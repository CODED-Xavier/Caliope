import React, { useEffect, useState } from "react";
import { api } from "../api.js";

// Which AI writes the story, switchable from the chat itself. The choice is global (every story uses it); the local
// engine starts or stops in the background, and each engine keeps its own context window (the server restores it).
const CHOICES = [
  { id: "builtin", label: "Local (this PC)" },
  { id: "groq", label: "Groq", key: "groq_api_key", model: "groq_model" },
  { id: "openrouter", label: "OpenRouter", key: "openrouter_api_key", model: "openrouter_model" },
];

export default function EngineSwitch({ busy, onChanged }) {
  const [s, setS] = useState(null);
  const [note, setNote] = useState("");
  useEffect(() => { api.settings().then(setS).catch(() => {}); }, []);
  if (!s) return null;

  const ready = (c) => !c.key || (!!s[c.key] && !!s[c.model]);
  const known = CHOICES.some((c) => c.id === s.ai_engine);
  const pick = async (id) => {
    setNote("");
    try {
      const next = await api.saveSettings({ ai_engine: id });
      setS(next);
      if (id === "builtin") setNote("Loading the local model…");
      onChanged?.();
      setTimeout(() => { onChanged?.(); setNote(""); }, 6000);
    } catch (e) { setNote(e.message); }
  };

  return (
    <div className="engine-switch" title="Which AI writes the stories. The choice applies to every story.">
      <select className="field small" value={s.ai_engine} disabled={busy} onChange={(e) => pick(e.target.value)}>
        {CHOICES.map((c) => (
          <option key={c.id} value={c.id} disabled={!ready(c)}>
            {ready(c) ? c.label : `${c.label} (needs a key and a model in Settings)`}
          </option>
        ))}
        {!known && <option value={s.ai_engine}>Other server</option>}
      </select>
      {note && <span className="muted tiny">{note}</span>}
    </div>
  );
}
