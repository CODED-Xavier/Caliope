import React, { useEffect, useState } from "react";

/** Number input that commits on blur / Enter. */
export function NumberField({ value, onCommit, min, max, className = "", width }) {
  const [v, setV] = useState(String(value ?? 0));
  useEffect(() => setV(String(value ?? 0)), [value]);
  const commit = () => {
    let n = parseInt(v, 10);
    if (Number.isNaN(n)) { setV(String(value ?? 0)); return; }
    if (min !== undefined) n = Math.max(min, n);
    if (max !== undefined) n = Math.min(max, n);
    setV(String(n));
    if (n !== value) onCommit(n);
  };
  return (
    <input className={`field num ${className}`} style={width ? { width } : undefined} inputMode="numeric" value={v}
      onChange={(e) => setV(e.target.value)} onBlur={commit}
      onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} />
  );
}

/** Text input / textarea that commits on blur. */
export function TextField({ value, onCommit, multiline, placeholder, className = "", rows = 3 }) {
  const [v, setV] = useState(value ?? "");
  useEffect(() => setV(value ?? ""), [value]);
  const commit = () => { if (v !== (value ?? "")) onCommit(v); };
  if (multiline) {
    return <textarea className={`field ${className}`} rows={rows} value={v} placeholder={placeholder} onChange={(e) => setV(e.target.value)} onBlur={commit} />;
  }
  return (
    <input className={`field ${className}`} value={v} placeholder={placeholder} onChange={(e) => setV(e.target.value)} onBlur={commit}
      onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); }} />
  );
}

/**
 * A box for a value that is not plain text (a list of names, a number). What you type stays on screen as you typed
 * it; `parse` turns it into the value (undefined = not a value yet, keep the old one). Tidied when you leave the box.
 */
export function DraftField({ value, format = (v) => String(v ?? ""), parse, onChange, multiline, ...props }) {
  const [text, setText] = useState(() => format(value));
  useEffect(() => { // changed from outside (not by this typing): show the new value
    setText((t) => (JSON.stringify(parse(t)) === JSON.stringify(value) ? t : format(value)));
  }, [JSON.stringify(value)]); // eslint-disable-line
  const Tag = multiline ? "textarea" : "input";
  return (
    <Tag {...props} value={text} onBlur={() => setText(format(value))}
      onChange={(e) => {
        setText(e.target.value);
        const next = parse(e.target.value);
        if (next !== undefined) onChange(next);
      }} />
  );
}
