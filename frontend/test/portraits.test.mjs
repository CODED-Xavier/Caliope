// node --test : the screen shows pictures for as many characters per reply as the server keeps (portraits.py).
import assert from "node:assert/strict";
import test from "node:test";
import { splitStory } from "../src/portraits.js";

test("six characters of a reply get their picture, a seventh does not", () => {
  const npcs = ["Ana", "Bia", "Caio", "Davi", "Eva", "Flor", "Gil"]
    .map((name) => ({ name, portraits: { default: `/api/uploads/${name}.png`, moods: [] } }));
  const parts = splitStory(npcs.map((n) => `[[show: ${n.name}]]\n"Hi."`).join("\n"), npcs);
  assert.deepEqual(parts.filter((p) => p.type === "portrait").map((p) => p.name), npcs.slice(0, 6).map((n) => n.name));
});
