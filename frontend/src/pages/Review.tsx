import { useEffect, useState } from "react";
import { api, ApiError } from "../api";
import { Badge, Button, Card, cx, Empty, Field, fmt, inputCls, Notice, RiskBadge, SCOPE_LABEL, ScopeBadge,
  SOURCE_LABEL, SuggestionLabel, Tags, Timeline, Warnings } from "../components/ui";
import type { Nugget, Provenance, Scope, ScopeOption } from "../types";

export default function Review({ scopes, known, onChange }: { scopes: ScopeOption[]; known: string[]; onChange: () => void }) {
  const [items, setItems] = useState<Nugget[] | null>(null);
  const [flash, setFlash] = useState<{ tone: "ok" | "danger"; text: string } | null>(null);
  const load = () => api.get<Nugget[]>("/api/nuggets/pending").then(setItems)
    .catch(() => setFlash({ tone: "danger", text: "Your suggestions could not be loaded. Reload the page." }));
  useEffect(() => { load(); }, []);

  const done = (text: string) => { setFlash({ tone: "ok", text }); load(); onChange(); };

  // One group per captured note: the original first, then everything suggested from it.
  const groups: { id: number; items: Nugget[] }[] = [];
  for (const n of items ?? []) {
    const g = groups.find((x) => x.id === n.input_id);
    if (g) g.items.unshift(n); else groups.push({ id: n.input_id, items: [n] });
  }
  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-slate-900">Review &amp; approval</h1>
      </header>
      {!!items?.length && known.length > 0 && <Notice tone="info">Left out because the repository already has it: {known.map((t) => `“${t}”`).join(", ")}.</Notice>}
      <div aria-live="polite">{flash && <Notice tone={flash.tone}>{flash.text}</Notice>}</div>
      {items === null ? <p className="text-sm text-slate-500">Loading…</p> : items.length === 0
        ? <Empty title="Nothing waiting for review"><a className="underline" href="#/capture">Capture something new</a> or <a className="underline" href="#/repository">open the repository</a>.</Empty>
        : groups.map((g) => (
          <section key={g.id} className="space-y-4">
            <Original n={g.items[0]} quotes={g.items.flatMap((x) => x.risk_explanation.map((w) => w.quote ?? ""))} />
            <h2 className="text-lg font-semibold text-slate-900">{g.items.length === 1 ? "Suggestion" : `${g.items.length} suggestions`} from this source</h2>
            {g.items.map((n) => <ReviewCard key={n.id} n={n} scopes={scopes} onDone={done} />)}
          </section>))}
    </div>);
}

// Marks every text a warning points at, so the author sees exactly what was detected.
function Highlight({ text, quotes }: { text: string; quotes: string[] }) {
  const q = [...new Set(quotes.filter((x) => x.trim().length > 1))].sort((a, b) => b.length - a.length);
  if (!q.length) return <>{text}</>;
  const rx = new RegExp(`(${q.map((x) => x.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|")})`, "g");
  return <>{text.split(rx).map((part, i) => q.includes(part)
    ? <mark key={i} className="rounded bg-amber-200/70 px-0.5 text-slate-900">{part}</mark> : part)}</>;
}

function Original({ n, quotes }: { n: Nugget; quotes: string[] }) {
  return (
    <Card className="p-5">
      <div className="flex flex-wrap items-center gap-2">
        <h2 className="mr-1 text-lg font-semibold text-slate-900">Original</h2>
        <Badge>{SOURCE_LABEL[n.source_type ?? ""] ?? n.source_type}</Badge>
        <span className="text-xs text-slate-500">Captured {fmt(n.input_created_at)}</span>
      </div>
      {n.source_title && <p className="mt-2 font-medium text-slate-800">{n.source_title}</p>}
      <p className="mt-3 max-h-96 overflow-auto whitespace-pre-wrap rounded-lg bg-slate-50 p-3 text-sm text-slate-700"><Highlight text={n.original_text ?? ""} quotes={quotes} /></p>
    </Card>);
}

function ReviewCard({ n, scopes, onDone }: { n: Nugget; scopes: ScopeOption[]; onDone: (msg: string) => void }) {
  const [title, setTitle] = useState(n.title);
  const [content, setContent] = useState(n.content);
  const [tags, setTags] = useState(n.topic_tags.join(", "));
  const [editReason, setEditReason] = useState("");
  const [current, setCurrent] = useState(n);
  const [scope, setScope] = useState<Scope>("PRIVATE");
  const [justification, setJustification] = useState("");
  const [ack, setAck] = useState(false);
  const [rejecting, setRejecting] = useState(false);
  const [rejectReason, setRejectReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [prov, setProv] = useState<Provenance | null>(null);
  const [showProv, setShowProv] = useState(false);

  const tagList = tags.split(",").map((t) => t.trim()).filter(Boolean);
  const dirty = title !== current.title || content !== current.content || tagList.join("|") !== current.topic_tags.join("|");
  const risky = current.risk_level !== "LOW" || current.initial_risk_level !== "LOW";
  const highLock = current.risk_level === "HIGH" || (current.initial_risk_level === "HIGH" && !current.human_edited) || !current.classification_ok;

  const run = async (fn: () => Promise<void>) => {
    setBusy(true); setError(null);
    try { await fn(); } catch (e) { setError(e instanceof ApiError ? e.message : "Something went wrong."); }
    finally { setBusy(false); }
  };
  const save = () => run(async () => {
    const updated = await api.patch<Nugget>(`/api/nuggets/${n.id}`, { title, content, topic_tags: tagList, reason: editReason || null });
    setCurrent(updated); setTags(updated.topic_tags.join(", ")); setAck(false); setScope("PRIVATE"); setEditReason(""); setProv(null);
  });
  const approve = () => run(async () => {
    await api.post(`/api/nuggets/${n.id}/approve`, { scope, justification: justification || null, acknowledge_risk: ack });
    onDone(`Approved “${current.title}” for ${SCOPE_LABEL[scope as Scope].toLowerCase()} sharing.`);
  });
  const reject = () => run(async () => {
    await api.post(`/api/nuggets/${n.id}/reject`, { reason: rejectReason.trim() });
    onDone(`Rejected “${current.title}”. It was removed; a minimal audit record was kept.`);
  });
  const toggleProv = async () => {
    setShowProv((v) => !v);
    if (!prov) setProv(await api.get<Provenance>(`/api/nuggets/${n.id}/provenance`));
  };

  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 bg-slate-50/70 px-5 py-3">
        <div className="flex flex-wrap items-center gap-2">
          <SuggestionLabel extractor={n.extractor} />
          {current.human_edited && <Badge tone="amber">Edited by you</Badge>}
        </div>
        <div className="flex items-center gap-2 text-xs text-slate-500"><RiskBadge level={current.risk_level} /> created {fmt(n.created_at)}</div>
      </div>

      <div className="grid gap-6 p-5 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <div className="space-y-4">
          {highLock && <Notice tone="danger"><b>Edit required before sharing.</b> {!current.classification_ok
            ? "Automatic checks did not complete, so this nugget can only be kept private."
            : current.human_edited && current.risk_level === "HIGH"
              ? "Your edited text still triggers a high-risk check. Remove the sensitive content before sharing."
              : "This suggestion was generated from high-risk content. Review it and save an edit; until then it can only be kept private."}</Notice>}
          <div>
            <p className="mb-2 text-sm font-medium text-slate-700">Warnings</p>
            <Warnings items={current.risk_explanation} />
          </div>
          <Field label="Title"><input className={inputCls} value={title} maxLength={150} onChange={(e) => setTitle(e.target.value)} /></Field>
          <Field label="Knowledge statement"><textarea className={cx(inputCls, "min-h-28")} value={content} maxLength={2000} onChange={(e) => setContent(e.target.value)} /></Field>
          <Field label="Topic tags"><input className={inputCls} value={tags} onChange={(e) => setTags(e.target.value)} /></Field>
          {dirty && (
            <div className="flex flex-wrap items-end gap-3 rounded-xl bg-amber-50 p-3">
              <div className="min-w-48 flex-1"><Field label="Reason for edit" hint="optional"><input className={inputCls} value={editReason} maxLength={300} onChange={(e) => setEditReason(e.target.value)} /></Field></div>
              <Button onClick={save} disabled={busy}>{busy ? "Checking…" : "Save and check"}</Button>
              <Button variant="ghost" onClick={() => { setTitle(current.title); setContent(current.content); setTags(current.topic_tags.join(", ")); }}>Discard</Button>
            </div>)}
          <button onClick={toggleProv} className="text-sm font-medium text-brand-700 hover:underline">{showProv ? "Hide" : "Show"} history</button>
          {showProv && prov && <div className="rounded-xl border border-slate-200 p-4"><Timeline steps={prov.steps} /></div>}
        </div>

        <div className="space-y-4">
          <div>
            <div className="mb-2 flex items-center justify-between"><p className="text-sm font-medium text-slate-700">Who needs to know?</p>
              <span className="text-xs text-slate-500">Suggested: <ScopeBadge scope={n.suggested_scope} /></span></div>
            <div className="mb-3 rounded-xl bg-slate-50 p-3 text-xs text-slate-600">
              <p className="mb-1 font-semibold text-slate-700">Why {SCOPE_LABEL[n.suggested_scope]} is suggested</p>
              <ul className="list-disc space-y-1 pl-4">{n.scope_reasons.map((r) => <li key={r}>{r}</li>)}</ul>
            </div>
            <div className="space-y-2" role="radiogroup">
              {scopes.map((o) => {
                const blocked = highLock && o.scope !== "PRIVATE";
                return (
                  <label key={o.scope} className={cx("flex gap-3 rounded-xl border p-3 transition", blocked ? "cursor-not-allowed border-slate-200 bg-slate-50 opacity-60" : "cursor-pointer hover:border-slate-300", !blocked && scope !== o.scope && "border-slate-200", scope === o.scope && "border-brand-500 bg-brand-50 ring-2 ring-brand-100")}>
                    <input type="radio" name={`scope-${n.id}`} className="mt-1" disabled={blocked} checked={scope === o.scope} onChange={() => setScope(o.scope)} />
                    <span className="text-sm">
                      <span className="font-semibold text-slate-800">{o.label}</span>
                      {blocked && <span className="block text-xs text-rose-700">Locked until the high-risk content is edited</span>}
                    </span>
                  </label>);
              })}
            </div>
          </div>
          <Field label="Justification"><textarea className={cx(inputCls, "min-h-16")} maxLength={500} value={justification} onChange={(e) => setJustification(e.target.value)} placeholder="Why does this audience need it?" /></Field>
          {risky && scope && scope !== "PRIVATE" && (
            <label className="flex gap-2 rounded-xl bg-amber-50 p-3 text-sm text-amber-900">
              <input type="checkbox" className="mt-0.5" checked={ack} onChange={(e) => setAck(e.target.checked)} />
              I reviewed the warnings and confirm this text is appropriate for the selected audience.
            </label>)}
          {dirty && <Notice tone="warn">Save or discard your edits before approving.</Notice>}
          {error && <Notice tone="danger">{error}</Notice>}
          <div className="flex flex-wrap gap-2">
            <Button variant="primary" disabled={!scope || busy || dirty} onClick={approve}>Approve{scope ? ` · ${SCOPE_LABEL[scope]}` : ""}</Button>
            {!rejecting ? <Button variant="danger" onClick={() => setRejecting(true)} disabled={busy}>Reject</Button> : null}
          </div>
          {rejecting && (
            <div className="space-y-2 rounded-xl border border-rose-200 bg-rose-50/60 p-3">
              <Field label="Reason for rejection" hint="required"><input className={inputCls} maxLength={300} value={rejectReason} onChange={(e) => setRejectReason(e.target.value)} /></Field>
              <div className="flex gap-2"><Button variant="danger" onClick={reject} disabled={busy || rejectReason.trim().length < 3}>Confirm rejection</Button><Button variant="ghost" onClick={() => setRejecting(false)}>Cancel</Button></div>
            </div>)}
          {current.human_edited && <div className="rounded-xl bg-slate-50 p-3 text-xs text-slate-500">Before your edit: <span className="text-slate-700">“{n.suggested_title}” {n.suggested_content}</span><Tags tags={n.suggested_tags} /></div>}
        </div>
      </div>
    </Card>);
}
