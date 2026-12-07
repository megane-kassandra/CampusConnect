(() => {
  const $ = (id) => document.getElementById(id);
  const cfg = JSON.parse($("cfg").textContent);
  const store = {
    get reg() { return sessionStorage.getItem("cc_reg"); }, set reg(v) { v ? sessionStorage.setItem("cc_reg", v) : sessionStorage.removeItem("cc_reg"); },
    get access() { return localStorage.getItem("cc_access"); }, get refresh() { return localStorage.getItem("cc_refresh"); },
    setTokens(t) { if (t) { localStorage.setItem("cc_access", t.accessToken); localStorage.setItem("cc_refresh", t.refreshToken); } else { localStorage.removeItem("cc_access"); localStorage.removeItem("cc_refresh"); } },
  };
  const show = (v) => { $("status").textContent = typeof v === "string" ? v : JSON.stringify(v, null, 2); };
  $("env").textContent = `Étapes obligatoires : ${cfg.required.join(", ") || "aucune (mode démo)"} · Méthodes actives : ${cfg.methods.join(", ")}`;

  // ---------------------------------------------------------------- HTTP
  async function call(path, { method = "POST", body, token, form } = {}) {
    const headers = { Accept: "application/json" };
    if (token) headers.Authorization = "Bearer " + token;
    let payload;
    if (form) payload = form; else if (body !== undefined) { headers["Content-Type"] = "application/json"; payload = JSON.stringify(body); }
    const res = await fetch("/api/auth/" + path, { method, headers, body: payload });
    if (res.status === 204) return {};
    const data = await res.json().catch(() => ({}));
    if (!res.ok) { const e = new Error(`${data.code || "HTTP " + res.status} — ${data.message || ""}`); e.data = data; e.status = res.status; throw e; }
    return data;
  }
  async function authed(path, opts = {}) {
    try { return await call(path, { ...opts, token: store.access }); }
    catch (e) {
      if (e.status !== 401 || !store.refresh) throw e;
      store.setTokens(await call("refresh", { body: { refreshToken: store.refresh } }));
      return call(path, { ...opts, token: store.access });
    }
  }

  // ---------------------------------------------------------------- WebAuthn
  const decode = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(s.length / 4) * 4, "=")), (c) => c.charCodeAt(0));
  const encode = (buf) => { if (buf == null) return null; let s = ""; for (const b of new Uint8Array(buf)) s += String.fromCharCode(b); return btoa(s).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, ""); };
  const creation = (o) => PublicKeyCredential.parseCreationOptionsFromJSON ? PublicKeyCredential.parseCreationOptionsFromJSON(o)
    : { ...o, challenge: decode(o.challenge), user: { ...o.user, id: decode(o.user.id) }, excludeCredentials: (o.excludeCredentials || []).map((c) => ({ ...c, id: decode(c.id) })) };
  const assertion = (o) => PublicKeyCredential.parseRequestOptionsFromJSON ? PublicKeyCredential.parseRequestOptionsFromJSON(o)
    : { ...o, challenge: decode(o.challenge), allowCredentials: (o.allowCredentials || []).map((c) => ({ ...c, id: decode(c.id) })) };
  const serialize = (c) => {
    if (typeof c.toJSON === "function") return c.toJSON();
    const r = c.response, response = { clientDataJSON: encode(r.clientDataJSON) };
    if (r.attestationObject) { response.attestationObject = encode(r.attestationObject); if (r.getTransports) response.transports = r.getTransports(); }
    else { response.authenticatorData = encode(r.authenticatorData); response.signature = encode(r.signature); response.userHandle = encode(r.userHandle); }
    return { id: c.id, rawId: encode(c.rawId), type: c.type, response, authenticatorAttachment: c.authenticatorAttachment || undefined, clientExtensionResults: c.getClientExtensionResults() };
  };
  const needSecure = () => { if (!window.isSecureContext || !window.PublicKeyCredential) throw new Error("HTTPS (ou localhost) et un navigateur compatible WebAuthn sont requis."); };

  async function enrollFingerprint(token) {
    needSecure();
    const options = await call("register/fingerprint/options", { token });
    show("Confirme avec ton empreinte sur l'appareil…");
    const cred = await navigator.credentials.create({ publicKey: creation(options.publicKey) });
    if (!cred) throw new Error("Enrôlement annulé.");
    return call("register/fingerprint/verify", { token, body: { challengeId: options.challengeId, response: serialize(cred) } });
  }
  async function loginFingerprint() {
    needSecure();
    const options = await call("webauthn/login/options");
    show("Choisis ta passkey et confirme avec ton empreinte…");
    const cred = await navigator.credentials.get({ publicKey: assertion(options.publicKey) });
    if (!cred) throw new Error("Vérification annulée.");
    return call("webauthn/login/verify", { body: { challengeId: options.challengeId, response: serialize(cred) } });
  }

  // ---------------------------------------------------------------- Caméra + vivacité
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  async function captureFrames(getChallenge) {
    if (!navigator.mediaDevices || !window.isSecureContext) throw new Error("La caméra exige HTTPS (ou localhost).");
    const stream = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } } });
    const video = $("video"), canvas = $("canvas"), msg = $("cam-msg");
    video.srcObject = stream; $("cam").hidden = false;
    try {
      msg.textContent = "Préparation…"; await wait(1200);
      const challenge = await getChallenge();
      const left = challenge.action === "TURN_LEFT";
      const grab = () => new Promise((resolve) => {
        canvas.width = video.videoWidth; canvas.height = video.videoHeight;
        canvas.getContext("2d").drawImage(video, 0, 0);
        canvas.toBlob(resolve, "image/jpeg", 0.85);
      });
      const frames = [];
      msg.textContent = "Regardez l'écran, de face…"; await wait(700); frames.push(await grab());
      msg.textContent = `${left ? "⬅️" : "➡️"} Tournez doucement la tête vers la ${left ? "GAUCHE" : "DROITE"} de l'écran`;
      await wait(500);
      for (let i = 0; i < 4; i++) { await wait(550); frames.push(await grab()); }
      msg.textContent = "Analyse…";
      return { challenge, frames };
    } finally {
      stream.getTracks().forEach((t) => t.stop()); video.srcObject = null;
      setTimeout(() => { $("cam").hidden = true; }, 400);
    }
  }
  function framesForm(frames, extra = {}) {
    const f = new FormData();
    Object.entries(extra).forEach(([k, v]) => f.append(k, v));
    frames.forEach((b, i) => f.append("frames", b, `frame${i}.jpg`));
    return f;
  }
  async function enrollFace(token) {
    const { challenge, frames } = await captureFrames(() => call("register/face/challenge", { token }));
    return call("register/face", { token, form: framesForm(frames, { challengeId: challenge.challengeId }) });
  }
  async function loginFace(identifier) {
    const { challenge, frames } = await captureFrames(() => call("face/challenge", { body: { identifier } }));
    return call("face/verify", { form: framesForm(frames, { identifier, challengeId: challenge.challengeId }) });
  }

  // ---------------------------------------------------------------- UI
  function tab(name) {
    document.querySelectorAll(".tab").forEach((s) => { s.hidden = s.id !== name; });
    document.querySelectorAll("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.tab === name));
    if (name === "account") refreshAccount(); if (name === "admin") refreshAdmin();
  }
  document.querySelectorAll("#tabs button").forEach((b) => b.addEventListener("click", () => tab(b.dataset.tab)));
  function bind(id, fn) {
    $(id).addEventListener("click", async () => {
      const b = $(id); b.disabled = true;
      try { await fn(); } catch (e) { show(`${e.name === "Error" ? "" : e.name + " : "}${e.message}`); }
      finally { b.disabled = false; }
    });
  }
  const consent = (token, kind, checkbox) => {
    if (!$(checkbox).checked) throw new Error("Accepte d'abord le consentement biométrique.");
    return call("register/consent", { token, body: { kind, accepted: true } });
  };

  // -- inscription
  function renderSteps(r) {
    $("reg-form").hidden = true; $("reg-steps").hidden = false;
    store.reg = r.registrationToken;
    const li = (s) => `<li>${r.completedSteps.includes(s) ? "✅" : "⬜"} ${s === "FINGERPRINT" ? "Empreinte" : "Visage"} ${r.requiredSteps.includes(s) ? "(obligatoire)" : "(facultatif)"}</li>`;
    $("steps").innerHTML = li("FINGERPRINT") + li("FACE");
    $("r-fp").hidden = !cfg.methods.includes("FINGERPRINT"); $("r-face").hidden = !cfg.methods.includes("FACE");
  }
  async function refreshSteps() { const st = await call("register/status", { method: "GET", token: store.reg }); renderSteps({ ...st, registrationToken: store.reg }); }
  bind("r-start", async () => {
    const r = await call("register", { body: { email: $("r-email").value, password: $("r-pass").value, firstName: $("r-first").value, lastName: $("r-last").value, phone: $("r-phone").value, requestedRole: $("r-role").value } });
    renderSteps(r); show("Compte créé (statut REGISTERING). Termine les étapes puis finalise.");
  });
  bind("r-resume", async () => { const r = await call("register/resume", { body: { identifier: $("rs-email").value, password: $("rs-pass").value } }); renderSteps(r); show("Inscription reprise."); });
  bind("r-fp", async () => { await consent(store.reg, "FINGERPRINT", "r-consent"); const r = await enrollFingerprint(store.reg); await refreshSteps(); show(r); });
  bind("r-face", async () => { await consent(store.reg, "FACE", "r-consent"); const r = await enrollFace(store.reg); await refreshSteps(); show(r); });
  bind("r-complete", async () => {
    try {
      const r = await call("register/complete", { token: store.reg });
      store.reg = null; show(r);
      if (r.status === "ACTIVE") show({ ...r, qr: r.qr ? { ...r.qr, imageDataUri: "(voir l'onglet Mon compte après connexion)" } : undefined, message: "Compte actif. Connecte-toi." });
      else show({ ...r, message: "En attente d'approbation par un administrateur." });
      $("reg-steps").hidden = true; $("reg-form").hidden = false; tab("login");
    } catch (e) { if (e.data && e.data.details && e.data.details.missingSteps) { show(`Étapes manquantes : ${e.data.details.missingSteps.join(", ")}`); return; } throw e; }
  });

  // -- connexion
  async function afterLogin(tokens) {
    store.setTokens(tokens);
    const next = new URLSearchParams(location.search).get("next");
    if (next && next.startsWith("/cmm/")) { location.href = next; return; }
    show("Connecté ✅"); tab("account");
  }
  bind("l-pwd", async () => afterLogin(await call("login", { body: { identifier: $("l-id").value, password: $("l-pass").value } })));
  bind("l-fp", async () => afterLogin(await loginFingerprint()));
  bind("l-face", async () => { if (!$("l-id").value) throw new Error("Saisis ton email ou matricule."); afterLogin(await loginFace($("l-id").value)); });

  // -- compte
  async function refreshAccount() {
    if (!store.access && !store.refresh) { $("acc-out").hidden = false; $("acc-in").hidden = true; return; }
    try {
      const me = await authed("me", { method: "GET" });
      $("acc-out").hidden = true; $("acc-in").hidden = false; $("me").textContent = JSON.stringify(me, null, 2);
      try { const qr = await authed("me/qr", { method: "GET" }); $("qr").src = qr.imageDataUri; $("qr-url").textContent = "Scanne-le avec l'appareil photo d'un autre téléphone."; }
      catch (e) { $("qr").removeAttribute("src"); $("qr-url").textContent = "Aucun QR actif (" + e.message + ")."; }
    } catch (e) { store.setTokens(null); $("acc-out").hidden = false; $("acc-in").hidden = true; }
  }
  const accConsent = (kind) => { if (!$("a-consent").checked) throw new Error("Accepte d'abord le consentement."); return authed("biometrics/consent", { body: { kind, accepted: true } }); };
  bind("a-fp", async () => { await accConsent("FINGERPRINT"); show(await enrollFingerprint(store.access)); });
  bind("a-face", async () => { await accConsent("FACE"); show(await enrollFace(store.access)); });
  bind("a-list", async () => {
    const d = await authed("webauthn/credentials", { method: "GET" }); const ul = $("creds"); ul.replaceChildren();
    d.credentials.forEach((c) => { const li = document.createElement("li"); li.textContent = `Passkey ${c.id} — ${c.createdAt} `;
      const b = document.createElement("button"); b.className = "danger"; b.textContent = "Révoquer";
      b.onclick = async () => { await authed(`webauthn/credentials/${c.id}`, { method: "DELETE" }); li.remove(); show("Passkey révoquée."); };
      li.appendChild(b); ul.appendChild(li); });
    if (!d.credentials.length) ul.textContent = "Aucune passkey.";
  });
  bind("a-del-face", async () => { await authed("face", { method: "DELETE" }); show("Gabarits faciaux supprimés."); });
  bind("a-del-fp", async () => { await authed("biometrics/consent?kind=FINGERPRINT", { method: "DELETE" }); show("Consentement retiré : passkeys supprimées côté serveur."); });
  bind("a-refresh", async () => { store.setTokens(await call("refresh", { body: { refreshToken: store.refresh } })); show("Jeton rafraîchi (rotation du refresh token)."); });
  bind("a-logout", async () => { try { await authed("logout", { body: { refreshToken: store.refresh } }); } catch (_) {} store.setTokens(null); show("Déconnecté."); refreshAccount(); });

  // -- admin
  async function refreshAdmin() {
    try { await authed("registrations?pageSize=1", { method: "GET" }); $("adm-out").hidden = true; $("adm-in").hidden = false; listPending(); }
    catch (e) { $("adm-out").hidden = false; $("adm-in").hidden = true; }
  }
  function row(ul, u, buttons) {
    const li = document.createElement("li"); li.textContent = `${u.firstName} ${u.lastName} — ${u.email} — ${u.requestedRole}→${u.role || "?"} — ${u.status}${u.matricule ? " — " + u.matricule : ""} `;
    buttons.forEach(([label, fn, cls]) => { const b = document.createElement("button"); b.textContent = label; if (cls) b.className = cls; b.onclick = async () => { try { show(await fn()); await Promise.all([listPending(), listUsers()]); } catch (e) { show(e.message); } }; li.appendChild(b); });
    ul.appendChild(li);
  }
  async function listPending() {
    const d = await authed("registrations", { method: "GET" }); const ul = $("pending"); ul.replaceChildren();
    d.items.forEach((u) => row(ul, u, [["Approuver", () => authed(`users/${u.id}/approve`, { body: {} })], ["Refuser", () => authed(`users/${u.id}/reject`, { body: { reason: "Refusé depuis l'interface de test" } }), "danger"]]));
    if (!d.items.length) ul.textContent = "Aucune inscription en attente.";
  }
  async function listUsers() {
    const d = await authed("users", { method: "GET" }); const ul = $("users"); ul.replaceChildren();
    d.items.forEach((u) => row(ul, u, u.status === "ACTIVE" ? [["Régénérer QR", () => authed(`users/${u.id}/qr/regenerate`, { body: { reason: "Régénéré (test)" } }).then((q) => ({ url: q.url }))], ["Révoquer QR", () => authed(`users/${u.id}/qr/revoke`, { body: { reason: "Révoqué (test)" } }).then(() => "QR révoqué")]] : []));
  }
  bind("ad-pending", listPending); bind("ad-users", listUsers);
  bind("ad-audit", async () => { const d = await authed("audit?pageSize=25", { method: "GET" }); $("audit").textContent = d.items.map((e) => `${e.createdAt.slice(11, 19)} ${e.success ? "✓" : "✗"} ${e.eventType} ${e.method} ${e.reason}`).join("\n"); });

  if (store.reg) refreshSteps().then(() => show("Inscription en cours reprise.")).catch(() => { store.reg = null; });
  if (new URLSearchParams(location.search).get("next")) tab("login");
})();
