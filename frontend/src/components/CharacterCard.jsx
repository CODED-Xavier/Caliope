import React, { useState } from "react";
import HelpTip from "./HelpTip.jsx";
import MoodEditor from "./MoodEditor.jsx";
import ScheduleEditor from "./ScheduleEditor.jsx";
import { api } from "../api.js";

const LOOKS = [["race", "Race / species"], ["hair", "Hair"], ["eyes", "Eyes"], ["build", "Build"], ["skin", "Skin"], ["outfit", "Style / outfit"], ["extra", "Other details"]];
const PARTS = [["profile", "Profile"], ["looks", "Looks"], ["stats", "Attributes"], ["extras", "Pictures and routine"]];

let seq = 0;
/** A key of its own for each character, so an open card stays open when another one is removed. Never saved. */
export const withKeys = (npcs) => (npcs || []).map((n) => (n._key ? n : { ...n, _key: ++seq }));

const stepsOf = (stat) => (Array.isArray(stat.rungs) ? stat.rungs : String(stat.rungs || "").split(",")).map((x) => x.trim()).filter(Boolean);

function StatBox({ stat, value, onChange }) {
  const label = <span className="lbl no-tr">{stat.name}</span>;
  if (stat.kind === "ladder") {
    const steps = stepsOf(stat);
    return (
      <label className="npc-stat">{label}
        <select className="field" value={value} onChange={(e) => onChange(e.target.value)}>
          <option value="">—</option>
          {value && !steps.includes(value) && <option value={value} className="no-tr">{value}</option>}
          {steps.map((s) => <option key={s} value={s} className="no-tr">{s}</option>)}
        </select>
      </label>
    );
  }
  const min = Number(stat.min ?? 0), max = Number(stat.max ?? 100);
  const fit = () => { if (value !== "") onChange(String(Math.max(min, Math.min(max, parseInt(value, 10) || 0)))); };
  return (
    <label className="npc-stat">{label}
      <input className="field" type="number" min={min} max={max} placeholder={`${min} – ${max}`} value={value} onChange={(e) => onChange(e.target.value)} onBlur={fit} />
    </label>
  );
}

/** One character of the card: closed it shows only the name, open it has the sheet in parts. `onPatch` receives the
 *  character as it is now and returns the fields to change, so a late AI answer never undoes what was typed. */
export default function CharacterCard({ npc, open, onToggle, onPatch, onRemove, card, manyCharacters }) {
  const [part, setPart] = useState("profile");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const set = (k, v) => onPatch(() => ({ [k]: v }));
  const stats = (card.card_stats?.stats || []).filter((s) => s.name?.trim());
  const values = npc.stats || {};

  const fill = async () => {
    setBusy(true); setError("");
    try {
      const sent = npc.stats || {};
      const got = (await api.draftNpcStats({ name: card.name, card_stats: card.card_stats, lorebook: card.lorebook }, npc)).stats;
      onPatch((now) => {
        const next = { ...(now.stats || {}) };
        for (const [k, v] of Object.entries(got)) if (!next[k] || next[k] === sent[k]) next[k] = v; // typed meanwhile: kept
        return { stats: next };
      });
    } catch (e) { setError(e.message); } finally { setBusy(false); }
  };

  const arrow = (
    <button type="button" className="icon-btn" onClick={onToggle} title={open ? "Collapse this character" : "Expand this character"} aria-expanded={open}>{open ? "▾" : "▸"}</button>
  );
  if (!open) {
    return (
      <div className="card">
        <div className="row gap center">
          {arrow}
          <button type="button" className="npc-title grow" onClick={onToggle}>{npc.name?.trim() ? <span className="no-tr">{npc.name}</span> : <span className="muted">Unnamed character</span>}</button>
        </div>
      </div>
    );
  }
  return (
    <div className="card">
      <div className="row gap center">
        {arrow}
        <input className="field grow" placeholder="Name" value={npc.name} onChange={(e) => set("name", e.target.value)} />
        <label className="small">Relationship</label>
        <input className="field num" style={{ width: 64 }} value={npc.relationship ?? 0} onChange={(e) => set("relationship", parseInt(e.target.value, 10) || 0)} />
        <button type="button" className="icon-btn" onClick={onRemove}>✕</button>
      </div>
      <div className="npc-parts">
        {PARTS.map(([key, label]) => (
          <button type="button" key={key} className={`btn tiny-btn ${part === key ? "active" : ""}`} onClick={() => setPart(key)}>{label}</button>
        ))}
      </div>

      {part === "profile" && (<>
        <textarea className="field" rows={2} placeholder="Description / history" value={npc.description || ""} onChange={(e) => set("description", e.target.value)} />
        <textarea className="field" rows={2} placeholder="Personality" value={npc.personality || ""} onChange={(e) => set("personality", e.target.value)} />
        <input className="field" placeholder="Speech style (how they talk)" value={npc.speech_style || ""} onChange={(e) => set("speech_style", e.target.value)} />
        <label className="check small"><input type="checkbox" checked={npc.in_prompt !== false} onChange={(e) => set("in_prompt", e.target.checked)} />
          Profile always in the prompt <HelpTip id="in_prompt" /></label>
        {(card.starts || []).length > 0 && (
          <label className="row gap center small">Appears in
            <select value={npc.route || ""} onChange={(e) => set("route", e.target.value)} title="A character of one route only (like the cult's students) never shows up in the card's other routes">
              <option value="">every route</option>
              <option value="default">{`${card.default_start?.name || "the default start"} only`}</option>
              {card.starts.map((st) => <option key={st.id || st.name} value={st.id || st.name}>{`${st.name} only`}</option>)}
            </select>
          </label>
        )}
      </>)}

      {part === "looks" && (<>
        <div className="lbl">Looks <HelpTip id="appearance" /></div>
        <div className="looks-grid">
          {LOOKS.map(([key, label]) => (
            <input key={key} className="field" placeholder={label} value={(npc.appearance || {})[key] || ""}
              onChange={(e) => onPatch((now) => ({ appearance: { ...(now.appearance || {}), [key]: e.target.value } }))} />
          ))}
        </div>
      </>)}

      {part === "stats" && (stats.length === 0 ? (
        <div className="muted small">This card has no stats yet. Add them under Stats and levels.</div>
      ) : (<>
        <div className="row gap center">
          <span className="lbl">Attributes <HelpTip id="npc_stats" /></span>
          <button type="button" className="btn tiny-btn" onClick={fill} disabled={busy || !npc.name?.trim()} title="Let the AI fill the empty attributes from this character's sheet">
            {busy ? "Writing…" : "✨ Fill with AI"}
          </button>
          {error && <span className="error-text tiny">{error}</span>}
        </div>
        <div className="npc-stats">
          {stats.map((s) => (
            <StatBox key={s.name} stat={s} value={values[s.name] ?? ""}
              onChange={(v) => onPatch((now) => ({ stats: { ...(now.stats || {}), [s.name]: v } }))} />
          ))}
        </div>
      </>))}

      {part === "extras" && (<>
        <details className="npc-pics" open={!manyCharacters}>
          <summary className="small">🖼 Pictures and moods (one picture per mood) {(npc.portraits?.default || npc.portraits?.moods?.length) ? <span className="muted tiny">({(npc.portraits.moods || []).length} moods)</span> : <span className="muted tiny">(none)</span>} <HelpTip id="portraits" /></summary>
          <MoodEditor portraits={npc.portraits} compact onChange={(v) => set("portraits", v)} />
        </details>
        <ScheduleEditor npc={npc} places={card.places} calendar={card.calendar} onGoal={(v) => set("goal", v)} onSchedule={(v) => set("schedule", v)} />
      </>)}
    </div>
  );
}
