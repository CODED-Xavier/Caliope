import React, { useEffect, useState } from "react";
import { api } from "../api.js";
import MainMenu from "./MainMenu.jsx";

/** One big illustrated tile (the home screen, the Library and the settings pages). */
function Tile({ art, title, text, onClick, big = false, badge }) {
  return (
    <button type="button" className={`hub-tile ${big ? "big" : ""}`} onClick={onClick}>
      <span className="hub-corner tl" aria-hidden="true" /><span className="hub-corner tr" aria-hidden="true" />
      <span className="hub-corner bl" aria-hidden="true" /><span className="hub-corner br" aria-hidden="true" />
      {art && <img className="hub-art" src={art} alt="" />}
      <span className="hub-title">{title}</span>
      {text && <span className="hub-text">{text}</span>}
      {badge && <span className="hub-badge">{badge}</span>}
    </button>
  );
}

function Crumbs({ trail, onView }) {
  return (
    <nav className="crumbs" aria-label="Where you are">
      {trail.map(([label, view], i) => (
        <React.Fragment key={label}>
          {i > 0 && <span className="crumb-sep">›</span>}
          {view && i < trail.length - 1 ? <button type="button" className="link-btn" onClick={() => onView(view)}>{label}</button> : <strong>{label}</strong>}
        </React.Fragment>
      ))}
    </nav>
  );
}

/**
 * The home screen: Games, Rules (rule sets and rulebooks), Calíope settings (skills, models, settings) and the Muse.
 */
export default function Home({ view, onView, menuKey, onPlay, onEdit, onCreate, onImport, onRulebooks, onSkills, onModels,
  onSettings, onMuse, onMusic, onTour, lastGame, onContinue }) {
  const [counts, setCounts] = useState({});
  useEffect(() => {
    api.scenarios().then((c) => setCounts((x) => ({ ...x, cards: c.length }))).catch(() => {});
  }, [menuKey]);

  if (view === "games") {
    return (
      <div className="hub-page">
        <Crumbs trail={[["Home", "hub"], ["Games"]]} onView={onView} />
        <MainMenu refreshKey={menuKey} onPlay={onPlay} onEdit={onEdit} onCreate={onCreate} onImport={onImport} />
      </div>
    );
  }
  if (view === "settings") {
    return (
      <div className="hub-page">
        <Crumbs trail={[["Home", "hub"], ["Calíope settings"]]} onView={onView} />
        <div className="hub-grid three">
          <Tile art="/emblems/druid.png" title="Skills" text="Extra know-how the Aedo can use" onClick={onSkills} />
          <Tile art="/emblems/artificer.png" title="Models" text="Download and manage the AI models" onClick={onModels} />
          <Tile art="/emblems/class.png" title="Settings" text="Model server, language, voice…" onClick={onSettings} />
          <Tile art="/emblems/bard.png" title="Music" text="The jukebox's tracks" onClick={onMusic} />
          <Tile art="/emblems/paladin.png" title="Guided tour" text="A walk through Calíope" onClick={onTour} />
        </div>
      </div>
    );
  }
  return (
    <div className="hub-page">
      {lastGame && (
        <button type="button" className="continue-banner" onClick={onContinue}>
          <span className="muted small">Continue</span>
          <strong>{lastGame.title || "your last game"}</strong>
          <span className="continue-go">▶</span>
        </button>
      )}
      <div className="hub-grid">
        <Tile big art="/emblems/sorcerer.png" title="Games" text="Your cards: play, edit, create, import" badge={counts.cards ? `${counts.cards} cards` : ""} onClick={() => onView("games")} />
        <Tile big art="/emblems/wizard.png" title="Rules" text="Rule sets and rulebooks the Aedo reads" onClick={onRulebooks} />
        <Tile big art="/emblems/artificer.png" title="Calíope settings" text="Skills, models, settings, music" onClick={() => onView("settings")} />
        <Tile big art="/emblems/bard.png" title="The Muse" text="Write stories and cards together" onClick={onMuse} />
      </div>
    </div>
  );
}
