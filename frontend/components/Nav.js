"use client";

import { useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import SearchBox from "./SearchBox";
import { useAuth } from "./AuthProvider";

function Lens() {
  return (
    <svg width="28" height="28" viewBox="0 0 64 64" aria-hidden="true">
      <circle cx="28" cy="28" r="14" fill="none" stroke="#5acdbc" strokeWidth="5" />
      <path d="M38 38 L52 52" stroke="#35bf67" strokeWidth="5" strokeLinecap="round" />
    </svg>
  );
}

export default function Nav() {
  const path = usePathname();
  const auth = useAuth();
  const [open, setOpen] = useState(false);
  const item = (href, label) => (
    <Link className={path === href || path.startsWith(`${href}/`) ? "active" : ""} href={href} onClick={() => setOpen(false)}>{label}</Link>
  );
  return (
    <header className="nav">
      <Link href="/" className="brand"><Lens /> <span className="word">Value<span className="lens">Lens</span></span></Link>
      <button className="nav-toggle" type="button" aria-expanded={open} onClick={() => setOpen((value) => !value)}>{open ? "Close" : "Menu"}</button>
      <nav className={open ? "nav-links open" : "nav-links"}>
        {item("/screener", "Screener")}
        {item("/watchlist", "Watchlist")}
        {item("/portfolio", "Portfolio")}
        {item("/help", "Help")}
      </nav>
      <SearchBox />
      <div className="nav-auth">
        {auth?.user ? (
          <>
            <Link href="/account">{auth.user.email}</Link>
            <button className="linkish" type="button" onClick={() => auth.logout()}>Log out</button>
          </>
        ) : (
          <>
            <Link href="/login">Log in</Link>
            <Link className="btn green slim" href="/signup">Sign up free</Link>
          </>
        )}
      </div>
    </header>
  );
}
