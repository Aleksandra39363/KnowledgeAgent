import { useState, type ButtonHTMLAttributes, type ReactNode } from "react";
import type { ProvenanceStep, Risk, Scope, Warning } from "../types";

export const cx = (...c: Array<string | false | null | undefined>) => c.filter(Boolean).join(" ");

export const SCOPE_LABEL: Record<Scope, string> = {
  PRIVATE: "Private", PROJECT_TEAM: "Project team", DEPARTMENT: "Department", ORGANISATION: "Organisation",
};
const CATEGORY_LABEL: Record<string, string> = {
  PERSONAL_INFORMATION: "Personal information", CREDENTIALS_AND_SECRETS: "Credentials & secrets",
  CONFIDENTIAL_INFORMATION: "Confidential information", UNSUPPORTED_CLAIM: "Unsupported claim",
  PROMPT_INJECTION: "Injected instruction",
  CLASSIFICATION_UNCERTAIN: "Uncertain classification", CLASSIFICATION_FAILED: "Classification failed",
};
export const SOURCE_LABEL: Record<string, string> = {
  USER_INPUT: "Your note", SYNTHETIC_EXAMPLE: "Synthetic example",
};
export const categoryLabel = (c: string) => CATEGORY_LABEL[c] ?? c;
export const fmt = (ts: string | null | undefined) => ts ? new Date(ts).toLocaleString(undefined,
  { dateStyle: "medium", timeStyle: "short" }) : "—";

export function Card({ children, className }: { children: ReactNode; className?: string }) {
  return <div className={cx("rounded-2xl border border-slate-200 bg-white shadow-sm", className)}>{children}</div>;
}

export function Button({ children, variant = "secondary", className, ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" | "ghost" }) {
  const styles = {
    primary: "bg-brand-600 text-white hover:bg-brand-700 disabled:bg-slate-300",
    secondary: "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 disabled:text-slate-400",
    danger: "border border-rose-200 bg-white text-rose-700 hover:bg-rose-50",
    ghost: "text-slate-600 hover:bg-slate-100",
  }[variant];
  return <button {...rest} className={cx("inline-flex items-center justify-center gap-2 rounded-lg px-3.5 py-2 text-sm font-medium transition disabled:cursor-not-allowed", styles, className)}>{children}</button>;
}

export function Badge({ children, tone = "slate", className }: { children: ReactNode; tone?: "slate" | "green" | "amber" | "rose" | "blue" | "violet"; className?: string }) {
  const tones = {
    slate: "bg-slate-100 text-slate-700 ring-slate-200", green: "bg-emerald-50 text-emerald-700 ring-emerald-200",
    amber: "bg-amber-50 text-amber-800 ring-amber-200", rose: "bg-rose-50 text-rose-700 ring-rose-200",
    blue: "bg-brand-50 text-brand-700 ring-brand-100", violet: "bg-violet-50 text-violet-700 ring-violet-200",
  }[tone];
  return <span className={cx("inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ring-1 ring-inset whitespace-nowrap", tones, className)}>{children}</span>;
}

export const RiskBadge = ({ level }: { level: Risk }) =>
  <Badge tone={level === "HIGH" ? "rose" : level === "MEDIUM" ? "amber" : "green"}>
    <span className={cx("h-1.5 w-1.5 rounded-full", level === "HIGH" ? "bg-rose-500" : level === "MEDIUM" ? "bg-amber-500" : "bg-emerald-500")} />
    {level === "LOW" ? "Low risk" : level === "MEDIUM" ? "Medium risk" : "High risk"}
  </Badge>;

export const ScopeBadge = ({ scope, prefix }: { scope: Scope; prefix?: string }) =>
  <Badge tone={scope === "PRIVATE" ? "slate" : "blue"}>{prefix}{SCOPE_LABEL[scope]}</Badge>;

export const StatusBadge = ({ status }: { status: string }) =>
  <Badge tone={status === "APPROVED" ? "green" : status === "PENDING" ? "amber" : "rose"}>{status === "PENDING" ? "Pending review" : status === "APPROVED" ? "Approved" : status}</Badge>;

export const Tags = ({ tags }: { tags: string[] }) =>
  <div className="flex flex-wrap gap-1.5">{tags.map((t) => <span key={t} className="rounded-md bg-slate-100 px-2 py-0.5 text-xs text-slate-600">{t}</span>)}</div>;

export function SuggestionLabel({ extractor }: { extractor: string }) {
  return <div className="flex items-center gap-2 text-xs font-medium text-violet-700">
    <span className="rounded bg-violet-100 px-1.5 py-0.5 uppercase tracking-wide">Suggestion</span>
    <span className="text-violet-600/80">{extractor}</span>
  </div>;
}

export function Warnings({ items, compact }: { items: Warning[]; compact?: boolean }) {
  if (!items.length) return <p className="text-sm text-emerald-700">No warnings from the automated checks. This is not proof the content is safe; review it yourself.</p>;
  return <ul className="space-y-2">
    {items.map((w, i) => (
      <li key={i} className={cx("rounded-lg border p-3 text-sm", w.level === "HIGH" ? "border-rose-200 bg-rose-50/60" : w.level === "MEDIUM" ? "border-amber-200 bg-amber-50/60" : "border-slate-200 bg-slate-50")}>
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-semibold text-slate-800">{categoryLabel(w.category)}</span>
          <RiskBadge level={w.level} />
          {w.rule === "scan:source" && <span className="text-xs text-slate-500">in the original note</span>}
        </div>
        <p className="mt-1 text-slate-700">{w.explanation}</p>
        {w.quote && <p className="mt-1 border-l-2 border-slate-300 pl-2 text-slate-600">“{w.quote}”</p>}
        {!compact && <p className="mt-1 text-slate-600"><span className="font-medium">Recommended action:</span> {w.recommended_action}</p>}
      </li>))}
  </ul>;
}

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return <label className="block">
    <span className="text-sm font-medium text-slate-700">{label}</span>
    {hint && <span className="ml-2 text-xs text-slate-500">{hint}</span>}
    <div className="mt-1.5">{children}</div>
  </label>;
}

export const inputCls = "w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm shadow-sm placeholder:text-slate-400 focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-100";

export function Timeline({ steps }: { steps: ProvenanceStep[] }) {
  const tone: Record<string, string> = { input: "bg-slate-400", suggestion: "bg-violet-500", edit: "bg-amber-500", approval: "bg-emerald-500", scope: "bg-brand-500" };
  return <ol className="relative space-y-4 border-l border-slate-200 pl-5">
    {steps.map((s, i) => (
      <li key={i} className="relative">
        <span className={cx("absolute -left-[26px] top-1 h-3 w-3 rounded-full ring-4 ring-white", tone[s.kind] ?? "bg-slate-400")} />
        <div className="flex flex-wrap items-baseline gap-x-2">
          <span className="text-sm font-semibold text-slate-800">{i + 1}. {s.step}</span>
          {s.at && <span className="text-xs text-slate-500">{fmt(s.at)}</span>}
        </div>
        <p className="text-sm text-slate-600">{s.detail}</p>
        {s.title && <p className="mt-1 text-sm font-medium text-slate-800">{s.title}</p>}
        {s.text && <p className="mt-1 max-h-40 overflow-auto whitespace-pre-wrap rounded-lg bg-slate-50 p-2 text-sm text-slate-700">{s.text}</p>}
      </li>))}
  </ol>;
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return <div className="rounded-2xl border border-dashed border-slate-300 bg-white/60 px-6 py-12 text-center">
    <p className="font-medium text-slate-800">{title}</p>
    {children && <div className="mt-1 text-sm text-slate-500">{children}</div>}
  </div>;
}

export function Notice({ tone = "info", children }: { tone?: "info" | "warn" | "danger" | "ok"; children: ReactNode }) {
  const t = { info: "border-brand-100 bg-brand-50 text-brand-700", warn: "border-amber-200 bg-amber-50 text-amber-900",
    danger: "border-rose-200 bg-rose-50 text-rose-800", ok: "border-emerald-200 bg-emerald-50 text-emerald-800" }[tone];
  return <div className={cx("rounded-xl border px-4 py-3 text-sm", t)}>{children}</div>;
}

export function useToggle(initial = false): [boolean, () => void] {
  const [v, set] = useState(initial);
  return [v, () => set((x) => !x)];
}
