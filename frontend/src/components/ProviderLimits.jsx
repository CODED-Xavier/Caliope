import React, { useEffect, useState } from "react";
import { api } from "../api.js";

const short = (n) => (n == null ? "–" : n >= 1000 ? `${Math.round(n / 100) / 10}K`.replace(".0K", "K") : String(n));

// What the free tier of an online service allows, so the context window is chosen with the numbers in front of you:
// one turn (the reply plus the tracker call) must fit in the tokens-per-minute limit.
export default function ProviderLimits({ provider, current, onPick }) {
  const [data, setData] = useState(null);
  useEffect(() => { setData(null); api.providerLimits(provider).then(setData).catch(() => setData(false)); }, [provider]);
  if (!data) return null;
  return (
    <div className="limits-box">
      <div className="muted tiny">{`As of ${data.as_of} · check again at ${data.where}`}</div>
      <table className="limits-table">
        <thead>
          <tr>
            <th>Model</th><th>Requests per minute</th><th>Requests per day</th><th>Tokens per minute</th><th>Tokens per day</th>
            <th>Suggested window</th>
          </tr>
        </thead>
        <tbody>
          {data.models.map((m) => (
            <tr key={m.model}>
              <td className="no-tr">{m.model}</td>
              <td>{short(m.rpm)}</td><td>{short(m.rpd)}</td><td>{short(m.tpm)}</td><td>{short(m.tpd)}</td>
              <td>
                {m.suggested_window
                  ? <button className="btn small" disabled={current === m.suggested_window} onClick={() => onPick(m.suggested_window)}>{`Use ${m.suggested_window}`}</button>
                  : "–"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="muted tiny">A turn needs the prompt, the reply and the tracker call to fit in the tokens per minute. Bigger windows read more of the story but may be refused.</div>
    </div>
  );
}
