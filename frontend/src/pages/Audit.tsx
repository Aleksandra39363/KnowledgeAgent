import { useEffect, useState } from "react";
import { api } from "../api";
import { Card, cx, Empty, fmt, SCOPE_LABEL } from "../components/ui";
import type { AuditEvent } from "../types";

const DECISION: Record<AuditEvent["action"], string> = {
  CREATED: "Suggested", EDITED: "Edited", APPROVED: "Accepted", REJECTED: "Rejected", SCOPE_CHANGED: "Scope changed",
};

function scopeText(e: AuditEvent) {
  if (e.action === "REJECTED") return "Not shared (deleted)";
  if (e.action === "SCOPE_CHANGED" && e.previous_scope && e.new_scope) return `${SCOPE_LABEL[e.previous_scope]} → ${SCOPE_LABEL[e.new_scope]}`;
  if (e.action === "APPROVED" && e.new_scope) return SCOPE_LABEL[e.new_scope];
  return "Private (pending)";
}

export default function Audit() {
  const [events, setEvents] = useState<AuditEvent[] | null>(null);
  const [all, setAll] = useState(false);
  useEffect(() => { api.get<AuditEvent[]>("/api/audit").then(setEvents).catch(() => setEvents([])); }, []);
  const shown = (events ?? []).filter((e) => all || e.action === "APPROVED" || e.action === "REJECTED" || e.action === "SCOPE_CHANGED");
  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold text-slate-900">Audit trail</h1>
        </div>
        <label className="flex items-center gap-2 text-sm text-slate-600"><input type="checkbox" checked={all} onChange={(e) => setAll(e.target.checked)} /> Also show suggestions and edits</label>
      </header>
      {events === null ? <p className="text-sm text-slate-500">Loading…</p> : !shown.length ? <Empty title="No decisions yet">Accept or reject a suggestion on the Review page.</Empty> :
        <Card className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
              <tr><th className="px-4 py-3">Input</th><th className="px-4 py-3">Decision</th><th className="px-4 py-3">Scope</th><th className="px-4 py-3">Timestamp</th><th className="px-4 py-3">Reason</th></tr>
            </thead>
            <tbody>
              {shown.map((e) => (
                <tr key={e.id} className="border-b border-slate-100 last:border-0">
                  <td className="px-4 py-3 text-slate-600">{e.input_id ?? "—"}</td>
                  <td className={cx("px-4 py-3 font-medium", e.action === "APPROVED" ? "text-emerald-700" : e.action === "REJECTED" ? "text-rose-700" : "text-slate-700")}>{DECISION[e.action]}</td>
                  <td className="px-4 py-3 text-slate-700">{scopeText(e)}</td>
                  <td className="whitespace-nowrap px-4 py-3 text-slate-600">{fmt(e.timestamp)}</td>
                  <td className="px-4 py-3 text-slate-600">{e.reason ?? "—"}</td>
                </tr>))}
            </tbody>
          </table>
        </Card>}
    </div>);
}
