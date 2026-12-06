import { useEffect, useState } from "react";
import { api, ApiError, qs } from "../api";
import { Badge, Button, Card, cx, Empty, fmt, inputCls, Notice, SCOPE_LABEL, ScopeBadge, Tags, Timeline } from "../components/ui";
import type { Facets, Provenance, RepoItem, Scope, ScopeOption } from "../types";

export default function Repository({ scopes }: { scopes: ScopeOption[] }) {
  const [items, setItems] = useState<RepoItem[] | null>(null);
  const [facets, setFacets] = useState<Facets>({ topics: [], departments: [], scopes: [] });
  const [q, setQ] = useState("");
  const [topic, setTopic] = useState("");
  const [dept, setDept] = useState("");
  const [scope, setScope] = useState("");
  const [open, setOpen] = useState<RepoItem | null>(null);

  const load = () => api.get<RepoItem[]>(`/api/repository?${qs({ q, topic, department_id: dept, scope })}`).then(setItems);
  useEffect(() => { api.get<Facets>("/api/repository/facets").then(setFacets); }, []);
  useEffect(() => { const t = setTimeout(load, 200); return () => clearTimeout(t); }, [q, topic, dept, scope]);

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-slate-900">Knowledge repository</h1>
      </header>
      <Card className="grid gap-3 p-4 md:grid-cols-[2fr_1fr_1fr_1fr]">
        <input className={inputCls} type="search" placeholder="Search title or statement…" value={q} maxLength={100} onChange={(e) => setQ(e.target.value)} aria-label="Search" />
        <select className={inputCls} value={topic} onChange={(e) => setTopic(e.target.value)} aria-label="Topic"><option value="">All topics</option>{facets.topics.map((t) => <option key={t}>{t}</option>)}</select>
        <select className={inputCls} value={dept} onChange={(e) => setDept(e.target.value)} aria-label="Department"><option value="">All departments</option>{facets.departments.map(([id, n]) => <option key={id} value={id}>{n}</option>)}</select>
        <select className={inputCls} value={scope} onChange={(e) => setScope(e.target.value)} aria-label="Sharing scope"><option value="">Any scope</option>{facets.scopes.map((s) => <option key={s} value={s}>{SCOPE_LABEL[s]}</option>)}</select>
      </Card>
      {items === null ? <p className="text-sm text-slate-500">Loading…</p> : items.length === 0
        ? <Empty title="No knowledge found">Nothing matches, or nothing has been shared with you yet.</Empty>
        : <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {items.map((n) => (
            <button key={n.id} onClick={() => setOpen(n)} className="text-left">
              <Card className="flex h-full flex-col gap-3 p-5 transition hover:border-slate-300 hover:shadow-md">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <ScopeBadge scope={n.sharing_scope} />
                  {n.is_mine && <Badge tone="violet">Yours</Badge>}
                </div>
                <h3 className="font-semibold text-slate-900">{n.title}</h3>
                <p className="line-clamp-3 text-sm text-slate-600">{n.content}</p>
                <Tags tags={n.topic_tags} />
                <p className="mt-auto text-xs text-slate-500">{n.creator_name} · {n.team_name} · {n.department_name}<br />Approved {fmt(n.approved_at)}</p>
              </Card>
            </button>))}
        </div>}
      {open && <Detail item={open} scopes={scopes} onClose={() => setOpen(null)} onChanged={() => { setOpen(null); load(); }} />}
    </div>);
}

function Detail({ item, scopes, onClose, onChanged }: { item: RepoItem; scopes: ScopeOption[]; onClose: () => void; onChanged: () => void }) {
  const [prov, setProv] = useState<Provenance | null>(null);
  const [newScope, setNewScope] = useState<Scope | "">("");
  const [reason, setReason] = useState("");
  const [ack, setAck] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => { api.get<Provenance>(`/api/nuggets/${item.id}/provenance`).then(setProv).catch(() => setProv(null)); }, [item.id]);
  useEffect(() => { const k = (e: KeyboardEvent) => e.key === "Escape" && onClose(); window.addEventListener("keydown", k); return () => window.removeEventListener("keydown", k); }, []);

  const change = async () => {
    setError(null);
    try { await api.post(`/api/nuggets/${item.id}/scope`, { scope: newScope, reason: reason || null, acknowledge_risk: ack }); onChanged(); }
    catch (e) { setError(e instanceof ApiError ? e.message : "Could not change the scope."); }
  };
  return (
    <div className="fixed inset-0 z-30 flex justify-end bg-slate-900/30" onClick={onClose}>
      <aside role="dialog" aria-modal="true" aria-label={item.title} className="h-full w-full max-w-xl overflow-y-auto bg-white p-6 shadow-xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-3">
          <div><ScopeBadge scope={item.sharing_scope} /><h2 className="mt-2 text-xl font-semibold text-slate-900">{item.title}</h2></div>
          <Button variant="ghost" onClick={onClose} aria-label="Close">✕</Button>
        </div>
        <p className="mt-1 text-xs font-medium uppercase tracking-wide text-emerald-700">Human-approved knowledge</p>
        <p className="mt-3 whitespace-pre-wrap text-slate-700">{item.content}</p>
        <div className="mt-3"><Tags tags={item.topic_tags} /></div>
        <dl className="mt-5 grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
          <dt className="text-slate-500">Author</dt><dd>{item.creator_name} ({item.team_name}, {item.department_name})</dd>
          <dt className="text-slate-500">Approved</dt><dd>{fmt(item.approved_at)}</dd>
          <dt className="text-slate-500">Visible to</dt><dd>{scopeAudience(item)}</dd>
        </dl>
        <h3 className="mt-6 mb-3 text-sm font-semibold text-slate-800">Provenance</h3>
        {prov ? <Timeline steps={prov.steps} /> : <p className="text-sm text-slate-500">Loading…</p>}
        {prov?.viewer === "reader" && <p className="mt-3 text-xs text-slate-500">You see the shared version only. The author's source and the original suggestion stay private.</p>}

        {item.is_mine && (
          <div className="mt-6 space-y-3 rounded-xl border border-slate-200 p-4">
            <p className="text-sm font-semibold text-slate-800">Change sharing scope</p>
            <select className={inputCls} value={newScope} onChange={(e) => setNewScope(e.target.value as Scope)} aria-label="New scope">
              <option value="">Choose a new scope…</option>
              {scopes.map((o) => <option key={o.scope} value={o.scope} disabled={o.scope === item.sharing_scope}>{o.label}</option>)}
            </select>
            <input className={inputCls} placeholder="Reason (optional)" value={reason} maxLength={300} onChange={(e) => setReason(e.target.value)} />
            {item.risk_level !== "LOW" && <label className="flex gap-2 text-sm"><input type="checkbox" checked={ack} onChange={(e) => setAck(e.target.checked)} /> I reviewed the risk warnings.</label>}
            {error && <Notice tone="danger">{error}</Notice>}
            <Button variant="primary" disabled={!newScope} onClick={change} className={cx(!newScope && "opacity-70")}>Update scope</Button>
          </div>)}
      </aside>
    </div>);
}

function scopeAudience(i: RepoItem) {
  return { PRIVATE: "Only the author", PROJECT_TEAM: `Members of ${i.team_name}`,
    DEPARTMENT: `Everyone in ${i.department_name}`, ORGANISATION: "Every member of the organisation" }[i.sharing_scope];
}
