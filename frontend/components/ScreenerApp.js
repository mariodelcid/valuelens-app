"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { api } from "../lib/api";
import { CRITERIA, defaultCriteria, toParams } from "../lib/criteria";
import { compactUsd, money, pct, points } from "../lib/format";
import { useAuth } from "./AuthProvider";

function show(row, criterion) {
  const value = row[criterion.field];
  if (value == null) return "—";
  if (criterion.kind === "ratio") return pct(value);
  if (criterion.kind === "percent") return `${Number(value).toFixed(0)}%`;
  if (criterion.kind === "cap") return compactUsd(value);
  if (criterion.kind === "years") return String(Math.round(value));
  return String(Math.round(value));
}

const SORT_FOR = {
  symbol: "symbol",
  fair: "margin",
  diff: "diff",
  grade: "grade",
  growth_margin: "growth_margin",
  stability_margin: "stability_margin",
  cash_roic: "cash_roic",
  roe: "roe",
  business_years: "business_years",
  balance_score: "balance",
  re_growth: "re_growth",
  net_margin: "net_margin",
  gross_margin: "gross_margin",
  capex_ratio: "capex_ratio",
  dividend_years: "dividend_years",
  buyback_pct: "buyback",
  market_cap_usd: "market_cap",
};

export default function ScreenerApp() {
  const auth = useAuth();
  const [criteria, setCriteria] = useState(defaultCriteria);
  const [active, setActive] = useState("grade");
  const [filters, setFilters] = useState({ regions: [], exchanges: [], sectors: [] });
  const [region, setRegion] = useState("All");
  const [exchange, setExchange] = useState("All");
  const [sector, setSector] = useState("All");
  const [sort, setSort] = useState("grade");
  const [direction, setDirection] = useState("desc");
  const [page, setPage] = useState(1);
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api("/api/filters").then(setFilters).catch(() => {});
  }, []);

  useEffect(() => {
    if (!auth?.ready || !auth.user) return undefined;
    let live = true;
    api("/api/me/screener")
      .then((saved) => {
        const next = saved?.criteria && typeof saved.criteria === "object" ? { ...defaultCriteria(), ...saved.criteria } : defaultCriteria();
        if (!live) return;
        setCriteria(next);
        run(1, "grade", "desc", next);
      })
      .catch(() => { if (live) run(1, "grade", "desc", defaultCriteria()); });
    return () => { live = false; };
    // run is recreated each render; this effect should fire when the account becomes available.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [auth?.ready, auth?.user]);

  async function run(nextPage = page, nextSort = sort, nextDir = direction, nextCriteria = criteria) {
    setBusy(true);
    setError("");
    const params = toParams(nextCriteria, { region, exchange, sector, sort: nextSort, direction: nextDir, page: nextPage, page_size: 25 });
    const search = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => search.set(key, String(value)));
    try {
      setResult(await api(`/api/screener?${search.toString()}`));
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  async function demo() {
    const payload = await api("/api/auth/login", { method: "POST", body: { email: "demo@valuelens.app", password: "demo1234" } });
    auth.login(payload);
  }

  function toggleSort(field) {
    const key = SORT_FOR[field];
    if (!key) return;
    const nextDir = sort === key && direction === "desc" ? "asc" : "desc";
    setSort(key);
    setDirection(nextDir);
    setPage(1);
    run(1, key, nextDir);
  }

  if (!auth?.ready) return <div className="wrap"><div className="card pad">Loading…</div></div>;
  if (!auth.user) {
    return (
      <div className="wrap">
        <div className="card gate">
          <h1>The screener is part of your account</h1>
          <p>Save a screen, or continue with the sample account to see undervalued and overvalued listings across regions.</p>
          <div className="hero-actions" style={{ justifyContent: "center" }}>
            <button className="btn green" type="button" onClick={demo}>Continue as demo</button>
            <Link className="btn ghost" href="/login?next=/screener">Log in</Link>
            <Link className="btn teal" href="/signup">Sign up free</Link>
          </div>
        </div>
      </div>
    );
  }

  const chosen = CRITERIA.find((item) => item.id === active) || CRITERIA[0];
  const row = criteria[chosen.id];
  const shown = CRITERIA.filter((item) => criteria[item.id]?.on);
  const pages = result ? Math.max(1, Math.ceil(result.total / result.page_size)) : 1;

  return (
    <div className="wrap">
      <h1 style={{ fontSize: 34 }}>Stock screener</h1>
      <p className="lede">Every row carries a fair value, the current price, and an undervalued or overvalued badge. Tighten a criterion, then press Screen.</p>
      <div className="screener">
        <div className="card criteria">
          {CRITERIA.map((item) => (
            <button key={item.id} type="button" className={item.id === active ? "item on" : "item"} onClick={() => setActive(item.id)}>
              <b>{item.title}</b>
              <span>{criteria[item.id].on ? item.phrase(criteria[item.id].value) : "Off"}</span>
            </button>
          ))}
        </div>
        <div className="card filters">
          <div>
            <label><input type="checkbox" checked={row.on} onChange={(event) => setCriteria({ ...criteria, [chosen.id]: { ...row, on: event.target.checked } })} /> Use {chosen.title}</label>
            <b>{chosen.phrase(row.value)}</b>
            <span className="slider-copy">{chosen.quality(row.value)}. {chosen.subtitle}.</span>
            <input type="range" min={chosen.min} max={chosen.max} step={chosen.step} value={row.value} onChange={(event) => setCriteria({ ...criteria, [chosen.id]: { ...row, on: true, value: Number(event.target.value) } })} />
          </div>
          <label>Region
            <select value={region} onChange={(event) => setRegion(event.target.value)}>
              <option>All</option>
              {filters.regions.map((name) => <option key={name}>{name}</option>)}
            </select>
          </label>
          <label>Exchange
            <select value={exchange} onChange={(event) => setExchange(event.target.value)}>
              <option>All</option>
              {filters.exchanges.map((name) => <option key={name}>{name}</option>)}
            </select>
          </label>
          <label>Sector
            <select value={sector} onChange={(event) => setSector(event.target.value)}>
              <option>All</option>
              {filters.sectors.map((name) => <option key={name}>{name}</option>)}
            </select>
          </label>
          <div className="hero-actions">
            <button className="btn green" type="button" disabled={busy} onClick={() => { setPage(1); run(1); }}>Screen</button>
            <button className="btn ghost" type="button" onClick={() => api("/api/me/screener", { method: "PUT", body: { criteria } }).then(() => setError("")).catch((err) => setError(err.message))}>Save this screen</button>
          </div>
          {error && <div className="error">{error}</div>}
        </div>
        <div className="card pad results">
          <p className="fine">{result ? `${result.total} listings` : "Run a screen to fill the table."} {busy ? "Updating…" : ""}</p>
          <div className="table-wrap">
            <table className="data">
              <thead>
                <tr>
                  <th><button className="clickhead" type="button" onClick={() => toggleSort("symbol")}>Symbol</button></th>
                  <th>Exchange</th>
                  <th>Price</th>
                  <th><button className="clickhead" type="button" onClick={() => toggleSort("fair")}>Fair value</button></th>
                  <th><button className="clickhead" type="button" onClick={() => toggleSort("diff")}>Vs price</button></th>
                  <th>Verdict</th>
                  {shown.map((item) => (
                    <th key={item.id}><button className="clickhead" type="button" onClick={() => toggleSort(item.field)}>{item.column}</button></th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(result?.results || []).map((item) => (
                  <tr key={item.symbol}>
                    <td className="sym"><Link href={`/analysis/${encodeURIComponent(item.symbol)}`}>{item.symbol}</Link><div className="fine">{item.name}</div></td>
                    <td>{item.exchange}</td>
                    <td>{money(item.price, item.currency)}</td>
                    <td>{money(item.fair_value, item.currency)}</td>
                    <td className={`tone-${item.color}`}>{points(item.diff_pct)}</td>
                    <td><span className={`badge ${item.color || "neutral"}`}>{item.verdict_label}</span></td>
                    {shown.map((criterion) => <td key={criterion.id}>{show(item, criterion)}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="pager">
            <button className="btn ghost slim" type="button" disabled={page <= 1} onClick={() => { setPage(page - 1); run(page - 1); }}>Previous</button>
            <span className="fine">Page {page} of {pages}</span>
            <button className="btn ghost slim" type="button" disabled={page >= pages} onClick={() => { setPage(page + 1); run(page + 1); }}>Next</button>
          </div>
        </div>
      </div>
    </div>
  );
}
