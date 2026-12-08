(() => {
  const PREFIX = "/api/enrollments/v1";
  const typeNames = { FIRST_ADMISSION: "Première admission", REENROLLMENT: "Réinscription" };
  const labels = {
    BROUILLON: "Brouillon", PUBLIEE: "Publiée", FERMEE: "Fermée", SOUMIS: "Soumis",
    EN_INSTRUCTION: "En instruction", A_CORRIGER: "À corriger", APPROUVE: "Approuvé",
    REFUSE: "Refusé", FINALISE: "Finalisé", RETIRE: "Retiré", PENDING: "En attente", VERIFIED: "Vérifié",
    REJECTED: "Rejeté", ACTIVE: "Active", DRAFT: "Brouillon", CONFIRMED: "Confirmé",
    REQUIRED: "Obligatoire", OPTIONAL: "Optionnelle", RETAKE: "À reprendre",
    DOCUMENT_UPLOADED: "Justificatif déposé", APPLICATION_SUBMITTED: "Dossier soumis",
    APPLICATION_RESUBMITTED: "Dossier soumis à nouveau", REVIEW_STARTED: "Prise en charge",
    DECISION_REQUEST_CHANGES: "Corrections demandées", DECISION_APPROVE: "Admission approuvée",
    DECISION_REJECT: "Admission refusée", ENROLLMENT_FINALIZED: "Inscription finalisée", APPLICATION_WITHDRAWN: "Dossier retiré",
    SUBMIT_APPLICATION: "Compléter et déposer le dossier", CORRECT_APPLICATION: "Apporter les corrections demandées",
    WAIT_FOR_REVIEW: "Attendre la décision de la scolarité", CLOSED: "Dossier clôturé",
    CHOOSE_SUBJECTS: "Choisir les UE", STUDENT_LINK: "Liaison Student à effectuer par la scolarité",
    FINALIZATION: "Finalisation à effectuer par la scolarité",
  };
  const status = code => labels[code] || (code?.endsWith("_VERIFICATION") ? "Contrôle en attente : " + code.split("_VERIFICATION")[0] : code);
  const local = iso => new Intl.DateTimeFormat("fr-CM", {
    timeZone: "Africa/Douala", dateStyle: "medium", timeStyle: "short",
  }).format(new Date(iso));
  const offerName = offer => [offer.facultyLabel, offer.programLabel, offer.levelLabel].join(" · ");
  const oneOf = (value, ...allowed) => allowed.includes(value);
  let uniqueId = 0;

  function el(tag, value = "", css = "") {
    const node = document.createElement(tag);
    node.textContent = value;
    node.className = css;
    return node;
  }
  function box(tag, css, ...items) {
    const node = el(tag, "", css);
    node.append(...items.filter(Boolean));
    return node;
  }
  function button(label, action, css = "secondary") {
    const node = el("button", label, css);
    node.type = "button";
    node.addEventListener("click", async () => {
      node.disabled = true;
      try { await action(); } finally { node.disabled = false; }
    });
    return node;
  }
  function card(title, ...items) {
    return box("section", "subcard academic-card", el("h2", title), ...items);
  }
  function field(label, control) {
    const caption = el("label", label);
    control.id = "inscription-field-" + (++uniqueId);
    caption.htmlFor = control.id;
    return box("div", "academic-field", caption, control);
  }
  function input(name, value = "", type = "text", required = false) {
    const node = el(type === "textarea" ? "textarea" : "input");
    if (type !== "textarea") node.type = type;
    node.name = name;
    node.value = value;
    node.required = required;
    return node;
  }
  function select(name, options, value = "") {
    const node = el("select");
    node.name = name;
    for (const [key, title] of options) node.append(new Option(title, key));
    if (value) node.value = value;
    return node;
  }
  function paragraph(text) { return el("p", text, "hint"); }
  function dataOf(form) { return Object.fromEntries(new FormData(form)); }
  function csv(value) { return value.split(",").map(item => item.trim().toUpperCase()).filter(Boolean); }
  function termsFromJson(value) {
    try {
      const parsed = JSON.parse(value);
      if (Array.isArray(parsed)) return parsed;
    } catch { /* Le formulaire reste affiché pour corriger la saisie. */ }
    throw new Error("Saisis un tableau JSON de semestres valide.");
  }
  function doualaInput(iso) {
    return iso ? new Date(new Date(iso).getTime() + 3600000).toISOString().slice(0, 16) : "";
  }
  function toInstant(value) {
    if (!value) return null;
    return new Date(value + ":00+01:00").toISOString();
  }

  window.campusEnrollments = session => {
    const panels = ["campaigns", "enrollment", "admissions"].map(name => document.getElementById(name + "-panel"));
    let pending = new AbortController();
    const scope = name => {
      pending.abort();
      pending = new AbortController();
      const { signal } = pending;
      const panel = document.getElementById(name + "-panel");
      const notice = el("p", "", "academic-notice");
      notice.hidden = true;
      notice.setAttribute("role", "status");
      const content = box("div", "academic-content", paragraph("Chargement…"));
      panel.replaceChildren(notice, content);
      let refreshRevision;
      let busy = false;
      function message(text, error = false) {
        if (signal.aborted) return;
        notice.textContent = text;
        notice.hidden = !text;
        notice.dataset.tone = error ? "error" : "success";
      }
      async function request(path, { method = "GET", data, headers = {}, publicAccess = false, file = false } = {}) {
        const send = () => fetch(path.startsWith("/api/") ? path : PREFIX + path, {
          method, signal, cache: "no-store",
          headers: {
            Accept: file ? "*/*" : "application/json",
            ...(!publicAccess && session.token() ? { Authorization: "Bearer " + session.token() } : {}),
            ...(data && !(data instanceof FormData) ? { "Content-Type": "application/json" } : {}),
            ...headers,
          },
          body: data instanceof FormData ? data : data ? JSON.stringify(data) : undefined,
        });
        const token = session.token();
        let response = await send();
        if (response.status === 401 && !publicAccess) {
          try {
            if (session.token() !== token || await session.refresh()) response = await send();
          } catch (error) {
            if (signal.aborted || !oneOf(error.status, 401, 403)) throw error;
          }
          if (response.status === 401 && !signal.aborted) session.expired();
        }
        if (file && response.ok) return response.blob();
        const body = await response.json().catch(() => null);
        if (!response.ok || !body) {
          const error = new Error(body?.message || "Service d’inscription indisponible. Réessaie.");
          error.status = response.status;
          error.code = body?.code;
          throw error;
        }
        return body;
      }

      async function run(action) {
        if (signal.aborted || busy) return;
        busy = true;
        message("");
        try { await action(); }
        catch (error) {
          if (signal.aborted) return;
          message(error.message, true);
          if (error.status === 412 && refreshRevision) {
            try { await refreshRevision(); }
            catch (refetchError) { message(refetchError.message, true); }
          }
        } finally { busy = false; }
      }

      function form(label, fields, action) {
        const submit = el("button", label);
        submit.type = "submit";
        const form = box("form", "form-stack", ...fields, submit);
        form.addEventListener("submit", event => {
          event.preventDefault();
          submit.disabled = true;
          run(() => action(dataOf(form), form)).finally(() => { submit.disabled = false; });
        });
        return form;
      }

      return {
        signal, content, message, request, run, form,
        action(label, action, css) { return button(label, () => run(action), css); },
        revision(action) { refreshRevision = action; },
        fail(error, retry) {
          if (signal.aborted) return;
          message(error.message, true);
          content.replaceChildren(button("Réessayer", retry));
        },
      };
    };

    function close() {
      pending.abort();
      panels.forEach(panel => panel.replaceChildren());
    }

    function pages(view, page, show) {
      const prior = button("Précédent", () => show(page.page - 1));
      const next = button("Suivant", () => show(page.page + 1));
      prior.disabled = !page.page;
      next.disabled = (page.page + 1) * page.size >= page.totalItems;
      return view.signal.aborted ? el("div") : box("div", "actions", prior, paragraph("Page " + (page.page + 1)), next);
    }

    async function download(view, url, name) {
      const blob = await view.request(url, { file: true });
      const object = URL.createObjectURL(blob);
      const anchor = Object.assign(document.createElement("a"), {href: object, download: name});
      document.body.append(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(object), 30000);
    }

    function campaignInfo(c) {
      const list = [
        paragraph(offerName(c.offer) + " · " + c.offer.yearCode),
        paragraph("Du " + local(c.opensAt) + " au " + local(c.closesAt) + " (Douala)"),
        paragraph((c.status === "PUBLIEE" && Date.now() >= Date.parse(c.closesAt) ? "Dépôt clos" : status(c.status))
          + " · " + c.settings.types.map(type => typeNames[type]).join(", ")),
      ];
      if (c.settings.description) list.push(el("p", c.settings.description));
      if (c.policy.requiredDocuments.length) list.push(paragraph("Pièces obligatoires : " + c.policy.requiredDocuments.join(", ")));
      if (c.policy.requiredChecks.length) list.push(paragraph("Contrôles prévus : " + c.policy.requiredChecks.join(", ")));
      if (c.settings.feesXaf !== null && c.settings.feesXaf !== undefined) list.push(paragraph("Frais annoncés : " + c.settings.feesXaf + " FCFA"));
      if (c.settings.communique) {
        const link = el("a", "Lire le communiqué");
        link.href = c.settings.communique;
        list.push(link);
      }
      return list;
    }

    async function publicCatalog(name = "campaigns", page = 0, filters = {}) {
      const view = scope(name);
      try {
        const query = new URLSearchParams({ page, ...filters });
        const result = await view.request("/campaigns?" + query, { publicAccess: true });
        if (view.signal.aborted) return;
        const filter = view.form("Filtrer", [
          field("Année académique, ex. 2026-2027", input("yearCode", filters.yearCode)),
          box("div", "field-grid",
            field("Code établissement", input("facultyCode", filters.facultyCode)),
            field("Code filière", input("programCode", filters.programCode))),
          field("Parcours", select("type", [["", "Tous"], ...Object.entries(typeNames)], filters.type)),
        ], data => publicCatalog(name, 0, Object.fromEntries(Object.entries(data).filter(([, value]) => value))));
        const cards = result.items.map(c => {
          const actions = [];
          const open = c.status === "PUBLIEE" && Date.now() >= Date.parse(c.opensAt) && Date.now() < Date.parse(c.closesAt);
          if (open && session.role() === "STUDENT") {
            const key = crypto.randomUUID();
            actions.push(view.form("Ouvrir un dossier", [
              field("Type de dossier", select("type", c.settings.types.map(type => [type, typeNames[type]]))),
            ], async ({ type }) => {
              const created = await view.request("/applications", { method: "POST",
                data: { campaignId: c.id, type, fields: {} }, headers: { "Idempotency-Key": key } });
              await showApplication(name, created.id);
            }));
          } else if (open && !session.role()) actions.push(button("Se connecter pour déposer", session.login));
          if (!open && session.role() === "STUDENT") actions.push(button("Suivre un dossier", () => listing(name)));
          return card(c.code, ...campaignInfo(c), ...actions);
        });
        view.content.replaceChildren(
          box("div", "actions", ...(session.role() === "STUDENT" ? [button("Mes dossiers", () => listing(name))] : [])),
          card("Rechercher une campagne", filter),
          ...cards, ...(cards.length ? [] : [paragraph("Aucune campagne ne correspond à la recherche.")]),
          pages(view,result,p => publicCatalog(name,p,filters)),
        );
      } catch (error) { view.fail(error, () => publicCatalog(name,page,filters)); }
    }

    function staffNav() {
      return box("div", "actions",
        button("File des dossiers", () => listing("admissions")),
        button("Gérer les campagnes", () => manageCampaigns()),
        button("Ouvrir au guichet", () => counter()));
    }

    async function listing(name, page = 0, filters = {}) {
      const view = scope(name);
      const admin = name === "admissions";
      try {
        const result = await view.request("/applications?" + new URLSearchParams({ page, ...filters }));
        if (view.signal.aborted) return;
        const items = result.items.map(a => box("li", "academic-item",
          box("div", "", el("strong", a.reference),
            el("small", [a.applicantName, typeNames[a.type], status(a.status)].filter(Boolean).join(" · "))),
          button("Ouvrir " + a.reference, () => showApplication(name, a.id))));
        const filter = view.form("Filtrer les dossiers", [
          field("Nom ou référence", input("q", filters.q)),
          field("Statut", select("status", [["", "Tous"], ...["BROUILLON","SOUMIS","EN_INSTRUCTION","A_CORRIGER","APPROUVE","REFUSE","FINALISE","RETIRE"].map(v => [v, status(v)])], filters.status)),
        ], data => listing(name, 0, Object.fromEntries(Object.entries(data).filter(([, value]) => value))));
        view.content.replaceChildren(admin ? staffNav() : button("Consulter les campagnes", () => publicCatalog(name)),
          card(admin ? "File de traitement" : "Mes dossiers d’inscription", filter,
            items.length ? box("ul", "item-list", ...items) : paragraph("Aucun dossier."),
            pages(view,result,p => listing(name,p,filters))));
      } catch (error) { view.fail(error, () => listing(name,page,filters)); }
    }

    async function showApplication(name, id, success = "") {
      const view = scope(name);
      const admin = name === "admissions";
      const route = "/applications/" + id;
      try {
        const a = await view.request(route);
        if (view.signal.aborted) return;
        let version = a.version;
        view.revision(async () => {
          const latest = await view.request(route);
          version = latest.version;
          view.message("Version " + latest.version + " · " + status(latest.status)
            + ". Ta saisie est conservée. Vérifie le nouvel état avant de soumettre à nouveau.", true);
        });
        async function change(path, data, method, label, headers = {}) {
          await view.request(route + path, { method, data, headers: { "If-Match": '"v' + version + '"', ...headers } });
          await showApplication(name,id,label);
        }
        const editable = oneOf(a.status,"BROUILLON","A_CORRIGER");
        const editableTarget = target => a.status === "BROUILLON" || a.correction?.targets.includes(target);
        const info = [paragraph(offerName(a.campaign.offer) + " · " + a.campaign.offer.yearCode),
          paragraph(typeNames[a.type] + " · " + status(a.status)), el("p", status(a.nextAction))];
        if (admin && a.applicant) info.push(paragraph(a.applicant.firstName + " " + a.applicant.lastName
          + (a.applicant.email ? " · " + a.applicant.email : "")));
        if (a.correction && a.status === "A_CORRIGER") info.push(el("p", a.correction.reason),
          paragraph("Avant le " + local(a.correction.deadline) + " (Douala)"),
          paragraph("À corriger : " + a.correction.targets.map(item => item.replace(/^(field|document):/, "")).join(", ")));
        if (a.enrollmentId) info.push(view.action("Voir l’inscription et les UE", () => registration(name, a.enrollmentId)));
        const fields = Object.entries(a.fields).map(([key,value]) => paragraph(key + " · " + value));
        const editableFields = a.policy.requiredFields.filter(key => editable && editableTarget("field:" + key));
        if (editableFields.length) fields.push(view.form("Enregistrer les champs",
          editableFields.map(key => field(key, input(key, a.fields[key] || "", "text", true))),
          values => change("", {fields: values}, "PATCH", "Champs enregistrés.")));
        const docs = a.policy.documentTypes.map(type => {
          const pieces = a.documents.filter(piece => piece.type === type);
          const title = type + (a.policy.requiredDocuments.includes(type) ? " (obligatoire)" : "");
          return box("div", "academic-content",
            el("strong", title),
            pieces.length ? box("ul","item-list",...pieces.map(piece => box("li","academic-item",
              paragraph(piece.originalName + " · Version " + piece.version + " · " + local(piece.uploadedAt)),
              view.action("Télécharger la pièce", () => download(view,route + "/documents/" + piece.id + "/content",piece.originalName)))))
              : paragraph("Pièce non déposée."),
            editable && editableTarget("document:" + type) ? uploadForm(type) : null);
        });
        function uploadForm(type) {
          const file = input("file","","file",true);
          file.accept = "application/pdf,image/png,image/jpeg";
          return view.form("Déposer " + type, [field("Fichier " + type,file)], async (_, form) => {
            const data = new FormData(form);
            data.append("type",type);
            await change("/documents",data,"POST","Pièce enregistrée.");
          });
        }
        const actions = [];
        if (editable) actions.push(view.action(a.status === "A_CORRIGER" ? "Soumettre les corrections" : "Soumettre le dossier",
          () => change("/submit",null,"POST","Dossier soumis."),""));
        if (oneOf(a.status,"BROUILLON","SOUMIS","A_CORRIGER")) {
          actions.push(view.form("Retirer le dossier",
            [field("Motif du retrait",input("reason","","text",true))], async data => {
              if (window.confirm("Retirer ce dossier ?")) await change("/withdraw",data,"POST","Dossier retiré.");
            }));
        }
        const controls = a.checks.map(check => box("li","",el("strong",check.type),
          paragraph(status(check.status) + (check.verifiedOn ? " · " + check.verifiedOn : "")),
          check.status === "REJECTED" && check.reason ? paragraph(check.reason) : null));
        const audit = a.history.map(event => box("li","",el("strong",status(event.action)),
          paragraph(event.author + " · " + local(event.occurredAt)),
          event.reason ? paragraph(event.reason) : null,event.reference ? paragraph("Référence : "+event.reference) : null));
        view.content.replaceChildren(button("Retour aux dossiers", () => listing(name)),
          card(a.reference,...info),
          fields.length ? card("Informations du dossier",...fields) : el("div"),
          docs.length ? card("Pièces du dossier",...docs) : el("div"),
          controls.length ? card("Formalités",box("ul","item-list",...controls)) : el("div"),
          ...(admin ? staffActions(view,a,route,change,name) : []),
          actions.length ? card("Actions sur le dossier",...actions) : el("div"),
          audit.length ? card("Historique",box("ul","item-list",...audit)) : el("div"));
        view.message(success);
      } catch (error) { view.fail(error, () => showApplication(name,id)); }
    }

    function staffActions(view,a,route,change,name) {
      const cards = [];
      if (a.status === "SOUMIS") cards.push(card("Instruction",view.action("Prendre en charge",
        () => change("/review",null,"POST","Dossier pris en charge."),"")));
      if (a.status === "EN_INSTRUCTION") {
        cards.push(card("Décision",decisionForm()));
      }
      if (!a.studentId && !oneOf(a.status,"REFUSE","RETIRE","FINALISE")) {
        const selection = select("studentId",[["","Rechercher d’abord une fiche Student"]]);
        const search = view.form("Chercher dans Student",[field("Nom ou matricule",input("q","","text",true))],async ({q})=>{
          const results=await view.request("/api/students/v1/records?" + new URLSearchParams({q}));
          selection.replaceChildren(new Option(results.totalItems?"Choisir la fiche":"Aucune fiche correspondante",""),
            ...results.items.map(student=>new Option(student.matricule+" · "+student.firstName+" "+student.lastName,student.id)));
        });
        selection.required = true;
        cards.push(card("Liaison de l’étudiant",search,view.form("Lier la fiche Student",[field("Fiche vérifiée",selection)],async data=>{
          if (window.confirm("Confirmer que la personne de ce dossier correspond à la fiche sélectionnée ?"))
            await change("/student-link",data,"PUT","Liaison vérifiée.");
        })));
      }
      if (oneOf(a.status,"EN_INSTRUCTION","APPROUVE")) {
        if (a.checks.length) cards.push(card("Vérifier les formalités",...a.checks.map(check =>
          box("details","",el("summary",check.type+" · "+status(check.status)),view.form("Enregistrer "+check.type,[
            field("Résultat "+check.type,select("status",[["PENDING","En attente"],["VERIFIED","Vérifié"],["REJECTED","Rejeté"]],check.status)),
            field("Référence de preuve "+check.type,input("reference",check.reference || "")),
            field("Date de vérification "+check.type,input("verifiedOn",check.verifiedOn || "","date")),
            field("Motif de rejet "+check.type,input("reason",check.reason || "")),
          ],data=>change("/checks/" + check.type,{...data,verifiedOn:data.verifiedOn || null},"PUT","Formalité enregistrée."))))));
      }
      if (a.status === "APPROUVE") {
        const blockers = [!a.studentId && "Fiche Student à lier", ...a.checks.filter(c=>c.status!=="VERIFIED").map(c=>"Contrôle "+c.type)].filter(Boolean);
        const key = crypto.randomUUID();
        cards.push(card("Finalisation",
          paragraph(blockers.length ? blockers.join(" · ") : "Le rattachement validé sera vérifié dans Student."),
          !blockers.length ? view.action("Finaliser l’inscription",async ()=>{
            if (window.confirm("Confirmer la création de l’inscription annuelle ?"))
              await change("/finalize",null,"POST","Inscription finalisée.",{"Idempotency-Key":key});
          },"") : null));
      }
      const journal = box("div","academic-content");
      cards.push(card("Révisions et journal de scolarité",
        view.action("Charger le journal",async ()=>{
          const [events,revisions]=await Promise.all([view.request(route+"/audit"),view.request(route+"/revisions")]);
          journal.replaceChildren(
            ...revisions.map(revision=>box("details","",el("summary","Dépôt v"+revision.version+" · "+local(revision.submittedAt)),
              ...Object.entries(revision.snapshot.fields).map(([key,value])=>paragraph(key+" · "+value)),
              ...Object.entries(revision.snapshot.documents).map(([kind,id])=>view.action("Télécharger "+kind,
                ()=>download(view,route+"/documents/"+id+"/content",kind))))),
            ...events.map(event=>paragraph(status(event.action)+" · "+local(event.occurredAt)+" · "+event.requestId)));
        }),journal));
      return cards;

      function decisionForm() {
        const selectDecision = select("decision",[["APPROVE","Approuver"],["REQUEST_CHANGES","Demander des corrections"],["REJECT","Refuser"]]);
        const deadline = input("deadline","","datetime-local");
        const targets = [
          ...a.policy.requiredFields.map(key=>["field:"+key,"Champ "+key]),
          ...a.policy.documentTypes.map(key=>["document:"+key,"Pièce "+key]),
        ].map(([value,label])=>{
          const choice=input("targets","","checkbox");
          choice.value=value;
          return box("label","check",choice,el("span",label));
        });
        const corrections=box("fieldset","academic-content",el("legend","Corrections demandées"),
          field("Échéance de correction (Douala)",deadline),...targets);
        const retake=field("Codes des UE à reprendre, séparés par des virgules",input("retakes"));
        function toggle() {
          corrections.hidden=selectDecision.value!=="REQUEST_CHANGES";
          corrections.disabled=corrections.hidden;
          retake.hidden=selectDecision.value!=="APPROVE";
        }
        selectDecision.addEventListener("change",toggle);
        toggle();
        return view.form("Enregistrer la décision",[
          field("Décision",selectDecision),field("Motif",input("reason","","textarea")),
          field("Référence officielle",input("reference")),corrections,retake,
        ],async(data,form)=>{
          await change("/decision",{decision:data.decision,reason:data.reason,reference:data.reference,
            targets:new FormData(form).getAll("targets"),deadline:toInstant(data.deadline),
            retakeSubjectIds:csv(data.retakes || "")},"POST","Décision enregistrée.");
        });
      }
    }

    async function registration(name, id, message = "") {
      const view = scope(name);
      const route="/enrollments/"+id;
      try {
        const e=await view.request(route);
        if (view.signal.aborted) return;
        const chooser=e.catalog.terms.map(term=>{
          const prior=e.selections.find(s=>s.termId===term.termId);
          const key=route+"/terms/"+term.termId+"/subjects";
          if (prior?.state==="CONFIRMED") return card(term.termId,
            paragraph("Sélection confirmée · "+prior.subjects.reduce((sum,s)=>sum+s.credits,0)+" crédits"),
            ...prior.subjects.map(s=>paragraph(s.id+" · "+s.title+" · "+s.credits+" crédits")),
            view.action("Télécharger la fiche UE",()=>download(view,key+"/certificate", e.reference+"-"+term.termId+".pdf")));
          const catalogSubjects=new Map(term.subjects.map(s=>[s.id,s]));
          for (const priorSubject of prior?.subjects || []) {
            if (!catalogSubjects.has(priorSubject.id)) catalogSubjects.set(priorSubject.id,priorSubject);
          }
          let choiceVersion=prior?.version;
          let existing=prior;
          const credits=paragraph("");
          const choices=[...catalogSubjects.values()].map(s=>{
            const checkbox=input("subjectIds","","checkbox");
            checkbox.value=s.id;
            checkbox.checked=prior?.subjectIds.includes(s.id) || s.category==="REQUIRED";
            checkbox.disabled=s.category==="RETAKE" && !e.retakeSubjectIds.includes(s.id);
            return box("label","check",checkbox,el("span",s.id+" · "+s.title+" · "+s.credits+" crédits · "+status(s.category)
              +(s.excludes?.length ? " · Incompatible avec "+s.excludes.join(", ") : "")));
          });
          function updateCredits() {
            const total=choices.map(label=>label.querySelector("input"))
              .filter(control=>control.checked && !control.disabled).reduce((sum,control)=>sum+catalogSubjects.get(control.value).credits,0);
            credits.textContent=total+" crédits sélectionnés · Attendus : "+term.minimumCredits+" à "+term.maximumCredits;
          }
          choices.forEach(label=>label.addEventListener("change",updateCredits));
          updateCredits();
          const form=view.form("Enregistrer le choix d’UE",choices,async(_,form)=>{
            const headers=existing?{"If-Match":'"v'+choiceVersion+'"'}:{"If-None-Match":"*"};
            await view.request(key,{method:"PUT",data:{subjectIds:new FormData(form).getAll("subjectIds"),
              catalogVersion:e.catalog.version},headers});
            await registration(name,id,"Brouillon d’UE enregistré.");
          });
          const confirm=existing?view.action("Confirmer les UE",async()=>{
            if (!window.confirm("Confirmer les UE déjà enregistrées pour "+term.termId+" ?")) return;
            await view.request(key+"/confirm",{method:"POST",headers:{"If-Match":'"v'+choiceVersion+'"'}});
            await registration(name,id,"Choix des UE confirmé.");
          },""):null;
          const onConflict=()=>view.revision(async()=>{
            const latest=await view.request(key);
            existing=latest;
            choiceVersion=latest.version;
            view.message("Dossier d’UE v"+latest.version+" · "+status(latest.state)+". Tes choix saisis sont conservés.",true);
          });
          form.addEventListener("submit",onConflict,{capture:true});
          confirm?.addEventListener("click",onConflict,{capture:true});
          return card(term.termId,credits,form,confirm);
        });
        for (const previous of e.selections.filter(s=>!e.catalog.terms.some(term=>term.termId===s.termId))) {
          chooser.push(card(previous.termId,paragraph(status(previous.state)),...previous.subjects.map(s=>paragraph(s.title)),
            previous.state==="CONFIRMED" ? view.action("Télécharger la fiche UE",
              ()=>download(view,route+"/terms/"+previous.termId+"/subjects/certificate",e.reference+"-UE.pdf")) : null));
        }
        view.content.replaceChildren(button("Retour au dossier",()=>showApplication(name,e.applicationId)),
          card(e.reference,paragraph(offerName(e.offer)+" · "+e.offer.yearCode),
            paragraph("Finalisée le "+local(e.finalizedAt)),view.action("Télécharger la fiche d’inscription",
              ()=>download(view,route+"/certificate",e.reference+".pdf"))),
          ...chooser,...(chooser.length?[]:[paragraph("Le catalogue des UE sera publié par la scolarité.")]));
        view.message(message);
      } catch(error) { view.fail(error,()=>registration(name,id)); }
    }

    function campaignForm(view, initial, action, selector = null) {
      const c = initial || {};
      const s = c.settings || {};
      const p = c.policy || {};
      const configured = (name,label,list) => field(label,input(name,list?.join(", ") || ""));
      const paths = Object.entries(typeNames).map(([value,label])=>{
        const checkbox=input("types","","checkbox");
        checkbox.value=value;
        checkbox.checked=s.types?.includes(value) || (!initial && value==="FIRST_ADMISSION");
        return box("label","check",checkbox,el("span",label));
      });
      const late=input("late","","checkbox");
      late.checked=p.allowLateCorrections || false;
      const amount=input("feesXaf",s.feesXaf ?? "","number");
      amount.min="0";
      return view.form(initial?"Enregistrer les modifications":"Créer le brouillon de campagne",[
        selector,
        initial?null:field("Code de campagne",input("code","","text",true)),
        box("div","field-grid",field("Ouverture (Douala)",input("opensAt",doualaInput(c.opensAt),"datetime-local",true)),
          field("Clôture (Douala)",input("closesAt",doualaInput(c.closesAt),"datetime-local",true))),
        ...paths,field("Description",input("description",s.description || "","textarea")),
        field("Lien du communiqué",input("communique",s.communique || "","url")),
        field("Frais annoncés en FCFA",amount),
        paragraph("Utilise des codes distincts séparés par des virgules."),
        configured("requiredFields","Champs obligatoires",p.requiredFields),
        configured("documentTypes","Types de pièces",p.documentTypes),
        configured("requiredDocuments","Pièces obligatoires",p.requiredDocuments),
        configured("requiredChecks","Formalités obligatoires",p.requiredChecks),
        box("label","check",late,el("span","Autoriser les corrections après clôture, jusqu’à l’échéance accordée")),
      ],(data,form)=>{
        const types=new FormData(form).getAll("types");
        return action({
          ...(!initial?{code:data.code.trim().toUpperCase(),yearId:data.yearId,offeringId:data.offeringId}:{}),
          opensAt:toInstant(data.opensAt),closesAt:toInstant(data.closesAt),
          settings:{types,description:data.description,communique:data.communique,feesXaf:data.feesXaf?Number(data.feesXaf):null},
          policy:{requiredFields:csv(data.requiredFields),documentTypes:csv(data.documentTypes),
            requiredDocuments:csv(data.requiredDocuments),requiredChecks:csv(data.requiredChecks),allowLateCorrections:late.checked},
        });
      });
    }

    async function manageCampaigns(page = 0) {
      const view=scope("admissions");
      try {
        const [years,campaigns]=await Promise.all([
          view.request("/api/students/v1/academic-years"),view.request("/campaigns?includeDrafts=true&page="+page),
        ]);
        if (view.signal.aborted) return;
        const year = select("yearId",[["","Sélectionner une année"],...years.map(y=>[y.id,y.code])]);
        const offer = select("offeringId",[["","Choisir une année d’abord"]]);
        year.required=true;
        offer.required=true;
        year.addEventListener("change",()=>view.run(async()=>{
          offer.replaceChildren(new Option("Sélectionner une offre",""));
          if (!year.value) return;
          const selected=year.value;
          const offers=await view.request("/api/students/v1/academic-years/"+selected+"/offerings");
          if (selected===year.value) offer.append(...offers.filter(o=>o.active).map(o=>new Option(offerName(o),o.id)));
        }));
        const key=crypto.randomUUID();
        const form=campaignForm(view,null,async data=>{
          const c=await view.request("/campaigns",{method:"POST",data,headers:{"Idempotency-Key":key}});
          await campaignDetail(c.id,"Brouillon de campagne créé.");
        },box("div","field-grid",field("Année académique",year),field("Offre active",offer)));
        view.content.replaceChildren(staffNav(),card("Campagnes",
          ...campaigns.items.map(c=>box("div","academic-item",paragraph(c.code+" · "+offerName(c.offer)+" · "+status(c.status)),
            button("Gérer "+c.code,()=>campaignDetail(c.id)))),
          pages(view,campaigns,manageCampaigns)),card("Nouvelle campagne",form));
      } catch(error) { view.fail(error,()=>manageCampaigns(page)); }
    }

    async function campaignDetail(id, message = "") {
      const view=scope("admissions");
      const route="/campaigns/"+id;
      try {
        const [c,catalog]=await Promise.all([view.request(route),view.request(route+"/catalog")]);
        if (view.signal.aborted) return;
        let version=c.version;
        view.revision(async()=>{
          const latest=await view.request(route);
          version=latest.version;
          view.message("Campagne v"+latest.version+" · "+status(latest.status)+". La saisie en cours est conservée.",true);
        });
        async function action(suffix,method,data,label) {
          await view.request(route+suffix,{method,data,headers:{"If-Match":'"v'+version+'"'}});
          await campaignDetail(id,label);
        }
        const controls=[];
        if (c.status==="BROUILLON") controls.push(campaignForm(view,c,data=>action("","PATCH",data,"Brouillon modifié.")),
          view.form("Publier la campagne",[field("Motif de publication",input("reason","","text",true)),
            field("Référence du communiqué",input("reference"))],data=>action("/publish","POST",data,"Campagne publiée.")));
        if (c.status==="PUBLIEE") controls.push(view.form("Prolonger la campagne",[
          field("Nouvelle clôture (Douala)",input("closesAt",doualaInput(c.closesAt),"datetime-local",true)),
          field("Motif de prorogation",input("reason","","text",true)),
          field("Communiqué de prorogation",input("reference","","text",true)),
        ],data=>action("","PATCH",{...data,closesAt:toInstant(data.closesAt)},"Campagne prolongée.")),
        view.form("Fermer la campagne",[field("Motif de fermeture",input("reason","","text",true))],async data=>{
          if (window.confirm("Fermer le dépôt des nouveaux dossiers ?")) await action("/close","POST",data,"Campagne fermée.");
        }));
        const sample=[{termId:"S1",minimumCredits:6,maximumCredits:12,
          subjects:[{id:"INF101",title:"Introduction à l’informatique",credits:6,category:"REQUIRED",excludes:[]}]}];
        const terms=input("terms",JSON.stringify(catalog.terms.length?catalog.terms:sample,null,2),"textarea",true);
        terms.rows=12;
        view.content.replaceChildren(button("Retour aux campagnes",()=>manageCampaigns()),card(c.code,...campaignInfo(c)),
          controls.length?card("Actions sur la campagne",...controls):el("div"),
          card("Catalogue des UE",
            paragraph(catalog.version?"Version "+catalog.version:"Aucun catalogue publié. Le formulaire propose un exemple à remplacer."),
            view.form("Importer une version du catalogue",[
              field("Semestres et UE, format JSON",terms),
            ],data=>action("/catalog","PUT",{terms:termsFromJson(data.terms)},"Catalogue importé."))));
        view.message(message);
      } catch(error) { view.fail(error,()=>campaignDetail(id)); }
    }

    async function counter() {
      const view=scope("admissions");
      try {
        const campaigns=await view.request("/campaigns?status=PUBLIEE&size=100");
        if (view.signal.aborted) return;
        const open=campaigns.items.filter(c=>Date.now()>=Date.parse(c.opensAt) && Date.now()<Date.parse(c.closesAt));
        const selection=select("campaignId",[["","Choisir une campagne"],...open.map(c=>[c.id,c.code+" · "+offerName(c.offer)])]);
        const types=select("type",[["","Choisir une campagne d’abord"]]);
        selection.required=true;
        types.required=true;
        selection.addEventListener("change",()=>{
          const c=open.find(c=>c.id===selection.value);
          types.replaceChildren(...(c?c.settings.types.map(type=>new Option(typeNames[type],type)):[new Option("Choisir une campagne d’abord","")]));
        });
        const key=crypto.randomUUID();
        const existing=box("div","academic-content");
        const search=view.form("Chercher un dossier existant",[
          field("Nom, courriel ou référence",input("q","","text",true)),
        ],async ({q})=>{
          const result=await view.request("/applications?" + new URLSearchParams({q}));
          existing.replaceChildren(...result.items.map(a=>button(a.reference+" · "+a.applicantName,()=>showApplication("admissions",a.id))),
            ...(result.items.length?[]:[paragraph("Aucun dossier correspondant.")]));
        });
        view.content.replaceChildren(staffNav(),card("Vérifier l’existence d’un dossier",search,existing),
          card("Ouvrir un dossier au guichet",open.length?view.form("Créer le dossier au guichet",[
            field("Campagne",selection),field("Parcours",types),
            field("Prénom du candidat",input("firstName","","text",true)),field("Nom du candidat",input("lastName","","text",true)),
            field("Courriel (facultatif)",input("email","","email")),
          ],async data=>{
            const created=await view.request("/applications",{method:"POST",
              headers:{"Idempotency-Key":key},data:{campaignId:data.campaignId,type:data.type,fields:{},
                applicant:{firstName:data.firstName,lastName:data.lastName,email:data.email}}});
            await showApplication("admissions",created.id,"Dossier guichet créé.");
          }):paragraph("Aucune campagne ouverte.")));
      } catch(error) { view.fail(error,counter); }
    }

    return { close, open(name) { if (name==="campaigns") publicCatalog(); else listing(name); } };
  };
})();
