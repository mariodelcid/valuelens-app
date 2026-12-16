"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import SearchBox from "../components/SearchBox";
import { api } from "../lib/api";
import { money, points } from "../lib/format";

function List({ title, rows, empty }) {
  return (
    <section className="card panel">
      <h2>{title}</h2>
      {rows.length === 0 && <p className="fine" style={{ padding: "0 12px 12px" }}>{empty}</p>}
      {rows.map((row) => (
        <Link className="rowlink" key={row.symbol} href={`/analysis/${encodeURIComponent(row.symbol)}`}>
          <span className="name">{row.symbol}</span>
          <span className={`right tone-${row.color || "neutral"}`}>{points(row.diff_pct)}</span>
          <span className="sub">{row.name}</span>
          <span className="right"><span className={`badge ${row.color || "neutral"}`}>{row.verdict_label || "Not rated"}</span></span>
          <span className="sub">{money(row.price, row.currency)} · fair {money(row.fair_value, row.currency)}</span>
          <span className="right fine">Grade {row.grade == null ? "—" : Math.round(row.grade)}</span>
        </Link>
      ))}
    </section>
  );
}

export default function HomePage() {
  const [region, setRegion] = useState("All");
  const [data, setData] = useState(null);
  useEffect(() => {
    api(`/api/home?region=${encodeURIComponent(region)}`).then(setData).catch(() => setData({ regions: ["All"], undervalued: [], overvalued: [], moat: [], counts: { companies: 0, valued: 0 } }));
  }, [region]);
  const counts = data?.counts || { companies: 0, valued: 0 };
  return (
    <div className="wrap">
      <section className="hero">
        <div className="hero-card">
          <div className="kicker">Worldwide value research</div>
          <h1>What is the business worth, and what does the market charge?</h1>
          <p className="lede">ValueLens estimates a fair value for listed companies across major exchanges, then marks each one undervalued or overvalued against the price you would pay today.</p>
          <SearchBox large placeholder="Try AAPL, NESN.SW, 7203.T, RELIANCE.NS" />
          <div className="hero-actions">
            <Link className="btn green" href="/signup">Create a free account</Link>
            <Link className="btn ghost" href="/screener">Open the screener</Link>
            <span className="fine">{counts.valued} valued of {counts.companies} listings</span>
          </div>
        </div>
        <div className="card stat-stack">
          <div className="stat-pill"><b>Four prices</b><span>Growth, Stability, net current assets, and book value.</span></div>
          <div className="stat-pill"><b>One verdict</b><span>Green when the estimate sits above the price. Red when it does not.</span></div>
          <div className="stat-pill"><b>Your books</b><span>A watchlist and a portfolio graded against the same fair values.</span></div>
        </div>
      </section>
      <div className="region-row">
        {(data?.regions || ["All"]).map((name) => (
          <button key={name} type="button" className={name === region ? "chip on" : "chip"} onClick={() => setRegion(name)}>{name}</button>
        ))}
      </div>
      {data?.large_cap_only && <p className="fine">Lists show large companies, above $10 billion in US dollars, so a yen quote is not treated as a mega cap.</p>}
      {counts.valued === 0 && <div className="card pad">The nightly cache is still filling. Search already knows the directory. Fair values appear as each listing is stored.</div>}
      <div className="grid-3">
        <List title="Most undervalued" rows={data?.undervalued || []} empty="No valued listings in this region yet." />
        <List title="Most overvalued" rows={data?.overvalued || []} empty="No valued listings in this region yet." />
        <List title="Strongest economic moat" rows={data?.moat || []} empty="Moat scores appear once statements are cached." />
      </div>
      <div className="features">
        <article className="card feature"><h3>A number you can recompute</h3><p>Move the growth and discount sliders on any report. The fair value and the verdict update in the browser with the same formulas the server stores.</p></article>
        <article className="card feature"><h3>Plain-language screen</h3><p>Ask for a grade, a margin of safety, a balance sheet, or a dividend history without writing a formula. Results stay sortable and paged.</p></article>
        <article className="card feature"><h3>Cached, not live-scraped</h3><p>Pages read the database. A scheduled job refreshes prices and statements, so a visit does not call the market-data source.</p></article>
      </div>
    </div>
  );
}
