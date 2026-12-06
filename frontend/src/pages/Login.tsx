import { useState, type FormEvent } from "react";
import { api, ApiError, setCsrf } from "../api";
import { Button, Field, inputCls, Notice } from "../components/ui";
import type { User } from "../types";

export default function Login({ onLogin }: { onLogin: (u: User) => void }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true); setError(null);
    try {
      const { user } = await api.post<{ user: User }>("/api/auth/login", { email, password });
      setCsrf(user.csrf_token ?? null);
      setPassword("");
      onLogin(user);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Sign-in failed.");
    } finally { setBusy(false); }
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <aside className="hidden flex-col justify-between bg-gradient-to-br from-slate-900 via-slate-800 to-brand-700 p-12 text-slate-100 lg:flex">
        <div className="flex items-center gap-2 font-semibold"><Logo /> Agent Knowledge</div>
        <div>
          <h1 className="text-3xl font-semibold leading-tight text-white">AI proposes knowledge.<br />People decide who needs to know.</h1>
          <p className="mt-4 max-w-md text-slate-300">Capture lessons from notes, review every suggestion, and share it only with the audience that needs it.</p>
        </div>
        <p className="text-xs text-slate-400"></p>
      </aside>
      <main className="flex items-center justify-center p-6">
        <div className="w-full max-w-sm">
          <div className="mb-8 flex items-center gap-2 font-semibold lg:hidden"><Logo /> Agent Knowledge</div>
          <h2 className="text-2xl font-semibold text-slate-900">Sign in</h2>
          <form onSubmit={submit} className="mt-6 space-y-4">
            <Field label="Email"><input className={inputCls} type="email" autoComplete="username" required value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
            <Field label="Password"><input className={inputCls} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></Field>
            {error && <Notice tone="danger">{error}</Notice>}
            <Button variant="primary" className="w-full" disabled={busy} type="submit">{busy ? "Signing in…" : "Sign in"}</Button>
          </form>
        </div>
      </main>
    </div>);
}

export function Logo() {
  return <span className="grid h-8 w-8 place-items-center rounded-lg bg-brand-600 text-sm font-bold text-white">A</span>;
}
