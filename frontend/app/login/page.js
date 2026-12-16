"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense } from "react";
import { api } from "../../lib/api";
import { useAuth } from "../../components/AuthProvider";

function LoginForm() {
  const auth = useAuth();
  const router = useRouter();
  const params = useSearchParams();
  const next = params.get("next") || "/";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    setError("");
    try {
      const payload = await api("/api/auth/login", { method: "POST", body: { email, password } });
      auth.login(payload);
      router.push(next);
    } catch (err) {
      setError(err.message);
    }
  }

  async function demo() {
    const payload = await api("/api/auth/login", { method: "POST", body: { email: "demo@valuelens.app", password: "demo1234" } });
    auth.login(payload);
    router.push(next);
  }

  return (
    <div className="wrap">
      <form className="card auth-card" onSubmit={submit}>
        <h1 style={{ fontSize: 32 }}>Log in</h1>
        {error && <div className="error">{error}</div>}
        <label className="field">Email<input type="email" value={email} onChange={(event) => setEmail(event.target.value)} required /></label>
        <label className="field">Password<input type="password" value={password} onChange={(event) => setPassword(event.target.value)} required /></label>
        <button className="btn green" type="submit">Log in</button>
        <button className="btn teal" type="button" style={{ marginLeft: 8 }} onClick={demo}>Continue as demo</button>
        <p className="fine">New here? <Link href="/signup">Create an account</Link>. Password is at least 7 characters.</p>
      </form>
    </div>
  );
}

export default function LoginPage() {
  return <Suspense fallback={<div className="wrap"><div className="card pad">Loading…</div></div>}><LoginForm /></Suspense>;
}
