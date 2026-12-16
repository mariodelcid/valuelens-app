"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { api } from "../../lib/api";
import { useAuth } from "../../components/AuthProvider";

export default function SignupPage() {
  const auth = useAuth();
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  async function submit(event) {
    event.preventDefault();
    setError("");
    try {
      const payload = await api("/api/auth/signup", { method: "POST", body: { email, password } });
      auth.login(payload);
      router.push("/screener");
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <div className="wrap">
      <form className="card auth-card" onSubmit={submit}>
        <h1 style={{ fontSize: 32 }}>Create an account</h1>
        <p>Watchlists, screens, and the portfolio stay on this server. No payment, no mailing list.</p>
        {error && <div className="error">{error}</div>}
        <label className="field">Email<input type="email" value={email} onChange={(event) => setEmail(event.target.value)} required /></label>
        <label className="field">Password<input type="password" minLength={7} value={password} onChange={(event) => setPassword(event.target.value)} required /></label>
        <button className="btn green" type="submit">Sign up free</button>
        <p className="fine">Already registered? <Link href="/login">Log in</Link>.</p>
      </form>
    </div>
  );
}
