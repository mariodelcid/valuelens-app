"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { api } from "../lib/api";

export default function SearchBox({ large = false, placeholder = "Search a company or ticker" }) {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [hits, setHits] = useState([]);
  const [open, setOpen] = useState(false);
  const box = useRef(null);

  useEffect(() => {
    const onDoc = (event) => {
      if (!box.current?.contains(event.target)) setOpen(false);
    };
    document.addEventListener("mousedown", onDoc);
    return () => document.removeEventListener("mousedown", onDoc);
  }, []);

  useEffect(() => {
    const query = q.trim();
    if (query.length < 1) {
      setHits([]);
      return undefined;
    }
    const handle = setTimeout(() => {
      api(`/api/search?q=${encodeURIComponent(query)}`)
        .then((data) => {
          setHits(data.results || []);
          setOpen(true);
        })
        .catch(() => setHits([]));
    }, 180);
    return () => clearTimeout(handle);
  }, [q]);

  function go(symbol) {
    setOpen(false);
    setQ("");
    router.push(`/analysis/${encodeURIComponent(symbol)}`);
  }

  return (
    <div className={large ? "hero-search" : "nav-search"} ref={box}>
      <form className="search" onSubmit={(event) => { event.preventDefault(); if (hits[0]) go(hits[0].symbol); else if (q.trim()) go(q.trim().toUpperCase()); }}>
        <input value={q} onChange={(event) => setQ(event.target.value)} onFocus={() => hits.length && setOpen(true)} placeholder={placeholder} aria-label="Search companies" />
        <button type="submit">View analysis</button>
      </form>
      {open && hits.length > 0 && (
        <div className="suggest">
          {hits.map((hit) => (
            <button type="button" key={`${hit.symbol}-${hit.exchange}`} onClick={() => go(hit.symbol)}>
              <span><span className="sym">{hit.symbol}</span> {hit.name}</span>
              <span className="meta">{hit.exchange} · {hit.region}</span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
