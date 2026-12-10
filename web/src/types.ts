export type ThemeMode = "dark" | "light";
export type Language = "en" | "ar";
export type NavTab = "chat" | "models" | "compare" | "knowledge" | "system";

export interface GPUInfo {
  name: string;
  vendor: string;
  backend: string;
  vram_total_gb: number;
  vram_free_gb: number;
  driver_version?: string | null;
  unified_memory: boolean;
}

export interface HardwareProfile {
  os_name: string;
  os_release: string;
  architecture: string;
  cpu_model: string;
  cpu_cores_physical: number;
  cpu_cores_logical: number;
  cpu_features: string[];
  ram_total_gb: number;
  ram_available_gb: number;
  gpus: GPUInfo[];
  total_vram_gb: number;
  best_accelerator: "cuda" | "rocm" | "metal" | "cpu";
  recommended_backend: string;
  disk_free_gb: number;
  disk_total_gb: number;
  disk_path: string;
}

export interface CatalogModel {
  id: string;
  name: string;
  family: string;
  repo_id: string;
  filename: string;
  mmproj_filename?: string | null;
  params_b: number;
  quant: string;
  size_bytes: number;
  context_length: number;
  tasks: string[];
  license: string;
  gated: boolean;
  description: string;
  tags: string[];
}

export interface CompatibilityResult {
  status: "runs_great" | "runs_slowly" | "too_large";
  label: string;
  required_ram_gb: number;
  recommended_vram_gb: number;
  estimated_offload: string;
  reason: string;
}

export interface CatalogEntry {
  model: CatalogModel;
  compatibility: CompatibilityResult;
  installed: boolean;
  recommended: boolean;
}

export interface InstalledModel {
  id: string;
  name: string;
  repo_id: string;
  filename: string;
  path: string;
  mmproj_path?: string | null;
  size_bytes: number;
  quant: string;
  backend: string;
  license?: string | null;
  tasks: string[];
  is_default: boolean;
  exists_on_disk: boolean;
}

export interface LoadedModelInfo {
  model_id: string;
  name: string;
  path: string;
  backend: string;
  context_length: number;
  gpu_layers: number;
  loaded_at: number;
  rss_mb: number;
}

export interface DownloadJob {
  id: string;
  repo_id: string;
  filename: string;
  status: "queued" | "downloading" | "paused" | "verifying" | "completed" | "failed" | "cancelled";
  total_bytes: number;
  downloaded_bytes: number;
  speed_bps: number;
  eta_seconds?: number | null;
  progress_pct: number;
  error?: string | null;
}

export interface HFRepoFile {
  filename: string;
  size_bytes: number;
  quant?: string | null;
  is_gguf: boolean;
  is_mmproj: boolean;
  sha256?: string | null;
}

export interface HFSearchResult {
  repo_id: string;
  downloads: number;
  likes: number;
  gated: boolean;
  license?: string | null;
  has_gguf: boolean;
}

export interface HFRepoInspection {
  repo_id: string;
  exists: boolean;
  gated: boolean;
  requires_auth: boolean;
  license?: string | null;
  downloads: number;
  likes: number;
  gguf_files: HFRepoFile[];
  suggested_gguf_repos: HFSearchResult[];
  error?: string | null;
}

export interface GenerationParams {
  temperature: number;
  top_p: number;
  top_k: number;
  max_tokens: number;
  context_length: number;
  repeat_penalty: number;
  seed?: number | null;
}

export interface Citation {
  document_id: string;
  filename: string;
  chunk_index: number;
  score: number;
  excerpt: string;
}

export interface Message {
  id: string;
  conversation_id: string;
  role: "system" | "user" | "assistant" | "tool";
  content: string;
  images: string[];
  model_id?: string | null;
  stats: {
    tokens_per_second?: number;
    completion_tokens?: number;
    ttft_ms?: number;
    citations?: Citation[];
    [key: string]: any;
  };
  created_at: number;
}

export interface Conversation {
  id: string;
  title: string;
  model_id?: string | null;
  system_prompt: string;
  params: Partial<GenerationParams>;
  pinned: boolean;
  branch_parent_id?: string | null;
  created_at: number;
  updated_at: number;
  messages?: Message[];
}

export interface PromptPreset {
  id: string;
  name: string;
  category: string;
  system_prompt: string;
  user_template: string;
  is_system_persona: boolean;
  builtin: boolean;
}

export interface RagDocument {
  id: string;
  filename: string;
  file_type: string;
  size_bytes: number;
  chunk_count: number;
  created_at: number;
}

export interface MemoryFact {
  id: string;
  content: string;
  source: string;
  enabled: boolean;
  created_at: number;
}

export interface BenchmarkEntry {
  id: string;
  model_id: string;
  model_name: string;
  backend: string;
  prompt_tokens: number;
  completion_tokens: number;
  ttft_ms: number;
  tokens_per_sec: number;
  ram_mb: number;
  created_at: number;
}

export interface VatesSettings {
  models_dir: string;
  host: string;
  port: number;
  default_backend: "auto" | "llamacpp" | "ollama" | "transformers";
  default_model_id?: string | null;
  context_length: number;
  gpu_layers: number;
  threads: number;
  theme: ThemeMode;
  language: Language;
  ollama_url: string;
  allow_web_search_plugin: boolean;
  auto_check_updates: boolean;
  enable_memory: boolean;
  onboarding_completed: boolean;
  hf_token_masked?: string | null;
  hf_token_configured?: boolean;
}
