import type {
  BenchmarkEntry,
  CatalogEntry,
  Conversation,
  DownloadJob,
  GenerationParams,
  HardwareProfile,
  HFRepoInspection,
  HFSearchResult,
  InstalledModel,
  LoadedModelInfo,
  MemoryFact,
  PromptPreset,
  RagDocument,
  VatesSettings,
} from "./types";

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json", ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      if (data?.detail) msg = String(data.detail);
    } catch {
      /* ignore */
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  health: () => req<{ status: string; version: string; loaded_model: LoadedModelInfo | null }>("/api/health"),
  about: () => req<{ name: string; version: string; motto: string; license: string; author: string; description: string; repository: string }>("/api/about"),
  hardware: (refresh = false) => req<HardwareProfile>(`/api/hardware?refresh=${refresh}`),
  doctor: () => req<{ healthy: boolean; checks: { name: string; status: string; summary: string; advice?: string }[] }>("/api/doctor"),
  privacy: () => req<Record<string, any>>("/api/privacy"),
  settings: () => req<VatesSettings>("/api/settings"),
  updateSettings: (payload: Record<string, any>) =>
    req<VatesSettings>("/api/settings", { method: "PATCH", body: JSON.stringify(payload) }),
  checkUpdates: () => req<{ current_version: string; latest_version: string; status: string }>("/api/updates/check"),

  catalog: (params?: { task?: string; compatibility?: string; license?: string; sort_by?: string }) => {
    const qs = new URLSearchParams();
    if (params?.task && params.task !== "all") qs.set("task", params.task);
    if (params?.compatibility && params.compatibility !== "all") qs.set("compatibility", params.compatibility);
    if (params?.license && params.license !== "all") qs.set("license", params.license);
    if (params?.sort_by) qs.set("sort_by", params.sort_by);
    return req<CatalogEntry[]>(`/api/catalog?${qs.toString()}`);
  },
  hfSearch: (q: string, ggufOnly = true) =>
    req<HFSearchResult[]>(`/api/hf/search?q=${encodeURIComponent(q)}&gguf_only=${ggufOnly}`),
  hfInspect: (repo_id: string) =>
    req<HFRepoInspection>("/api/hf/inspect", { method: "POST", body: JSON.stringify({ repo_id }) }),

  downloads: () => req<DownloadJob[]>("/api/downloads"),
  startDownload: (payload: { repo_id: string; filename: string; total_bytes?: number; expected_sha256?: string | null; mmproj_filename?: string | null }) =>
    req<DownloadJob>("/api/downloads", { method: "POST", body: JSON.stringify(payload) }),
  pauseDownload: (id: string) => req<DownloadJob>(`/api/downloads/${id}/pause`, { method: "POST" }),
  resumeDownload: (id: string) => req<DownloadJob>(`/api/downloads/${id}/resume`, { method: "POST" }),
  cancelDownload: (id: string) => req<DownloadJob>(`/api/downloads/${id}/cancel`, { method: "POST" }),

  models: () =>
    req<{ models: InstalledModel[]; loaded_model: LoadedModelInfo | null; total_size_bytes: number; models_dir: string }>("/api/models"),
  importModel: (path: string, copy_to_library = false) =>
    req<InstalledModel>("/api/models/import", { method: "POST", body: JSON.stringify({ path, copy_to_library }) }),
  loadModel: (model_id: string) =>
    req<{ status: string; loaded_model: LoadedModelInfo }>("/api/models/load", { method: "POST", body: JSON.stringify({ model_id }) }),
  unloadModel: () => req<{ status: string }>("/api/models/unload", { method: "POST" }),
  setDefaultModel: (model_id: string) =>
    req<InstalledModel>("/api/models/default", { method: "POST", body: JSON.stringify({ model_id }) }),
  deleteModel: (model_id: string) =>
    req<{ status: string }>("/api/models/delete", { method: "POST", body: JSON.stringify({ model_id }) }),

  conversations: (q = "") =>
    req<Conversation[]>(`/api/conversations${q ? `?q=${encodeURIComponent(q)}` : ""}`),
  createConversation: (payload: { title?: string; model_id?: string | null; system_prompt?: string }) =>
    req<Conversation>("/api/conversations", { method: "POST", body: JSON.stringify(payload) }),
  getConversation: (id: string) => req<Conversation>(`/api/conversations/${id}`),
  updateConversation: (id: string, payload: Record<string, any>) =>
    req<Conversation>(`/api/conversations/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteConversation: (id: string) =>
    req<{ status: string }>(`/api/conversations/${id}`, { method: "DELETE" }),
  branchConversation: (id: string, up_to_message_id?: string) =>
    req<Conversation>(`/api/conversations/${id}/branch`, {
      method: "POST",
      body: JSON.stringify({ up_to_message_id }),
    }),
  stopChat: (stream_id: string) =>
    req<{ stopped: boolean }>("/api/chat/stop", { method: "POST", body: JSON.stringify({ stream_id }) }),

  compare: (payload: { prompt: string; model_a_id: string; model_b_id: string; system_prompt?: string; params?: GenerationParams }) =>
    req<{ results: { model_id: string; model_name?: string; output: string; stats?: Record<string, any>; error?: string }[] }>("/api/chat/compare", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  presets: () => req<PromptPreset[]>("/api/presets"),
  savePreset: (payload: Partial<PromptPreset> & { name: string }) =>
    req<PromptPreset>("/api/presets", { method: "POST", body: JSON.stringify(payload) }),
  deletePreset: (id: string) => req<{ status: string }>(`/api/presets/${id}`, { method: "DELETE" }),
  importPresets: (presets: Partial<PromptPreset>[]) =>
    req<PromptPreset[]>("/api/presets/import", { method: "POST", body: JSON.stringify({ presets }) }),

  ragDocs: () => req<RagDocument[]>("/api/rag/documents"),
  uploadRagDoc: async (file: File): Promise<RagDocument> => {
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch("/api/rag/documents", { method: "POST", body: fd });
    if (!res.ok) {
      const d = await res.json().catch(() => ({}));
      throw new Error(d.detail || `Upload failed (${res.status})`);
    }
    return res.json();
  },
  deleteRagDoc: (id: string) => req<{ status: string }>(`/api/rag/documents/${id}`, { method: "DELETE" }),

  memory: () => req<MemoryFact[]>("/api/memory"),
  addMemory: (content: string) => req<MemoryFact>("/api/memory", { method: "POST", body: JSON.stringify({ content }) }),
  toggleMemory: (id: string, enabled: boolean) =>
    req<MemoryFact>(`/api/memory/${id}`, { method: "PATCH", body: JSON.stringify({ enabled }) }),
  deleteMemory: (id: string) => req<{ status: string }>(`/api/memory/${id}`, { method: "DELETE" }),

  plugins: () => req<{ name: string; description: string; requires_network: boolean; enabled: boolean }[]>("/api/plugins"),
  runPlugin: (name: string, argument: string) =>
    req<{ name: string; output: string }>("/api/plugins/run", { method: "POST", body: JSON.stringify({ name, argument }) }),

  benchmarks: () => req<BenchmarkEntry[]>("/api/benchmarks"),
  runBenchmark: (model_id: string) =>
    req<BenchmarkEntry>("/api/benchmarks/run", { method: "POST", body: JSON.stringify({ model_id }) }),
};

export function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  const idx = Math.min(units.length - 1, Math.floor(Math.log(bytes) / Math.log(1024)));
  return `${(bytes / 1024 ** idx).toFixed(idx >= 2 ? 2 : 0)} ${units[idx]}`;
}
