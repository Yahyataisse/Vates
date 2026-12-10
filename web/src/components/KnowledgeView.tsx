import {
  BookOpen,
  Brain,
  FileUp,
  Plus,
  Terminal,
  Trash2,
  Upload,
} from "lucide-react";
import { useEffect, useState } from "react";
import { api, formatBytes } from "../api";
import type { TranslationDict } from "../i18n";
import type { MemoryFact, PromptPreset, RagDocument } from "../types";

export function KnowledgeView({
  presets,
  ragDocs,
  t,
  onRefresh,
  onUsePromptInChat,
}: {
  presets: PromptPreset[];
  ragDocs: RagDocument[];
  t: TranslationDict;
  onRefresh: () => Promise<void>;
  onUsePromptInChat: (text: string) => void;
}) {
  const [memoryFacts, setMemoryFacts] = useState<MemoryFact[]>([]);
  const [newFact, setNewFact] = useState("");
  const [newPresetName, setNewPresetName] = useState("");
  const [newPresetSystem, setNewPresetSystem] = useState("");
  const [newPresetTemplate, setNewPresetTemplate] = useState("");
  const [plugins, setPlugins] = useState<
    { name: string; description: string; requires_network: boolean; enabled: boolean }[]
  >([]);
  const [selectedPlugin, setSelectedPlugin] = useState("calculator");
  const [pluginArg, setPluginArg] = useState("2**10 + sqrt(144)");
  const [pluginOutput, setPluginOutput] = useState("");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const loadAux = async () => {
    const [mem, plugs] = await Promise.all([api.memory(), api.plugins()]);
    setMemoryFacts(mem);
    setPlugins(plugs);
  };

  useEffect(() => {
    loadAux();
  }, []);

  const handleUploadRag = async (file: File | undefined) => {
    if (!file) return;
    setStatusMsg(null);
    try {
      await api.uploadRagDoc(file);
      await onRefresh();
      setStatusMsg(`Indexed '${file.name}' locally.`);
    } catch (e: any) {
      setStatusMsg(e.message);
    }
  };

  const handleAddMemory = async () => {
    if (!newFact.trim()) return;
    await api.addMemory(newFact.trim());
    setNewFact("");
    await loadAux();
  };

  const handleSavePreset = async () => {
    if (!newPresetName.trim()) return;
    await api.savePreset({
      name: newPresetName.trim(),
      category: "custom",
      system_prompt: newPresetSystem.trim(),
      user_template: newPresetTemplate.trim(),
      is_system_persona: !newPresetTemplate.trim(),
    });
    setNewPresetName("");
    setNewPresetSystem("");
    setNewPresetTemplate("");
    await onRefresh();
  };

  const handleExportPrompts = () => {
    const blob = new Blob([JSON.stringify(presets, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "vates-prompts.json";
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleImportPrompts = async (file: File | undefined) => {
    if (!file) return;
    const txt = await file.text();
    const parsed = JSON.parse(txt);
    const list = Array.isArray(parsed) ? parsed : parsed.presets || [];
    await api.importPresets(list);
    await onRefresh();
  };

  const handleRunPlugin = async () => {
    setPluginOutput("");
    try {
      const res = await api.runPlugin(selectedPlugin, pluginArg);
      setPluginOutput(res.output);
    } catch (e: any) {
      setPluginOutput(`Error: ${e.message}`);
    }
  };

  return (
    <div className="mx-auto max-w-6xl p-4 sm:p-6 space-y-6">
      {statusMsg && (
        <div className="rounded-xl border border-laurel-500/40 bg-laurel-500/10 px-4 py-2 text-sm">
          {statusMsg}
        </div>
      )}

      {/* RAG Documents */}
      <section className="rounded-2xl border roman-border bg-marble-50 dark:bg-obsidian-800 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2">
            <BookOpen className="h-5 w-5 text-laurel-500" />
            <h2 className="font-serif text-lg font-semibold text-imperial-600 dark:text-laurel-400">
              {t.ragTitle}
            </h2>
          </div>
          <label className="cursor-pointer inline-flex items-center gap-2 rounded-xl bg-imperial-600 hover:bg-imperial-500 text-white px-4 py-2 text-xs font-medium">
            <FileUp className="h-4 w-4" />
            {t.ragUpload}
            <input
              type="file"
              accept=".pdf,.docx,.md,.txt,.csv,.json"
              className="hidden"
              onChange={(e) => handleUploadRag(e.target.files?.[0])}
            />
          </label>
        </div>

        {ragDocs.length === 0 ? (
          <p className="text-sm opacity-70">
            Upload local documents to index them privately in SQLite for citation-backed chat.
          </p>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            {ragDocs.map((doc) => (
              <div
                key={doc.id}
                className="flex items-center justify-between rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-4 py-3 text-sm"
              >
                <div>
                  <div className="font-medium">{doc.filename}</div>
                  <div className="text-xs opacity-70 font-mono">
                    {doc.file_type.toUpperCase()} · {doc.chunk_count} chunks ·{" "}
                    {formatBytes(doc.size_bytes)}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={async () => {
                    await api.deleteRagDoc(doc.id);
                    await onRefresh();
                  }}
                  className="p-1.5 rounded-lg text-rose-500 hover:bg-rose-500/10"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Prompt Library */}
      <section className="rounded-2xl border roman-border bg-marble-50 dark:bg-obsidian-800 p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="font-serif text-lg font-semibold text-imperial-600 dark:text-laurel-400">
            {t.promptsTitle}
          </h2>
          <div className="flex gap-2 text-xs">
            <button
              type="button"
              onClick={handleExportPrompts}
              className="rounded-xl border roman-border px-3 py-1.5 hover:bg-marble-200 dark:hover:bg-obsidian-700"
            >
              Export JSON
            </button>
            <label className="cursor-pointer inline-flex items-center gap-1 rounded-xl border roman-border px-3 py-1.5 hover:bg-marble-200 dark:hover:bg-obsidian-700">
              <Upload className="h-3.5 w-3.5" /> Import JSON
              <input
                type="file"
                accept=".json"
                className="hidden"
                onChange={(e) => handleImportPrompts(e.target.files?.[0])}
              />
            </label>
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
          {presets.map((p) => (
            <div
              key={p.id}
              className="rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 p-3.5 space-y-2"
            >
              <div className="flex items-center justify-between">
                <span className="font-semibold text-sm">{p.name}</span>
                <span className="rounded-md bg-imperial-600/15 px-2 py-0.5 text-[10px] uppercase">
                  {p.category}
                </span>
              </div>
              <p className="text-xs opacity-75 line-clamp-2">
                {p.user_template || p.system_prompt}
              </p>
              <div className="flex items-center justify-between pt-1">
                {p.user_template ? (
                  <button
                    type="button"
                    onClick={() => onUsePromptInChat(p.user_template)}
                    className="rounded-lg bg-imperial-600 text-white px-2.5 py-1 text-xs"
                  >
                    Use in Dialogue
                  </button>
                ) : (
                  <span className="text-[11px] opacity-60">System Persona</span>
                )}
                {!p.builtin && (
                  <button
                    type="button"
                    onClick={async () => {
                      await api.deletePreset(p.id);
                      await onRefresh();
                    }}
                    className="text-rose-500 p-1"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>
            </div>
          ))}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-2 pt-2 border-t roman-border">
          <input
            value={newPresetName}
            onChange={(e) => setNewPresetName(e.target.value)}
            placeholder="Preset Name"
            className="rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-2 text-xs"
          />
          <input
            value={newPresetSystem}
            onChange={(e) => setNewPresetSystem(e.target.value)}
            placeholder="System Prompt"
            className="rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-2 text-xs"
          />
          <div className="flex gap-2">
            <input
              value={newPresetTemplate}
              onChange={(e) => setNewPresetTemplate(e.target.value)}
              placeholder="Optional Prompt Template"
              className="flex-1 rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-2 text-xs"
            />
            <button
              type="button"
              onClick={handleSavePreset}
              className="rounded-xl bg-imperial-600 text-white px-3 py-2 text-xs font-medium"
            >
              <Plus className="h-4 w-4" />
            </button>
          </div>
        </div>
      </section>

      {/* Memory & Plugins */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <section className="rounded-2xl border roman-border bg-marble-50 dark:bg-obsidian-800 p-5 space-y-3">
          <div className="flex items-center gap-2">
            <Brain className="h-5 w-5 text-laurel-500" />
            <h2 className="font-serif text-base font-semibold text-imperial-600 dark:text-laurel-400">
              {t.memoryTitle}
            </h2>
          </div>
          <div className="flex gap-2">
            <input
              value={newFact}
              onChange={(e) => setNewFact(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleAddMemory()}
              placeholder="Add a local fact (e.g. 'Prefer TypeScript examples')…"
              className="flex-1 rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-2 text-xs"
            />
            <button
              type="button"
              onClick={handleAddMemory}
              className="rounded-xl bg-imperial-600 text-white px-3 py-2 text-xs"
            >
              Add
            </button>
          </div>
          <div className="space-y-1.5 max-h-56 overflow-y-auto">
            {memoryFacts.map((f) => (
              <div
                key={f.id}
                className="flex items-center justify-between gap-2 rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-2 text-xs"
              >
                <label className="flex items-center gap-2 cursor-pointer flex-1">
                  <input
                    type="checkbox"
                    checked={f.enabled}
                    onChange={async (e) => {
                      await api.toggleMemory(f.id, e.target.checked);
                      await loadAux();
                    }}
                  />
                  <span className={f.enabled ? "" : "line-through opacity-50"}>{f.content}</span>
                </label>
                <button
                  type="button"
                  onClick={async () => {
                    await api.deleteMemory(f.id);
                    await loadAux();
                  }}
                  className="text-rose-500"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
        </section>

        <section className="rounded-2xl border roman-border bg-marble-50 dark:bg-obsidian-800 p-5 space-y-3">
          <div className="flex items-center gap-2">
            <Terminal className="h-5 w-5 text-laurel-500" />
            <h2 className="font-serif text-base font-semibold text-imperial-600 dark:text-laurel-400">
              {t.pluginsTitle}
            </h2>
          </div>
          <div className="flex flex-wrap gap-1.5">
            {plugins.map((pl) => (
              <button
                key={pl.name}
                type="button"
                onClick={() => setSelectedPlugin(pl.name)}
                className={`rounded-lg border px-2.5 py-1 text-xs font-mono ${
                  selectedPlugin === pl.name
                    ? "border-laurel-500 bg-laurel-500/15 text-laurel-500"
                    : "roman-border opacity-75"
                }`}
              >
                {pl.name} {!pl.enabled && "(off)"}
              </button>
            ))}
          </div>
          <div className="flex gap-2">
            <input
              value={pluginArg}
              onChange={(e) => setPluginArg(e.target.value)}
              placeholder="Tool argument or Python snippet…"
              className="flex-1 rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 px-3 py-2 text-xs font-mono"
            />
            <button
              type="button"
              onClick={handleRunPlugin}
              className="rounded-xl bg-imperial-600 text-white px-4 py-2 text-xs font-medium"
            >
              Run
            </button>
          </div>
          {pluginOutput && (
            <pre className="rounded-xl bg-obsidian-950 text-marble-100 p-3 text-xs font-mono overflow-x-auto">
              {pluginOutput}
            </pre>
          )}
        </section>
      </div>
    </div>
  );
}
