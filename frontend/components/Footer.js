import Link from "next/link";

export default function Footer() {
  return (
    <footer className="site-footer">
      <div className="wrap">
        <div className="foot-grid">
          <div>
            <strong>ValueLens</strong>
            <p>A worldwide value-investing research desk. Fair value is estimated from public filings and market prices, then compared with the price you would pay today.</p>
          </div>
          <div>
            <p><Link href="/about">About</Link></p>
            <p><Link href="/features">Features</Link></p>
            <p><Link href="/help">How the math works</Link></p>
            <p><Link href="/contact">Contact</Link></p>
          </div>
          <div>
            <p><Link href="/privacy">Privacy</Link></p>
            <p><Link href="/terms">Terms</Link></p>
            <p><Link href="/screener">Stock screener</Link></p>
          </div>
        </div>
        <p className="disclaimer">
          ValueLens is an independent research prototype and is not investment advice. Prices and fundamentals are cached from Yahoo Finance through yfinance for personal use. A licensed market-data provider can replace that source without changing the valuation engine. Nothing here is affiliated with any former investing website.
        </p>
      </div>
    </footer>
  );
}
