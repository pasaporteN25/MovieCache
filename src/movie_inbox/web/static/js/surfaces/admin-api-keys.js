import { escapeAttr, escapeHtml, setInlineFeedback } from "../core/format.js";
import { apiFetch } from "../core/http.js";
import { currentIdentity } from "../core/state.js";

let state = { keys: [], secure_channel: false };
const list = () => document.querySelector("#apiKeysList");
const feedback = (message, tone = "") => setInlineFeedback(document.querySelector("#apiKeysFeedback"), message, tone);

export async function loadApiKeys() {
  if (currentIdentity?.user?.role !== "owner") return;
  try {
    const response = await apiFetch("/api/admin/api-keys");
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.reason);
    state = payload;
    render();
  } catch (error) {
    list().innerHTML = "";
    feedback(errorMessage(error.message), "error");
  }
}

function render() {
  list().innerHTML = `${state.secure_channel ? "" : `<p class="api-key-notice">Desde esta conexión no se puede guardar una clave. Usá HTTPS o accedé desde la misma máquina.</p>`}
    ${state.keys.map((key) => {
      const name = escapeAttr(key.name);
      const status = key.managed_by_server ? "La administra el servidor" : key.configured ? `Configurada · ${escapeHtml(key.hint || "")}` : "Sin configurar";
      return `<article class="api-key-row"><div><strong>${escapeHtml(key.label)}</strong><p>${status}</p></div>
        ${key.managed_by_server ? "" : `<form data-api-key="${name}" autocomplete="off">
          <label>Clave nueva<input type="password" name="value" autocomplete="new-password" minlength="16" maxlength="4096" required ${state.secure_channel ? "" : "disabled"}></label>
          <div class="member-row-actions"><button type="submit" ${state.secure_channel ? "" : "disabled"}>Guardar</button>
          ${key.configured ? `<button type="button" class="quiet-action" data-api-key-remove="${name}">Quitar</button>` : ""}</div>
        </form>`}</article>`;
    }).join("")}`;
}

async function change(name, method, value) {
  try {
    const options = { method };
    if (method === "PUT") {
      options.headers = { "Content-Type": "application/json" };
      options.body = JSON.stringify({ value });
    }
    const response = await apiFetch(`/api/admin/api-keys/${encodeURIComponent(name)}`, options);
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.reason);
    state.keys = state.keys.map((key) => key.name === name ? payload.key : key);
    render();
    feedback(method === "PUT" ? "Clave guardada." : "Clave quitada.");
    list().querySelector(`form[data-api-key="${CSS.escape(name)}"] input`)?.focus();
  } catch (error) {
    feedback(errorMessage(error.message), "error");
  }
}

export async function handleApiKeySubmit(event) {
  const form = event.target.closest("form[data-api-key]");
  if (!form) return;
  event.preventDefault();
  const input = form.elements.value;
  const value = input.value;
  input.value = "";
  await change(form.dataset.apiKey, "PUT", value);
}

export async function handleApiKeyClick(event) {
  const button = event.target.closest("[data-api-key-remove]");
  if (!button || !confirm("¿Quitar esta clave de API? La fuente dejará de usarla.")) return;
  await change(button.dataset.apiKeyRemove, "DELETE");
}

function errorMessage(reason) {
  return ({
    api_key_requires_secure_channel: "No se puede guardar desde esta conexión. Usá HTTPS o accedé desde la misma máquina.",
    api_key_managed_by_server: "Esta clave la administra el servidor y no se puede modificar desde el panel.",
    api_key_invalid: "La clave debe tener entre 16 y 4096 caracteres ASCII imprimibles, sin espacios.",
    owner_required: "Solo el dueño de la instancia puede administrar las claves.",
    api_keys_unavailable: "No se pudo acceder al almacenamiento de claves. Probá de nuevo.",
    api_key_unknown: "Esta clave ya no está disponible. Actualizá los datos."
  })[reason] || "No se pudo completar la operación. Probá de nuevo.";
}
