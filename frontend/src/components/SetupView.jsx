import React, { useEffect, useState } from "react";
import PlayerLore from "./PlayerLore.jsx";

const NO_LORE = [];
import { api } from "../api.js";
import HelpTip from "./HelpTip.jsx";
import { CharacterPreview, StartPicker } from "./CardExtras.jsx";
import PersonaBar from "./Personas.jsx";
import CardSheetForm, { startValues } from "./CardSheetForm.jsx";
import SkillsEditor from "./SkillsEditor.jsx";
import SystemsSheet from "./SystemsSheet.jsx";
import MoodEditor from "./MoodEditor.jsx";

const SKILLS_FIELD = /^(skills?|habilidades?|abilities|powers|poderes)\b/i; // the card's own Skills field: filled from "Your skills"

const filled = (values) => Object.fromEntries(Object.entries(values).filter(([, v]) => {
  const t = String(v || "").trim();
  return t && !/^-?\s*\[\d+\/\d+\]$/.test(t);
}));

/** The start screen of a new game: "Who are you?" (name, looks, personality, background), or let the card's own
 * story ask. */
export default function SetupView({ scenarioId, onBack, onStart }) {
  const [card, setCard] = useState(null);
  const [p, setP] = useState(null);
  const [way, setWay] = useState("app");
  const [busy, setBusy] = useState(false);
  const [drafting, setDrafting] = useState(false);
  const [error, setError] = useState("");
  const [lore, setLore] = useState([]);
  const [loreKey, setLoreKey] = useState(0); // a loaded persona redraws the world additions box with its entries
  const [startId, setStartId] = useState("default");
  const [lang, setLang] = useState(""); // this game's story language ("" = the one in Settings)
  const [showCast, setShowCast] = useState(false);
  const [sheet, setSheet] = useState(null); // the card's own sheet (Lumencia: Tier, Attributes, Stats with EXP)
  const [sheetValues, setSheetValues] = useState({});
  const [sys, setSys] = useState(null); // the card's own sheet (Black Sheep: stats and loadout), checked by the app
  const [skills, setSkills] = useState([]); // your own skills: the Aedo always sees them; name one in the story to use it
  useEffect(() => {
    api.scenario(scenarioId).then((s) => {
      const d = s.data;
      setCard({ ...d, name: s.name });
      const tpl = d.player || {};
      setP({
        name: "", race: tpl.race || "", class: tpl.class || "", level: tpl.level || 1,
        stats: { ...(tpl.stats || { STR: 10, DEX: 10, CON: 10, INT: 10, WIS: 10, CHA: 10 }) },
        background: "", description: "", traits: "", // your own story, not the card's example
      });
      // Imported cards usually create the character inside the story: offer that first,
      // unless the card keeps its own sheet: then it is filled here, like a D&D sheet.
      if (d.systems && (d.systems.stats || d.systems.loadout)) {
        api.trySystems(scenarioId, {}).then((r) => setSys({ ...r, error: "" })).catch(() => {});
      }
      api.startSheet(scenarioId).then((sh) => {
        if (sh?.groups?.length) { setSheet(sh); setSheetValues(startValues(sh.groups, true)); setWay("app"); }
        else if (d.systems && (d.systems.stats || d.systems.loadout)) setWay("app");
        else if ((d.information?.description || "").trim()) setWay("card");
      }).catch(() => { if ((d.information?.description || "").trim()) setWay("card"); });
    }).catch((e) => setError(e.message));
  }, [scenarioId]);

  // another start can offer other choices in the card's own sheet
  useEffect(() => {
    if (sys?.state) api.trySystems(scenarioId, { state: sys.state, start: startId }).then((r) => setSys({ ...r, error: "" })).catch(() => {});
  }, [startId]);

  // another start can use other stats: ask the sheet again and keep what you already picked
  useEffect(() => {
    if (!sheet) return;
    api.startSheet(scenarioId, startId).then((sh) => {
      setSheet(sh);
      setSheetValues((x) => ({ ...startValues(sh.groups, true), ...filled(x) }));
    }).catch((e) => setError(e.message));
  }, [startId]);

  if (!card || !p) return <div className="muted small">{error || "Loading…"}</div>;

  const set = (k, v) => setP((x) => ({ ...x, [k]: v }));

  const help = async () => {
    setDrafting(true); setError("");
    try {
      const got = await api.draftPlayer(scenarioId, p);
      setP((x) => {
        const next = { ...x };
        for (const [k, v] of Object.entries(got)) if (!String(x[k] || "").trim()) next[k] = v; // never overwrite what you wrote
        return next;
      });
    } catch (e) { setError(e.message); } finally { setDrafting(false); }
  };

  const sysTry = async (body) => {
    try { const r = await api.trySystems(scenarioId, { state: sys?.state, start: startId, ...body }); setSys({ ...r, error: r.error || "" }); } catch (e) { setSys((x) => ({ ...x, error: e.message })); }
  };
  const sysValue = (stat, value) => {
    const next = { ...sys.state, values: { ...sys.state.values, [stat]: value } };
    setSys((x) => ({ ...x, state: next }));
    api.trySystems(scenarioId, { state: next, start: startId }).then((r) => setSys({ ...r, error: "" })).catch(() => {});
  };
  const start = async () => {
    setBusy(true); setError("");
    try {
      const common = { player_lore: lore, start: startId, ...(lang ? { language: lang } : {}) };
      if (way === "card") {
        await onStart(scenarioId, { setup: "card", player_name: p.name.trim() || undefined, ...common });
      } else {
        if (!p.name.trim()) { setError("Give your character a name."); setBusy(false); return; }
        const player = { ...p, name: p.name.trim() };
        delete player.stats;  // the card's own numbers stay as they are
        // only what you filled: an empty box or a stat without a grade ("- [0/100]") keeps the card's own value
        const own = sheet ? filled(sheetValues) : null;
        const mySkills = skills.filter((k) => String(k.name || "").trim());
        await onStart(scenarioId, { setup: "app", player, ...common, ...(own ? { card_status: own } : {}),
          ...(mySkills.length ? { abilities: mySkills } : {}), ...(sys?.state ? { systems_state: sys.state } : {}) });
      }
    } catch (e) { setError(e.message); setBusy(false); }
  };

  return (
    <div className="setup">
      <h3 className="setup-title">{"Who are you?"} <span className="muted small">· {card.name}</span>
        {(card.npcs || []).length > 0 && <button type="button" className="btn small ghost" style={{ marginLeft: 8 }} onClick={() => setShowCast((v) => !v)}>👥 {showCast ? "Hide characters" : "Characters"}</button>}</h3>
      {showCast && <CharacterPreview npcs={card.npcs} />}
      <StartPicker card={card} value={startId} onChange={setStartId} />
      <div className="row gap story-lang">
        <span className="small">Language of this story</span>
        <select className="field" value={lang} onChange={(e) => setLang(e.target.value)}>
          <option value="">As in Settings</option>
          <option value="en">English</option>
          <option value="pt-BR">Português (Brasil)</option>
        </select>
        {lang === "pt-BR" && (card.language || "en") !== "pt-BR" && <span className="muted tiny">The opening is translated when the story starts (about half a minute).</span>}
      </div>

      <div className="section-title">Your character</div>
      <PersonaBar player={p} lore={lore} sheet={filled(sheetValues)} skills={skills} systems={sys?.state?.values} onLoad={(persona) => {
        // the card's own sheet shape stays (stats, class list); the persona fills in who you are
        setP((x) => ({ ...x, ...Object.fromEntries(Object.entries(persona.player || {}).filter(([k, v]) => v !== "" && v != null && !(k === "stats" && !Object.keys(v || {}).length))) }));
        if ((persona.lore || []).length) { setLore(persona.lore); setLoreKey((k) => k + 1); }
        // sheet values go only into fields this card also has
        setSheetValues((x) => ({ ...x, ...Object.fromEntries(Object.entries(persona.sheet || {}).filter(([k]) => k in x)) }));
        if ((persona.skills || []).length) {
          const pools = (card.resources || []).map((r) => r.name);
          setSkills(persona.skills.map((k) => ({ ...k, costs: Object.fromEntries(Object.entries(k.costs || {}).filter(([r]) => pools.includes(r))) })));
        }
        const mine = Object.entries(persona.systems || {}).filter(([k]) => k in (sys?.state?.values || {}));
        if (mine.length) sysTry({ state: { ...sys.state, values: { ...sys.state.values, ...Object.fromEntries(mine) } } });
      }} />
      <div className="way-pick">
        <label className={`way ${way === "app" ? "active" : ""}`}>
          <input type="radio" checked={way === "app"} onChange={() => setWay("app")} />
          <span><strong>Create my character here</strong><br /><span className="muted tiny">Fill in the form below. The story starts with your character ready.</span></span>
        </label>
        <label className={`way ${way === "card" ? "active" : ""}`}>
          <input type="radio" checked={way === "card"} onChange={() => setWay("card")} />
          <span><strong>Let the story ask me</strong><br /><span className="muted tiny">The card creates your character in the chat, its own way.</span></span>
        </label>
      </div>

      {way === "card" ? (
        <>
          <label className="lbl">Your character's name (optional)</label>
          <input className="field" value={p.name} onChange={(e) => set("name", e.target.value)} placeholder="Leave empty to decide in the story" />
        </>
      ) : (
        <>
          <div className="row gap center setup-me">
            <div className="setup-portrait" title="Your character's picture: it shows on your sheet">
              <MoodEditor portraits={p.portraits} mainOnly onChange={(v) => set("portraits", v)} />
            </div>
            <div className="grow muted tiny">{"Your character's picture (optional): a file from this PC or a link. It shows on your Sheet tab."}</div>
          </div>
          <div className="row gap">
            <div className="grow"><label className="lbl">Name</label><input className="field" value={p.name} onChange={(e) => set("name", e.target.value)} autoFocus /></div>
          </div>

          <div className="row gap center setup-help">
            <div className="section-title grow">About you</div>
            <button type="button" className="btn small" onClick={help} disabled={drafting}>{drafting ? "Writing…" : "✨ Fill the empty fields"}</button>
          </div>
          <label className="lbl">Background</label>
          <textarea className="field" rows={3} value={p.background} onChange={(e) => set("background", e.target.value)} placeholder="Where you come from, what you want" />
          <label className="lbl">Appearance</label>
          <textarea className="field" rows={2} value={p.description} onChange={(e) => set("description", e.target.value)} placeholder="Hair, eyes, build, clothes" />
          <label className="lbl">Personality</label>
          <input className="field" value={p.traits} onChange={(e) => set("traits", e.target.value)} placeholder="Two or three words are enough" />
          {sheet && (
            <>
              <div className="section-title">{`${card.name}'s sheet`}</div>
              <div className="muted tiny">The card's own values. The story raises them as you play: EXP fills each stat's bar, and a full bar raises its grade. They live in the Sheet tab.</div>
              {sheet.rules && (
                <details className="card-rules-box">
                  <summary className="small">What the card asks for</summary>
                  <div className="card-rules muted">{sheet.rules}</div>
                </details>
              )}
              <CardSheetForm groups={sheet.groups} values={sheetValues} onChange={setSheetValues} hide={SKILLS_FIELD} zero={sheet.zero} />
            </>
          )}
          {sys?.state && (
            <>
              {!sheet && <div className="section-title">{`${card.name}'s sheet`}</div>}
              <div className="muted tiny">Kept by the app with the card's rules: pick your parts (the budget and level locks are checked) and set your starting numbers. It lives in the Sheet tab, and the Aedo sees the real numbers.</div>
              <SystemsSheet creating systems={sys.systems || card.systems} state={sys.state} computed={sys.computed} error={sys.error}
                onValue={sysValue} onPart={(slot, item) => sysTry({ slot, item })} />
            </>
          )}
          <>
              <div className="section-title">Your skills</div>
              <div className="muted tiny">{(card.resources || []).length
                ? "Your special abilities, written your way. The Aedo always sees them and follows what you write. In the story, just name one (\"I use my Soul Forge\") and it happens, paying its cost. They also sit in the Sheet tab with a Use button."
                : "Your special abilities, written your way. The Aedo always sees them and follows what you write. In the story, just name one (\"I use my Soul Forge\") and it happens. They also sit in the Sheet tab with a Use button."}</div>
              <SkillsEditor skills={skills} onChange={setSkills} resources={(card.resources || []).map((r) => r.name)} />
          </>
        </>
      )}

      <PlayerLore key={loreKey} entries={loreKey ? lore : NO_LORE} onChange={setLore} />

      {error && <div className="error-text small">{error}</div>}
      <div className="row gap end">
        <button className="btn" onClick={onBack}>Back</button>
        <button className="btn primary" onClick={start} disabled={busy}>{busy ? (lang === "pt-BR" && (card.language || "en") !== "pt-BR" ? "Translating the opening…" : "Starting…") : "Start the story"}</button>
      </div>
    </div>
  );
}
