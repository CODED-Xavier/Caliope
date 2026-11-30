import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import HelpTip from "./HelpTip.jsx";

// the same names as app/cardstats.py
const AXES = [["strength", "Strength"], ["speed", "Speed"], ["durability", "Durability"]];
const LEVELS = [["equal", "Equal"], ["advantage", "Advantage"], ["far", "Far above"], ["absolute", "Absolute"]];
const WORDS = [["all_out", "Words for going all out (comma separated)"], ["holding_back", "Words for holding back (comma separated)"],
  ["tricks", "Words for tricks (comma separated)"]];

/** Card editor: the Combat area (app/combat.py). An empty box shows, and plays as, the app's own guess. */
export default function CombatArea({ stats, value, rulebooks, onChange }) {
  const [guess, setGuess] = useState(null);
  const [books, setBooks] = useState([]);
  const combat = value || {};
  const set = (k, v) => onChange({ ...combat, [k]: v });
  const shape = JSON.stringify(stats.map((s) => [s.name, s.kind, s.rungs, s.per_tier]));
  useEffect(() => {
    // waits for the typing to stop before asking again
    const timer = setTimeout(() => api.guessCombat({ stats }).then((r) => setGuess(r.combat)).catch(() => setGuess(null)), 400);
    return () => clearTimeout(timer);
  }, [shape]);
  useEffect(() => { api.rulebooks().then((r) => setBooks(r.books)).catch(() => setBooks([])); }, []);

  const axes = Object.fromEntries(AXES.map(([k]) => [k, combat.axes?.[k]?.length ? combat.axes[k] : guess?.axes?.[k] || []]));
  const setSources = (axis, rows) => set("axes", { ...axes, [axis]: rows });
  const setSource = (axis, i, k, v) => setSources(axis, axes[axis].map((x, j) => (j === i ? { ...x, [k]: v } : x)));
  const pick = (label, list, v, onPick) => (
    <label className="lbl">{label}
      <select className="field no-tr" value={v || ""} onChange={(e) => onPick(e.target.value)}>
        <option value="">…</option>
        {list.map((s, i) => <option key={i} value={s.name}>{s.name}</option>)}
      </select>
    </label>
  );
  const named = stats.filter((s) => s.name);
  const ladders = named.filter((s) => s.kind === "ladder");
  const numbers = named.filter((s) => s.kind === "number");
  const words = (k) => {
    const typed = combat.words?.[k];
    if (typeof typed === "string") return typed;
    return (typed?.length ? typed : guess?.words?.[k] || []).join(", ");
  };
  const held = combat.held_rules || [];
  const heldList = Array.isArray(held) ? held : String(held).split(",").map((x) => x.trim()).filter(Boolean);
  const attached = books.filter((b) => (rulebooks || []).includes(b.id)).map((b) => b.name);
  const names = [...new Set([...attached, ...heldList])];
  const style = combat.style || "free";

  return (
    <details className="story-frame">
      <summary className="lbl">Combat <HelpTip id="combat_area" /></summary>
      <div className="stack gap">
        <label className="lbl">A new game starts in this style <HelpTip id="combat_style" />
          <select className="field" value={style} onChange={(e) => set("style", e.target.value)}>
            <option value="free">Free</option>
            <option value="challenging">Challenging</option>
            {style === "dice" && <option value="dice">Dice (not built yet)</option>}
          </select>
        </label>
        <span className="muted small">What each side of a fight is measured by. An empty part shows the app's guess: correct it. <HelpTip id="combat_sources" /></span>
        {AXES.map(([axis, title]) => (
          <div key={axis} className="stack gap sub-box">
            <span className="small">{title}</span>
            {axes[axis].map((src, i) => (
              <div key={i} className="row gap wrap center">
                {pick("Grade stat", named, src.stat, (v) => setSource(axis, i, "stat", v))}
                {pick("Tier stat", ladders, src.tier, (v) => setSource(axis, i, "tier", v))}
                {pick("Talent number", numbers, src.talent, (v) => setSource(axis, i, "talent", v))}
                <label className="check small"><input type="checkbox" checked={!!src.magic} onChange={(e) => setSource(axis, i, "magic", e.target.checked)} />Used by magic attacks</label>
                <button type="button" className="btn small ghost" onClick={() => setSources(axis, axes[axis].filter((_, j) => j !== i))}>Remove source</button>
              </div>
            ))}
            <div><button type="button" className="btn small" disabled={axes[axis].length >= 6}
              onClick={() => setSources(axis, [...axes[axis], { stat: "", tier: "", talent: "", magic: false }])}>+ Add source</button></div>
          </div>
        ))}
        {WORDS.map(([k, label]) => (
          <label key={k} className="lbl">{label}
            <textarea className="field no-tr" rows={2} value={words(k)} onChange={(e) => set("words", { ...combat.words, [k]: e.target.value })} />
          </label>
        ))}
        <label className="lbl">Name of the tiredness <HelpTip id="combat_strain" />
          <input className="field no-tr" maxLength={40} value={combat.strain_name || ""} onChange={(e) => set("strain_name", e.target.value)} placeholder="exhaustion" />
        </label>
        <details className="story-frame">
          <summary className="muted small">A sentence for the AI per axis and level (optional) <HelpTip id="combat_sentences" /></summary>
          {AXES.map(([axis, title]) => (
            <div key={axis} className="stack gap sub-box">
              <span className="small">{title}</span>
              {LEVELS.map(([level, label]) => (
                <label key={level} className="lbl">{label}
                  <input className="field no-tr" maxLength={200} value={combat.sentences?.[axis]?.[level] || ""}
                    onChange={(e) => set("sentences", { ...combat.sentences, [axis]: { ...combat.sentences?.[axis], [level]: e.target.value } })} />
                </label>
              ))}
            </div>
          ))}
        </details>
        <span className="muted small">Rule sets the app applies by itself: their text is not sent in the Challenging style. <HelpTip id="combat_held" /></span>
        {names.length === 0 && <span className="muted tiny">Attach a rule set to this card first (Advanced).</span>}
        {names.map((name) => (
          <label key={name} className="check small no-tr">
            <input type="checkbox" checked={heldList.includes(name)}
              onChange={(e) => set("held_rules", e.target.checked ? [...heldList, name] : heldList.filter((x) => x !== name))} />
            {name}
          </label>
        ))}
      </div>
    </details>
  );
}
