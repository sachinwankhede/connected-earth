import { test } from 'node:test';
import assert from 'node:assert/strict';
import { pickPlaces } from '../perf/metrics.mjs';

test('a timing place that left the main app is replaced by the main place closest in size', () => {
  const places = [{ id: 'a', nodes: 17 }, { id: 'gone', stage: 'pilot', nodes: 24 }, { id: 'near', nodes: 23 }, { id: 'far', nodes: 40 }];
  assert.deepEqual(pickPlaces([['a', 17], ['gone', 24]], places), ['a', 'near']);
  assert.deepEqual(pickPlaces([['missing', 39]], places), ['far']);
});
