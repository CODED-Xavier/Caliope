import React, { useEffect, useState } from "react";
import { ask } from "../dialogs.jsx";
import { api } from "../api.js";
import HelpTip from "./HelpTip.jsx";

const parseKeys = (t) => t.split(",").map((x) => x.trim()).filter(Boolean);

/** 🗜 A shorter copy of the card's description: blocks that always go in, and blocks that wait for a keyword.
 *  The original description is never changed; the copy is saved with the card. */
export default function CompileCard({ description, value, onChange }) {
  const [report, setReport] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const text = description || "";
  const blocks = value?.blocks || [];

  useEffect(() => {
    if (!value) { setReport(null); return undefined; }
    let live = true;
    const t = setTimeout(() => api.checkCompiled(text, value).then((r) => { if (live) setReport(r); }).catch((e) => { if (live) setError(e.message); }), 400);
    return () => { live = false; clearTimeout(t); };
  }, [text, value]);

  const compile = async () => {
    if (value && !await ask.confirm("Compile again? Your ticks, keywords and edits in the compiled version are replaced.", { ok: "Compile again" })) return;
    setBusy(true); setError("");
    try { onChange(await api.compileCard(text)); } catch (e) { setError(e.message); } finally { setBusy(false); }
  };
  const setBlock = (i, patch) => onChange({ ...value, blocks: blocks.map((b, j) => (j === i ? { ...b, ...patch } : b)) });
  const names = (list) => <span className="no-tr">{list.join(" · ")}</span>;

  return (
    <details>
      <summary className="muted small">Compiled card <HelpTip id="compiled_card" /> {value && <span className="tiny">({blocks.length} blocks)</span>}</summary>
      <p className="muted tiny">The compiled version is saved with the card. After saving, games already running get it with ⟳ Update from card.</p>
      <div className="row gap center">
        <button type="button" className="btn small" onClick={compile} disabled={busy || !text.trim()}>{value ? "Compile again" : "🗜 Compile card"}</button>
        {value && <button type="button" className="btn small" onClick={() => onChange(null)}>Remove compiled version</button>}
      </div>
      {error && <div className="error-text tiny">{error}</div>}
      {value && <label className="check small"><input type="checkbox" checked={value.use !== false} onChange={(e) => onChange({ ...value, use: e.target.checked })} />Use the compiled version in the game</label>}
      {value && report && (
        <div className="small">
          <div className={report.description_tokens > report.limit ? "error-text" : ""}>{`Always in the prompt: ${report.description_tokens} of ${report.limit} tokens (original: ${report.original_tokens})`}</div>
          <div className="muted">{`Lore blocks waiting for a keyword: ${report.entries}`}</div>
          {report.stale && <div className="error-text">The description changed after this was compiled, so the game uses the original. Compile again.</div>}
          {report.no_keys.length > 0 && <div className="error-text"><span>Never seen by the Aedo (no keywords and not ticked):</span> {names(report.no_keys)}</div>}
          {report.too_big.length > 0 && <div className="error-text"><span>Too big to fit as lore, shorten or tick:</span> {names(report.too_big)}</div>}
          {report.missing.length > 0
            ? <details><summary className="error-text">{`Sentences of the original that are nowhere in the compiled card: ${report.missing.length}`}</summary>
                {report.missing.slice(0, 50).map((m, i) => <div key={i} className="muted tiny no-tr">• {m}</div>)}
              </details>
            : <div className="muted">✔ Every sentence of the original is in the compiled card.</div>}
        </div>
      )}
      {value && (<>
        <label className="lbl">Your own short description (optional)</label>
        <textarea className="field" rows={3} value={value.override || ""} placeholder="Empty = the ticked blocks are used" onChange={(e) => onChange({ ...value, override: e.target.value })} />
        {blocks.map((b, i) => (
          <div className="card lore-entry" key={i}>
            <div className="row gap center">
              <input className="field grow" placeholder="Entry name" value={b.name} onChange={(e) => setBlock(i, { name: e.target.value })} />
              <label className="check small"><input type="checkbox" checked={b.keep} onChange={(e) => setBlock(i, { keep: e.target.checked })} />Always</label>
              <span className="muted tiny">~{Math.ceil(b.text.length / 3.3)} tokens</span>
            </div>
            {!b.keep && <input className="field" key={b.keys.join()} placeholder="Keywords, separated by commas" defaultValue={b.keys.join(", ")} onBlur={(e) => setBlock(i, { keys: parseKeys(e.target.value) })} />}
            <textarea className="field" rows={3} value={b.text} onChange={(e) => setBlock(i, { text: e.target.value })} />
          </div>
        ))}
      </>)}
    </details>
  );
}
