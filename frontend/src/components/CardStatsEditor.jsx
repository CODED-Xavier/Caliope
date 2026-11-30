import React, { useState } from "react";
import { api } from "../api.js";
import HelpTip from "./HelpTip.jsx";
import CombatArea from "./CombatArea.jsx";
import { patchStats } from "./cardStatsValue.js";

// the same fixed set as app/cardstats.py: nothing is downloaded
const ICONS = ["❤", "★", "⚔", "🛡", "✨", "🔥", "💧", "⚡", "🍃", "☀", "🌙", "👁", "🧠", "💪", "🏃", "🤝", "👑", "🐉", "💰", "📖"];
const NEW_STAT = { name: "", kind: "number", icon: "", color: "", description: "", group: "", min: 0, max: 100, default: 0, unit: "",
  rungs: [], change: { small: 2, medium: 5, big: 10 }, grows: false, levels: [], per_tier: {}, starts: [] };

// lists are typed as comma lines and kept as text until the card is saved (the server splits them)
const line = (v) => (Array.isArray(v) ? v.join(", ") : v || "");
const pairs = (v) => (typeof v === "string" ? v : Object.entries(v || {}).map(([k, x]) => `${k}=${x}`).join(", "));

function Box({ label, value, onChange, ...rest }) {
  return (
    <label className="lbl">{label}
      <input className="field" value={value ?? ""} onChange={(e) => onChange(e.target.value)} {...rest} />
    </label>
  );
}

function Stat({ stat, starts, onChange, onRemove }) {
  const set = (k, v) => onChange({ ...stat, [k]: v });
  const levels = stat.levels || [];
  const setLevel = (i, k, v) => set("levels", levels.map((x, j) => (j === i ? { ...x, [k]: v } : x)));
  const ladder = stat.kind === "ladder";
  return (
    <details className="story-frame" open={!stat.name}>
      <summary className="small no-tr" style={{ color: stat.color || undefined }}>{stat.icon} {stat.name || "…"}</summary>
      <div className="stack gap">
        <div className="row gap wrap">
          <Box label="Name" value={stat.name} onChange={(v) => set("name", v)} maxLength={30} />
          <label className="lbl">Kind
            <select className="field" value={stat.kind} onChange={(e) => set("kind", e.target.value)}>
              <option value="number">Number</option>
              <option value="ladder">Ladder of steps</option>
            </select>
          </label>
          <label className="lbl">Icon
            <select className="field" value={stat.icon || ""} onChange={(e) => set("icon", e.target.value)}>
              <option value="">(none)</option>
              {ICONS.map((x) => <option key={x} value={x}>{x}</option>)}
            </select>
          </label>
          <label className="lbl">Colour
            <input className="field" type="color" value={stat.color || "#8b5cf6"} onChange={(e) => set("color", e.target.value)} />
          </label>
          <Box label="Group" value={stat.group} onChange={(v) => set("group", v)} placeholder="talent, status, tier" />
        </div>
        {ladder ? (
          <>
            <Box label="Steps, lowest first (comma separated)" value={line(stat.rungs)} onChange={(v) => set("rungs", v)} placeholder="D-, D, D+" />
            <Box label="Starts at" value={stat.default} onChange={(v) => set("default", v)} />
          </>
        ) : (
          <div className="row gap wrap">
            <Box label="Min" type="number" value={stat.min} onChange={(v) => set("min", v)} />
            <Box label="Max" type="number" value={stat.max} onChange={(v) => set("max", v)} />
            <Box label="Starts at" type="number" value={stat.default} onChange={(v) => set("default", v)} />
            <Box label="Unit" value={stat.unit} onChange={(v) => set("unit", v)} placeholder="%" maxLength={10} />
          </div>
        )}
        <label className="row gap center small">
          <input type="checkbox" checked={!!stat.grows} onChange={(e) => set("grows", e.target.checked)} />
          Changes in play by these steps
        </label>
        <div className="row gap wrap">
          {[["small", "Small change"], ["medium", "Medium change"], ["big", "Big change"]].map(([k, label]) => (
            <Box key={k} label={label} type="number" value={stat.change?.[k]} onChange={(v) => set("change", { ...stat.change, [k]: v })} />
          ))}
        </div>
        <label className="lbl">What makes it go up or down
          <textarea className="field" rows={3} maxLength={1000} value={stat.description || ""} onChange={(e) => set("description", e.target.value)} />
        </label>
        <Box label="Value assumed for a character who only has a tier (tier=value, comma separated)" value={pairs(stat.per_tier)}
          onChange={(v) => set("per_tier", v)} placeholder="1-Circle=D, 2-Circle=C" />
        {starts.length > 0 && (
          <div className="row gap wrap center"><span className="muted small">Used in (none ticked = every start):</span>
            {starts.map((name) => (
              <label key={name} className="row gap center small no-tr">
                <input type="checkbox" checked={(stat.starts || []).includes(name)}
                  onChange={(e) => set("starts", e.target.checked ? [...(stat.starts || []), name] : stat.starts.filter((x) => x !== name))} />
                {name}
              </label>
            ))}
          </div>
        )}
        <span className="muted small">Levels</span>
        {levels.map((lv, i) => (
          <div key={i} className="stack gap sub-box">
            <div className="row gap wrap">
              <Box label="Level name" value={lv.name} onChange={(v) => setLevel(i, "name", v)} />
              <Box label="From" value={lv.from} onChange={(v) => setLevel(i, "from", v)} />
              <Box label="To" value={lv.to} onChange={(v) => setLevel(i, "to", v)} />
              <button type="button" className="btn small ghost" onClick={() => set("levels", levels.filter((_, j) => j !== i))}>Remove level</button>
            </div>
            <Box label="Level prompt" value={lv.prompt} onChange={(v) => setLevel(i, "prompt", v)} maxLength={200} />
            <Box label="What it unlocks" value={lv.unlocks} onChange={(v) => setLevel(i, "unlocks", v)} maxLength={300} />
          </div>
        ))}
        <div className="row gap wrap">
          <button type="button" className="btn small" onClick={() => set("levels", [...levels, { name: `Level ${levels.length + 1}`, from: "", to: "", prompt: "", unlocks: "" }])}>+ Add level</button>
          <button type="button" className="btn small ghost" onClick={onRemove}>Remove stat</button>
        </div>
      </div>
    </details>
  );
}

/** Card editor: the card's stats and levels (app/cardstats.py). Nothing here is saved until the card is saved. */
export default function CardStatsEditor({ cardId, value, starts, rulebooks, onChange }) {
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const stats = value?.stats || [];
  const rules = value?.zero_rules || [];
  const put = (patch) => onChange(patchStats(value, patch));
  const setRule = (i, k, v) => put({ zero_rules: rules.map((x, j) => (j === i ? { ...x, [k]: v } : x)) });
  const fill = async (ai) => {
    setBusy(ai ? "ai" : "read"); setError("");
    try { const r = await api.fillCardStats(cardId, value || {}, ai); onChange(r.card_stats); } catch (e) { setError(e.message); } finally { setBusy(""); }
  };
  const names = stats.map((s) => s.name).filter(Boolean);
  const pick = (v, onPick, label) => (
    <label className="lbl">{label}
      <select className="field no-tr" value={v || ""} onChange={(e) => onPick(e.target.value)}>
        <option value="">…</option>
        {names.map((n) => <option key={n} value={n}>{n}</option>)}
      </select>
    </label>
  );
  return (
    <div className="stack gap">
      <div className="muted small">The stats and levels of this world. A new game's sheet is picked from them. <HelpTip id="card_stats" /></div>
      <div className="row gap wrap">
        <button type="button" className="btn small" disabled={!!busy || !cardId} onClick={() => fill(false)} title={cardId ? "Add what the card's text spells out" : "Save the card first"}>
          {busy === "read" ? "Reading the card…" : "🔍 Read from the card"}</button>
        <button type="button" className="btn small" disabled={!!busy || !cardId} onClick={() => fill(true)} title={cardId ? "The AI writes only the empty boxes. It can take some minutes." : "Save the card first"}>
          {busy === "ai" ? "The AI is writing…" : "✨ Fill the gaps with AI"}</button>
        <button type="button" className="btn small" disabled={stats.length >= 30} onClick={() => put({ stats: [...stats, { ...NEW_STAT }] })}>+ Add stat</button>
      </div>
      {error && <div className="error-text small">{error}</div>}
      {stats.map((s, i) => (
        <Stat key={i} stat={s} starts={starts} onChange={(next) => put({ stats: stats.map((x, j) => (j === i ? next : x)) })}
          onRemove={() => put({ stats: stats.filter((_, j) => j !== i) })} />
      ))}
      {names.length > 0 && <CombatArea stats={stats} value={value?.combat} rulebooks={rulebooks} onChange={(combat) => put({ combat })} />}
      {stats.length > 0 && (
        <>
          <span className="muted small">Zero rules (a rare exception)</span>
          {rules.map((r, i) => (
            <div key={i} className="row gap wrap">
              {pick(r.stat, (v) => setRule(i, "stat", v), "If this stat is 0")}
              {pick(r.set, (v) => setRule(i, "set", v), "this stat becomes")}
              <Box label="Value" type="number" value={r.value} onChange={(v) => setRule(i, "value", v)} />
              <Box label="Locked stats (comma separated)" value={line(r.lock)} onChange={(v) => setRule(i, "lock", v)} />
              <button type="button" className="btn small ghost" onClick={() => put({ zero_rules: rules.filter((_, j) => j !== i) })}>Remove rule</button>
            </div>
          ))}
          <div><button type="button" className="btn small" disabled={rules.length >= 6} onClick={() => put({ zero_rules: [...rules, { stat: "", set: "", value: 20, lock: "" }] })}>+ Add zero rule</button></div>
        </>
      )}
    </div>
  );
}
