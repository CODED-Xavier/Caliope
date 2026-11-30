import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import HelpTip from "./HelpTip.jsx";

const STYLES = { free: "Free", challenging: "Challenging", dice: "Dice" };
const AXES = { strength: "Strength", speed: "Speed", durability: "Durability" };
const LEVELS = { equal: "Equal", advantage: "Advantage", far: "Far above", absolute: "Absolute" };
const LANDS = { "barely hurts": "Lands, but barely hurts", hurts: "Lands: it hurts", severe: "Lands: severe", critical: "Lands: critical" };

const dots = (n, of) => "●".repeat(Math.min(n, of)) + "○".repeat(Math.max(0, of - n));

function Row({ name, children }) {
  return <div className="status-line"><span className="status-key">{name}</span>{children}</div>;
}

/** Side panel: the fight as the app measures it (app/combat.py). Only for cards with stats; nothing goes in the story. */
export default function FightBox({ convId, state, turns, busy, onState }) {
  const [view, setView] = useState(null);
  const [error, setError] = useState("");
  useEffect(() => {
    let gone = false;
    api.fight(convId).then((r) => { if (!gone) setView(r); }).catch(() => { if (!gone) setView(null); });
    return () => { gone = true; };
  }, [convId, state, turns]);
  if (!view?.style) return null;
  const change = async (what) => {
    try { const r = await api.changeFight(convId, what); setError(""); setView(r.fight); onState?.(r.state); } catch (e) { setError(e.message); }
  };
  const f = view.fight;
  const verdict = f?.verdict?.hit === "blocked" ? "Blocked or dodged" : f?.verdict?.hit === "lands" ? LANDS[f.verdict.severity] || LANDS.hurts : "";
  const rolled = f?.verdict?.roll ? `${f.verdict.roll} (hits on ${f.verdict.chance} or less)`
    : f?.verdict?.chance === 0 ? "no chance to land" : "no roll this turn";
  return (
    <div className="tab-body fight-box">
      <div className="section-title">Fight <HelpTip id="fight_panel" /></div>
      <label className="lbl">Combat style
        <select className="field" value={view.style} disabled={busy} onChange={(e) => change({ action: "style", style: e.target.value })}>
          {view.styles.map((s) => <option key={s} value={s}>{STYLES[s]}</option>)}
        </select>
      </label>
      {error && <div className="error-text small">{error}</div>}
      {!f && view.style !== "free" && <div className="muted tiny">No fight. Attacking a character by name starts one.</div>}
      {f && !f.measured && (
        <>
          <Row name="Opponent"><span className="no-tr">{f.opponent}</span></Row>
          <div className="muted tiny">A fight is open, but this style does not measure it.</div>
        </>
      )}
      {f && f.measured && (
        <>
          <label className="lbl">Opponent
            <select className="field no-tr" value={f.opponent} disabled={busy} onChange={(e) => change({ action: "opponent", name: e.target.value })}>
              {!f.opponents.includes(f.opponent) && <option value={f.opponent}>{f.opponent}</option>}
              {f.opponents.map((n) => <option key={n} value={n}>{n}</option>)}
            </select>
          </label>
          {f.levels.map((r) => (
            <Row key={r.axis} name={AXES[r.axis]}>
              <span>{!r.known ? "unknown (counts as equal)" : r.edge ? "You have the edge" : LEVELS[r.level]}</span>
            </Row>
          ))}
          <Row name="Difficulty"><span>{LEVELS[f.difficulty]}</span></Row>
          <Row name="Exchange"><span>{f.minimum ? `${f.exchanges} of at least ${f.minimum}` : String(f.exchanges)}</span></Row>
          {view.style === "dice" ? <Row name="Die roll"><span>{rolled}</span></Row> : (
            <Row name="Opening">
              {f.need ? <span title={`${Math.min(f.opening, f.need)}/${f.need}`}>{dots(f.opening, f.need)}</span> : <span>never opens</span>}
            </Row>
          )}
          <Row name="Strain">
            <span title={`${f.strain}/${f.strain_limit}`}>{dots(f.strain, f.strain_limit)}</span>
            {f.tired && <span className={f.strain_name ? "no-tr" : undefined}>{f.strain_name || "worn out"}</span>}
          </Row>
          <Row name="Last turn">
            <span>{verdict || "nothing decided yet"}</span>
            {verdict && f.verdict.light && <span>(held back)</span>}
          </Row>
          <details className="story-frame">
            <summary className="muted small">Correct their values <HelpTip id="fight_values" /></summary>
            <div className="stack gap">
              {f.values.map((v) => {
                const empty = v.from_tier ? `${v.from_tier} (from their tier)` : "unknown";
                const save = (x) => change({ action: "values", values: { [v.name]: x } });
                return (
                  <label key={v.name} className="lbl"><span className="no-tr">{v.name}</span>
                    {v.choices.length ? (
                      <select className="field" value={v.value} disabled={busy} onChange={(e) => save(e.target.value)}>
                        <option value="">{empty}</option>
                        {v.choices.map((c) => <option key={c} value={c}>{c}</option>)}
                      </select>
                    ) : (
                      <input key={`${f.opponent}-${v.value}`} className="field" type="number" defaultValue={v.value} placeholder={empty} disabled={busy}
                        onBlur={(e) => { if (e.target.value !== v.value) save(e.target.value); }}
                        onKeyDown={(e) => { if (e.key === "Enter") e.target.blur(); }} />
                    )}
                  </label>
                );
              })}
            </div>
          </details>
        </>
      )}
      {f && <button type="button" className="btn small" disabled={busy} onClick={() => change({ action: "end" })}>End the fight</button>}
    </div>
  );
}
