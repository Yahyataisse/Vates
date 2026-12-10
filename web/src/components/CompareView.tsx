import { GitCompare, Play } from "lucide-react";
import { useState } from "react";
import { api } from "../api";
import type { TranslationDict } from "../i18n";
import type { InstalledModel } from "../types";
import { MarkdownRenderer } from "./MarkdownRenderer";

export function CompareView({
  models,
  t,
}: {
  models: InstalledModel[];
  t: TranslationDict;
}) {
  const [modelA, setModelA] = useState(models[0]?.id || "");
  const [modelB, setModelB] = useState(models[1]?.id || models[0]?.id || "");
  const [prompt, setPrompt] = useState("");
  const [running, setRunning] = useState(false);
  const [results, setResults] = useState<
    { model_id: string; model_name?: string; output: string; stats?: Record<string, any>; error?: string }[]
  >([]);

  const runCompare = async () => {
    if (!prompt.trim() || !modelA || !modelB) return;
    setRunning(true);
    setResults([]);
    try {
      const res = await api.compare({
        prompt: prompt.trim(),
        model_a_id: modelA,
        model_b_id: modelB,
      });
      setResults(res.results);
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="mx-auto max-w-6xl p-4 sm:p-6 space-y-5">
      <div className="rounded-2xl border roman-border bg-marble-50 dark:bg-obsidian-800 p-5 space-y-4">
        <div className="flex items-center gap-2">
          <GitCompare className="h-5 w-5 text-laurel-500" />
          <h2 className="font-serif text-lg font-semibold text-imperial-600 dark:text-laurel-400">
            {t.compareTitle}
          </h2>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <select
            value={modelA}
            onChange={(e) => setModelA(e.target.value)}
            className="rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-2 text-sm"
          >
            {models.map((m) => (
              <option key={m.id} value={m.id}>
                Model I: {m.name}
              </option>
            ))}
          </select>
          <select
            value={modelB}
            onChange={(e) => setModelB(e.target.value)}
            className="rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-2 text-sm"
          >
            {models.map((m) => (
              <option key={m.id} value={m.id}>
                Model II: {m.name}
              </option>
            ))}
          </select>
        </div>

        <div className="flex gap-2">
          <textarea
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            rows={2}
            placeholder="Enter one prompt to evaluate both models sequentially…"
            className="flex-1 rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 p-3 text-sm outline-none"
          />
          <button
            type="button"
            onClick={runCompare}
            disabled={running || models.length === 0}
            className="inline-flex items-center gap-2 rounded-xl bg-imperial-600 hover:bg-imperial-500 disabled:opacity-40 text-white px-5 py-2.5 text-sm font-medium"
          >
            <Play className="h-4 w-4" />
            {running ? "Running…" : t.compareRun}
          </button>
        </div>
      </div>

      {results.length > 0 && (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {results.map((r, i) => (
            <div
              key={i}
              className="rounded-2xl border roman-border bg-marble-50 dark:bg-obsidian-800 p-5 space-y-3"
            >
              <div className="flex items-center justify-between border-b roman-border pb-2">
                <span className="font-semibold text-sm text-laurel-600 dark:text-laurel-400">
                  {r.model_name || r.model_id}
                </span>
                {r.stats?.tokens_per_second && (
                  <span className="font-mono text-xs opacity-75">
                    {r.stats.tokens_per_second} tok/s · TTFT {r.stats.ttft_ms} ms
                  </span>
                )}
              </div>
              {r.error ? (
                <p className="text-sm text-rose-500">{r.error}</p>
              ) : (
                <MarkdownRenderer content={r.output} />
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
