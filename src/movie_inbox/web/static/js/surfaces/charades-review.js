import { apiFetch } from "../core/http.js";

export const DIFFICULTIES = ["facil", "medio", "medio_alto", "dificil"];
export const LABELS = ["Fácil", "Medio", "Medio alto", "Difícil"];
export function moveSelection(index, direction, length) {
  return length ? Math.max(0, Math.min(length - 1, index + direction)) : 0;
}

export function initializeCharadesReview() {
  const get = id => document.getElementById(id);
  const dialog = get("charadesReview"), list = get("charadesList"), feedback = get("charadesFeedback");
  let works = [], selected = 0, pending = 0, last = null, busy = false, loaded = false, generation = 0;
  const announce = text => { feedback.textContent = text; };
  function render() {
    get("charadesPending").textContent = loaded ? `${pending} ${pending === 1 ? "obra pendiente" : "obras pendientes"}` : "Sin datos de progreso";
    get("charadesBatch").textContent = works.length ? `Lote: ${works.length} en pantalla` : "";
    list.replaceChildren();
    works.forEach((work, index) => {
      const row = document.createElement("button");
      row.type = "button"; row.className = "charades-row"; row.id = `charades-work-${index}`;
      row.setAttribute("role", "option"); row.setAttribute("aria-selected", String(index === selected));
      const title = document.createElement("span"); title.textContent = work.title;
      const year = document.createElement("small"); year.textContent = work.year || "Año desconocido";
      row.append(title, year); row.addEventListener("click", () => { selected = index; render(); list.focus(); });
      row.tabIndex = -1; list.append(row);
    });
    if (works.length) list.setAttribute("aria-activedescendant", `charades-work-${selected}`);
    else list.removeAttribute("aria-activedescendant");
    get("charadesHelp").textContent = works.length ? `Seleccionada: ${works[selected].title}` : !loaded || pending ? "No hay obras cargadas." : "No quedan obras pendientes de revisión.";
    get("charadesActions").querySelectorAll("button").forEach(button => { button.disabled = busy || !works.length; });
    get("charadesUndo").disabled = busy || !last;
  }
  async function load() {
    const request = generation;
    busy = true; render(); get("charadesRetry").hidden = true;
    try {
      const response = await apiFetch("/api/charades/review?limit=50");
      if (!response.ok) throw new Error();
      const payload = await response.json();
      if (request !== generation) return;
      works = payload.works; pending = payload.pending; selected = 0; loaded = true;
    } catch {
      if (request === generation) { announce("No pudimos cargar las obras. Volvé a intentar."); get("charadesRetry").hidden = false; }
    } finally { if (request === generation) { busy = false; render(); } }
  }
  async function save(work, difficulty) {
    const response = await apiFetch("/api/charades/difficulty", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ key: work.key, difficulty }) });
    if (!response.ok) throw new Error();
  }
  async function assign(difficulty) {
    if (busy || !works.length) return;
    const request = generation, work = works[selected], index = selected;
    busy = true; render();
    try {
      await save(work, difficulty);
      if (request !== generation) return;
      works.splice(index, 1); pending--; last = { work, index };
      selected = Math.min(index, Math.max(0, works.length - 1));
      announce(`${work.title}: ${LABELS[DIFFICULTIES.indexOf(difficulty)]}. Guardado.`);
      if (!works.length && pending > 0) { await load(); }
    } catch { if (request === generation) announce(`No pudimos guardar ${work.title}. Volvé a intentar.`); }
    finally { if (request === generation) { busy = false; render(); list.focus(); } }
  }
  async function undo() {
    if (busy || !last) return;
    const request = generation, entry = last;
    busy = true; render();
    try {
      await save(entry.work, "");
      if (request !== generation) return;
      works.splice(Math.min(entry.index, works.length), 0, entry.work); selected = Math.min(entry.index, works.length - 1);
      pending++; last = null; announce(`Se deshizo la asignación de ${entry.work.title}.`);
    } catch { if (request === generation) announce("No pudimos deshacer la asignación. Volvé a intentar."); }
    finally { if (request === generation) { busy = false; render(); list.focus(); } }
  }
  get("charadesReviewButton").addEventListener("click", () => { get("systemMenu").open = false; generation++; last = null; works = []; pending = 0; loaded = false; announce(""); dialog.showModal(); load().then(() => { if (dialog.open) list.focus(); }); });
  get("charadesClose").addEventListener("click", () => dialog.close());
  dialog.addEventListener("close", () => { generation++; });
  get("charadesRetry").addEventListener("click", load);
  get("charadesUndo").addEventListener("click", undo);
  get("charadesActions").addEventListener("click", event => { const button = event.target.closest("button[data-difficulty]"); if (button) assign(button.dataset.difficulty); });
  dialog.addEventListener("keydown", event => {
    if (event.altKey || event.ctrlKey || event.metaKey || event.repeat) return;
    if (/^[1-4]$/.test(event.key)) { event.preventDefault(); assign(DIFFICULTIES[Number(event.key) - 1]); }
    else if (["ArrowDown", "ArrowRight", "ArrowUp", "ArrowLeft"].includes(event.key) && works.length && !busy) {
      event.preventDefault(); selected = moveSelection(selected, ["ArrowDown", "ArrowRight"].includes(event.key) ? 1 : -1, works.length); render(); list.focus(); list.querySelector('[aria-selected="true"]').scrollIntoView({ block: "nearest" });
    }
  });
}
