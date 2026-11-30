// node --test : the card editor keeps the Combat area when stats or zero rules change.
import assert from "node:assert/strict";
import test from "node:test";
import { patchStats } from "../src/components/cardStatsValue.js";

const card = { stats: [{ name: "Body" }], zero_rules: [], combat: { style: "challenging", strain_name: "Ether Burn" } };

test("editing the stats keeps the Combat area", () => {
  assert.deepEqual(patchStats(card, { stats: [] }).combat, card.combat);
});

test("editing the zero rules keeps the Combat area and the stats", () => {
  const next = patchStats(card, { zero_rules: [{ stat: "Body" }] });
  assert.deepEqual([next.combat, next.stats], [card.combat, card.stats]);
});

test("a card with no stats yet gets the two lists", () => {
  assert.deepEqual(patchStats(undefined, {}), { stats: [], zero_rules: [] });
});
