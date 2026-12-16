export default function PrivacyPage() {
  return (
    <div className="wrap prose">
      <div className="card pad">
        <h1>Privacy</h1>
        <p>An account stores an email address and a password hash. Watchlists, saved screens, and portfolio transactions are stored with that account. ValueLens does not sell this information and does not run advertising.</p>
        <p>Market data is fetched from a public source and cached so the site can show reports. Do not put secrets in a transaction note; the trade form stores only the symbol, date, type, shares, price, and fees.</p>
      </div>
    </div>
  );
}
