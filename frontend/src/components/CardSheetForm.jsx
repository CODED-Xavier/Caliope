import React from "react";

/** "C- [40/100]" -> { grade: "C-", exp: 40, max: 100 } (the card's stats with an EXP bar). */
export function parseProgress(value) {
  const m = String(value || "").trim().match(/^(.*?)\s*\[\s*(-?\d+)\s*\/\s*(\d+)\s*\]$/);
  return m && m[1] ? { grade: m[1], exp: Number(m[2]), max: Number(m[3]) || 100 } : null;
}

const empty = (v) => !String(v || "").trim() || /^[-?]$/.test(String(v).trim());

/** The values to start a form with: the card's opening values, with its blanks ("-") left empty to fill.
 * `useDefaults` (a new game): a list the card leaves blank starts at the stat's own starting value. */
export function startValues(groups, useDefaults) {
  const out = {};
  for (const g of groups || []) {
    for (const f of g.fields) {
      const start = useDefaults ? f.default || "" : "";
      if (f.progress) out[f.key] = `${empty(f.grade) ? start : f.grade} [${f.exp || 0}/${f.max || 100}]`.trim();
      else out[f.key] = empty(f.value) ? start : f.value;
    }
  }
  return out;
}

// a group field ("Tier") is saved as "Magic tier: 3-Circle; Sword: Beginner"; anything else in it is kept
function splitParts(value, parts) {
  const picked = {};
  const rest = [];
  for (const piece of String(value || "").split(";").map((x) => x.trim()).filter(Boolean)) {
    const k = piece.indexOf(":");
    const part = k > 0 && parts.find((p) => p.name.toLowerCase() === piece.slice(0, k).trim().toLowerCase());
    const tier = part && piece.slice(k + 1).trim();
    if (part) { if (!/^none$/i.test(tier)) picked[part.name] = tier; }
    else if (!/^(none|-)$/i.test(piece)) rest.push(piece);
  }
  return { picked, rest: rest.join("; ") };
}

const joinParts = (picked, rest, parts) =>
  [rest, ...parts.filter((p) => picked[p.name]).map((p) => `${p.name}: ${picked[p.name]}`)].filter(Boolean).join("; ") || "None";

/** A list from the card's stats. A value that is not on it (an older game, a persona) stays as one more choice. */
function Pick({ value, options, onChange, label, locked, className = "" }) {
  const all = value && !options.includes(value) ? [value, ...options] : options;
  return (
    <select className={`field ${className}`} value={value} aria-label={label} disabled={locked}
      title={locked ? "Locked by a zero rule" : undefined} onChange={(e) => onChange(e.target.value)}>
      <option value="">—</option>
      {all.map((x) => <option className="no-tr" key={x} value={x}>{x}</option>)}
    </select>
  );
}

/**
 * The card's own sheet (for example: Tier, Affiliation, Attributes 1-10, Stats with grades and EXP), grouped like
 * the card's status block. Used on the start screen and in the Sheet tab. With card stats, fields are picked from
 * lists, and `zero` says what a stat at 0 forces and locks.
 */
export default function CardSheetForm({ groups, values, onChange, hide, zero }) {
  const set = (k, v) => onChange({ ...values, [k]: v });
  const active = (zero || []).filter((z) => String(values[z.when] ?? "").trim() === "0");
  const force = Object.assign({}, ...active.map((z) => z.force));
  const dropped = active.flatMap((z) => z.drop);

  const field = (f) => {
    // the zero itself stays open, so a mistake can be undone
    const locked = f.key in force && !active.some((z) => z.when === f.key);
    const value = String((locked ? force[f.key] : values[f.key]) ?? "");
    if (f.progress) {
      const p = parseProgress(value) || { grade: "", exp: 0, max: f.max || 100 };
      const grade = p.grade.replace(/^-$/, "");
      const put = (gr, exp) => set(f.key, `${gr || "-"} [${Math.max(0, parseInt(exp, 10) || 0)}/${p.max}]`);
      return (
        <div className="card-sheet-field with-exp" key={f.key}>
          <span className="lbl">{f.key}</span>
          <div className="row gap center">
            {f.options ? (
              <Pick className="grade" value={grade} options={f.options} locked={locked} label={`${f.key} grade`}
                onChange={(v) => put(v, p.exp)} />
            ) : (
              <input className="field grade" value={grade} placeholder="Grade" aria-label={`${f.key} grade`} disabled={locked}
                onChange={(e) => put(e.target.value.trim(), p.exp)} />
            )}
            <input className="field num exp" value={p.exp} aria-label={`${f.key} EXP`} disabled={locked}
              onChange={(e) => put(grade, e.target.value)} />
            <span className="muted tiny">{`/ ${p.max} EXP`}</span>
          </div>
          <span className="tracker-bar wide"><span style={{ width: `${Math.min(100, Math.round((p.exp / p.max) * 100))}%` }} /></span>
        </div>
      );
    }
    if (f.parts) {
      const { picked, rest } = splitParts(values[f.key], f.parts);
      const gone = (name) => dropped.some((d) => d.field === f.key && d.stat === name);
      const kept = Object.fromEntries(Object.entries(picked).filter(([name]) => !gone(name)));
      return (
        <div className="card-sheet-field with-parts" key={f.key}>
          <span className="lbl">{f.key}</span>
          <div className="row gap wrap">
            {f.parts.map((part) => (
              <label className="card-sheet-field" key={part.name}>
                <span className="muted tiny no-tr">{part.name}</span>
                <Pick value={kept[part.name] || ""} options={part.options} locked={gone(part.name)} label={part.name}
                  onChange={(v) => set(f.key, joinParts({ ...kept, [part.name]: v }, rest, f.parts))} />
              </label>
            ))}
          </div>
          {rest && (
            <input className="field" value={rest} aria-label={f.key} placeholder="Anything else"
              onChange={(e) => set(f.key, joinParts(kept, e.target.value, f.parts))} />
          )}
        </div>
      );
    }
    return (
      <label className="card-sheet-field" key={f.key}>
        <span className="lbl">{f.key}</span>
        {f.options ? (
          <Pick value={value} options={f.options} locked={locked} label={f.key} onChange={(v) => set(f.key, v)} />
        ) : (
          <input className="field" value={value} placeholder={f.hint && f.hint !== f.key ? f.hint : ""} disabled={locked}
            onChange={(e) => set(f.key, e.target.value)} />
        )}
      </label>
    );
  };

  return (
    <div className="card-sheet-form">
      {(groups || []).map((g, gi) => (
        <fieldset className="card-sheet-group" key={`${g.title}-${gi}`}>
          {g.title && <legend>{g.title}</legend>}
          <div className="card-sheet-fields">
            {g.fields.filter((f) => !(hide && hide.test(f.key))).map(field)}
          </div>
        </fieldset>
      ))}
    </div>
  );
}
