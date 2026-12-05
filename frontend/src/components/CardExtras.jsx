import React, { useEffect, useState } from "react";
import { ask } from "../dialogs.jsx";
import { api, streamPost } from "../api.js";
import { moodUrl, portraitSrc } from "../portraits.js";
import HelpTip from "./HelpTip.jsx";
import { DraftField } from "./Fields.jsx";

/** First sentence of a character's description: their role at a glance. */
const roleOf = (n) => {
  const t = String(n.description || n.personality || "").replace(/\s+/g, " ").trim();
  const first = t.split(/(?<=[.!?])\s/)[0] || "";
  return first.length > 110 ? `${first.slice(0, 107)}…` : first;
};

/** Every character of a card with their standard picture, name and role. */
export function CharacterPreview({ npcs, onClose }) {
  const [zoom, setZoom] = useState(null);
  const [q, setQ] = useState("");
  const list = (npcs || []).filter((n) => !q || n.name.toLowerCase().includes(q.toLowerCase()));
  return (
    <div className="cast-preview">
      <div className="row gap center">
        <input className="field grow" placeholder="Find a character…" value={q} onChange={(e) => setQ(e.target.value)} />
        <span className="muted small">{(npcs || []).length} characters</span>
        {onClose && <button className="btn small" onClick={onClose}>‹ Back</button>}
      </div>
      <div className="cast-grid">
        {list.map((n) => {
          const url = moodUrl(n.portraits, "");
          return (
            <div key={n.name} className="cast-card" onClick={() => url && setZoom({ url, name: n.name })}>
              {url ? <img src={portraitSrc(url)} alt="" loading="lazy" onError={(e) => { e.currentTarget.style.visibility = "hidden"; }} />
                : <div className="cast-empty">{n.name.slice(0, 1)}</div>}
              <div className="cast-name">{n.name}</div>
              <div className="muted tiny cast-role">{roleOf(n)}</div>
            </div>
          );
        })}
      </div>
      {zoom && (
        <div className="lightbox" onClick={() => setZoom(null)}>
          <img src={portraitSrc(zoom.url)} alt={zoom.name} />
        </div>
      )}
    </div>
  );
}

/** Starts of a card, as the backend lists them (default, alternate openings, the card's own starts). */
export function startsOf(card) {
  const ds = card.default_start || {};
  const out = [{ id: "default", name: ds.name || "Default start", description: ds.description || "The card's own opening." }];
  (card.alternate_openings || []).forEach((t, i) => {
    const first = String(t).replace(/[*_#>[\]!()]/g, "").trim().split("\n")[0];
    out.push({ id: `alt-${i + 1}`, name: `Alternate opening ${i + 1}`, description: first.length > 140 ? `${first.slice(0, 137)}…` : first });
  });
  return out.concat(card.starts || []);
}

/** "Choose your start" on the new game screen (only shown when a card has more than one). */
export function StartPicker({ card, value, onChange }) {
  const starts = startsOf(card);
  if (starts.length < 2) return null;
  return (
    <>
      <div className="section-title">Choose your start <HelpTip id="card_starts" /></div>
      <div className="way-pick starts-pick">
        {starts.map((s) => (
          <label key={s.id} className={`way ${value === s.id ? "active" : ""}`}>
            <input type="radio" checked={value === s.id} onChange={() => onChange(s.id)} />
            <span><strong>{s.name}</strong><br /><span className="muted tiny">{s.description || "—"}</span></span>
          </label>
        ))}
      </div>
    </>
  );
}

const SCENE_SPLIT = /\n\s*---+\s*\n/;
const trimmed = (parts) => parts.map((x) => x.trim()).filter(Boolean);
const namesText = (list) => (list || []).join(", ");
const parseNames = (t) => trimmed(t.split(","));
const scenesText = (list) => (list || []).join("\n\n---\n\n");
const parseScenes = (t) => trimmed(t.split(SCENE_SPLIT));
const linesText = (list) => (list || []).join("\n");
const parseLines = (t) => trimmed(t.split("\n"));
const valuesText = (map) => Object.entries(map || {}).map(([k, v]) => `${k}: ${v}`).join("\n");
const parseValues = (t) => Object.fromEntries(t.split("\n").map((line) => {
  const at = line.indexOf(":");
  return at > 0 ? [line.slice(0, at).trim(), line.slice(at + 1).trim()] : null;
}).filter((x) => x && x[0] && x[1]));

/** The parts a start can have besides its name and opening: framing, characters known from the beginning, fixed scenes. */
function StartFields({ s, names, set, listId }) {
  return (
    <>
      <label className="lbl">How the world is on this route</label>
      <textarea className="field" rows={3} value={s.setting || ""} onChange={(e) => set("setting", e.target.value)} placeholder="Sent to the Aedo every turn: what is different here, the tone, the goal…" />
      <label className="lbl">Starts with (characters known from the beginning)</label>
      <DraftField className="field" list={listId} value={s.focus || []} format={namesText} parse={parseNames}
        onChange={(v) => set("focus", v)}
        placeholder="Names, separated by commas. Everyone else is met in the story." />
      <datalist id={listId}>{names.map((n) => <option key={n} value={n} />)}</datalist>
      <label className="lbl">Fixed scenes, in order <span className="muted tiny">(separate scenes with a line of ---)</span></label>
      <DraftField multiline className="field" rows={5} value={s.scenes || []} format={scenesText} parse={parseScenes}
        onChange={(v) => set("scenes", v)}
        placeholder={"The welcoming ceremony: …\n\n---\n\nThe first night in the dormitory: …"} />
      <label className="lbl">Play Guide <span className="muted tiny">(only you see it, under the opening)</span></label>
      <textarea className="field" rows={3} value={s.guide || ""} onChange={(e) => set("guide", e.target.value)} />
      <label className="lbl">Suggested first replies <span className="muted tiny">(one per line, up to 4)</span></label>
      <DraftField multiline className="field" rows={3} value={s.suggestions || []} format={linesText} parse={parseLines} onChange={(v) => set("suggestions", v)} />
      <label className="lbl">Hour the story begins <span className="muted tiny">(0 to 23, empty uses the calendar's)</span></label>
      <input className="field" type="number" min={0} max={23} value={s.hour ?? ""} onChange={(e) => set("hour", e.target.value === "" ? "" : Number(e.target.value))} />
      <label className="lbl">Sheet values at the start <span className="muted tiny">(one per line: Field: value)</span></label>
      <DraftField multiline className="field" rows={4} value={s.values || {}} format={valuesText} parse={parseValues} onChange={(v) => set("values", v)} />
    </>
  );
}

/** Card editor: the default start (the card's opening message) can be named and scripted like the other starts. */
function DefaultStartEditor({ value, npcs, onChange }) {
  const s = value || {};
  const set = (k, v) => onChange({ ...s, [k]: v });
  return (
    <details className="card">
      <summary className="small"><strong>{s.name || "Default start"}</strong> <span className="muted tiny">(the card's opening message{(s.scenes || []).length ? ` · ${s.scenes.length} scenes` : ""})</span></summary>
      <input className="field" placeholder="Name on the start screen (e.g. Light route)" value={s.name || ""} onChange={(e) => set("name", e.target.value)} />
      <input className="field" placeholder="One line for the start screen" value={s.description || ""} onChange={(e) => set("description", e.target.value)} />
      <StartFields s={s} names={(npcs || []).map((n) => n.name)} set={set} listId="default-start-npcs" />
    </details>
  );
}

/** Card editor: the card's own starts (routes). */
export function StartsEditor({ starts, npcs, onChange, defaultStart, onDefault }) {
  const list = starts || [];
  const setAt = (i, k, v) => onChange(list.map((s, j) => (j === i ? { ...s, [k]: v } : s)));
  const names = (npcs || []).map((n) => n.name);
  return (
    <>
      <div className="section-title">Starts (routes) <HelpTip id="card_starts" /> <span className="muted tiny">({list.length}/8)</span></div>
      <div className="muted tiny">The card's opening message is the default start. Add other ways into the same world: their own opening, how the world differs on this route, who the story starts with, and scenes the Aedo plays in order.</div>
      {onDefault && <DefaultStartEditor value={defaultStart} npcs={npcs} onChange={onDefault} />}
      {list.map((s, i) => (
        <div className="card" key={i}>
          <div className="row gap center">
            <input className="field grow" placeholder="Name (e.g. Cult member)" value={s.name || ""} onChange={(e) => setAt(i, "name", e.target.value)} />
            <button className="icon-btn" title="Remove this start" onClick={() => onChange(list.filter((_, j) => j !== i))}>✕</button>
          </div>
          <input className="field" placeholder="One line for the start screen" value={s.description || ""} onChange={(e) => setAt(i, "description", e.target.value)} />
          <label className="lbl">Opening message</label>
          <textarea className="field" rows={4} value={s.opening || ""} onChange={(e) => setAt(i, "opening", e.target.value)} placeholder="The first scene the player sees (leave empty to use the card's opening)" />
          <StartFields s={s} names={names} set={(k, v) => setAt(i, k, v)} listId={`start-npcs-${i}`} />
        </div>
      ))}
      {list.length < 8 && <button className="btn small" onClick={() => onChange([...list, { name: "", description: "", opening: "", setting: "", focus: [], scenes: [] }])}>＋ Add a start</button>}
    </>
  );
}

/** Card editor: take every character's pictures from a folder on this PC (Character/1.png … 6.png). */
export function PicturesFolder({ cardId, npcs, onApplied }) {
  const [folder, setFolder] = useState("");
  const [addr, setAddr] = useState("");
  const [scan, setScan] = useState(null);
  const [picks, setPicks] = useState({});
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState("");
  const [err, setErr] = useState("");
  const run = async (fn) => { setBusy(true); setErr(""); setNote(""); try { await fn(); } catch (e) { setErr(e.message); } finally { setBusy(false); } };

  const [home, setHome] = useState("");
  useEffect(() => { if (cardId) api.cardPicturesHome(cardId).then((r) => setHome(r.folder)).catch(() => {}); }, [cardId]);
  const show = (r) => { if (r.folder) setFolder(r.folder); setScan(r.scan); setPicks({}); };
  // 🔍 Search: pick a folder anywhere on this PC; its pictures are copied into the card's Calíope folder
  const search = () => run(async () => {
    const r = await api.cardPicturesImport(cardId);
    if (r.cancelled) return;
    show(r);
    setNote(`Copied ${r.copied.pictures} pictures (${r.copied.characters} characters) into Calíope's folder for this card. Check below, then Apply.`);
  });
  const fromAddress = (f) => run(async () => { const r = await api.cardPicturesImport(cardId, f); show(r); });
  const readHome = () => run(async () => { const r = await api.cardPicturesHome(cardId); show(r); });
  const openHome = () => run(async () => { await api.cardPicturesOpen(cardId); });
  const apply = () => run(async () => {
    const r = await api.cardPicturesApply(cardId, folder || home, picks);
    setNote(`Pictures set for ${r.characters} characters${r.new?.length ? ` (new: ${r.new.join(", ")})` : ""}${r.games ? `, also in ${r.games} game(s) using this card` : ""}.`);
    setScan(null);
    onApplied(r.card);
  });
  const toR2 = () => run(async () => {
    const r = await api.cardPicturesToR2(cardId);
    setNote(`${r.uploaded} pictures are now in your private R2 bucket.`);
    onApplied(r.card);
  });

  if (!cardId) return <div className="muted tiny">Save the card once to take its pictures from a folder.</div>;
  return (
    <div className="pics-folder">
      <div className="row gap center wrap">
        <button className="btn small primary" disabled={busy} onClick={search}>🔍 Search my PC for the pictures folder…</button>
        <input className="field grow" style={{ minWidth: 180 }} value={addr} placeholder="or paste its address, e.g. D:\MyCard\pictures"
          onChange={(e) => setAddr(e.target.value)} onKeyDown={(e) => e.key === "Enter" && addr.trim() && fromAddress(addr)} />
        <button className="btn small" disabled={busy || !addr.trim()} onClick={() => fromAddress(addr)}>Copy in</button>
      </div>
      {home && (
        <div className="row gap center wrap">
          <span className="muted tiny grow">📁 Calíope's folder for this card: <code className="no-tr">{home}</code></span>
          <button className="btn small" disabled={busy} onClick={openHome} title="Open it in Windows to drop pictures straight in">Open</button>
          <button className="btn small" disabled={busy} onClick={readHome} title="Read what the folder holds now">↻ Read it</button>
        </div>
      )}
      <div className="muted tiny">One folder per character with 1.png … 6.png (1 Standard, 2 Happy, 3 Sad, 4 Angry, 5 Disgusted, 6 Blushing), or a single Name.png. Missing moods use the closest one. Finished more pictures? Drop them in Calíope's folder (Open) and press ↻ Read it, or Search again: files with the same name are replaced.</div>
      {busy && <div className="muted small"><span className="spinner" /> Working…</div>}
      {scan && (
        <div className="card">
          <div className="small"><b>{scan.characters.length}</b> characters found{scan.missing.length ? `, ${scan.missing.length} without pictures` : ""}.</div>
          <div className="pics-found">
            {scan.characters.map((c) => (
              <span key={c.character} className="chip" title={c.folder || "single picture"}>{c.character} · {c.moods.join(",")}</span>
            ))}
          </div>
          {scan.unmatched.length > 0 && (
            <>
              <div className="small" style={{ marginTop: 8 }}>Not matched to a character: pick who they are, add them as new characters, or leave them out</div>
              {scan.unmatched.map((u) => (
                <div key={u.folder} className="row gap center">
                  <span className="small grow">{u.folder} <span className="muted tiny">({u.count})</span></span>
                  <select className="field" value={picks[u.folder] || ""} onChange={(e) => setPicks((p) => ({ ...p, [u.folder]: e.target.value }))}>
                    <option value="">(leave out)</option>
                    <option value="__new__">＋ Add as a new character ({u.folder.replace(/\.(png|jpe?g|webp|gif)$/i, "")})</option>
                    {(npcs || []).map((n) => <option key={n.name} value={n.name}>{n.name}</option>)}
                  </select>
                </div>
              ))}
            </>
          )}
          <div className="row gap end" style={{ marginTop: 8 }}>
            <button className="btn small" onClick={() => setScan(null)}>Cancel</button>
            <button className="btn small primary" disabled={busy} onClick={apply}>Apply</button>
          </div>
        </div>
      )}
      <div className="row gap center">
        <button className="btn small ghost" disabled={busy} onClick={toR2} title="Needs your R2 keys in Settings">☁ Upload this card's pictures to my private R2</button>
        <HelpTip id="r2" />
      </div>
      {note && <div className="ok-text small">{note}</div>}
      {err && <div className="error-text small">{err}</div>}
    </div>
  );
}


/** Card editor: write the empty looks / personality / speech boxes from what the card says (the rest invented once
 *  to fit the character), saved in the card and in games already using it. */
export function FillCharacters({ cardId, npcs, onFilled }) {
  const [busy, setBusy] = useState(false);
  const [step, setStep] = useState("");
  const [note, setNote] = useState("");
  const [err, setErr] = useState("");
  const LOOK = ["race", "hair", "eyes", "build", "skin", "outfit"];
  const empty = (npcs || []).filter((n) => !n.personality || !n.speech_style || LOOK.some((k) => !(n.appearance || {})[k])).length;
  const run = async () => {
    if (!await ask.confirm(`Fill the empty boxes of ${empty} character(s)? What the card says is used; what it doesn't say is invented once to fit each character. You can edit everything afterwards.`)) return;
    setBusy(true); setErr(""); setNote(""); setStep("Starting…");
    try {
      await streamPost(`/api/scenarios/${cardId}/npcs/fill`, {}, (ev) => {
        if (ev.type === "progress") setStep(ev.step);
        else if (ev.type === "filled") onFilled({ data: { npcs: [ev.npc] } });  // each character as soon as it is written
        else if (ev.type === "error") setErr(ev.message);
        else if (ev.type === "done") { setNote(`Filled ${ev.filled} character(s). Saved in the card and in games using it.`); if (ev.card) onFilled(ev.card); }
      });
    } catch (e) { setErr(e.message); }
    setBusy(false); setStep("");
  };
  if (!cardId || !empty) return null;
  return (
    <div className="row gap center fill-chars">
      <button className="btn small" disabled={busy} onClick={run}>✨ Fill looks, personality and speech from the card ({empty})</button>
      <HelpTip id="fill_characters" />
      {busy && <span className="muted small"><span className="spinner" /> {step}</span>}
      {note && <span className="ok-text small">{note}</span>}
      {err && <span className="error-text small">{err}</span>}
    </div>
  );
}

/** Card editor: places with a fixed picture (from this PC or a link), shown when the story arrives there. */
export function PlacesEditor({ places, onChange }) {
  const list = places || [];
  const setAt = (i, k, v) => onChange(list.map((p, j) => (j === i ? { ...p, [k]: v } : p)));
  const upload = async (i, file) => {
    if (!file) return;
    try { const r = await api.uploadPicture(file); setAt(i, "picture", r.url); } catch (e) { ask.alert(e.message); }
  };
  return (
    <details className="places-edit" open={list.length > 0 && list.length <= 4}>
      <summary className="section-title">Places <HelpTip id="places" /> <span className="muted tiny">({list.length})</span></summary>
      <div className="muted tiny">Places of this world with a fixed picture. When the story arrives at one, its picture appears at once (nothing is painted). The Aedo also learns their names.</div>
      {list.map((p, i) => (
        <div className="card place-row" key={i}>
          <div className="row gap">
            {p.picture ? <img className="place-thumb" src={portraitSrc(p.picture)} alt="" /> : <div className="place-thumb empty">🏞</div>}
            <div className="grow col">
              <div className="row gap center">
                <input className="field grow" placeholder="Name (e.g. Grand Hall)" value={p.name || ""} onChange={(e) => setAt(i, "name", e.target.value)} />
                <button className="icon-btn" title="Remove" onClick={() => onChange(list.filter((_, j) => j !== i))}>✕</button>
              </div>
              <DraftField className="field" placeholder="Other names, separated by commas (e.g. Great Hall, Salão)" value={p.aliases || []}
                format={namesText} parse={parseNames} onChange={(v) => setAt(i, "aliases", v)} />
              <div className="row gap center">
                <label className="btn small">⬆ From this PC<input type="file" accept="image/*" hidden onChange={(e) => upload(i, e.target.files?.[0])} /></label>
                <input className="field grow" placeholder="…or a picture link" value={p.picture || ""} onChange={(e) => setAt(i, "picture", e.target.value.trim())} />
              </div>
              <input className="field" placeholder="Short description (optional)" value={p.description || ""} onChange={(e) => setAt(i, "description", e.target.value)} />
              <label className="check small"><input type="checkbox" checked={!!p.hidden} onChange={(e) => setAt(i, "hidden", e.target.checked)} />
                Hidden from the player's list until the story names it</label>
            </div>
          </div>
        </div>
      ))}
      {list.length < 60 && <button className="btn small" onClick={() => onChange([...list, { name: "", aliases: [], picture: "", description: "" }])}>＋ Add a place</button>}
    </details>
  );
}
