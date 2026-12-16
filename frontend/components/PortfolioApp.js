"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { CartesianGrid, Legend, Line, LineChart, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis, Cell } from "recharts";
import { api } from "../lib/api";
import { compactUsd, gradeTone, money, pct, points } from "../lib/format";
import { useAuth } from "./AuthProvider";

const PIE_COLORS = {
  undervalued: "#35bf67",
  slightly_undervalued: "#8ed36a",
  fair: "#f80",
  overvalued: "#fe7271",
};
const PIE_LABELS = {
  undervalued: "Undervalued",
  slightly_undervalued: "Slightly undervalued",
  fair: "Fairly valued",
  overvalued: "Overvalued",
};

export default function PortfolioApp() {
  const auth = useAuth();
  const [data, setData] = useState(null);
  const [tab, setTab] = useState("fundamentals");
  const [showNumbers, setShowNumbers] = useState(true);
  const [error, setError] = useState("");
  const [form, setForm] = useState({ symbol: "", trade_date: new Date().toISOString().slice(0, 10), type: "buy", shares: "", price: "", fees: "0" });

  function load() {
    return api("/api/portfolio").then(setData).catch((err) => setError(err.message));
  }
  useEffect(() => { if (auth?.user) load(); }, [auth?.user]);

  async function demo() {
    const payload = await api("/api/auth/login", { method: "POST", body: { email: "demo@valuelens.app", password: "demo1234" } });
    auth.login(payload);
  }

  async function addTrade(event) {
    event.preventDefault();
    setError("");
    try {
      await api("/api/portfolio/transactions", {
        method: "POST",
        body: { ...form, shares: Number(form.shares), price: Number(form.price), fees: Number(form.fees || 0) },
      });
      setForm({ ...form, symbol: "", shares: "", price: "" });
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
          <h1>Your portfolio</h1>
          <p>Holdings are graded with the same fair-value verdict as the stock reports, and the curve is compared with SPY, DIA, and QQQ.</p>
          <button className="btn green" type="button" onClick={demo}>Continue as demo</button>
        </div>
      </div>
    );
  }
  if (!data) return <div className="wrap"><div className="card pad">Loading portfolio…</div></div>;

  const pie = Object.entries(data.pie || {}).filter(([, count]) => count > 0).map(([key, count]) => ({ key, name: PIE_LABELS[key], value: count }));
  const hide = (value) => (showNumbers ? value : "••••");

  return (
    <div className="wrap">
      <h1 style={{ fontSize: 34 }}>Portfolio</h1>
      <div className="holdings">
        <div className="card pie-card" style={{ background: gradeTone(data.grade) === "green" ? "#e8f8ec" : gradeTone(data.grade) === "red" ? "#ffecec" : "#fff3e4" }}>
          <div className="kicker">Portfolio grade</div>
          <div className="big-num">{data.grade == null ? "—" : Math.round(data.grade)}</div>
          <p className="fine">Value-weighted when prices are available. Equal-weighted otherwise.</p>
          <div style={{ height: 180 }}>
            <ResponsiveContainer>
              <PieChart>
                <Pie data={pie} dataKey="value" nameKey="name" innerRadius={42} outerRadius={70}>
                  {pie.map((entry) => <Cell key={entry.key} fill={PIE_COLORS[entry.key]} />)}
                </Pie>
                <Tooltip />
              </PieChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="card return-card">
          <label className="fine"><input type="checkbox" checked={showNumbers} onChange={(event) => setShowNumbers(event.target.checked)} /> Show numbers</label>
          <div className="stats">
            <div className="stat"><span>Market value</span><b>{hide(compactUsd(data.market_value_usd))}</b></div>
            <div className="stat"><span>Day</span><b className={data.day_pct >= 0 ? "tone-green" : "tone-red"}>{hide(points(data.day_pct))}</b></div>
            <div className="stat"><span>Total return</span><b className={data.total_return_pct >= 0 ? "tone-green" : "tone-red"}>{hide(points(data.total_return_pct))}</b></div>
            <div className="stat"><span>Profit</span><b>{hide(compactUsd(data.total_pnl_usd))}</b></div>
          </div>
          <p className="note">{data.currency_note}</p>
        </div>
      </div>
      <div className="tabs">
        <button type="button" className={tab === "fundamentals" ? "on" : ""} onClick={() => setTab("fundamentals")}>Fundamentals</button>
        <button type="button" className={tab === "performance" ? "on" : ""} onClick={() => setTab("performance")}>Performance</button>
      </div>
      {tab === "performance" ? (
        <div className="card pad" style={{ height: 340 }}>
          <ResponsiveContainer>
            <LineChart data={data.performance?.series || []}>
              <CartesianGrid stroke="#eef2f6" />
              <XAxis dataKey="date" minTickGap={28} />
              <YAxis />
              <Tooltip />
              <Legend />
              <Line dataKey="portfolio" stroke="#304a63" dot={false} strokeWidth={2} name="Portfolio" />
              <Line dataKey="SPY" stroke="#5acdbc" dot={false} name="SPY" />
              <Line dataKey="DIA" stroke="#f80" dot={false} name="DIA" />
              <Line dataKey="QQQ" stroke="#35bf67" dot={false} name="QQQ" />
            </LineChart>
          </ResponsiveContainer>
        </div>
      ) : (
        <div className="card pad table-wrap">
          <table className="data">
            <thead>
              <tr>
                <th>Symbol</th><th>Shares</th><th>Avg cost</th><th>Price</th><th>Fair value</th><th>Verdict</th><th>Value</th><th>Return</th>
                {tab === "fundamentals" && <th>Grade</th>}
                <th></th>
              </tr>
            </thead>
            <tbody>
              {data.holdings.map((row) => (
                <tr key={row.symbol}>
                  <td className="sym"><Link href={`/analysis/${encodeURIComponent(row.symbol)}`}>{row.symbol}</Link></td>
                  <td>{row.shares_held}</td>
                  <td>{money(row.average_cost, row.currency)}</td>
                  <td>{money(row.price, row.currency)}</td>
                  <td>{money(row.fair_value, row.currency)}</td>
                  <td><span className={`badge ${row.color || "neutral"}`}>{row.verdict_label || "Not rated"}</span></td>
                  <td>{hide(money(row.market_value, row.currency))}</td>
                  <td className={row.total_return_pct >= 0 ? "tone-green" : "tone-red"}>{points(row.total_return_pct)}</td>
                  <td>{row.grade == null ? "—" : Math.round(row.grade)}</td>
                  <td><button className="btn ghost slim" type="button" onClick={() => api(`/api/portfolio/holdings/${encodeURIComponent(row.symbol)}`, { method: "DELETE" }).then(load)}>Remove</button></td>
                </tr>
              ))}
            </tbody>
          </table>
          {data.holdings.length === 0 && <p>No holdings yet. Record a buy below. The sample account receives a starter book after the first data refresh.</p>}
        </div>
      )}
      <form className="card pad trade" style={{ marginTop: 14 }} onSubmit={addTrade}>
        <input placeholder="Symbol" value={form.symbol} onChange={(event) => setForm({ ...form, symbol: event.target.value })} required />
        <input type="date" value={form.trade_date} onChange={(event) => setForm({ ...form, trade_date: event.target.value })} required />
        <select value={form.type} onChange={(event) => setForm({ ...form, type: event.target.value })}>
          <option value="buy">Buy</option>
          <option value="sell">Sell</option>
          <option value="dividend">Dividend</option>
        </select>
        <input placeholder="Shares" value={form.shares} onChange={(event) => setForm({ ...form, shares: event.target.value })} required />
        <input placeholder="Price" value={form.price} onChange={(event) => setForm({ ...form, price: event.target.value })} required />
        <button className="btn teal" type="submit">Add trade</button>
      </form>
      {error && <div className="error" style={{ marginTop: 10 }}>{error}</div>}
      <p className="note">Return on a row is a fraction from the server, shown here as a percent. Dollar totals are converted at the latest stored exchange rate.</p>
    </div>
  );
}
