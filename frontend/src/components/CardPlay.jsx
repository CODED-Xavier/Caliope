import React from "react";
import { Markdown } from "../markdown.jsx";
import { portraitSrc } from "../portraits.js";

/* What a card adds to the chat, all from its own data: a start's Play Guide and suggested replies, the "/"
   command list and the card of an ending (see backend/app/cardextras.py). */

const withName = (text, name) => String(text || "").replaceAll("{{user}}", name || "you");

/** The start this game began with. */
function startOf(scenario) {
  const id = scenario?.route?.id;
  const own = id && (scenario.starts || []).find((s) => s.id === id);
  return own || scenario?.default_start || {};
}

/** Under the opening, before your first message: the Play Guide (only you see it) and replies you can start from. */
export function StartHelp({ game, onPick }) {
  const { messages } = game;
  if (messages.length !== 1 || !messages[0].meta?.opening) return null;
  const start = startOf(game.conversation.scenario);
  const name = game.state?.player?.name;
  if (!start.guide && !start.suggestions?.length) return null;
  return (
    <div className="start-help">
      {start.guide && (
        <div className="card play-guide">
          <b>Play Guide</b>
          <div className="small no-tr">{withName(start.guide, name)}</div>
          <div className="muted tiny">Only you see this; the Aedo does not.</div>
        </div>
      )}
      {(start.suggestions || []).map((s, i) => (
        <button key={i} type="button" className="suggestion no-tr" title="Put it in the message box" onClick={() => onPick(withName(s, name))}>
          {withName(s, name)}
        </button>
      ))}
    </div>
  );
}

/** While you type "/…": the card's commands that begin like that. */
export function CommandMenu({ commands, text, onPick }) {
  const typed = text.toLowerCase();
  if (!/^\/[\w-]*$/.test(typed)) return null;
  const found = (commands || []).filter((c) => c.name.startsWith(typed) && c.name !== typed);
  if (!found.length) return null;
  return (
    <div className="command-menu">
      {found.map((c) => (
        <button key={c.name} type="button" onClick={() => onPick(c.name)}>
          <span className="mark no-tr">{c.name}</span>
          <span className={`muted small ${c.name === "/places" ? "" : "no-tr"}`}>{c.description}</span>
        </button>
      ))}
    </div>
  );
}

/** One of the card's endings, under the reply where it happened. */
export function EndingCard({ ending }) {
  return (
    <div className="card ending-card">
      {ending.picture && <img src={portraitSrc(ending.picture)} alt="" loading="lazy" onError={(e) => { e.currentTarget.style.display = "none"; }} />}
      <div className="ending-text">
        <div className="muted tiny">🏁 Ending reached</div>
        <div><span className={`rarity rarity-${ending.rarity} no-tr`}>{ending.rarity}</span> <b className="no-tr">{ending.name}</b></div>
        {ending.epilogue && <div className="no-tr"><Markdown text={ending.epilogue} /></div>}
        <div className="muted tiny">You can keep playing, or undo the last reply.</div>
      </div>
    </div>
  );
}
