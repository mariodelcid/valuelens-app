"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "../lib/api";
import { money, points } from "../lib/format";
import { useAuth } from "./AuthProvider";

export default function WatchlistApp() {
  const auth = useAuth();
  const [items, setItems] = useState(null);
  const [symbol, setSymbol] = useState("");
  const [error, setError] = useState("");

  function load() {
    return api("/api/watchlist").then((data) => setItems(data.items)).catch((err) => setError(err.message));
  }
  useEffect(() => { if (auth?.user) load(); }, [auth?.user]);

  async function demo() {
    const payload = await api("/api/auth/login", { method: "POST", body: { email: "demo@valuelens.app", password: "demo1234" } });
    auth.login(payload);
  }

  async function add(event) {
    event.preventDefault();
    setError("");
    try {
      await api("/api/watchlist", { method: "POST", body: { symbol } });
      setSymbol("");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  if (!auth?.ready) return <div className="wrap"><div className="card pad">Loading…</div></div>;
  if (!auth.user) {
    return (
      <div className="wrap">
        <div className="card gate">
          <h1>Watchlist</h1>
          <p>Follow companies and see the fair-value verdict next to the price.</p>
          <button className="btn green" type="button" onClick={demo}>Continue as demo</button>
        </div>
      </div>
    );
  }

  return (
    <div className="wrap">
      <h1 style={{ fontSize: 34 }}>Watchlist</h1>
      <form className="trade" onSubmit={add} style={{ marginBottom: 14 }}>
        <input placeholder="Add a symbol, such as 7203.T" value={symbol} onChange={(event) => setSymbol(event.target.value)} />
        <button className="btn teal" type="submit">Add</button>
      </form>
      {error && <div className="error">{error}</div>}
      <div className="card pad table-wrap">
        <table className="data">
          <thead>
            <tr><th>Symbol</th><th>Price</th><th>Fair value</th><th>Difference</th><th>Verdict</th><th>Grade</th><th></th></tr>
          </thead>
          <tbody>
            {(items || []).map((row) => (
              <tr key={row.symbol}>
                <td className="sym"><Link href={`/analysis/${encodeURIComponent(row.symbol)}`}>{row.symbol}</Link><div className="fine">{row.name}</div></td>
                <td>{money(row.price, row.currency)}</td>
                <td>{money(row.fair_value, row.currency)}</td>
                <td className={`tone-${row.color}`}>{points(row.diff_pct)}</td>
                <td><span className={`badge ${row.color || "neutral"}`}>{row.verdict_label || "Not rated"}</span></td>
                <td>{row.grade == null ? "—" : Math.round(row.grade)}</td>
                <td><button className="btn ghost slim" type="button" onClick={() => api(`/api/watchlist/${encodeURIComponent(row.symbol)}`, { method: "DELETE" }).then(load)}>Remove</button></td>
              </tr>
            ))}
          </tbody>
        </table>
        {items && items.length === 0 && <p>Nothing followed yet.</p>}
      </div>
    </div>
  );
}
