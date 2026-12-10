import {
  CheckCircle2,
  Download,
  FolderUp,
  HardDrive,
  Pause,
  Play,
  Search,
  Sparkles,
  Star,
  Trash2,
  X,
} from "lucide-react";
import { useState } from "react";
import { api, formatBytes } from "../api";
import type { TranslationDict } from "../i18n";
import type {
  CatalogEntry,
  DownloadJob,
  HFRepoInspection,
  HFSearchResult,
  InstalledModel,
  LoadedModelInfo,
} from "../types";

export function ModelsView({
  catalog,
  installed,
  loadedModel,
  totalSizeBytes,
  modelsDir,
  downloads,
  t,
  onRefresh,
  onJumpToChat,
}: {
  catalog: CatalogEntry[];
  installed: InstalledModel[];
  loadedModel: LoadedModelInfo | null;
  totalSizeBytes: number;
  modelsDir: string;
  downloads: DownloadJob[];
  t: TranslationDict;
  onRefresh: () => Promise<void>;
  onJumpToChat: () => void;
}) {
  const [taskFilter, setTaskFilter] = useState("all");
  const [compatFilter, setCompatFilter] = useState("all");
  const [sortBy, setSortBy] = useState("recommended");

  const [repoInput, setRepoInput] = useState("");
  const [inspecting, setInspecting] = useState(false);
  const [inspection, setInspection] = useState<HFRepoInspection | null>(null);
  const [inspectError, setInspectError] = useState<string | null>(null);

  const [hfQuery, setHfQuery] = useState("");
  const [hfResults, setHfResults] = useState<HFSearchResult[]>([]);
  const [searchingHf, setSearchingHf] = useState(false);

  const [localPath, setLocalPath] = useState("");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const fitBadge = (status: string) => {
    if (status === "runs_great")
      return "bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 border-emerald-500/30";
    if (status === "runs_slowly")
      return "bg-amber-500/15 text-amber-600 dark:text-amber-300 border-amber-500/30";
    return "bg-rose-500/15 text-rose-600 dark:text-rose-300 border-rose-500/30";
  };

  const fitIcon = (status: string) =>
    status === "runs_great" ? "✅" : status === "runs_slowly" ? "⚠️" : "❌";

  const filteredCatalog = catalog
    .filter((c) => taskFilter === "all" || c.model.tasks.includes(taskFilter))
    .filter((c) => compatFilter === "all" || c.compatibility.status === compatFilter)
    .sort((a, b) => {
      if (sortBy === "size_asc") return a.model.size_bytes - b.model.size_bytes;
      if (sortBy === "size_desc") return b.model.size_bytes - a.model.size_bytes;
      if (sortBy === "name") return a.model.name.localeCompare(b.model.name);
      return 0;
    });

  const handleInspect = async (targetId?: string) => {
    const repo = (targetId ?? repoInput).trim();
    if (!repo) return;
    setRepoInput(repo);
    setInspecting(true);
    setInspectError(null);
    setInspection(null);
    try {
      const res = await api.hfInspect(repo);
      setInspection(res);
      if (!res.exists || res.requires_auth) {
        setInspectError(res.error || "Unable to inspect repository.");
      }
    } catch (e: any) {
      setInspectError(e.message);
    } finally {
      setInspecting(false);
    }
  };

  const handleHfSearch = async () => {
    if (!hfQuery.trim()) return;
    setSearchingHf(true);
    try {
      setHfResults(await api.hfSearch(hfQuery, true));
    } catch (e: any) {
      setInspectError(e.message);
    } finally {
      setSearchingHf(false);
    }
  };

  const startDownload = async (payload: {
    repo_id: string;
    filename: string;
    total_bytes?: number;
    expected_sha256?: string | null;
    mmproj_filename?: string | null;
  }) => {
    setStatusMsg(null);
    try {
      await api.startDownload(payload);
      await onRefresh();
    } catch (e: any) {
      setStatusMsg(e.message);
    }
  };

  const handleImportLocal = async () => {
    if (!localPath.trim()) return;
    try {
      await api.importModel(localPath.trim(), false);
      setLocalPath("");
      setStatusMsg("Imported local GGUF model.");
      await onRefresh();
    } catch (e: any) {
      setStatusMsg(e.message);
    }
  };

  return (
    <div className="mx-auto max-w-6xl p-4 sm:p-6 space-y-6">
      {statusMsg && (
        <div className="rounded-xl border border-laurel-500/40 bg-laurel-500/10 px-4 py-2.5 text-sm">
          {statusMsg}
        </div>
      )}

      {/* Active Download Queue */}
      {downloads.length > 0 && (
        <section className="rounded-2xl border roman-border bg-marble-50 dark:bg-obsidian-800 p-4 space-y-3">
          <h2 className="font-serif text-lg font-semibold text-laurel-600 dark:text-laurel-400">
            {t.downloadQueue}
          </h2>
          <div className="space-y-2.5">
            {downloads.slice(0, 6).map((job) => (
              <div
                key={job.id}
                className="rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 p-3 space-y-2"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
                  <div>
                    <span className="font-semibold">{job.filename}</span>
                    <span className="ms-2 text-xs opacity-70">{job.repo_id}</span>
                  </div>
                  <div className="flex items-center gap-2 text-xs font-mono">
                    <span className="uppercase">{job.status}</span>
                    {job.speed_bps > 0 && <span>{formatBytes(job.speed_bps)}/s</span>}
                    {job.eta_seconds != null && job.status === "downloading" && (
                      <span>ETA {Math.round(job.eta_seconds)}s</span>
                    )}
                    {job.status === "downloading" && (
                      <button
                        type="button"
                        onClick={() => api.pauseDownload(job.id)}
                        className="rounded p-1 hover:bg-white/10"
                        title="Pause"
                      >
                        <Pause className="h-3.5 w-3.5" />
                      </button>
                    )}
                    {(job.status === "paused" || job.status === "failed") && (
                      <button
                        type="button"
                        onClick={() => api.resumeDownload(job.id)}
                        className="rounded p-1 hover:bg-white/10"
                        title="Resume"
                      >
                        <Play className="h-3.5 w-3.5" />
                      </button>
                    )}
                    {["queued", "downloading", "paused"].includes(job.status) && (
                      <button
                        type="button"
                        onClick={() => api.cancelDownload(job.id)}
                        className="rounded p-1 text-rose-500 hover:bg-rose-500/10"
                        title="Cancel"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                </div>
                <div className="h-2 w-full rounded-full bg-marble-300 dark:bg-obsidian-700 overflow-hidden">
                  <div
                    className="h-full bg-gradient-to-r from-imperial-600 to-laurel-400 transition-all"
                    style={{ width: `${job.progress_pct}%` }}
                  />
                </div>
                <div className="flex justify-between text-[11px] opacity-75 font-mono">
                  <span>
                    {formatBytes(job.downloaded_bytes)} / {formatBytes(job.total_bytes)}
                  </span>
                  <span>{job.progress_pct}%</span>
                </div>
                {job.error && <p className="text-xs text-rose-500">{job.error}</p>}
              </div>
            ))}
          </div>
        </section>
      )}

      {/* Installed Library */}
      <section className="rounded-2xl border roman-border bg-marble-50 dark:bg-obsidian-800 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-serif text-lg font-semibold text-imperial-600 dark:text-laurel-400">
              Installed Library ({installed.length})
            </h2>
            <p className="text-xs opacity-70 flex items-center gap-1.5">
              <HardDrive className="h-3.5 w-3.5" />
              {formatBytes(totalSizeBytes)} used in {modelsDir}
            </p>
          </div>
          {loadedModel && (
            <button
              type="button"
              onClick={async () => {
                await api.unloadModel();
                await onRefresh();
              }}
              className="rounded-xl border roman-border px-3 py-1.5 text-xs hover:bg-marble-200 dark:hover:bg-obsidian-700"
            >
              {t.unload}: {loadedModel.name}
            </button>
          )}
        </div>

        {installed.length === 0 ? (
          <p className="text-sm opacity-70">No models installed yet. Pick a recommended model below.</p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {installed.map((m) => {
              const isLoaded = loadedModel?.model_id === m.id;
              return (
                <div
                  key={m.id}
                  className="flex flex-col justify-between gap-3 rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 p-4"
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-sm">{m.name}</span>
                      <span className="rounded-md bg-imperial-600/15 px-2 py-0.5 text-[11px] font-mono text-imperial-600 dark:text-imperial-400">
                        {m.quant}
                      </span>
                    </div>
                    <p className="text-xs opacity-70 mt-1 truncate">
                      {m.repo_id} · {formatBytes(m.size_bytes)} · {m.backend}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={async () => {
                        await api.loadModel(m.id);
                        await onRefresh();
                        onJumpToChat();
                      }}
                      className={`inline-flex items-center gap-1 rounded-lg px-3 py-1.5 text-xs font-medium ${
                        isLoaded
                          ? "bg-emerald-600 text-white"
                          : "bg-imperial-600 hover:bg-imperial-500 text-white"
                      }`}
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      {isLoaded ? "Loaded · Chat" : t.load}
                    </button>
                    <button
                      type="button"
                      onClick={async () => {
                        await api.setDefaultModel(m.id);
                        await onRefresh();
                      }}
                      className={`inline-flex items-center gap-1 rounded-lg border roman-border px-2.5 py-1.5 text-xs ${
                        m.is_default ? "border-laurel-500 text-laurel-500" : ""
                      }`}
                    >
                      <Star className="h-3.5 w-3.5" />
                      {m.is_default ? "Default" : t.setDefault}
                    </button>
                    <button
                      type="button"
                      onClick={async () => {
                        if (window.confirm(`Delete ${m.name} from disk?`)) {
                          await api.deleteModel(m.id);
                          await onRefresh();
                        }
                      }}
                      className="ms-auto rounded-lg p-1.5 text-rose-500 hover:bg-rose-500/10"
                      title={t.delete}
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {/* Import Local GGUF */}
        <div className="pt-2 border-t roman-border flex flex-col sm:flex-row gap-2">
          <input
            value={localPath}
            onChange={(e) => setLocalPath(e.target.value)}
            placeholder="/path/to/existing-model.gguf"
            className="flex-1 rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-2 text-xs font-mono outline-none"
          />
          <button
            type="button"
            onClick={handleImportLocal}
            className="inline-flex items-center justify-center gap-1.5 rounded-xl border roman-border px-4 py-2 text-xs font-medium hover:bg-marble-200 dark:hover:bg-obsidian-700"
          >
            <FolderUp className="h-4 w-4 text-laurel-500" />
            {t.importBtn}
          </button>
        </div>
      </section>

      {/* Manual Hugging Face Repo ID & Live Search */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="rounded-2xl border roman-border bg-marble-50 dark:bg-obsidian-800 p-5 space-y-3">
          <h2 className="font-serif text-base font-semibold text-laurel-600 dark:text-laurel-400">
            {t.manualRepoTitle}
          </h2>
          <p className="text-xs opacity-75">{t.manualRepoHint}</p>
          <div className="flex gap-2">
            <input
              value={repoInput}
              onChange={(e) => setRepoInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleInspect()}
              placeholder="Qwen/Qwen3-8B or unsloth/Qwen3-0.6B-GGUF"
              className="flex-1 rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-2 text-xs font-mono outline-none"
            />
            <button
              type="button"
              onClick={() => handleInspect()}
              disabled={inspecting}
              className="rounded-xl bg-imperial-600 hover:bg-imperial-500 text-white px-4 py-2 text-xs font-medium"
            >
              {inspecting ? "Inspecting…" : t.inspectRepo}
            </button>
          </div>
          {inspectError && <p className="text-xs text-rose-500">{inspectError}</p>}
          {inspection && inspection.exists && !inspection.requires_auth && (
            <div className="space-y-2 pt-2 max-h-64 overflow-y-auto">
              {inspection.gguf_files.length > 0 ? (
                inspection.gguf_files
                  .filter((f) => !f.is_mmproj)
                  .slice(0, 12)
                  .map((f) => (
                    <div
                      key={f.filename}
                      className="flex items-center justify-between gap-2 rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-2 text-xs"
                    >
                      <div className="min-w-0">
                        <div className="font-mono truncate">{f.filename}</div>
                        <div className="opacity-70">
                          {f.quant || "GGUF"} · {formatBytes(f.size_bytes)}
                        </div>
                      </div>
                      <button
                        type="button"
                        onClick={() =>
                          startDownload({
                            repo_id: inspection.repo_id,
                            filename: f.filename,
                            total_bytes: f.size_bytes,
                            expected_sha256: f.sha256,
                          })
                        }
                        className="shrink-0 rounded-lg bg-imperial-600 text-white px-3 py-1 font-medium"
                      >
                        {t.install}
                      </button>
                    </div>
                  ))
              ) : inspection.suggested_gguf_repos.length > 0 ? (
                <div className="space-y-1.5">
                  <p className="text-xs text-amber-500">
                    Base repository has no GGUF files. Select a GGUF conversion:
                  </p>
                  {inspection.suggested_gguf_repos.map((sug) => (
                    <button
                      key={sug.repo_id}
                      type="button"
                      onClick={() => handleInspect(sug.repo_id)}
                      className="w-full flex items-center justify-between rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-2 text-xs hover:border-laurel-500"
                    >
                      <span className="font-mono">{sug.repo_id}</span>
                      <span className="opacity-70">{sug.downloads.toLocaleString()} ↓</span>
                    </button>
                  ))}
                </div>
              ) : (
                <p className="text-xs opacity-70">No GGUF files found in this repo.</p>
              )}
            </div>
          )}
        </div>

        {/* Live Hugging Face Search */}
        <div className="rounded-2xl border roman-border bg-marble-50 dark:bg-obsidian-800 p-5 space-y-3">
          <h2 className="font-serif text-base font-semibold text-laurel-600 dark:text-laurel-400">
            Hugging Face Hub Search
          </h2>
          <div className="flex gap-2">
            <input
              value={hfQuery}
              onChange={(e) => setHfQuery(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleHfSearch()}
              placeholder={t.searchHfPlaceholder}
              className="flex-1 rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-2 text-xs outline-none"
            />
            <button
              type="button"
              onClick={handleHfSearch}
              disabled={searchingHf}
              className="inline-flex items-center gap-1 rounded-xl border roman-border px-4 py-2 text-xs font-medium hover:bg-marble-200 dark:hover:bg-obsidian-700"
            >
              <Search className="h-3.5 w-3.5" />
              {searchingHf ? "Searching…" : "Search"}
            </button>
          </div>
          <div className="space-y-1.5 max-h-64 overflow-y-auto">
            {hfResults.map((r) => (
              <div
                key={r.repo_id}
                className="flex items-center justify-between gap-2 rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-2 text-xs"
              >
                <div className="min-w-0">
                  <div className="font-mono font-medium truncate">{r.repo_id}</div>
                  <div className="opacity-70">
                    {r.downloads.toLocaleString()} downloads · {r.likes} likes · {r.license || "open"}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => handleInspect(r.repo_id)}
                  className="shrink-0 rounded-lg border roman-border px-2.5 py-1 hover:border-laurel-500"
                >
                  Inspect
                </button>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Curated Catalog */}
      <section className="rounded-2xl border roman-border bg-marble-50 dark:bg-obsidian-800 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="font-serif text-lg font-semibold text-imperial-600 dark:text-laurel-400">
            Curated Open-Source Catalog ({filteredCatalog.length})
          </h2>
          <div className="flex flex-wrap gap-2 text-xs">
            <select
              value={compatFilter}
              onChange={(e) => setCompatFilter(e.target.value)}
              className="rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-1.5"
            >
              <option value="all">All Compatibility</option>
              <option value="runs_great">✅ Runs great</option>
              <option value="runs_slowly">⚠️ Runs slowly</option>
              <option value="too_large">❌ Too large</option>
            </select>
            <select
              value={taskFilter}
              onChange={(e) => setTaskFilter(e.target.value)}
              className="rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-1.5"
            >
              <option value="all">All Tasks</option>
              <option value="chat">Chat</option>
              <option value="coding">Coding</option>
              <option value="reasoning">Reasoning</option>
              <option value="vision">Vision</option>
            </select>
            <select
              value={sortBy}
              onChange={(e) => setSortBy(e.target.value)}
              className="rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-1.5"
            >
              <option value="recommended">Recommended</option>
              <option value="size_asc">Smallest First</option>
              <option value="size_desc">Largest First</option>
              <option value="name">Name</option>
            </select>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {filteredCatalog.map((entry) => {
            const { model, compatibility } = entry;
            return (
              <div
                key={model.id}
                className={`rounded-xl border p-4 flex flex-col justify-between gap-3 ${
                  entry.recommended
                    ? "border-laurel-500/70 bg-laurel-500/5"
                    : "roman-border bg-marble-100 dark:bg-obsidian-900"
                }`}
              >
                <div className="space-y-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-sm flex items-center gap-1.5">
                      {entry.recommended && <Sparkles className="h-4 w-4 text-laurel-500" />}
                      {model.name}
                    </span>
                    <span
                      className={`rounded-full border px-2.5 py-0.5 text-[11px] font-medium ${fitBadge(
                        compatibility.status
                      )}`}
                    >
                      {fitIcon(compatibility.status)} {compatibility.label}
                    </span>
                  </div>
                  <p className="text-xs opacity-80">{model.description}</p>
                  <div className="flex flex-wrap gap-1.5 text-[11px] opacity-75 font-mono">
                    <span>{formatBytes(model.size_bytes)}</span>
                    <span>· {model.params_b}B</span>
                    <span>· {model.license}</span>
                    <span>· {model.tasks.join(", ")}</span>
                  </div>
                  <p className="text-[11px] opacity-65">{compatibility.reason}</p>
                </div>

                <div className="flex items-center justify-between gap-2">
                  <span className="text-[11px] font-mono opacity-60 truncate">{model.repo_id}</span>
                  {entry.installed ? (
                    <span className="rounded-lg bg-emerald-500/15 px-3 py-1 text-xs font-medium text-emerald-500">
                      ✓ {t.installed}
                    </span>
                  ) : (
                    <button
                      type="button"
                      onClick={() =>
                        startDownload({
                          repo_id: model.repo_id,
                          filename: model.filename,
                          total_bytes: model.size_bytes,
                          mmproj_filename: model.mmproj_filename,
                        })
                      }
                      className="inline-flex items-center gap-1.5 rounded-xl bg-imperial-600 hover:bg-imperial-500 text-white px-3.5 py-1.5 text-xs font-medium transition"
                    >
                      <Download className="h-3.5 w-3.5" />
                      {t.install}
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      </section>
    </div>
  );
}
