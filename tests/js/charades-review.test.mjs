import test from 'node:test';
import assert from 'node:assert/strict';

globalThis.document = { querySelector: () => ({ content: '' }) };
const { DIFFICULTIES, LABELS, moveSelection } = await import('../../src/movie_inbox/web/static/js/surfaces/charades-review.js');

test('keyboard categories follow the server order', () => {
  assert.deepEqual(DIFFICULTIES, ['facil', 'medio', 'medio_alto', 'dificil']);
  assert.deepEqual(LABELS, ['Fácil', 'Medio', 'Medio alto', 'Difícil']);
});
test('arrow navigation stays within the loaded batch', () => {
  assert.equal(moveSelection(0, -1, 50), 0);
  assert.equal(moveSelection(0, 1, 50), 1);
  assert.equal(moveSelection(49, 1, 50), 49);
  assert.equal(moveSelection(0, 1, 0), 0);
});
