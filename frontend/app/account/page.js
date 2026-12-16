"use client";

import { useState } from "react";
import Link from "next/link";
import { api } from "../../lib/api";
import { useAuth } from "../../components/AuthProvider";

export default function AccountPage() {
  const auth = useAuth();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  if (!auth?.ready) return <div className="wrap"><div className="card pad">Loading…</div></div>;
  if (!auth.user) {
    return <div className="wrap"><div className="card pad"><p>Log in to manage the account. <Link href="/login?next=/account">Log in</Link></p></div></div>;
  }

  async function submit(event) {
    event.preventDefault();
    setError("");
    setMessage("");
    try {
      await api("/api/auth/password", { method: "POST", body: { current_password: current, new_password: next } });
      setMessage("Password updated.");
      setCurrent("");
      setNext("");
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="wrap">
      <form className="card auth-card" onSubmit={submit}>
        <h1 style={{ fontSize: 32 }}>Account</h1>
        <p>Signed in as {auth.user.email}.</p>
        {error && <div className="error">{error}</div>}
        {message && <p className="tone-green">{message}</p>}
        <label className="field">Current password<input type="password" value={current} onChange={(event) => setCurrent(event.target.value)} required /></label>
        <label className="field">New password<input type="password" minLength={7} value={next} onChange={(event) => setNext(event.target.value)} required /></label>
        <button className="btn teal" type="submit">Change password</button>
      </form>
    </div>
  );
}
