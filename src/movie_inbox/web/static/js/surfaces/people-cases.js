import { apiFetch } from "../core/http.js";
import { escapeHtml } from "../core/format.js";
import { personYears } from "../core/person.js";

function casePerson(person) {
  const refs = [["Wikidata", person?.wikidata_id], ["TMDb", person?.tmdb_person_id]]
    .filter(([, id]) => id);
  const years = person ? personYears(person) : "";
  return `<div class="person-case-record">
    <strong class="person-case-name">${escapeHtml(person?.name || "Persona")}</strong>
    ${years ? `<span class="person-years">${escapeHtml(years)}</span>` : ""}
    ${person?.description ? `<p>${escapeHtml(person.description)}</p>` : ""}
    ${refs.length ? `<dl class="person-case-refs">${refs.map(([source, id]) => `<div><dt>${source}</dt><dd>${escapeHtml(id)}</dd></div>`).join("")}</dl>` : ""}
  </div>`;
}

function caseEvidence(item) {
  if (!item.evidence) return "";
  const evidence = typeof item.evidence === "string" ? item.evidence : JSON.stringify(item.evidence);
  const tmdb = /^P4985=(\d+)$/.exec(evidence);
  if (tmdb) return `Las dos fichas remiten al ID de TMDb <code>${tmdb[1]}</code>.`;
  const redirect = /^(Q\d+)>(Q\d+)$/.exec(evidence);
  if (redirect) return `Wikidata redirigió <code>${redirect[1]}</code> a <code>${redirect[2]}</code>.`;
  return `<code>${escapeHtml(evidence)}</code>`;
}

const CASE_TITLES = {
  shared_tmdb_id: "ID compartido en TMDb",
  wikidata_redirect: "Redirección en Wikidata"
};

export function setupPeopleCases() {
  const button = document.querySelector("#loadPeopleCases");
  const panel = document.querySelector("#peopleCases");
  if (!button || !panel) return;
  async function load() {
    panel.hidden = false;
    panel.innerHTML = '<p role="status">Cargando casos…</p>';
    try {
      const response = await apiFetch("/api/people/cases?state=open");
      const data = await response.json();
      if (!response.ok) throw new Error(data.reason);
      panel.innerHTML = (data.cases || []).map((item, index) => {
        const evidence = caseEvidence(item);
        const titleId = `person-case-${index}-title`;
        return `<article class="person-case" aria-labelledby="${titleId}">
          <h5 id="${titleId}">${CASE_TITLES[item.kind] || "Identidad por revisar"}</h5>
          ${evidence ? `<p class="person-case-evidence">${evidence}</p>` : ""}
          <div class="person-case-pair">${casePerson(item.person)}${casePerson(item.other_person)}</div>
          <div class="person-case-actions">
            <button class="quiet-action" type="button" data-case="${index}" data-action="keep-separate">Mantener separadas</button>
            <button class="quiet-action person-merge" type="button" data-case="${index}" data-action="merge">Unir</button>
          </div>
        </article>`;
      }).join("") || '<p role="status">No hay casos de personas pendientes.</p>';
      panel.querySelectorAll("[data-case]").forEach(el => el.addEventListener("click", async () => {
        if (el.dataset.action === "merge" && !window.confirm("¿Unir estas personas y sus colecciones?")) return;
        el.disabled = true;
        try {
          const id = data.cases[Number(el.dataset.case)].id;
          const result = await apiFetch(`/api/people/cases/${encodeURIComponent(id)}/${el.dataset.action}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
          if (!result.ok) throw new Error();
          await load();
        } catch { el.disabled = false; panel.insertAdjacentHTML("afterbegin", "<p role=\"alert\">No pudimos resolver el caso. Reintentá.</p>"); }
      }));
    } catch { panel.innerHTML = '<p role="alert">No pudimos cargar los casos de personas. Reintentá.</p>'; }
  }
  button.addEventListener("click", load);
}
