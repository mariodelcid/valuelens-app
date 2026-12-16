"use client";

import { useEffect, useState } from "react";
import { api } from "../../lib/api";

export default function HelpPage() {
  const [notes, setNotes] = useState([]);
  useEffect(() => { api("/api/methodology").then((data) => setNotes(data.notes || [])).catch(() => {}); }, []);
  return (
    <div className="wrap prose">
      <div className="card pad">
        <div className="kicker">Methodology</div>
        <h1>How to read ValueLens</h1>
        <p>Every report starts with one comparison: an estimated fair value against the price. Green means the estimate is above the price. Red means the price is above the estimate. Amber means the two are close.</p>
        <h2>The four prices</h2>
        <ul>
          <li><b>Growth Price.</b> Twenty years of free cash flow. Growth fades for ten years, then continues at 3%. Current equity is added and the total is divided by shares. The default discount rate is 15%.</li>
          <li><b>Stability Price.</b> What the business is worth if it never grows: normalized earnings, after a maintenance-spending adjustment, capitalized at the discount rate, plus excess cash, minus debt.</li>
          <li><b>NCA Price.</b> Current assets minus total liabilities, per share. It can be negative.</li>
          <li><b>Book Price.</b> The average year-end price-to-book, applied to today’s equity per share. Financial companies use this as the headline price.</li>
        </ul>
        <h2>The grade</h2>
        <p>The 0–100 grade is 60% quality and 40% valuation. Quality averages Management, Financial Strength, Economic Moat, and Dividends & Buybacks. The badge follows the headline fair value, so a high-quality company can still be marked overvalued.</p>
        <h2>The screener</h2>
        <p>Turn a criterion on, set the floor in plain language, and press Screen. Fair value, price, the percent gap, and the badge stay on every row. Screens can be saved to the account.</p>
        <h2>Where the numbers come from</h2>
        <p>This prototype caches prices and statements from Yahoo Finance. Pages read that cache. A scheduled job refreshes it. The provider sits behind an interface, so a licensed feed can replace Yahoo without rewriting the valuation math. US history can optionally be extended from SEC EDGAR.</p>
        <h2>Choices the public formulas left open</h2>
        {notes.map((note) => (
          <details key={note.id} open>
            <summary><b>{note.title}</b></summary>
            <p>{note.text}</p>
          </details>
        ))}
      </div>
    </div>
  );
}
