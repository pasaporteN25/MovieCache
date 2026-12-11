import { readFile } from 'node:fs/promises';
import vm from 'node:vm';
import test from 'node:test';
import assert from 'node:assert/strict';

const source = await readFile(new URL('../../src/movie_inbox/web/static/js/core/library-sound.js', import.meta.url), 'utf8');
async function setup({ blocked = false, storageBlocked = false } = {}) {
  let now = 1000, starts = 0, stops = 0, requests = 0, contexts = 0;
  const env = { document: { hidden: false }, performance: { now: () => now },
    localStorage: { getItem() { if (storageBlocked) throw Error(); return null; }, setItem() { if (storageBlocked) throw Error(); } },
    fetch: async () => { requests++; return { ok: true, arrayBuffer: async () => new ArrayBuffer(1) }; },
    AudioContext: class { constructor() { contexts++; this.state = blocked ? 'suspended' : 'running'; this.destination = {}; }
      async resume() { if (!blocked) this.state = 'running'; }
      async decodeAudioData() { return {}; }
      createBufferSource() { return { connect() {}, start() { starts++; }, stop() { stops++; } }; }
    } };
  const context = vm.createContext({ ...env, globalThis: env, Object, JSON, Promise });
  const module = new vm.SourceTextModule(source, { context });
  await module.link(() => {}); await module.evaluate();
  const sound = module.namespace.createLibrarySound(env);
  return { sound, env, advance: n => { now += n; }, stats: () => ({ starts, stops, requests, contexts }) };
}
const gesture = { isTrusted: true };
test('apagado, programático y pestaña oculta no crean audio', async () => {
  const { sound, env, stats } = await setup();
  await sound.play('selection', gesture); sound.setEnabled(true);
  await sound.play('selection', { isTrusted: false }); env.document.hidden = true;
  await sound.play('selection', gesture);
  assert.deepEqual(stats(), { starts: 0, stops: 0, requests: 0, contexts: 0 });
});
test('debounce, una reproducción y mute inmediato con storage bloqueado', async () => {
  const { sound, advance, stats } = await setup({ storageBlocked: true });
  sound.setEnabled(true); await sound.play('selection', gesture); await sound.play('selection', gesture);
  assert.equal(stats().starts, 1); advance(200); await sound.play('selection', gesture);
  assert.equal(stats().starts, 2); assert.equal(stats().stops, 1); assert.equal(stats().requests, 1);
  sound.setEnabled(false); assert.equal(stats().stops, 2);
});
test('un contexto bloqueado no descarga ni reproduce', async () => {
  const { sound, stats } = await setup({ blocked: true }); sound.setEnabled(true);
  await sound.play('selection', gesture); assert.equal(stats().starts, 0); assert.equal(stats().requests, 0);
});
test('mute durante la descarga impide reproducir la respuesta tardía', async () => {
  const { sound, env, stats } = await setup(); let resolve;
  env.fetch = () => new Promise(r => { resolve = r; }); sound.setEnabled(true);
  const pending = sound.play('selection', gesture); while (!resolve) await Promise.resolve();
  sound.setEnabled(false); resolve({ ok: true, arrayBuffer: async () => new ArrayBuffer(1) });
  await pending; assert.equal(stats().starts, 0);
});
