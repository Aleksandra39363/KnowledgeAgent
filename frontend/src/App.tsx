import { useEffect, useState } from "react";
import { api, ApiError, setCsrf } from "./api";
import { Button, cx } from "./components/ui";
import Audit from "./pages/Audit";
import Capture from "./pages/Capture";
import Login, { Logo } from "./pages/Login";
import Repository from "./pages/Repository";
import Review from "./pages/Review";
import type { Meta, Nugget, User } from "./types";

type Page = "capture" | "review" | "repository" | "audit";
const pageFromHash = (): Page => {
  const h = window.location.hash.replace("#/", "");
  return h === "review" || h === "repository" || h === "audit" ? h : "capture";
};

export default function App() {
  const [user, setUser] = useState<User | null | undefined>(undefined);
  const [meta, setMeta] = useState<Meta | null>(null);
  const [page, setPage] = useState<Page>(pageFromHash());
  // null = not known yet. While anything is pending, review is the only page available.
  const [pending, setPending] = useState<number | null>(null);
  const [known, setKnown] = useState<string[]>([]);

  useEffect(() => {
    api.get<{ user: User }>("/api/auth/me").then(({ user }) => { setCsrf(user.csrf_token ?? null); setUser(user); })
      .catch(() => setUser(null));
    const onHash = () => setPage(pageFromHash());
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  const refreshPending = () => api.get<Nugget[]>("/api/nuggets/pending").then((x) => setPending(x.length)).catch(() => setPending((p) => p ?? 0));
  useEffect(() => {
    if (!user) return;
    api.get<Meta>("/api/meta").then(setMeta).catch((e) => e instanceof ApiError && e.status === 401 && setUser(null));
    refreshPending();
  }, [user]);

  useEffect(() => { if (pending) window.location.hash = "#/review"; }, [pending, page]);

  async function logout() {
    await api.post("/api/auth/logout").catch(() => {});
    setCsrf(null); setUser(null); setMeta(null); setPending(null); setKnown([]); window.location.hash = "#/capture";
  }

  if (user === undefined) return <div className="grid min-h-screen place-items-center text-sm text-slate-500">Loading…</div>;
  if (user === null) return <Login onLogin={(u) => { setUser(u); window.location.hash = "#/capture"; }} />;

  const nav: [Page, string, number?][] = [["capture", "Capture & Generate"], ["review", "Review & Approval", pending ?? 0], ["repository", "Knowledge Repository"], ["audit", "Audit trail"]];
  const locked = !!pending;
  const shown: Page = locked ? "review" : page;
  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center gap-x-6 gap-y-2 px-4 py-3 sm:px-6">
          <a href="#/capture" className="flex items-center gap-2 font-semibold text-slate-900"><Logo /> <span>Agent Knowledge</span></a>
          <nav className="order-3 flex w-full flex-wrap gap-1 md:order-none md:w-auto" aria-label="Main">
            {nav.map(([id, label, count]) => (
              locked && id !== "review"
              ? <span key={id} aria-disabled="true" title="Finish your review first" className="flex cursor-not-allowed items-center whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium text-slate-300">{label}</span>
              : <a key={id} href={`#/${id}`} aria-current={shown === id ? "page" : undefined}
                className={cx("flex items-center gap-2 whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium transition", shown === id ? "bg-brand-50 text-brand-700" : "text-slate-600 hover:bg-slate-100 hover:text-slate-900")}>
                {label}{!!count && <span className="rounded-full bg-brand-600 px-1.5 text-xs text-white">{count}</span>}
              </a>))}
          </nav>
          <div className="ml-auto flex items-center gap-3">
            <div className="hidden text-right text-xs leading-tight sm:block">
              <p className="font-medium text-slate-800">{user.name}</p>
              <p className="text-slate-500">{user.team} · {user.department}</p>
            </div>
            <Button variant="secondary" onClick={logout}>Log out</Button>
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
        {!meta || pending === null ? <p className="text-sm text-slate-500">Loading…</p> :
          shown === "capture" ? <Capture meta={meta} onGenerated={async (k) => { setKnown(k); await refreshPending(); window.location.hash = "#/review"; window.scrollTo({ top: 0 }); }} /> :
          shown === "review" ? <Review scopes={meta.scopes} known={known} onChange={refreshPending} /> :
          shown === "audit" ? <Audit /> : <Repository scopes={meta.scopes} />}
        <footer className="mt-12 border-t border-slate-200 pt-4 text-xs text-slate-400"></footer>
      </main>
    </div>);
}
