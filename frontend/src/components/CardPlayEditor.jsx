import React, { useState } from "react";
import { api } from "../api.js";
import { portraitSrc } from "../portraits.js";
import { DraftField } from "./Fields.jsx";
import HelpTip from "./HelpTip.jsx";

/* Card editor: the cover, the card's "/" commands and its endings (backend/app/cardextras.py). */

const RARITIES = ["N", "R", "SR", "SSR"];

/** A picture of this PC, shown small, with replace and remove. */
function PicturePick({ url, onChange, label }) {
  const [error, setError] = useState("");
  const pick = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    setError("");
    try { onChange((await api.uploadPicture(file)).url); } catch (x) { setError(x.message); }
  };
  return (
    <div className="row gap center wrap">
      {url && <img className="pick-thumb" src={portraitSrc(url)} alt="" />}
      <label className="btn small">{label}<input type="file" accept="image/*" hidden onChange={pick} /></label>
      {url && <button type="button" className="btn small ghost" onClick={() => onChange("")}>Remove</button>}
      {error && <span className="warn-text small">{error}</span>}
    </div>
  );
}

const needsText = (list) => (list || []).map((n) => (n.min !== undefined ? `${n.field} >= ${n.min}`
  : n.is !== undefined ? `${n.field} is ${n.is}` : `${n.field} not ${n.not}`)).join("\n");
const parseNeeds = (text) => text.split("\n").map((line) => {
  const m = line.trim().match(/^(.+?)\s*(>=|\bis\b|\bnot\b)\s*(.+)$/);
  if (!m) return null;
  const [, field, op, value] = m;
  if (op === ">=") return /^\d+$/.test(value.trim()) ? { field: field.trim(), min: Number(value) } : null;
  return { field: field.trim(), [op]: value.trim() };
}).filter(Boolean);
const cuesText = (list) => (list || []).join(", ");
const parseCues = (text) => text.split(",").map((x) => x.trim()).filter(Boolean);

function Commands({ list, onChange }) {
  const setAt = (i, patch) => onChange(list.map((c, j) => (j === i ? { ...c, ...patch } : c)));
  return (
    <>
      <div className="section-title">Commands <HelpTip id="card_play" /> <span className="muted tiny">({list.length}/20)</span></div>
      {list.map((c, i) => {
        const own = c.answer !== undefined;
        return (
          <details className="card" key={i} open={!c.name}>
            <summary className="small no-tr"><strong>{c.name || "/…"}</strong> <span className="muted tiny">{c.description}</span></summary>
            <div className="row gap center">
              <input className="field" style={{ width: 160 }} placeholder="/status" value={c.name || ""} onChange={(e) => setAt(i, { name: e.target.value })} />
              <input className="field grow" placeholder="One line shown in the list" value={c.description || ""} onChange={(e) => setAt(i, { description: e.target.value })} />
              <button type="button" className="icon-btn" title="Remove" onClick={() => onChange(list.filter((_, j) => j !== i))}>✕</button>
            </div>
            <select className="field" value={own ? "app" : "aedo"}
              onChange={(e) => onChange(list.map((x, j) => {
                if (j !== i) return x;
                const { prompt, answer, ...rest } = x;
                return e.target.value === "app" ? { ...rest, answer: answer ?? prompt ?? "" } : { ...rest, prompt: prompt ?? answer ?? "" };
              }))}>
              <option value="aedo">The Aedo writes the reply</option>
              <option value="app">The app replies by itself (no AI)</option>
            </select>
            <textarea className="field" rows={own ? 6 : 3} value={(own ? c.answer : c.prompt) || ""}
              placeholder={own ? "{sheet}  {levels}  {relationships}  {date}  {commands}" : "[OOC: …] for a question outside the story"}
              onChange={(e) => setAt(i, own ? { answer: e.target.value } : { prompt: e.target.value })} />
          </details>
        );
      })}
      {list.length < 20 && <button type="button" className="btn small" onClick={() => onChange([...list, { name: "", description: "", prompt: "" }])}>＋ Add a command</button>}
    </>
  );
}

function Endings({ list, onChange }) {
  const setAt = (i, patch) => onChange(list.map((c, j) => (j === i ? { ...c, ...patch } : c)));
  return (
    <>
      <div className="section-title">Endings <span className="muted tiny">({list.length}/20)</span></div>
      {list.map((e, i) => (
        <details className="card" key={i} open={!e.name}>
          <summary className="small"><span className="no-tr">{e.rarity || "N"}</span> <strong className="no-tr">{e.name || "…"}</strong></summary>
          <div className="row gap center">
            <input className="field grow" placeholder="Ending name" value={e.name || ""} onChange={(x) => setAt(i, { name: x.target.value })} />
            <select className="field" style={{ width: 80 }} value={e.rarity || "N"} onChange={(x) => setAt(i, { rarity: x.target.value })}>
              {RARITIES.map((r) => <option key={r} value={r}>{r}</option>)}
            </select>
            <button type="button" className="icon-btn" title="Remove" onClick={() => onChange(list.filter((_, j) => j !== i))}>✕</button>
          </div>
          <label className="lbl">Available from turn</label>
          <input className="field" type="number" min="1" style={{ width: 100 }} value={e.from_turn ?? 10} onChange={(x) => setAt(i, { from_turn: Number(x.target.value) || 1 })} />
          <label className="lbl">It happens when…</label>
          <textarea className="field" rows={3} value={e.condition || ""} onChange={(x) => setAt(i, { condition: x.target.value })} />
          <label className="lbl">Epilogue</label>
          <textarea className="field" rows={3} value={e.epilogue || ""} onChange={(x) => setAt(i, { epilogue: x.target.value })} />
          <label className="lbl">Hint</label>
          <input className="field" value={e.hint || ""} onChange={(x) => setAt(i, { hint: x.target.value })} />
          <label className="lbl">Sheet conditions <span className="muted tiny">(one per line: Field &gt;= 85, Field is Gold, Field not Unbonded)</span></label>
          <DraftField multiline className="field" rows={2} value={e.needs || []} format={needsText} parse={parseNeeds} onChange={(v) => setAt(i, { needs: v })} />
          <label className="lbl">Words the story must already have <span className="muted tiny">(any one of them, separated by commas)</span></label>
          <DraftField className="field" value={e.cues || []} format={cuesText} parse={parseCues} onChange={(v) => setAt(i, { cues: v })} />
          <label className="lbl">Someone must be this close to you <span className="muted tiny">(0 to 100)</span></label>
          <input className="field" type="number" min="0" max="100" style={{ width: 100 }} value={e.affinity || 0} onChange={(x) => setAt(i, { affinity: Number(x.target.value) || 0 })} />
          <PicturePick url={e.picture} label="Ending picture" onChange={(url) => setAt(i, { picture: url })} />
        </details>
      ))}
      {list.length < 20 && <button type="button" className="btn small" onClick={() => onChange([...list, { name: "", condition: "", rarity: "N", from_turn: 10 }])}>＋ Add an ending</button>}
    </>
  );
}

export default function CardPlayEditor({ card, set }) {
  return (
    <>
      <label className="lbl">Card cover</label>
      <PicturePick url={card.cover} label="Choose a cover" onChange={(v) => set("cover", v)} />
      <Commands list={card.commands || []} onChange={(v) => set("commands", v)} />
      <Endings list={card.endings || []} onChange={(v) => set("endings", v)} />
    </>
  );
}
