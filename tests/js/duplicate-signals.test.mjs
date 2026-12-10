// duplicateSignalsCollide() (Bandeja / comparador) sin navegador: hallazgo de [F5.4].
// La señal de "misma fuente" tiene que comparar la clave de la fuente, no su etiqueta:
// dos fuentes distintas sin etiqueta se muestran igual ("Sin fuente") pero no son la misma.
// Run: node --experimental-vm-modules --test tests/js/duplicate-signals.test.mjs
import { readFile } from 'node:fs/promises';
import vm from 'node:vm';
import test from 'node:test';
import assert from 'node:assert/strict';

const base = new URL('../../src/movie_inbox/web/static/js/', import.meta.url);
const curationSource = await readFile(new URL('surfaces/inbox-curation.js', base), 'utf8');
const formatSource = await readFile(new URL('core/format.js', base), 'utf8');

// Cada import del módulo, salvo format.js (que se usa de verdad), se reemplaza por un
// módulo inerte que exporta los mismos nombres.
function importedNames(source) {
  const names = new Map();
  for (const match of source.matchAll(/import\s*\{([^}]*)\}\s*from\s*"([^"]+)"/g)) {
    names.set(match[2], match[1].split(',').map((name) => name.trim()).filter(Boolean));
  }
  return names;
}

async function loadCuration() {
  const context = vm.createContext({ URL, console, Intl, Date, globalThis: {} });
  const format = new vm.SourceTextModule(formatSource, { context });
  await format.link(() => { throw new Error('format.js no importa nada'); });
  await format.evaluate();
  const stubs = new Map();
  for (const [specifier, names] of importedNames(curationSource)) {
    if (specifier.endsWith('/format.js')) continue;
    stubs.set(specifier, new vm.SyntheticModule(names, function () {
      for (const name of names) this.setExport(name, () => undefined);
    }, { context }));
  }
  const curation = new vm.SourceTextModule(curationSource, { context });
  await curation.link((specifier) => (specifier.endsWith('/format.js') ? format : stubs.get(specifier)));
  await curation.evaluate();
  return { curation: curation.namespace, format: format.namespace };
}

const { curation: C, format: F } = await loadCuration();

const entry = (source) => ({
  title: 'Heat',
  year: '1995',
  source,
  added_at: '2026-09-07T10:00:00Z',
  local_files_count: 0
});

test('premisa: dos fuentes sin etiqueta se muestran igual', () => {
  assert.equal(F.sourceLabel('fuente_nueva'), F.sourceLabel('otra_fuente'));
});

test('dos fuentes distintas sin etiqueta no colisionan', () => {
  assert.equal(C.duplicateSignalsCollide(entry('fuente_nueva'), entry('otra_fuente')), false);
});

test('la misma fuente colisiona, con etiqueta o sin ella', () => {
  assert.equal(C.duplicateSignalsCollide(entry('imdb'), entry('imdb')), true);
  assert.equal(C.duplicateSignalsCollide(entry('fuente_nueva'), entry('fuente_nueva')), true);
  assert.equal(C.duplicateSignalsCollide(entry(''), entry(undefined)), true);
});

test('dos fuentes con etiqueta distinta siguen sin colisionar', () => {
  assert.equal(C.duplicateSignalsCollide(entry('imdb'), entry('wikipedia')), false);
});

test('otra señal distinta (archivos, fecha) basta para no colisionar', () => {
  assert.equal(C.duplicateSignalsCollide(entry('imdb'), { ...entry('imdb'), local_files_count: 1 }), false);
  assert.equal(C.duplicateSignalsCollide(entry('imdb'), { ...entry('imdb'), added_at: '2026-09-08T10:00:00Z' }), false);
  assert.equal(C.duplicateSignalsCollide(entry('imdb'), null), false);
});
