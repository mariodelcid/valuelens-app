"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "../lib/api";
import { classLabel, compact, compactUsd, gradeTone, money, pct, points } from "../lib/format";
import { growthPrice, projectFcfs, reverseDcfGrowth, selectHeadline, stabilityPrice, verdictFor } from "../lib/valuation.mjs";
import { useAuth } from "./AuthProvider";
import { MetricChart, PriceChart, StatementTable } from "./Charts";

const TABS = [
  { id: "summary", label: "Summary" },
  { id: "valuation", label: "Valuation" },
  { id: "management", label: "Management" },
  { id: "financial-strength", label: "Financial Strength" },
  { id: "economic-moat", label: "Economic Moat" },
  { id: "dividends", label: "Dividends & Buybacks" },
];

const BLOCK_KEY = {
  management: "management",
  "financial-strength": "financialStrength",
  "economic-moat": "economicMoat",
  dividends: "dividendsBuybacks",
};

const METHOD = { growth: "Growth Price", stability: "Stability Price", book: "Book Price", nca: "NCA Price" };

function ScoreBar({ label, score }) {
  const width = score == null ? 0 : Math.max(0, Math.min(100, score));
  return (
    <div className="bar-row">
      <span>{label}</span>
      <div className="split" aria-label={`${label} ${score == null ? "not scored" : Math.round(score)}`}>
        <span className="pos" style={{ width: `${width}%` }} />
        <span className="neg" style={{ width: `${100 - width}%` }} />
      </div>
      <span>{score == null ? "—" : Math.round(score)}</span>
    </div>
  );
}

export default function Report({ symbol, tab }) {
  const router = useRouter();
  const auth = useAuth();
  const [data, setData] = useState(null);
  const [prices, setPrices] = useState([]);
  const [trending, setTrending] = useState([]);
  const [error, setError] = useState("");
  const [menu, setMenu] = useState(false);
  const [note, setNote] = useState("");
  const [more, setMore] = useState(false);
  const [growthPct, setGrowthPct] = useState(0);
  const [discountPct, setDiscountPct] = useState(15);
  const [slidersReady, setSlidersReady] = useState(false);

  useEffect(() => {
    let live = true;
    setData(null);
    setError("");
    setSlidersReady(false);
    api(`/api/stocks/${encodeURIComponent(symbol)}`)
      .then((payload) => {
        if (!live) return;
        setData(payload);
        const rate = payload.valuation?.growth_rate;
        const discount = payload.valuation?.discount_rate;
        setGrowthPct(rate == null ? 0 : rate * 100);
        setDiscountPct(discount == null ? 15 : discount * 100);
        setSlidersReady(true);
      })
      .catch((err) => live && setError(err.message));
    api(`/api/stocks/${encodeURIComponent(symbol)}/prices`).then((payload) => live && setPrices(payload.prices || [])).catch(() => {});
    api("/api/trending").then((payload) => live && setTrending(payload.items || [])).catch(() => {});
    return () => { live = false; };
  }, [symbol]);

  const live = useMemo(() => {
    const valuation = data?.valuation;
    const price = data?.quote?.price;
    if (!valuation || !slidersReady) return null;
    const growth = growthPct / 100;
    const discount = discountPct / 100;
    const equityKnown = valuation.equity != null;
    const shared = { shares: valuation.shares, currencyRate: valuation.currency_rate || 1 };
    const growthValue = growthPrice({ normFcf: valuation.norm_fcf, growth, discount, equity: valuation.equity || 0, ...shared });
    const stabilityValue = stabilityPrice({
      earnings: valuation.normalized_earnings,
      discount,
      debt: valuation.debt || 0,
      excessCash: valuation.excess_cash || 0,
      ...shared,
    });
    const implied = equityKnown
      ? reverseDcfGrowth({ normFcf: valuation.norm_fcf, price, discount, equity: valuation.equity || 0, ...shared })
      : { growth: null, inside: false };
    const choice = selectHeadline({
      isFinancial: data.company?.is_financial,
      growthPrice: growthValue,
      stabilityPrice: stabilityValue,
      bookPrice: valuation.book_price,
      equityKnown,
    });
    return {
      growthValue,
      stabilityValue,
      implied,
      equityKnown,
      primary: choice.primary,
      method: choice.method,
      verdict: verdictFor(choice.primary, price),
      fcfs: valuation.norm_fcf == null ? [] : projectFcfs(valuation.norm_fcf, growth).slice(0, 10),
    };
  }, [data, growthPct, discountPct, slidersReady]);

  async function save(path) {
    if (!auth?.user) {
      router.push(`/login?next=${encodeURIComponent(`/analysis/${symbol}`)}`);
      return;
    }
    try {
      await api(path, { method: "POST", body: { symbol: data.company.symbol } });
      setNote(path.includes("watch") ? "Added to your watchlist." : "Added to your portfolio.");
      setMenu(false);
    } catch (err) {
      setNote(err.message);
    }
  }

  if (error) {
    return <div className="wrap"><div className="card pad"><h1>Listing not found</h1><p>{error}</p><Link href="/">Back to the lists</Link></div></div>;
  }
  if (!data) return <div className="wrap"><div className="card pending">Loading the report for {symbol}…</div></div>;

  const company = data.company;
  const currency = company.currency || "USD";
  const valuation = data.valuation;
  const active = TABS.some((item) => item.id === tab) ? tab : "summary";
  const verdict = live?.verdict;
  const description = company.description || "";

  return (
    <div className="wrap">
      {trending.length > 0 && (
        <div className="region-row">
          {trending.slice(0, 8).map((item) => (
            <Link key={item.symbol} className="chip" href={`/analysis/${encodeURIComponent(item.symbol)}`}>
              {item.symbol} <span className={item.change_pct >= 0 ? "tone-green" : "tone-red"}>{points(item.change_pct)}</span>
            </Link>
          ))}
        </div>
      )}
      <div className="card pad report-head">
        <div>
          <div className="symbol-line">{company.symbol} · {company.exchange} · {company.region}</div>
          <h1 style={{ fontSize: 36 }}>{company.name}</h1>
          <div className="fine">{[company.sector, company.industry, classLabel(company.cap_class)].filter(Boolean).join(" · ")}</div>
        </div>
        <div className="menu">
          <button className="btn teal" type="button" onClick={() => setMenu((open) => !open)}>+ Add to</button>
          {menu && (
            <div className="pop">
              <button type="button" onClick={() => save("/api/watchlist")}>Watchlist</button>
              <button type="button" onClick={() => save("/api/portfolio/holdings")}>Portfolio</button>
            </div>
          )}
          {note && <p className="fine">{note}</p>}
        </div>
      </div>

      {data.pending && (
        <div className="card pending" style={{ marginTop: 14 }}>
          <h2>Statements are not cached yet</h2>
          <p>{data.message}</p>
        </div>
      )}

      {!data.pending && (
        <div className="report-layout">
          <aside className="card side">
            {TABS.map((item) => (
              <Link key={item.id} className={item.id === active ? "on" : ""} href={item.id === "summary" ? `/analysis/${encodeURIComponent(company.symbol)}` : `/analysis/${encodeURIComponent(company.symbol)}/${item.id}`}>
                {item.label}
              </Link>
            ))}
          </aside>
          <div>
            <div className={`card verdict ${verdict?.color || "neutral"}`}>
              <div>
                <div className="kicker">{METHOD[live?.method] || "Fair value"}</div>
                <h2 className={`tone-${verdict?.color || "neutral"}`}>{verdict?.label || "Not rated"}</h2>
                <p className="explain">
                  Estimated fair value {money(live?.primary, currency)} against a price of {money(data.quote.price, currency)}.
                  {valuation.limited_history ? " History is shorter than five years, so the grade is provisional." : ""}
                  {valuation.not_rated_reason ? ` ${valuation.not_rated_reason}` : ""}
                </p>
              </div>
              <div className="fair-pair">
                <div><span>Fair value</span><b>{money(live?.primary, currency)}</b></div>
                <div><span>Price</span><b>{money(data.quote.price, currency)}</b></div>
                <div><span>Difference</span><b className={`tone-${verdict?.color || "neutral"}`}>{points(verdict?.diffPct)}</b></div>
                <div><span>Grade</span><b className={`tone-${gradeTone(valuation.grade)}`}>{valuation.grade == null ? "—" : Math.round(valuation.grade)}</b></div>
              </div>
            </div>

            {active === "summary" && <Summary data={data} prices={prices} currency={currency} more={more} setMore={setMore} description={description} />}
            {active === "valuation" && (
              <ValuationPanel
                data={data}
                currency={currency}
                live={live}
                growthPct={growthPct}
                discountPct={discountPct}
                setGrowthPct={setGrowthPct}
                setDiscountPct={setDiscountPct}
              />
            )}
            {BLOCK_KEY[active] && <Fundamentals blocks={data.blocks[BLOCK_KEY[active]] || []} currency={currency} />}
          </div>
        </div>
      )}
    </div>
  );
}

function Summary({ data, prices, currency, more, setMore, description }) {
  const valuation = data.valuation;
  const cats = data.categories || {};
  const short = description.length > 460 && !more;
  return (
    <>
      <div className="stats">
        <div className="card stat"><span>Price</span><b>{money(data.quote.price, currency)}</b><span className={data.quote.change_pct >= 0 ? "tone-green" : "tone-red"}>{points(data.quote.change_pct)} today</span></div>
        <div className="card stat"><span>Market cap</span><b>{compact(data.company.market_cap, currency)}</b><span>{compactUsd(data.company.market_cap_usd)} USD</span></div>
        <div className="card stat"><span>52-week range</span><b>{money(data.quote.week52_low, currency)}</b><span>to {money(data.quote.week52_high, currency)}</span></div>
        <div className="card stat"><span>Dividend yield</span><b>{pct(data.quote.dividend_yield)}</b><span>{money(data.quote.dividend_rate, currency)} per share</span></div>
      </div>
      <div className="card bars">
        <ScoreBar label="Management" score={cats.management?.score} />
        <ScoreBar label="Financial Strength" score={cats.financial_strength?.score} />
        <ScoreBar label="Economic Moat" score={cats.economic_moat?.score} />
        <ScoreBar label="Dividends & Buybacks" score={cats.dividends_buybacks?.score} />
      </div>
      <div className="ratio-grid">
        {(data.ratios || []).map((ratio) => (
          <div className="card ratio" key={ratio.label} title={ratio.hint}>
            <span>{ratio.label}</span>
            <b className={`tone-${ratio.color}`}>{ratio.display}</b>
          </div>
        ))}
      </div>
      <PriceChart prices={prices} currency={currency} />
      <div className="card pad" style={{ marginTop: 14 }}>
        <h3 className="section-title">About {data.company.name}</h3>
        <p className="desc">{short ? `${description.slice(0, 460)}…` : description || "No business description was returned for this listing."}</p>
        {description.length > 460 && <button className="btn ghost slim" type="button" onClick={() => setMore((open) => !open)}>{more ? "Show less" : "Show more"}</button>}
        <p className="note">{data.history_note}</p>
        <div className="downloads">
          <a className="btn ghost slim" href={`/api/stocks/${encodeURIComponent(data.company.symbol)}/export?statement=income`}>Income CSV</a>
          <a className="btn ghost slim" href={`/api/stocks/${encodeURIComponent(data.company.symbol)}/export?statement=balance`}>Balance sheet CSV</a>
          <a className="btn ghost slim" href={`/api/stocks/${encodeURIComponent(data.company.symbol)}/export?statement=cashflow`}>Cash flow CSV</a>
        </div>
      </div>
      <div className="card pad" style={{ marginTop: 14 }}>
        <h3 className="section-title">Income statement</h3>
        <StatementTable table={data.statements.income} currency={currency} />
      </div>
      {data.news?.length > 0 && (
        <div className="card pad news" style={{ marginTop: 14 }}>
          <h3 className="section-title">Recent headlines</h3>
          {data.news.map((item) => (
            <a key={item.url || item.title} href={item.url} target="_blank" rel="noreferrer">
              {item.title}
              <br />
              <small>{item.source} {item.published_at ? `· ${item.published_at.slice(0, 10)}` : ""}</small>
            </a>
          ))}
        </div>
      )}
    </>
  );
}

function ValuationPanel({ data, currency, live, growthPct, discountPct, setGrowthPct, setDiscountPct }) {
  const valuation = data.valuation;
  const price = data.quote.price;
  return (
    <>
      <div className="sliders">
        <div className="card slider-card">
          <div className="kicker">Growth Price</div>
          <div className="big-num">{money(live?.growthValue, currency)}</div>
          <p className="explain">
            Discounted free cash flow with growth fading over ten years, plus current equity, per share.{" "}
            {live?.equityKnown ? verdictFor(live?.growthValue, price).label : "Not rated. Equity is missing, so this cash-flow price is not used as a verdict."}
          </p>
          <label>Growth rate {growthPct.toFixed(1)}%</label>
          <input type="range" min="-25" max="25" step="0.1" value={growthPct} onChange={(event) => setGrowthPct(Number(event.target.value))} />
          <label>Discount rate {discountPct.toFixed(1)}%</label>
          <input type="range" min="7" max="20" step="0.1" value={discountPct} onChange={(event) => setDiscountPct(Number(event.target.value))} />
          <p className="note">Starting free cash flow {compact(valuation.norm_fcf, currency)}. Stored default growth {pct(valuation.growth_rate)}.</p>
        </div>
        <div className="card slider-card">
          <div className="kicker">Stability Price</div>
          <div className="big-num">{money(live?.stabilityValue, currency)}</div>
          <p className="explain">Earnings power if the business never grows, after maintenance spending, excess cash, and debt. {verdictFor(live?.stabilityValue, price).label}.</p>
          <p>Normalized earnings {compact(valuation.normalized_earnings, currency)}</p>
          <p>Excess cash {compact(valuation.excess_cash, currency)} · Debt {compact(valuation.debt, currency)}</p>
          <p className="note">The discount slider on the left also moves this price. Growth does not.</p>
        </div>
      </div>
      <div className="two">
        <div className="card pad">
          <h3 className="section-title">What the price implies</h3>
          <p className="big-num">{live?.implied?.growth == null ? "—" : `${(live.implied.growth * 100).toFixed(1)}%`}</p>
          <p className="explain">
            Growth rate that makes Growth Price equal the current price at a {discountPct.toFixed(1)}% discount.
            {live?.implied && !live.implied.inside ? " The price sits outside the search range of −90% to +150%." : ""}
          </p>
        </div>
        <div className="card pad">
          <h3 className="section-title">Asset values</h3>
          <p>NCA Price {money(valuation.nca_price, currency)} — current assets minus all liabilities, per share.</p>
          <p>Book Price {money(valuation.book_price, currency)} — average historical price-to-book times current equity per share. {verdictFor(valuation.book_price, price).label}.</p>
        </div>
      </div>
      <div className="card pad" style={{ marginTop: 14 }}>
        <h3 className="section-title">Projected free cash flow, years 1–10</h3>
        <div className="table-wrap">
          <table className="data">
            <thead><tr><th>Year</th>{(live?.fcfs || []).map((_, index) => <th key={index}>{index + 1}</th>)}</tr></thead>
            <tbody><tr><td>Free cash flow</td>{(live?.fcfs || []).map((value, index) => <td key={index}>{compact(value, currency)}</td>)}</tr></tbody>
          </table>
        </div>
        <h3 className="section-title">History</h3>
        <div className="table-wrap">
          <table className="data">
            <thead><tr><th>Year</th>{(data.history_fcf || []).map((row) => <th key={row.year}>{row.year}</th>)}</tr></thead>
            <tbody><tr><td>Free cash flow</td>{(data.history_fcf || []).map((row) => <td key={row.year}>{compact(row.fcf, currency)}</td>)}</tr></tbody>
          </table>
        </div>
      </div>
      <div className="card pad" style={{ marginTop: 14 }}>
        <h3 className="section-title">How these numbers were decided</h3>
        {(data.methodology || []).map((item) => (
          <details key={item.id}>
            <summary><b>{item.title}</b></summary>
            <p className="explain">{item.text}</p>
          </details>
        ))}
      </div>
    </>
  );
}

function Fundamentals({ blocks, currency }) {
  if (!blocks.length) return <div className="card pad">This section has no scored blocks for this company.</div>;
  return blocks.map((block) => (
    <div className="card pad" key={block.id} style={{ marginBottom: 14 }}>
      <div className="metric-head">
        <h3 className="section-title">{block.title}</h3>
        <span className={`badge ${block.color}`}>{block.label}</span>
      </div>
      <p className="explain"><b>{block.headline}</b></p>
      {block.figure && <p>{block.figure}</p>}
      <p className="explain">{block.explanation}</p>
      <MetricChart chart={block.chart} currency={currency} />
      <StatementTable table={block.table} currency={currency} />
    </div>
  ));
}
