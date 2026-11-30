import React from "react";
import HelpTip from "./HelpTip.jsx";

// The same keys as DAY_PARTS in app/scene.py.
const PARTS = [["dawn", "Dawn"], ["morning", "Morning"], ["midday", "Midday"], ["afternoon", "Afternoon"], ["evening", "Evening"], ["night", "Night"]];
const MAX_ROWS = 12;

/** A character's goal and schedule ("days + parts of the day -> place"), used by the scene director. */
export default function ScheduleEditor({ npc, places, calendar, onGoal, onSchedule }) {
  const rows = npc.schedule || [];
  const names = (places || []).map((p) => p.name).filter(Boolean);
  const weekdays = calendar?.enabled ? calendar.weekdays || [] : [];
  const set = (i, patch) => onSchedule(rows.map((r, j) => (j === i ? { ...r, ...patch } : r)));
  const toggle = (list, value) => ((list || []).includes(value) ? list.filter((x) => x !== value) : [...(list || []), value]);
  return (
    <details className="npc-schedule">
      <summary className="small">
        🕒 Goal and schedule (optional) {(npc.goal || rows.length > 0) ? null : <span className="muted tiny">(none)</span>} <HelpTip id="schedule" />
      </summary>
      <input className="field" maxLength={160} placeholder="What they want right now (one short sentence)" value={npc.goal || ""} onChange={(e) => onGoal(e.target.value)} />
      {names.length === 0 && <div className="warn-text small">Add places to the card (World) first: without them the schedule does nothing.</div>}
      {names.length > 0 && !calendar?.enabled && <div className="muted tiny">Without a calendar on this card, only lines with no day and no part of the day work.</div>}
      {rows.map((r, i) => (
        <div className="schedule-row" key={i}>
          <div className="row gap center">
            <label className="small">Place</label>
            <select className="field grow" value={r.place || ""} onChange={(e) => set(i, { place: e.target.value })}>
              {!names.includes(r.place) && <option value={r.place || ""} className="no-tr">{r.place || "—"}</option>}
              {names.map((name) => <option key={name} value={name} className="no-tr">{name}</option>)}
            </select>
            <label className="small">From day</label>
            <input className="field num" style={{ width: 64 }} type="number" min="0" value={r.from_day || ""} onChange={(e) => set(i, { from_day: parseInt(e.target.value, 10) || 0 })} />
            <button type="button" className="icon-btn" title="Remove this line" onClick={() => onSchedule(rows.filter((_, j) => j !== i))}>✕</button>
          </div>
          {(calendar?.enabled || (r.parts || []).length > 0) && (
            <div className="schedule-checks">
              {PARTS.map(([key, label]) => (
                <label key={key} className="check small"><input type="checkbox" checked={(r.parts || []).includes(key)} onChange={() => set(i, { parts: toggle(r.parts, key) })} /> {label}</label>
              ))}
            </div>
          )}
          {weekdays.length > 0 && (
            <div className="schedule-checks">
              {weekdays.map((day) => (
                <label key={day} className="check small no-tr"><input type="checkbox" checked={(r.days || []).includes(day)} onChange={() => set(i, { days: toggle(r.days, day) })} /> {day}</label>
              ))}
            </div>
          )}
        </div>
      ))}
      {names.length > 0 && rows.length < MAX_ROWS && (
        <button type="button" className="btn small" onClick={() => onSchedule([...rows, { place: names[0], days: [], parts: [], from_day: 0 }])}>＋ Add line</button>
      )}
      {rows.length > 0 && <div className="muted tiny">The first line that matches wins. No day or part ticked means always.</div>}
    </details>
  );
}
