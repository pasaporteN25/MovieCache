// Las muestras son provisionales; la elección perceptiva corresponde al owner.
export const samples = {
  '01-roce': '01 · Roce', '02-clic': '02 · Clic', '03-toque': '03 · Toque',
  '04-sacar-vhs': '04 · Sacar VHS', '05-abrir-caja': '05 · Abrir caja',
  '06-sacar-y-abrir': '06 · Sacar y abrir'
};
const key = 'movie-inbox-library-sound';
export function createLibrarySound(env = globalThis) {
  let settings = { enabled: false, selection: '01-roce', opening: '05-abrir-caja' };
  try {
    const saved = JSON.parse(env.localStorage.getItem(key) || '{}');
    settings.enabled = saved.enabled === true;
    for (const kind of ['selection', 'opening']) if (Object.hasOwn(samples, saved[kind])) settings[kind] = saved[kind];
  } catch (_) { /* storage bloqueado: preferencia en memoria */ }
  let context, active, version = 0, last = -Infinity;
  const buffers = new Map();
  const save = () => { try { env.localStorage.setItem(key, JSON.stringify(settings)); } catch (_) {} };
  function stop() { version++; if (active) { try { active.stop(); } catch (_) {} active = null; } }
  function setEnabled(enabled) { settings.enabled = Boolean(enabled); if (!enabled) stop(); save(); }
  function setSample(kind, value) { if (['selection', 'opening'].includes(kind) && Object.hasOwn(samples, value)) { settings[kind] = value; save(); } }
  async function play(kind, event) {
    if (!settings.enabled || !event?.isTrusted || env.document.hidden || !['selection', 'opening'].includes(kind)) return;
    const now = env.performance.now();
    if (now - last < 180) return;
    last = now;
    stop();
    const request = version;
    try {
      const Audio = env.AudioContext || env.webkitAudioContext;
      if (!Audio) return;
      context ||= new Audio();
      // resume se invoca durante el gesto, antes de cualquier espera o carga.
      const resumed = context.state === 'suspended' ? context.resume() : Promise.resolve();
      await resumed;
      if (context.state !== 'running' || request !== version || !settings.enabled || env.document.hidden) return;
      const name = settings[kind];
      let buffer = buffers.get(name);
      if (!buffer) {
        const response = await env.fetch(`/static/sound/${name}.wav`);
        if (!response.ok) return;
        buffer = await context.decodeAudioData(await response.arrayBuffer());
        buffers.set(name, buffer);
      }
      if (request !== version || !settings.enabled || env.document.hidden || context.state !== 'running' || settings[kind] !== name) return;
      active = context.createBufferSource();
      active.buffer = buffer;
      active.connect(context.destination);
      const source = active;
      source.onended = () => { if (active === source) active = null; };
      source.start();
    } catch (_) { /* Audio bloqueado o no disponible: la navegación sigue igual. */ }
  }
  return { get settings() { return { ...settings }; }, setEnabled, setSample, play, stop };
}
export const librarySound = createLibrarySound();
export function initializeLibrarySound() {
  const enabled = document.getElementById('librarySoundEnabled');
  const selection = document.getElementById('librarySoundSelection');
  const opening = document.getElementById('librarySoundOpening');
  const test = document.getElementById('librarySoundTest');
  if (!enabled || !selection || !opening || !test) return;
  for (const select of [selection, opening]) for (const [value, label] of Object.entries(samples)) select.add(new Option(label, value));
  const sync = () => { const state = librarySound.settings; enabled.checked = state.enabled; selection.value = state.selection; opening.value = state.opening; test.disabled = !state.enabled; };
  sync();
  enabled.addEventListener('change', event => { librarySound.setEnabled(enabled.checked); sync(); if (enabled.checked) librarySound.play('selection', event); });
  selection.addEventListener('change', () => librarySound.setSample('selection', selection.value));
  opening.addEventListener('change', () => librarySound.setSample('opening', opening.value));
  test.addEventListener('click', event => librarySound.play('selection', event));
  document.addEventListener('visibilitychange', () => { if (document.hidden) librarySound.stop(); });
}
