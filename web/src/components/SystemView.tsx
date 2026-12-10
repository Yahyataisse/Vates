import {
  Activity,
  Cpu,
  Gauge,
  RefreshCw,
  ShieldCheck,
  Stethoscope,
} from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "../api";
import type { TranslationDict } from "../i18n";
import type {
  BenchmarkEntry,
  HardwareProfile,
  InstalledModel,
  VatesSettings,
} from "../types";

export function SystemView({
  hardware,
  models,
  settings,
  t,
  onSettingsUpdated,
}: {
  hardware: HardwareProfile | null;
  models: InstalledModel[];
  settings: VatesSettings | null;
  t: TranslationDict;
  onSettingsUpdated: (next: VatesSettings) => void;
}) {
  const [doctorChecks, setDoctorChecks] = useState<
    { name: string; status: string; summary: string; advice?: string }[]
  >([]);
  const [privacy, setPrivacy] = useState<Record<string, any> | null>(null);
  const [benchmarks, setBenchmarks] = useState<BenchmarkEntry[]>([]);
  const [benchModelId, setBenchModelId] = useState(models[0]?.id || "");
  const [runningBench, setRunningBench] = useState(false);

  const [form, setForm] = useState<Partial<VatesSettings>>({});
  const [hfTokenInput, setHfTokenInput] = useState("");
  const [saveNotice, setSaveNotice] = useState<string | null>(null);
  const [updateInfo, setUpdateInfo] = useState<string | null>(null);

  useEffect(() => {
    if (settings) setForm(settings);
  }, [settings]);

  useEffect(() => {
    if (!benchModelId && models[0]) setBenchModelId(models[0].id);
  }, [models, benchModelId]);

  const loadDiagnostics = async () => {
    const [doc, priv, bms] = await Promise.all([
      api.doctor(),
      api.privacy(),
      api.benchmarks(),
    ]);
    setDoctorChecks(doc.checks);
    setPrivacy(priv);
    setBenchmarks(bms);
  };

  useEffect(() => {
    loadDiagnostics();
  }, []);

  const handleSaveSettings = async () => {
    setSaveNotice(null);
    const payload: Record<string, any> = {
      models_dir: form.models_dir,
      host: form.host,
      port: Number(form.port),
      default_backend: form.default_backend,
      context_length: Number(form.context_length),
      gpu_layers: Number(form.gpu_layers),
      theme: form.theme,
      language: form.language,
      allow_web_search_plugin: Boolean(form.allow_web_search_plugin),
      auto_check_updates: Boolean(form.auto_check_updates),
      enable_memory: Boolean(form.enable_memory),
    };
    if (hfTokenInput.trim()) payload.hf_token = hfTokenInput.trim();
    const updated = await api.updateSettings(payload);
    setHfTokenInput("");
    onSettingsUpdated(updated);
    await loadDiagnostics();
    setSaveNotice("Settings saved locally.");
  };

  const handleRunBenchmark = async () => {
    if (!benchModelId) return;
    setRunningBench(true);
    try {
      await api.runBenchmark(benchModelId);
      setBenchmarks(await api.benchmarks());
    } finally {
      setRunningBench(false);
    }
  };

  const handleCheckUpdates = async () => {
    const res = await api.checkUpdates();
    setUpdateInfo(`Current: v${res.current_version} · Status: ${res.status} (v${res.latest_version})`);
  };

  return (
    <div className="mx-auto max-w-6xl p-4 sm:p-6 space-y-6">
      {/* Privacy Dashboard */}
      {privacy && (
        <section className="rounded-2xl border border-emerald-500/40 bg-emerald-500/5 p-5 space-y-3">
          <div className="flex items-center gap-2 text-emerald-600 dark:text-emerald-400">
            <ShieldCheck className="h-5 w-5" />
            <h2 className="font-serif text-lg font-semibold">{t.privacyTitle}</h2>
          </div>
          <p className="text-sm opacity-85">{privacy.network_scope}</p>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div className="rounded-xl border roman-border bg-marble-50 dark:bg-obsidian-900 p-3">
              <div className="opacity-65">Inference</div>
              <div className="font-semibold text-emerald-500">100% Local</div>
            </div>
            <div className="rounded-xl border roman-border bg-marble-50 dark:bg-obsidian-900 p-3">
              <div className="opacity-65">Telemetry</div>
              <div className="font-semibold text-emerald-500">Zero (Disabled)</div>
            </div>
            <div className="rounded-xl border roman-border bg-marble-50 dark:bg-obsidian-900 p-3">
              <div className="opacity-65">Bind Address</div>
              <div className="font-mono font-semibold">
                {privacy.bind_host} {privacy.is_loopback_only ? "(Loopback)" : "(LAN)"}
              </div>
            </div>
            <div className="rounded-xl border roman-border bg-marble-50 dark:bg-obsidian-900 p-3">
              <div className="opacity-65">HF Token</div>
              <div className="font-mono font-semibold">
                {privacy.hf_token_masked || "Not set"}
              </div>
            </div>
          </div>
        </section>
      )}

      {/* Hardware & Doctor */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {hardware && (
          <section className="rounded-2xl border roman-border bg-marble-50 dark:bg-obsidian-800 p-5 space-y-3">
            <div className="flex items-center gap-2">
              <Cpu className="h-5 w-5 text-laurel-500" />
              <h2 className="font-serif text-base font-semibold text-imperial-600 dark:text-laurel-400">
                {t.hardwareTitle}
              </h2>
            </div>
            <dl className="grid grid-cols-2 gap-2 text-xs">
              <dt className="opacity-70">OS / Arch</dt>
              <dd className="font-mono">{hardware.os_name} ({hardware.architecture})</dd>
              <dt className="opacity-70">CPU</dt>
              <dd>{hardware.cpu_model} ({hardware.cpu_cores_physical}C/{hardware.cpu_cores_logical}T)</dd>
              <dt className="opacity-70">RAM</dt>
              <dd className="font-mono">{hardware.ram_available_gb} / {hardware.ram_total_gb} GB</dd>
              <dt className="opacity-70">Accelerator</dt>
              <dd className="font-mono uppercase">{hardware.best_accelerator}</dd>
              <dt className="opacity-70">GPUs</dt>
              <dd>
                {hardware.gpus.length > 0
                  ? hardware.gpus.map((g) => `${g.name} (${g.vram_total_gb} GB)`).join(", ")
                  : "CPU-only"}
              </dd>
              <dt className="opacity-70">Disk Free</dt>
              <dd className="font-mono">{hardware.disk_free_gb} GB</dd>
            </dl>
          </section>
        )}

        <section className="rounded-2xl border roman-border bg-marble-50 dark:bg-obsidian-800 p-5 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Stethoscope className="h-5 w-5 text-laurel-500" />
              <h2 className="font-serif text-base font-semibold text-imperial-600 dark:text-laurel-400">
                {t.doctorTitle}
              </h2>
            </div>
            <button
              type="button"
              onClick={loadDiagnostics}
              className="rounded-lg p-1.5 hover:bg-marble-200 dark:hover:bg-obsidian-700"
            >
              <RefreshCw className="h-4 w-4" />
            </button>
          </div>
          <div className="space-y-1.5 text-xs">
            {doctorChecks.map((c) => (
              <div
                key={c.name}
                className="flex items-start justify-between gap-2 rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-2"
              >
                <div>
                  <div className="font-semibold">{c.name}</div>
                  <div className="opacity-75">{c.summary}</div>
                </div>
                <span
                  className={`font-mono uppercase text-[11px] ${
                    c.status === "ok"
                      ? "text-emerald-500"
                      : c.status === "warn"
                        ? "text-amber-500"
                        : "text-rose-500"
                  }`}
                >
                  {c.status}
                </span>
              </div>
            ))}
          </div>
        </section>
      </div>

      {/* Benchmark */}
      <section className="rounded-2xl border roman-border bg-marble-50 dark:bg-obsidian-800 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <Gauge className="h-5 w-5 text-laurel-500" />
            <h2 className="font-serif text-base font-semibold text-imperial-600 dark:text-laurel-400">
              {t.benchmarkTitle}
            </h2>
          </div>
          <div className="flex gap-2">
            <select
              value={benchModelId}
              onChange={(e) => setBenchModelId(e.target.value)}
              className="rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-1.5 text-xs"
            >
              {models.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={handleRunBenchmark}
              disabled={runningBench || models.length === 0}
              className="rounded-xl bg-imperial-600 text-white px-4 py-1.5 text-xs font-medium disabled:opacity-40"
            >
              {runningBench ? "Benchmarking…" : "Run Speed Test"}
            </button>
          </div>
        </div>

        {benchmarks.length > 0 && (
          <div className="overflow-x-auto">
            <table className="w-full text-xs text-start">
              <thead>
                <tr className="border-b roman-border opacity-70">
                  <th className="py-2 text-start">Model</th>
                  <th className="py-2 text-start">Backend</th>
                  <th className="py-2 text-start">Speed</th>
                  <th className="py-2 text-start">TTFT</th>
                  <th className="py-2 text-start">RSS RAM</th>
                </tr>
              </thead>
              <tbody>
                {benchmarks.map((b) => (
                  <tr key={b.id} className="border-b roman-border/50">
                    <td className="py-2 font-medium">{b.model_name}</td>
                    <td className="py-2 font-mono">{b.backend}</td>
                    <td className="py-2 font-mono text-laurel-500 font-semibold">
                      {b.tokens_per_sec} tok/s
                    </td>
                    <td className="py-2 font-mono">{b.ttft_ms} ms</td>
                    <td className="py-2 font-mono">{b.ram_mb} MB</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Settings */}
      <section className="rounded-2xl border roman-border bg-marble-50 dark:bg-obsidian-800 p-5 space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="font-serif text-lg font-semibold text-imperial-600 dark:text-laurel-400">
            {t.settingsTitle}
          </h2>
          <button
            type="button"
            onClick={handleCheckUpdates}
            className="inline-flex items-center gap-1 rounded-xl border roman-border px-3 py-1.5 text-xs"
          >
            <Activity className="h-3.5 w-3.5" /> Check Updates
          </button>
        </div>

        {updateInfo && <p className="text-xs font-mono text-laurel-500">{updateInfo}</p>}
        {saveNotice && <p className="text-xs text-emerald-500">{saveNotice}</p>}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
          <label className="space-y-1">
            <span className="opacity-75">Models Storage Path</span>
            <input
              value={form.models_dir || ""}
              onChange={(e) => setForm((p) => ({ ...p, models_dir: e.target.value }))}
              className="w-full rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-2 font-mono"
            />
          </label>
          <label className="space-y-1">
            <span className="opacity-75">Default Backend</span>
            <select
              value={form.default_backend || "auto"}
              onChange={(e) => setForm((p) => ({ ...p, default_backend: e.target.value as any }))}
              className="w-full rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-2"
            >
              <option value="auto">Auto (Best for Hardware)</option>
              <option value="llamacpp">llama.cpp (GGUF)</option>
              <option value="ollama">Ollama</option>
              <option value="transformers">Transformers</option>
            </select>
          </label>
          <label className="space-y-1">
            <span className="opacity-75">Hugging Face Token (optional, stored chmod 600)</span>
            <input
              type="password"
              value={hfTokenInput}
              onChange={(e) => setHfTokenInput(e.target.value)}
              placeholder={settings?.hf_token_masked || "hf_..."}
              className="w-full rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-2 font-mono"
            />
          </label>
          <div className="grid grid-cols-2 gap-2">
            <label className="space-y-1">
              <span className="opacity-75">Default Context</span>
              <input
                type="number"
                value={form.context_length || 4096}
                onChange={(e) => setForm((p) => ({ ...p, context_length: Number(e.target.value) }))}
                className="w-full rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-2 font-mono"
              />
            </label>
            <label className="space-y-1">
              <span className="opacity-75">GPU Layers (-1 auto)</span>
              <input
                type="number"
                value={form.gpu_layers ?? -1}
                onChange={(e) => setForm((p) => ({ ...p, gpu_layers: Number(e.target.value) }))}
                className="w-full rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-2 font-mono"
              />
            </label>
          </div>
        </div>

        <div className="flex flex-wrap gap-4 text-xs pt-1">
          <label className="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={Boolean(form.enable_memory)}
              onChange={(e) => setForm((p) => ({ ...p, enable_memory: e.target.checked }))}
            />
            Enable local conversation memory
          </label>
          <label className="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={Boolean(form.allow_web_search_plugin)}
              onChange={(e) =>
                setForm((p) => ({ ...p, allow_web_search_plugin: e.target.checked }))
              }
            />
            Allow optional web search plugin
          </label>
          <label className="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={Boolean(form.auto_check_updates)}
              onChange={(e) => setForm((p) => ({ ...p, auto_check_updates: e.target.checked }))}
            />
            Opt-in update check
          </label>
        </div>

        <div className="flex justify-end">
          <button
            type="button"
            onClick={handleSaveSettings}
            className="rounded-xl bg-imperial-600 hover:bg-imperial-500 text-white px-5 py-2 text-xs font-medium"
          >
            {t.saveSettings}
          </button>
        </div>
      </section>

      {/* About Vates */}
      <section className="rounded-2xl border border-laurel-500/40 bg-marble-50 dark:bg-obsidian-800 p-5 flex flex-col sm:flex-row items-center gap-4">
        <img src="/logo.svg" alt="Vates" className="h-14 w-14" />
        <div className="space-y-1 text-center sm:text-start">
          <h2 className="font-serif text-lg font-bold text-imperial-600 dark:text-laurel-400">
            {t.aboutTitle} · v0.1.0
          </h2>
          <p className="text-xs opacity-80">
            {t.tagline} — Open-source local-first AI runtime built with FastAPI, llama.cpp, Hugging Face Hub, and React.
          </p>
          <p className="text-xs font-medium text-laurel-600 dark:text-laurel-300">
            MIT License · Created by Yahya Taisse
          </p>
        </div>
      </section>
    </div>
  );
}
