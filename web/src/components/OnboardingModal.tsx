import { Cpu, Download, HardDrive, Sparkles, X } from "lucide-react";
import { formatBytes } from "../api";
import type { TranslationDict } from "../i18n";
import type { CatalogEntry, HardwareProfile } from "../types";

export function OnboardingModal({
  open,
  hardware,
  catalog,
  t,
  onInstall,
  onSkip,
}: {
  open: boolean;
  hardware: HardwareProfile | null;
  catalog: CatalogEntry[];
  t: TranslationDict;
  onInstall: (entry: CatalogEntry) => void;
  onSkip: () => void;
}) {
  if (!open) return null;

  const recommended = catalog.find((c) => c.recommended) || catalog[0];
  const fastStarter = catalog.find((c) => c.model.repo_id === "unsloth/Qwen3-0.6B-GGUF");

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4"
      role="dialog"
      aria-modal="true"
      aria-label={t.onboardingTitle}
    >
      <div className="relative w-full max-w-2xl rounded-2xl border border-laurel-500/40 bg-marble-50 dark:bg-obsidian-800 p-6 shadow-2xl roman-glow">
        <button
          type="button"
          onClick={onSkip}
          className="absolute top-4 end-4 rounded-lg p-1.5 text-obsidian-700 dark:text-marble-300 hover:bg-marble-200 dark:hover:bg-obsidian-700"
          aria-label="Close"
        >
          <X className="h-5 w-5" />
        </button>

        <div className="flex items-center gap-3 mb-4">
          <img src="/logo.svg" alt="Vates" className="h-12 w-12" />
          <div>
            <h2 className="font-serif text-2xl font-bold tracking-wide text-imperial-600 dark:text-laurel-400">
              {t.onboardingTitle}
            </h2>
            <p className="text-xs uppercase tracking-widest text-laurel-600 dark:text-laurel-300">
              {t.tagline}
            </p>
          </div>
        </div>

        <p className="text-sm text-obsidian-700 dark:text-marble-200 mb-5">{t.onboardingDesc}</p>

        {hardware && (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 mb-5">
            <div className="rounded-xl border border-marble-300 dark:border-obsidian-700 bg-marble-100 dark:bg-obsidian-900 p-3">
              <div className="flex items-center gap-1.5 text-xs font-medium text-laurel-600 dark:text-laurel-400">
                <Cpu className="h-3.5 w-3.5" /> CPU & RAM
              </div>
              <div className="mt-1 text-sm font-semibold truncate">{hardware.cpu_model}</div>
              <div className="text-xs opacity-75">
                {hardware.cpu_cores_physical}C · {hardware.ram_total_gb} GB RAM
              </div>
            </div>
            <div className="rounded-xl border border-marble-300 dark:border-obsidian-700 bg-marble-100 dark:bg-obsidian-900 p-3">
              <div className="flex items-center gap-1.5 text-xs font-medium text-imperial-600 dark:text-imperial-400">
                <Sparkles className="h-3.5 w-3.5" /> Accelerator
              </div>
              <div className="mt-1 text-sm font-semibold uppercase">
                {hardware.best_accelerator}
              </div>
              <div className="text-xs opacity-75">
                {hardware.gpus[0]?.name || "CPU inference ready"}
              </div>
            </div>
            <div className="rounded-xl border border-marble-300 dark:border-obsidian-700 bg-marble-100 dark:bg-obsidian-900 p-3">
              <div className="flex items-center gap-1.5 text-xs font-medium text-emerald-600 dark:text-emerald-400">
                <HardDrive className="h-3.5 w-3.5" /> Storage
              </div>
              <div className="mt-1 text-sm font-semibold">{hardware.disk_free_gb} GB Free</div>
              <div className="text-xs opacity-75 truncate">{hardware.disk_path}</div>
            </div>
          </div>
        )}

        <div className="space-y-3 mb-6">
          {[recommended, fastStarter && fastStarter.model.id !== recommended?.model.id ? fastStarter : null]
            .filter((x): x is CatalogEntry => Boolean(x))
            .map((entry, idx) => (
              <div
                key={entry.model.id}
                className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-xl border border-laurel-500/40 bg-marble-100 dark:bg-obsidian-900/90 p-4"
              >
                <div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="font-semibold text-base">{entry.model.name}</span>
                    <span className="rounded-full bg-emerald-500/15 px-2.5 py-0.5 text-xs font-medium text-emerald-600 dark:text-emerald-300">
                      ✅ {entry.compatibility.label}
                    </span>
                    {idx === 0 && (
                      <span className="rounded-full bg-laurel-500/20 px-2.5 py-0.5 text-xs font-medium text-laurel-600 dark:text-laurel-300">
                        ★ {t.recommended}
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-xs opacity-80">
                    {entry.model.repo_id} · {formatBytes(entry.model.size_bytes)} ·{" "}
                    {entry.compatibility.reason}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => onInstall(entry)}
                  className="shrink-0 inline-flex items-center justify-center gap-2 rounded-xl bg-imperial-600 hover:bg-imperial-500 text-white px-4 py-2.5 text-sm font-medium transition"
                >
                  <Download className="h-4 w-4" />
                  {t.install}
                </button>
              </div>
            ))}
        </div>

        <div className="flex justify-end">
          <button
            type="button"
            onClick={onSkip}
            className="rounded-xl px-4 py-2 text-sm font-medium text-obsidian-700 dark:text-marble-300 hover:bg-marble-200 dark:hover:bg-obsidian-700 transition"
          >
            {t.skipOnboarding}
          </button>
        </div>
      </div>
    </div>
  );
}
