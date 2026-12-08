(() => {
  const PREFIX = "/api/students/v1";
  const states = {
    NO_CURRENT_YEAR: "Année académique à configurer",
    AWAITING_ASSIGNMENT: "En attente de validation",
    READY: "Rattachement validé",
    VALIDATED: "Validé",
    DRAFT: "Brouillon",
  };
  const events = {
    STUDENT_CREATED: "Fiche créée",
    IDENTITY_SYNCED: "Identité actualisée",
    DRAFT_CREATED: "Brouillon créé",
    DRAFT_UPDATED: "Brouillon modifié",
    RECORD_VALIDATED: "Rattachement validé",
    RECORD_CORRECTED: "Rattachement corrigé",
  };

  function node(tag, value, classes) {
    const element = document.createElement(tag);
    if (value) element.textContent = value;
    if (classes) element.className = classes;
    return element;
  }

  function button(label, action, classes = "secondary") {
    const element = node("button", label, classes);
    element.type = "button";
    element.addEventListener("click", action);
    return element;
  }

  function container(tag, classes, ...contents) {
    const element = node(tag, null, classes);
    element.append(...contents);
    return element;
  }

  function card(title, ...contents) {
    return container("section", "subcard academic-card", node("h2", title), ...contents);
  }

  function definition(values) {
    const list = node("dl", null, "profile");
    for (const [label, value] of Object.entries(values)) {
      list.append(container("div", "", node("dt", label), node("dd", value)));
    }
    return list;
  }

  let fieldSequence = 0;

  function field(label, control) {
    const caption = node("label", label);
    control.id = "academic-field-" + (++fieldSequence);
    caption.htmlFor = control.id;
    return container("div", "academic-field", caption, control);
  }

  function input(name, type = "text", maxLength = 100) {
    const control = node("input");
    control.name = name;
    control.type = type;
    control.maxLength = maxLength;
    return control;
  }

  function select(name, placeholder, options, selected = "") {
    const control = node("select");
    control.name = name;
    if (placeholder) control.append(new Option(placeholder, ""));
    for (const [id, label] of options) control.append(new Option(label, id));
    control.value = selected;
    if (control.selectedIndex === -1) control.selectedIndex = 0;
    return control;
  }

  function submitButton(label) {
    const control = node("button", label);
    control.type = "submit";
    return control;
  }

  function offerLabel(offer) {
    return [offer.facultyLabel, offer.programLabel, offer.levelLabel].join(" · ");
  }

  function recordLabel(record) {
    return [record.faculty, record.program, record.level].join(" · ");
  }

  function offeringOptions(offers) {
    return offers.map(offer => [offer.id, offerLabel(offer) + (offer.active ? "" : " (indisponible)")]);
  }

  window.campusAcademic = ({ token, refresh, expired }) => {
    const student = document.getElementById("student-panel");
    const school = document.getElementById("school-panel");
    let pending = new AbortController();
    let directory = { q: "", year: "", offering: "", status: "", page: 0 };

    async function request(path, { method = "GET", data, match } = {}, signal) {
      const send = () => fetch(PREFIX + path, {
        method, signal, cache: "no-store",
        headers: {
          Accept: "application/json",
          Authorization: "Bearer " + token(),
          ...(data ? { "Content-Type": "application/json" } : {}),
          ...(match ? { "If-Match": match } : {}),
        },
        body: data ? JSON.stringify(data) : undefined,
      });
      const previous = token();
      let response = await send();
      if (response.status === 401) {
        try {
          if (previous !== token() || await refresh()) response = await send();
        } catch (error) {
          if (signal.aborted) throw error;
          if (error.status !== 401 && error.status !== 403) throw error;
        }
        if (response.status === 401 && !signal.aborted) expired();
      }
      const payload = await response.json().catch(() => null);
      if (!response.ok || payload === null) {
        const error = new Error(payload?.message || "Service étudiant indisponible. Réessayez.");
        error.status = response.status;
        error.code = payload?.code;
        error.details = payload?.details;
        throw error;
      }
      return { data: payload, etag: response.headers.get("ETag") };
    }

    function close() {
      pending.abort();
      pending = new AbortController();
      directory = { q: "", year: "", offering: "", status: "", page: 0 };
      student.replaceChildren();
      school.replaceChildren();
    }

    function scope(panel) {
      pending.abort();
      pending = new AbortController();
      const { signal } = pending;
      const notice = node("p", null, "academic-notice");
      notice.hidden = true;
      notice.setAttribute("role", "status");
      const content = node("div", null, "academic-content");
      const loading = node("p", "Chargement…", "hint");
      loading.setAttribute("role", "status");
      content.append(loading);
      panel.replaceChildren(notice, content);
      return {
        content, signal,
        request: (path, options) => request(path, options, signal),
        message(text, error = false) {
          if (signal.aborted) return;
          notice.textContent = text;
          notice.hidden = !text;
          notice.dataset.tone = error ? "error" : "success";
        },
      };
    }

    function errorText(error) {
      const details = Object.values(error.details || {}).filter(value => typeof value === "string");
      return [error.message, ...details].join(" ");
    }

    function retry(view, error, action) {
      if (view.signal.aborted) return;
      view.message(errorText(error), true);
      view.content.replaceChildren(button("Réessayer", action));
    }

    function fieldErrors(form, error) {
      for (const [name, text] of Object.entries(error.details || {})) {
        const control = form.elements.namedItem(name);
        if (!control || typeof text !== "string") continue;
        const message = node("small", text, "academic-field-error");
        message.id = "academic-error-" + name;
        control.setAttribute("aria-invalid", "true");
        control.setAttribute("aria-describedby", message.id);
        control.insertAdjacentElement("afterend", message);
      }
    }

    function submitted(view, form, action) {
      form.addEventListener("submit", async event => {
        event.preventDefault();
        const controls = [...form.querySelectorAll("button[type=submit]")];
        if (controls.some(control => control.dataset.pending)) return;
        for (const control of controls) {
          control.dataset.pending = "true";
          control.disabled = true;
        }
        form.querySelectorAll(".academic-field-error").forEach(error => error.remove());
        form.querySelectorAll("[aria-invalid=true]").forEach(control => {
          control.removeAttribute("aria-invalid");
          control.removeAttribute("aria-describedby");
        });
        view.message("");
        try {
          await action(Object.fromEntries(new FormData(form)), event.submitter?.value);
        } catch (error) {
          if (!view.signal.aborted) fieldErrors(form, error);
          view.message(errorText(error), true);
        } finally {
          for (const control of controls) {
            delete control.dataset.pending;
            control.disabled = false;
          }
        }
      });
    }

    async function myRecord() {
      const view = scope(student);
      function render(record) {
        const current = record.currentRecord
          ? definition({ Faculté: record.currentRecord.faculty, Filière: record.currentRecord.program, Niveau: record.currentRecord.level })
          : node("p", record.recordState === "NO_CURRENT_YEAR"
            ? "L’année académique est en cours de configuration."
            : "Rattachement académique en attente de validation.", "hint");
        const identity = card("Identité", definition({
          Nom: record.firstName + " " + record.lastName,
          Matricule: record.matricule,
        }));
        const sync = button("Actualiser mon identité", async () => {
          sync.disabled = true;
          try {
            const result = await view.request("/me/identity-sync", { method: "POST" });
            if (view.signal.aborted) return;
            render(result.data);
            view.message("Identité actualisée.");
          } catch (error) {
            view.message(errorText(error), true);
            sync.disabled = false;
          }
        });
        identity.append(sync);
        const history = record.history.map(row =>
          container("li", "", node("strong", row.academicYear), node("p", recordLabel(row), "hint")));
        view.content.replaceChildren(identity,
          card(record.currentAcademicYear ? "Année " + record.currentAcademicYear.code : "Année en cours", current),
          card("Historique académique", history.length
            ? container("ul", "item-list", ...history)
            : node("p", "Aucun rattachement validé pour les années précédentes.", "hint")));
      }
      try {
        let result;
        try {
          result = await view.request("/me");
        } catch (error) {
          if (error.code !== "STUDENT_NOT_FOUND") throw error;
          result = await view.request("/me", { method: "PUT" });
        }
        if (!view.signal.aborted) render(result.data);
      } catch (error) {
        retry(view, error, myRecord);
      }
    }

    function schoolTabs(active) {
      const tabs = container("div", "actions academic-navigation",
        button("Étudiants", () => directoryView(), active === "directory" ? "" : "secondary"),
        button("Référentiel académique", () => catalogView(), active === "catalog" ? "" : "secondary"));
      tabs.children[active === "directory" ? 0 : 1].setAttribute("aria-current", "page");
      return tabs;
    }

    function pages(result, changePage) {
      const last = Math.max(0, Math.ceil(result.totalItems / result.size) - 1);
      const previous = button("Précédent", () => changePage(result.page - 1));
      const next = button("Suivant", () => changePage(result.page + 1));
      previous.disabled = result.page === 0;
      next.disabled = result.page >= last;
      return container("div", "actions academic-pages", previous, node("span", "Page " + (result.page + 1)), next);
    }

    async function directoryView() {
      const view = scope(school);
      try {
        const params = new URLSearchParams({ q: directory.q, page: directory.page });
        if (directory.year) params.set("academicYearId", directory.year);
        if (directory.year && directory.offering) params.set("offeringId", directory.offering);
        if (directory.year && directory.status) params.set("academicStatus", directory.status);
        const [yearResult, results, offerResult] = await Promise.all([
          view.request("/academic-years"), view.request("/records?" + params),
          directory.year ? view.request("/academic-years/" + directory.year + "/offerings") : { data: [] },
        ]);
        if (view.signal.aborted) return;
        const query = input("q");
        query.value = directory.q;
        const year = select("year", "Toutes les années", yearResult.data.map(item => [item.id, item.code]), directory.year);
        const offering = select("offering", "Toutes les offres", offeringOptions(offerResult.data), directory.offering);
        const status = select("status", "Tous les statuts", [["DRAFT", "Brouillon"], ["VALIDATED", "Validé"]], directory.status);
        offering.disabled = !directory.year;
        status.disabled = !directory.year;
        year.addEventListener("change", () => {
          directory = { q: query.value, year: year.value, offering: "", status: "", page: 0 };
          directoryView();
        });
        const form = container("form", "form-stack",
          field("Nom ou matricule", query),
          container("div", "field-grid", field("Année académique", year), field("Offre", offering)),
          field("Statut annuel", status),
          container("div", "actions", submitButton("Rechercher"),
            button("Réinitialiser", () => {
              directory = { q: "", year: "", offering: "", status: "", page: 0 };
              directoryView();
            })));
        submitted(view, form, values => {
          directory = { q: values.q, year: values.year, offering: values.offering || "", status: values.status || "", page: 0 };
          return directoryView();
        });
        const result = results.data;
        const rows = result.items.map(row => container("li", "academic-item",
          container("div", "", node("strong", row.firstName + " " + row.lastName),
            node("small", row.matricule + " · " + states[row.matchedAcademicStatus || row.currentRecordState])),
          button("Ouvrir le dossier", () => dossier(row.id))));
        view.content.replaceChildren(schoolTabs("directory"), card("Recherche d’étudiants", form),
          card("Dossiers", rows.length ? container("ul", "item-list", ...rows) : node("p", "Aucun dossier correspondant.", "hint"),
            pages(result, page => { directory.page = page; directoryView(); })));
      } catch (error) {
        retry(view, error, directoryView);
      }
    }

    async function dossier(id, focusYear = "", success = "") {
      const view = scope(school);
      const root = "/records/" + id;
      try {
        const [record, years] = await Promise.all([view.request(root), view.request("/academic-years")]);
        if (view.signal.aborted) return;
        const profile = record.data;
        const chooser = select("year", "Choisir l’année", years.data.map(year => [year.id, year.code]),
          focusYear || years.data.find(year => year.current)?.id || "");
        const editor = node("div", null, "academic-content");
        const auditPanel = node("div");
        let editorRevision = 0;
        async function audit(page = 0) {
          const result = await view.request(root + "/audit?page=" + page);
          if (view.signal.aborted) return;
          const rows = result.data.items.map(event => container("li", "",
            node("strong", events[event.action] || event.action),
            node("small", new Date(event.occurredAt).toLocaleString("fr-FR")),
            ...(event.reason ? [node("p", event.reason)] : [])));
          auditPanel.replaceChildren(rows.length ? container("ul", "item-list", ...rows) : node("p", "Aucune intervention enregistrée.", "hint"),
            pages(result.data, index => audit(index).catch(error => view.message(errorText(error), true))));
        }

        async function editYear(yearId) {
          const revision = ++editorRevision;
          editor.replaceChildren();
          if (!yearId) return;
          editor.append(node("p", "Chargement de l’année…", "hint"));
          try {
            const annual = root + "/academic-records/" + yearId;
            const [offerings, selected] = await Promise.all([
              view.request("/academic-years/" + yearId + "/offerings"),
              view.request(annual).catch(error => {
                if (error.code === "RECORD_NOT_FOUND") return null;
                throw error;
              }),
            ]);
            if (view.signal.aborted || revision !== editorRevision) return;
            let stored = selected;
            const options = offerings.data;
            const selectedRecord = stored?.data;
            const validated = selectedRecord?.status === "VALIDATED";
            const eligible = options.filter(offer => offer.active && (!validated || offer.id !== selectedRecord.offeringId));
            const chosen = select("offeringId", "Choisir une offre", offeringOptions(eligible),
              validated ? "" : selectedRecord?.offeringId || "");
            chosen.required = true;
            const reason = input("reason", "text", 500);
            reason.minLength = 5;
            reason.required = validated;
            const current = node("p", selectedRecord ? states[selectedRecord.status] + " · " + recordLabel(selectedRecord)
              : "Aucun rattachement pour cette année.", "hint");
            const reconciliation = node("p", null, "hint");
            const form = container("form", "form-stack", field(validated ? "Nouvelle offre" : "Offre académique", chosen));
            if (validated) form.append(field("Motif de la correction", reason));
            if (eligible.length) form.append(submitButton(validated ? "Corriger le rattachement" : "Enregistrer le brouillon"));
            else form.append(node("p", "Aucune autre offre active pour cette année. Vérifiez le référentiel.", "hint"));
            async function onConflict(error) {
              if (error.status !== 412 || !stored) throw error;
              const latest = await view.request(annual);
              if (view.signal.aborted || revision !== editorRevision) return;
              reconciliation.textContent = "Version actuelle · " + states[latest.data.status] + " · " + recordLabel(latest.data)
                + ". Votre saisie a été conservée.";
              if (latest.data.status !== stored.data.status) {
                for (const control of form.querySelectorAll("button[type=submit]")) control.hidden = true;
                editor.append(button("Recharger les actions de cette année", () => editYear(yearId)));
              }
              stored = latest;
              throw error;
            }

            submitted(view, form, async values => {
              const selectedOffer = eligible.find(offer => offer.id === values.offeringId);
              if (!selectedOffer) return;
              if (revision !== editorRevision) return;
              const yearCode = years.data.find(year => year.id === yearId).code;
              if (validated && !window.confirm(
                "Corriger le rattachement de " + profile.matricule + " pour " + yearCode
                + " ?\nActuel : " + recordLabel(stored.data) + "\nNouveau : " + offerLabel(selectedOffer)
                + "\nMotif : " + values.reason,
              )) return;
              try {
                if (validated) {
                  await view.request(annual + "/corrections", { method: "POST", data: values, match: stored.etag });
                } else if (stored) {
                  await view.request(annual, { method: "PATCH", data: { offeringId: values.offeringId }, match: stored.etag });
                } else {
                  await view.request(root + "/academic-records",
                    { method: "POST", data: { academicYearId: yearId, offeringId: values.offeringId } });
                }
              } catch (error) {
                await onConflict(error);
              }
              if (!view.signal.aborted && revision === editorRevision) {
                await dossier(id, yearId, validated ? "Rattachement corrigé." : "Brouillon enregistré.");
              }
            });

            editor.replaceChildren(current, reconciliation, form);
            if (selectedRecord?.status === "DRAFT") {
              const validate = button("Valider le rattachement", async () => {
                if (stored.data.status !== "DRAFT") return;
                const yearCode = years.data.find(year => year.id === yearId).code;
                if (!window.confirm("Valider le rattachement de " + profile.matricule + " pour " + yearCode
                  + " ?\n" + recordLabel(stored.data))) return;
                validate.disabled = true;
                try {
                  try {
                    await view.request(annual + "/validate", { method: "POST", match: stored.etag });
                  } catch (error) {
                    await onConflict(error);
                  }
                  if (!view.signal.aborted && revision === editorRevision) await dossier(id, yearId, "Rattachement validé.");
                } catch (error) {
                  view.message(errorText(error), true);
                  validate.disabled = stored.data.status !== "DRAFT";
                }
              }, "");
              editor.append(validate);
            }
          } catch (error) {
            if (!view.signal.aborted && revision === editorRevision) {
              editor.replaceChildren(button("Réessayer", () => editYear(yearId)));
              view.message(errorText(error), true);
            }
          }
        }

        chooser.addEventListener("change", () => { view.message(""); editYear(chooser.value); });
        const history = profile.academicRecords.map(record => container("li", "academic-item",
          container("div", "", node("strong", record.academicYear), node("small", states[record.status] + " · " + recordLabel(record))),
          button("Ouvrir " + record.academicYear, () => {
            chooser.value = record.academicYearId;
            editYear(chooser.value);
            chooser.focus();
          })));
        view.content.replaceChildren(button("Retour aux étudiants", () => directoryView()),
          card(profile.firstName + " " + profile.lastName, definition({ Matricule: profile.matricule })),
          card("Rattachement annuel", field("Année académique", chooser), editor),
          card("Historique des rattachements", history.length
            ? container("ul", "item-list", ...history) : node("p", "Aucune année renseignée.", "hint")),
          card("Journal du dossier", auditPanel));
        view.message(success);
        await Promise.all([editYear(chooser.value), audit()]);
      } catch (error) {
        retry(view, error, () => dossier(id, focusYear));
      }
    }

    async function catalogView(yearId = "", success = "") {
      const view = scope(school);
      try {
        const yearResult = await view.request("/academic-years");
        if (view.signal.aborted) return;
        const years = yearResult.data;
        const selected = yearId || years.find(year => year.current)?.id || years[0]?.id || "";
        const options = years.map(year => [year.id, year.code + (year.current ? " (courante)" : "")]);
        const yearChooser = select("academicYearId", "Choisir l’année", options, selected);
        yearChooser.addEventListener("change", () => catalogView(yearChooser.value));
        const active = years.find(year => year.current);
        const setCurrent = button("Définir comme année courante", async () => {
          if (!window.confirm("Définir " + years.find(year => year.id === selected).code + " comme année courante ?")) return;
          setCurrent.disabled = true;
          try {
            await view.request("/academic-years/current", { method: "PUT", data: { academicYearId: selected } });
            if (!view.signal.aborted) await catalogView(selected, "Année courante modifiée.");
          } catch (error) {
            view.message(errorText(error), true);
            setCurrent.disabled = false;
          }
        });
        setCurrent.disabled = !selected || active?.id === selected;
        const code = input("code", "text", 9);
        code.placeholder = "2026-2027";
        code.pattern = "[0-9]{4}-[0-9]{4}";
        const starts = input("startsOn", "date");
        const ends = input("endsOn", "date");
        [code, starts, ends].forEach(control => { control.required = true; });
        const yearForm = container("form", "form-stack", field("Code de l’année", code),
          container("div", "field-grid", field("Date de début", starts), field("Date de fin", ends)),
          submitButton("Créer l’année"));
        submitted(view, yearForm, async data => {
          const result = await view.request("/academic-years", { method: "POST", data });
          if (!view.signal.aborted) await catalogView(result.data.id, "Année créée.");
        });
        view.content.replaceChildren(schoolTabs("catalog"), card("Années académiques",
          field("Année à consulter", yearChooser), setCurrent),
          card("Ajouter une année", yearForm));
        if (selected) {
          const path = "/academic-years/" + selected + "/offerings";
          const offerResult = await view.request(path);
          if (view.signal.aborted) return;
          const rows = offerResult.data.map(offer => {
            const toggle = button(offer.active ? "Désactiver" : "Réactiver", async () => {
              if (offer.active && !window.confirm("Désactiver l’offre " + offerLabel(offer) + " ?")) return;
              toggle.disabled = true;
              try {
                await view.request("/offerings/" + offer.id, { method: "PATCH", data: { active: !offer.active } });
                if (!view.signal.aborted) await catalogView(selected, "Disponibilité actualisée.");
              } catch (error) {
                view.message(errorText(error), true);
                toggle.disabled = false;
              }
            });
            return container("li", "academic-item",
              container("div", "", node("strong", offerLabel(offer)), node("small", offer.active ? "Disponible" : "Désactivée")),
              toggle);
          });
          function offerFields(name, label) {
            const key = input(name + "Code", "text", 32);
            const value = input(name + "Label", "text", 120);
            key.pattern = "[a-zA-Z0-9_\\-]+";
            key.required = true;
            value.required = true;
            return container("div", "field-grid", field("Code " + label, key), field("Libellé " + label, value));
          }
          const offerForm = container("form", "form-stack", offerFields("faculty", "faculté"),
            offerFields("program", "filière"), offerFields("level", "niveau"), submitButton("Créer l’offre"));
          submitted(view, offerForm, async data => {
            await view.request(path, { method: "POST", data });
            if (!view.signal.aborted) await catalogView(selected, "Offre créée.");
          });
          view.content.append(card("Offres de l’année", rows.length ? container("ul", "item-list", ...rows)
            : node("p", "Aucune offre pour cette année.", "hint")), card("Ajouter une offre", offerForm));
        }
        view.message(success);
      } catch (error) {
        retry(view, error, () => catalogView(yearId));
      }
    }

    return {
      close,
      open(name) {
        if (name === "student") myRecord();
        if (name === "school") directoryView();
      },
    };
  };
})();
