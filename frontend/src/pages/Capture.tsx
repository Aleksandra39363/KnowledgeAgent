import { useState } from "react";
import { api, ApiError } from "../api";
import { Button, Card, cx, Field, inputCls, Notice } from "../components/ui";
import type { Meta } from "../types";

type Tab = "USER_INPUT" | "SYNTHETIC_EXAMPLE";

export default function Capture({ meta, onGenerated }: { meta: Meta; onGenerated: (alreadyKnown: string[]) => Promise<void> }) {
  const [tab, setTab] = useState<Tab>("USER_INPUT");
  const [text, setText] = useState("");
  const [exampleId, setExampleId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Check if the current tab has all required information
  const ready = tab === "USER_INPUT" ? text.trim().length >= 15 : !!exampleId;

  async function generate() {
    setBusy(true); setError(null);
    try {
      const body = tab === "USER_INPUT" ? { source_type: "USER_INPUT", text } : { source_type: "SYNTHETIC_EXAMPLE", example_id: exampleId };
      const r = await api.post<{ already_known: string[] }>("/api/ingest", body);
      await onGenerated(r.already_known);
    } catch (e) { setError(e instanceof ApiError ? e.message : "Generation failed."); }
    finally { setBusy(false); }
  }

  const tabs: [Tab, string][] = [["USER_INPUT", "Write a note"], ["SYNTHETIC_EXAMPLE", "Synthetic example"]];

  return (
    <div className="space-y-6">
      <header>
        <h1 className="text-2xl font-semibold text-slate-900">Capture &amp; generate</h1>
      </header>

      <Card className="p-5">
        <div className="flex flex-wrap gap-1 rounded-xl bg-slate-100 p-1" role="tablist">
          {tabs.map(([id, label]) => (
            <button key={id} role="tab" aria-selected={tab === id} onClick={() => { setTab(id); setError(null); }}
              className={cx("rounded-lg px-3 py-1.5 text-sm font-medium transition", tab === id ? "bg-white text-slate-900 shadow-sm" : "text-slate-600 hover:text-slate-900")}>{label}</button>))}
        </div>

        <div className="mt-5">
          {tab === "USER_INPUT" && (
            <Field label="Your note" hint={`${text.length}/5000`}>
              <textarea className={cx(inputCls, "min-h-36")} maxLength={5000} value={text} onChange={(e) => setText(e.target.value)} />
            </Field>)}

          {tab === "SYNTHETIC_EXAMPLE" && (
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
              {meta.examples.map((ex) => (
                <button key={ex.id} onClick={() => setExampleId(ex.id)} aria-pressed={exampleId === ex.id}
                  className={cx("rounded-xl border p-4 text-left transition", exampleId === ex.id ? "border-brand-500 bg-brand-50 ring-2 ring-brand-100" : "border-slate-200 bg-white hover:border-slate-300")}>
                  <p className="text-sm font-semibold text-slate-800">{ex.label}</p>
                  <p className="mt-1 line-clamp-3 text-xs text-slate-600">{ex.text}</p>
                </button>))}
            </div>)}
        </div>

        <div className="mt-5 flex flex-wrap items-center justify-end gap-3 border-t border-slate-100 pt-4">
          <Button variant="primary" disabled={!ready || busy} onClick={generate}>{busy ? "Analysing…" : "Generate suggestions"}</Button>
        </div>
        {error && <div className="mt-4"><Notice tone="danger">{error}</Notice></div>}
      </Card>
    </div>);
}
