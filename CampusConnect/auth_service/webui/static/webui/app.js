(() => {
  const $ = (id) => document.getElementById(id);
  const cfg = JSON.parse($("cfg").textContent);
  const store = {
    get reg() { return sessionStorage.getItem("cc_reg"); }, set reg(v) { v ? sessionStorage.setItem("cc_reg", v) : sessionStorage.removeItem("cc_reg"); },
    get access() { return localStorage.getItem("cc_access"); }, get refresh() { return localStorage.getItem("cc_refresh"); },
    setTokens(t) { if (t) { localStorage.setItem("cc_access", t.accessToken); localStorage.setItem("cc_refresh", t.refreshToken); } else { localStorage.removeItem("cc_access"); localStorage.removeItem("cc_refresh"); } },
  };
  const methods = cfg.methods;
  const labels = { PASSWORD: "Mot de passe", FINGERPRINT: "Clé d’accès", FACE: "Visage" };
  const roles = { STUDENT: "Étudiant", LECTURER: "Enseignant", ADMIN: "Administrateur" };
  const statuses = { ACTIVE: "Actif", PENDING_APPROVAL: "En attente de validation", REGISTERING: "Inscription en cours", REJECTED: "Refusé", SUSPENDED: "Suspendu" };

  function show(message = "", tone = "info") {
    const status = $("status");
    status.dataset.tone = tone;
    status.hidden = !message;
    status.textContent = message;
    if (tone === "error") status.scrollIntoView({ block: "nearest" });
  }

  function errorMessage(error) {
    if (error.name === "NotAllowedError" || error.name === "AbortError") return "La vérification a été annulée ou l’autorisation a été refusée. Tu peux réessayer.";
    if (error.name === "NotFoundError") return "Aucune caméra compatible n’a été trouvée.";
    if (error.name === "SecurityError") return "Ouvre CampusConnect via son adresse HTTPS ou via localhost pour utiliser une clé d’accès.";
    if (error instanceof TypeError) return "Impossible de joindre le service. Vérifie ta connexion et réessaie.";
    return error.message;
  }

  // ---------------------------------------------------------------- HTTP
  async function call(path, { method = "POST", body, token, form } = {}) {
    const headers = { Accept: "application/json" };
    if (token) headers.Authorization = "Bearer " + token;
    let payload;
    if (form) payload = form; else if (body !== undefined) { headers["Content-Type"] = "application/json"; payload = JSON.stringify(body); }
    const res = await fetch("/api/auth/" + path, { method, headers, body: payload });
    if (res.status === 204) return {};
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      const fieldNames = { email: "Adresse e-mail", password: "Mot de passe", phone: "Téléphone", firstName: "Prénom", lastName: "Nom" };
      const fields = Object.entries(data.details?.fields || {}).filter(([key, value]) => fieldNames[key] && Array.isArray(value));
      const message = fields.length ? fields.map(([key, value]) => `${fieldNames[key]} — ${value.join(" ")}`).join(" ")
        : data.message || "Le service ne peut pas traiter la demande. Réessaie dans un instant.";
      const error = new Error(message);
      error.data = data;
      error.status = res.status;
      throw error;
    }
    return data;
  }
  let refreshRequest;
  async function refreshTokens() {
    if (!refreshRequest) {
      refreshRequest = call("refresh", { body: { refreshToken: store.refresh } })
        .then(tokens => store.setTokens(tokens))
        .finally(() => { refreshRequest = null; });
    }
    await refreshRequest;
  }

  async function authed(path, opts = {}) {
    const previousAccess = store.access;
    try { return await call(path, { ...opts, token: previousAccess }); }
    catch (error) {
      if (error.status !== 401 || !store.refresh) throw error;
      if (store.access === previousAccess) await refreshTokens();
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
  let cancelCamera;
  async function captureFrames(getChallenge) {
    if (!navigator.mediaDevices || !window.isSecureContext) throw new Error("La caméra exige HTTPS (ou localhost).");
    const stream = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: "user", width: { ideal: 640 }, height: { ideal: 480 } } });
    const video = $("video"), canvas = $("canvas"), msg = $("cam-msg");
    const dialog = $("cam");
    const controller = new AbortController();
    const pause = async (ms) => { await wait(ms); controller.signal.throwIfAborted(); };
    cancelCamera = () => {
      controller.abort();
      stream.getTracks().forEach(track => track.stop());
      dialog.close();
    };
    video.srcObject = stream;
    dialog.showModal();
    try {
      msg.textContent = "Préparation…"; await pause(1200);
      const challenge = await getChallenge();
      controller.signal.throwIfAborted();
      const left = challenge.action === "TURN_LEFT";
      const grab = () => new Promise((resolve) => {
        canvas.width = video.videoWidth; canvas.height = video.videoHeight;
        canvas.getContext("2d").drawImage(video, 0, 0);
        canvas.toBlob(resolve, "image/jpeg", 0.85);
      });
      const frames = [];
      msg.textContent = "Regardez l'écran, de face…"; await pause(700); frames.push(await grab());
      msg.textContent = `${left ? "⬅️" : "➡️"} Tournez doucement la tête vers la ${left ? "GAUCHE" : "DROITE"} de l'écran`;
      await pause(500);
      for (let i = 0; i < 4; i++) { await pause(550); frames.push(await grab()); }
      msg.textContent = "Analyse…";
      return { challenge, frames };
    } finally {
      stream.getTracks().forEach(track => track.stop());
      video.srcObject = null;
      cancelCamera = undefined;
      dialog.close();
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

  // ---------------------------------------------------------------- Interface
  const loggedIn = () => Boolean(store.access || store.refresh);
  let currentTab = "login";
  let profile = null;
  let missingSteps = [];
  let activeAction = false;
  const academicSession = {
    token: () => store.access,
    refresh: async () => {
      if (!store.refresh) return false;
      await refreshTokens();
      return true;
    },
    expired: () => {
      store.setTokens(null);
      clearAccount();
      tab("login");
      show("Ta session a expiré. Connecte-toi à nouveau.", "error");
    },
  };
  const academic = window.campusAcademic(academicSession);
  const enrollment = window.campusEnrollments({...academicSession, role: () => profile?.role, login: () => tab("login")});

  function updateNav() {
    document.querySelectorAll("#tabs button").forEach(button => {
      const name = button.dataset.tab;
      const inAccount = ["account", "admin", "student", "school", "enrollment", "admissions"].includes(currentTab)
        || (currentTab === "campaigns" && loggedIn());
      if (name === "campaigns") button.hidden = false;
      else if (name === "enrollment") button.hidden = !inAccount || profile?.role !== "STUDENT";
      else if (name === "admissions") button.hidden = !inAccount || profile?.role !== "ADMIN";
      else if (name === "student") button.hidden = !inAccount || profile?.role !== "STUDENT";
      else if (name === "admin" || name === "school") button.hidden = !inAccount || profile?.role !== "ADMIN";
      else button.hidden = name === "account" ? !inAccount : inAccount;
      button.classList.toggle("on", name === currentTab);
      if (name === currentTab) button.setAttribute("aria-current", "page");
      else button.removeAttribute("aria-current");
    });
  }

  function tab(name, { focus = true, clear = true } = {}) {
    if (name === "register" && currentTab === "login" && !$("reg-done").hidden) {
      $("registration-form").reset();
      $("role-hint").hidden = true;
      registrationStage("info");
    }
    currentTab = name;
    document.querySelectorAll(".tab").forEach(section => { section.hidden = section.id !== name; });
    updateNav();
    if (clear) show();
    if (focus) {
      window.scrollTo(0, 0);
      $(name).querySelector("h1").focus({ preventScroll: true });
    }
    academic.close();
    enrollment.close();
    if (["campaigns", "enrollment", "admissions"].includes(name)) enrollment.open(name);
    if (name === "student" || name === "school") academic.open(name);
    if (name === "account") refreshAccount();
    if (name === "admin") refreshAdmin();
  }

  document.querySelectorAll("[data-tab], [data-go]").forEach(button => {
    button.addEventListener("click", () => { if (!activeAction) tab(button.dataset.tab || button.dataset.go); });
  });
  document.querySelectorAll("[data-password]").forEach(button => {
    button.addEventListener("click", () => {
      const input = $(button.dataset.password);
      const reveal = input.type === "password";
      input.type = reveal ? "text" : "password";
      button.textContent = reveal ? "Masquer" : "Afficher";
      button.setAttribute("aria-label", reveal ? "Masquer le mot de passe" : "Afficher le mot de passe");
    });
  });
  $("cam").addEventListener("cancel", event => {
    event.preventDefault();
    cancelCamera?.();
  });
  $("cam-cancel").addEventListener("click", () => cancelCamera?.());

  async function run(button, task) {
    if (activeAction) return;
    activeAction = true;
    button.disabled = true;
    button.setAttribute("aria-busy", "true");
    show("Action en cours…");
    try { await task(); }
    catch (error) { show(errorMessage(error), "error"); }
    finally {
      activeAction = false;
      button.disabled = button.id === "r-complete" && missingSteps.length > 0;
      button.removeAttribute("aria-busy");
    }
  }

  function bind(id, task) {
    $(id).addEventListener("click", () => run($(id), task));
  }

  function bindForm(form, button, task) {
    $(form).addEventListener("submit", event => {
      event.preventDefault();
      run($(button), task);
    });
  }

  function option(id, method) {
    $(id).hidden = !methods.includes(method);
  }

  option("l-fp", "FINGERPRINT");
  option("l-face", "FACE");
  option("face-hint", "FACE");
  option("login-password", "PASSWORD");
  option("l-pwd", "PASSWORD");
  $("login-identifier").hidden = !methods.includes("PASSWORD") && !methods.includes("FACE");
  $("login-alternatives").hidden = !methods.includes("FINGERPRINT") && !methods.includes("FACE");
  $("login-alternatives").querySelector(".divider").hidden = !methods.includes("PASSWORD");
  $("l-id").required = methods.includes("PASSWORD");
  $("l-pass").required = methods.includes("PASSWORD");
  for (const id of ["a-fp", "a-list", "a-del-fp"]) option(id, "FINGERPRINT");
  for (const id of ["a-face", "a-del-face"]) option(id, "FACE");
  $("account-biometrics").hidden = !methods.includes("FINGERPRINT") && !methods.includes("FACE");
  $("r-role").addEventListener("change", () => { $("role-hint").hidden = $("r-role").value === "STUDENT"; });

  function consent(token, kind, checkbox) {
    if (!$(checkbox).checked) {
      $(checkbox).focus();
      throw new Error("Coche la case de consentement pour continuer.");
    }
    return call("register/consent", { token, body: { kind, accepted: true } });
  }

  // -- inscription
  function registrationStage(stage) {
    const stages = ["info", "verify", "done"];
    const current = stages.indexOf(stage);
    stages.forEach((name, index) => {
      const item = $("progress-" + name);
      item.classList.toggle("complete", index < current);
      if (index === current) item.setAttribute("aria-current", "step");
      else item.removeAttribute("aria-current");
    });
    $("reg-form").hidden = stage !== "info";
    $("reg-steps").hidden = stage !== "verify";
    $("reg-done").hidden = stage !== "done";
    $("register-switch").hidden = stage === "done";
    const caption = $("register").querySelector(".page-heading p");
    caption.textContent = ["Renseigne tes informations pour commencer.", "Effectue les vérifications demandées pour ton compte.", "Ton inscription a été transmise."][current];
  }

  function renderSteps(data, focus = false) {
    registrationStage("verify");
    store.reg = data.registrationToken;
    const steps = ["FINGERPRINT", "FACE"].filter(method => methods.includes(method));
    missingSteps = steps.filter(step => data.requiredSteps.includes(step) && !data.completedSteps.includes(step));
    $("steps").replaceChildren();
    for (const step of steps) {
      const complete = data.completedSteps.includes(step);
      const li = document.createElement("li");
      const status = document.createElement("small");
      li.textContent = labels[step];
      li.dataset.done = complete;
      status.textContent = complete ? "Terminé" : data.requiredSteps.includes(step) ? "Obligatoire" : "Facultatif";
      li.append(status);
      $("steps").append(li);
    }
    $("r-fp").hidden = !steps.includes("FINGERPRINT") || data.completedSteps.includes("FINGERPRINT");
    $("r-face").hidden = !steps.includes("FACE") || data.completedSteps.includes("FACE");
    $("registration-biometrics").hidden = $("r-fp").hidden && $("r-face").hidden;
    $("r-complete").disabled = missingSteps.length > 0;
    $("finish-hint").textContent = missingSteps.length
      ? "Étapes à terminer : " + missingSteps.map(step => labels[step]).join(", ") + "."
      : "Tu peux finaliser ton inscription.";
    if (focus && currentTab === "register") $("steps-title").focus();
  }

  async function refreshSteps() {
    const status = await call("register/status", { method: "GET", token: store.reg });
    renderSteps({ ...status, registrationToken: store.reg });
  }

  bindForm("registration-form", "r-start", async () => {
    const data = await call("register", { body: {
      email: $("r-email").value, password: $("r-pass").value, firstName: $("r-first").value,
      lastName: $("r-last").value, phone: $("r-phone").value, requestedRole: $("r-role").value,
    } });
    $("l-id").value = $("r-email").value.trim();
    $("r-pass").value = "";
    renderSteps(data, true);
    show();
  });
  bindForm("resume-form", "r-resume", async () => {
    const data = await call("register/resume", { body: { identifier: $("rs-email").value, password: $("rs-pass").value } });
    $("l-id").value = $("rs-email").value.trim();
    $("rs-pass").value = "";
    renderSteps(data, true);
    show("Tu as repris ton inscription.", "success");
  });
  bind("r-fp", async () => {
    await consent(store.reg, "FINGERPRINT", "r-consent");
    await enrollFingerprint(store.reg);
    await refreshSteps();
    $("steps-title").focus();
    show("Clé d’accès enregistrée.", "success");
  });
  bind("r-face", async () => {
    await consent(store.reg, "FACE", "r-consent");
    await enrollFace(store.reg);
    await refreshSteps();
    $("steps-title").focus();
    show("Visage enregistré.", "success");
  });
  bind("r-complete", async () => {
    const result = await call("register/complete", { token: store.reg });
    store.reg = null;
    const active = result.status === "ACTIVE";
    $("done-title").textContent = active ? "Ton compte est prêt" : "Inscription en attente de validation";
    $("done-description").textContent = active
      ? `Connecte-toi avec ton adresse e-mail${result.matricule ? " ou ton matricule " + result.matricule : ""} pour accéder à ton compte.`
      : "Un administrateur doit approuver ton compte avant ta première connexion.";
    registrationStage("done");
    show();
    $("done-title").focus();
  });

  // -- connexion
  function afterLogin(tokens) {
    store.setTokens(tokens);
    $("l-pass").value = "";
    const next = new URLSearchParams(location.search).get("next");
    if (next && /^\/cmm\/[a-f0-9-]+$/i.test(next)) { location.href = next; return; }
    tab("account");
  }

  bindForm("login-form", "l-pwd", async () => {
    if (!methods.includes("PASSWORD")) { show(); return; }
    afterLogin(await call("login", { body: { identifier: $("l-id").value.trim(), password: $("l-pass").value } }));
  });
  bind("l-fp", async () => afterLogin(await loginFingerprint()));
  bind("l-face", async () => {
    const identifier = $("l-id").value.trim();
    if (!identifier) {
      $("l-id").focus();
      throw new Error("Saisis ton adresse e-mail ou ton matricule pour te connecter avec ton visage.");
    }
    afterLogin(await loginFace(identifier));
  });

  // -- compte
  function renderProfile(user) {
    const fields = [
      ["Nom", [user.firstName, user.lastName].filter(Boolean).join(" ")],
      ["Adresse e-mail", user.email], ["Matricule", user.matricule],
      ["Téléphone", user.phone], ["Type de compte", roles[user.role] || user.role],
      ["Statut", statuses[user.status] || user.status],
    ];
    $("me").replaceChildren(...fields.filter(([, value]) => value).map(([label, value]) => {
      const field = document.createElement("div");
      const term = document.createElement("dt");
      const description = document.createElement("dd");
      term.textContent = label;
      description.textContent = value;
      field.append(term, description);
      return field;
    }));
  }

  function clearAccount() {
    profile = null;
    academic.close();
    enrollment.close();
    $("acc-in").hidden = true;
    $("qr").hidden = true;
    $("qr").removeAttribute("src");
    $("me").replaceChildren();
    $("creds").replaceChildren();
    $("creds").hidden = true;
    $("a-consent").checked = false;
    for (const id of ["pending", "users", "audit"]) $(id).replaceChildren();
  }

  async function refreshAccount() {
    if (!loggedIn()) { tab("login"); return; }
    $("acc-out").hidden = false;
    $("account-info").textContent = "Chargement du compte…";
    $("account-retry").hidden = true;
    try {
      profile = await authed("me", { method: "GET" });
      renderProfile(profile);
      updateNav();
      $("acc-out").hidden = true;
      $("acc-in").hidden = false;
      $("qr-url").textContent = "Chargement du QR code…";
      $("qr").hidden = true;
      try {
        const qr = await authed("me/qr", { method: "GET" });
        $("qr").src = qr.imageDataUri;
        $("qr").hidden = false;
        $("qr-url").textContent = "Ouvre l’appareil photo d’un autre téléphone pour scanner ce code.";
      } catch (error) {
        $("qr").removeAttribute("src");
        $("qr-url").textContent = error.status === 404 || error.status === 410 ? "Aucun QR code actif." : errorMessage(error);
      }
    } catch (error) {
      clearAccount();
      if (error.status === 401) {
        store.setTokens(null);
        tab("login");
        show("Ta session a expiré. Connecte-toi à nouveau.", "error");
      } else {
        updateNav();
        $("account-info").textContent = errorMessage(error);
        $("account-retry").hidden = false;
      }
    }
  }

  $("account-retry").addEventListener("click", refreshAccount);
  async function accountConsent(kind) {
    if (!$("a-consent").checked) {
      $("a-consent").focus();
      throw new Error("Coche la case de consentement pour continuer.");
    }
    return authed("biometrics/consent", { body: { kind, accepted: true } });
  }
  bind("a-fp", async () => {
    await accountConsent("FINGERPRINT");
    await enrollFingerprint(store.access);
    if (!$("creds").hidden) await listCredentials();
    show("Clé d’accès ajoutée.", "success");
  });
  bind("a-face", async () => {
    await accountConsent("FACE");
    await enrollFace(store.access);
    show("Visage enregistré.", "success");
  });

  async function listCredentials() {
    const data = await authed("webauthn/credentials", { method: "GET" });
    const list = $("creds");
    list.hidden = false;
    list.replaceChildren();
    data.credentials.forEach((credential, index) => {
      const item = document.createElement("li");
      item.textContent = `Clé d’accès ${index + 1} · ajoutée le ${formatDate(credential.createdAt)}`;
      const actions = document.createElement("div");
      actions.className = "actions";
      actions.append(actionButton("Révoquer la clé", async () => {
        await authed(`webauthn/credentials/${credential.id}`, { method: "DELETE" });
        await listCredentials();
        $("a-list").focus();
        show("Clé d’accès révoquée.", "success");
      }, "danger", "Révoquer cette clé d’accès ?"));
      item.append(actions);
      list.append(item);
    });
    if (!data.credentials.length) emptyList(list, "Aucune clé d’accès enregistrée.");
  }
  bind("a-list", async () => { await listCredentials(); show(); });
  bind("a-del-face", async () => {
    if (!window.confirm("Supprimer les données faciales enregistrées ?")) { show(); return; }
    await authed("face", { method: "DELETE" });
    show("Données faciales supprimées.", "success");
  });
  bind("a-del-fp", async () => {
    if (!window.confirm("Retirer ton consentement et supprimer toutes les clés d’accès associées ?")) { show(); return; }
    await authed("biometrics/consent?kind=FINGERPRINT", { method: "DELETE" });
    $("a-consent").checked = false;
    if (!$("creds").hidden) await listCredentials();
    show("Consentement retiré et clés d’accès supprimées.", "success");
  });
  bind("a-refresh", async () => { await refreshTokens(); show("Session actualisée.", "success"); });
  bind("a-logout", async () => {
    try { await authed("logout", { body: { refreshToken: store.refresh } }); } catch {}
    store.setTokens(null);
    clearAccount();
    tab("login");
    show("Tu es déconnecté.", "success");
  });

  // -- administration
  function emptyList(list, message) {
    const item = document.createElement("li");
    item.className = "hint";
    item.textContent = message;
    list.append(item);
  }

  function formatDate(date) {
    if (!date) return "";
    const value = new Date(date);
    return Number.isNaN(value.getTime()) ? "" : value.toLocaleString("fr", { dateStyle: "medium", timeStyle: "short" });
  }

  function actionButton(label, fn, style = "secondary", confirmation = "") {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = label;
    button.className = style;
    button.addEventListener("click", () => {
      if (!confirmation || window.confirm(confirmation)) run(button, fn);
    });
    return button;
  }

  async function refreshAdmin() {
    $("adm-in").hidden = true;
    $("adm-out").hidden = false;
    $("adm-out").textContent = "Chargement des inscriptions…";
    try {
      await listPending();
      $("adm-out").hidden = true;
      $("adm-in").hidden = false;
    } catch (error) {
      $("adm-out").textContent = error.status === 403 ? "L’accès est réservé aux administrateurs." : errorMessage(error);
    }
  }

  function userRow(user) {
    const item = document.createElement("li");
    const name = document.createElement("strong");
    const details = document.createElement("small");
    name.textContent = [user.firstName, user.lastName].filter(Boolean).join(" ") || user.email;
    details.textContent = [
      user.email, roles[user.role || user.requestedRole], statuses[user.status] || user.status, user.matricule,
    ].filter(Boolean).join(" · ");
    const actions = document.createElement("div");
    actions.className = "actions";
    item.append(name, details, actions);
    return { item, actions };
  }

  async function listPending() {
    const data = await authed("registrations", { method: "GET" });
    const list = $("pending");
    list.replaceChildren();
    for (const user of data.items) {
      const { item, actions } = userRow(user);
      const decide = async (resolution, body, message) => {
        await authed(`users/${user.id}/${resolution}`, { body });
        await listPending();
        if ($("users").children.length) await listUsers();
        $("ad-pending").focus();
        show(message, "success");
      };
      actions.append(
        actionButton("Approuver", () => decide("approve", {}, "Inscription approuvée.")),
        actionButton("Refuser", () => decide("reject", { reason: "Refusé depuis l’interface CampusConnect" }, "Inscription refusée."), "danger", `Refuser l’inscription de ${user.email} ?`),
      );
      list.append(item);
    }
    if (!data.items.length) emptyList(list, "Aucune inscription en attente.");
  }

  async function listUsers() {
    const data = await authed("users", { method: "GET" });
    const list = $("users");
    list.replaceChildren();
    $("ad-users").textContent = "Actualiser les utilisateurs";
    for (const user of data.items) {
      const { item, actions } = userRow(user);
      if (user.status === "ACTIVE") {
        const changeQR = async (operation, reason, message) => {
          await authed(`users/${user.id}/qr/${operation}`, { body: { reason } });
          await listUsers();
          $("ad-users").focus();
          show(message, "success");
        };
        actions.append(
          actionButton("Régénérer le QR", () => changeQR("regenerate", "Régénéré depuis CampusConnect", "Nouveau QR code généré."), "secondary", `Remplacer le QR code de ${user.email} ?`),
          actionButton("Révoquer le QR", () => changeQR("revoke", "Révoqué depuis CampusConnect", "QR code révoqué."), "danger", `Révoquer le QR code de ${user.email} ?`),
        );
      }
      list.append(item);
    }
    if (!data.items.length) emptyList(list, "Aucun utilisateur à afficher.");
  }

  bind("ad-pending", async () => { await listPending(); show(); });
  bind("ad-users", async () => { await listUsers(); show(); });
  bind("ad-audit", async () => {
    const data = await authed("audit?pageSize=25", { method: "GET" });
    const list = $("audit");
    list.replaceChildren();
    for (const entry of data.items) {
      const item = document.createElement("li");
      const date = document.createElement("small");
      item.textContent = `${entry.success ? "Confirmé" : "Échec"} · ${entry.eventType}`;
      date.textContent = [formatDate(entry.createdAt), labels[entry.method] || entry.method, entry.reason].filter(Boolean).join(" · ");
      item.append(date);
      list.append(item);
    }
    if (!data.items.length) emptyList(list, "Aucun événement à afficher.");
    show();
  });

  $("workspace").hidden = false;
  $("tabs").hidden = false;
  if (new URLSearchParams(location.search).has("next")) {
    updateNav();
  } else if (loggedIn()) tab("account", { focus: false });
  else if (store.reg) {
    tab("register", { focus: false });
    refreshSteps().catch(error => {
      if (error.status === 401 || error.status === 403) {
        store.reg = null;
        show("Reprends ton inscription avec ton adresse e-mail et ton mot de passe.");
      } else show(errorMessage(error), "error");
    });
  } else updateNav();

  // Diagnostic proxy : l'origine reconstruite par le serveur doit être celle du navigateur,
  // sinon les clés d'accès (WebAuthn) et les QR codes échouent (typiquement derrière un tunnel HTTPS).
  if (cfg.serverOrigin && cfg.serverOrigin !== location.origin) {
    const warning = $("origin-warning");
    warning.textContent = `Configuration proxy à corriger : le serveur voit « ${cfg.serverOrigin} » alors que ce navigateur est sur « ${location.origin} ». Les clés d’accès et les QR codes échoueront (voir le README, section Téléphone).`;
    warning.hidden = false;
  }
})();
