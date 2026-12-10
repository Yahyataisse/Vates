import {
  BookOpen,
  Command,
  Cpu,
  GitCompare,
  Languages,
  MessageSquare,
  Moon,
  Settings,
  Sun,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { ChatView } from "./components/ChatView";
import { CommandPalette } from "./components/CommandPalette";
import { CompareView } from "./components/CompareView";
import { KnowledgeView } from "./components/KnowledgeView";
import { ModelsView } from "./components/ModelsView";
import { OnboardingModal } from "./components/OnboardingModal";
import { SystemView } from "./components/SystemView";
import { translations } from "./i18n";
import type {
  CatalogEntry,
  DownloadJob,
  HardwareProfile,
  InstalledModel,
  Language,
  LoadedModelInfo,
  NavTab,
  PromptPreset,
  RagDocument,
  ThemeMode,
  VatesSettings,
} from "./types";

const NAV_ITEMS: { id: NavTab; numeral: string; icon: any; key: keyof (typeof translations)["en"] }[] = [
  { id: "chat", numeral: "I", icon: MessageSquare, key: "navChat" },
  { id: "models", numeral: "II", icon: Cpu, key: "navModels" },
  { id: "compare", numeral: "III", icon: GitCompare, key: "navCompare" },
  { id: "knowledge", numeral: "IV", icon: BookOpen, key: "navKnowledge" },
  { id: "system", numeral: "V", icon: Settings, key: "navSystem" },
];

export default function App() {
  const [tab, setTab] = useState<NavTab>("chat");
  const [theme, setTheme] = useState<ThemeMode>("dark");
  const [lang, setLang] = useState<Language>("en");
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [onboardingOpen, setOnboardingOpen] = useState(false);

  const [hardware, setHardware] = useState<HardwareProfile | null>(null);
  const [catalog, setCatalog] = useState<CatalogEntry[]>([]);
  const [installed, setInstalled] = useState<InstalledModel[]>([]);
  const [loadedModel, setLoadedModel] = useState<LoadedModelInfo | null>(null);
  const [totalSizeBytes, setTotalSizeBytes] = useState(0);
  const [modelsDir, setModelsDir] = useState("");
  const [downloads, setDownloads] = useState<DownloadJob[]>([]);
  const [presets, setPresets] = useState<PromptPreset[]>([]);
  const [ragDocs, setRagDocs] = useState<RagDocument[]>([]);
  const [settings, setSettings] = useState<VatesSettings | null>(null);
  const [draftInput, setDraftInput] = useState("");

  const t = translations[lang];

  const refreshAll = useCallback(async () => {
    const [hw, cat, mods, dls, pre, docs, cfg] = await Promise.all([
      api.hardware(),
      api.catalog(),
      api.models(),
      api.downloads(),
      api.presets(),
      api.ragDocs(),
      api.settings(),
    ]);
    setHardware(hw);
    setCatalog(cat);
    setInstalled(mods.models);
    setLoadedModel(mods.loaded_model);
    setTotalSizeBytes(mods.total_size_bytes);
    setModelsDir(mods.models_dir);
    setDownloads(dls);
    setPresets(pre);
    setRagDocs(docs);
    setSettings(cfg);
    setTheme(cfg.theme);
    setLang(cfg.language);
    if (mods.models.length === 0 && !cfg.onboarding_completed) {
      setOnboardingOpen(true);
    }
  }, []);

  useEffect(() => {
    refreshAll();
  }, [refreshAll]);

  // Apply theme & RTL direction cleanly on root <html>
  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === "ar" ? "rtl" : "ltr";
  }, [theme, lang]);

  // Real-time SSE listener for model downloads
  useEffect(() => {
    const es = new EventSource("/api/downloads/stream");
    es.onmessage = (ev) => {
      try {
        const data = JSON.parse(ev.data);
        if (data.type === "snapshot") {
          setDownloads(data.jobs || []);
        } else if (data.type === "download_update" && data.job) {
          const job: DownloadJob = data.job;
          setDownloads((prev) => {
            const idx = prev.findIndex((j) => j.id === job.id);
            if (idx === -1) return [job, ...prev];
            const next = [...prev];
            next[idx] = job;
            return next;
          });
          if (job.status === "completed") {
            refreshAll();
          }
        }
      } catch {
        /* ignore */
      }
    };
    return () => es.close();
  }, [refreshAll]);

  // Global keyboard shortcuts (Ctrl/Cmd+K)
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setPaletteOpen((p) => !p);
      } else if (e.key === "Escape") {
        setPaletteOpen(false);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const toggleTheme = async () => {
    const next: ThemeMode = theme === "dark" ? "light" : "dark";
    setTheme(next);
    await api.updateSettings({ theme: next });
  };

  const toggleLanguage = async () => {
    const next: Language = lang === "en" ? "ar" : "en";
    setLang(next);
    await api.updateSettings({ language: next });
  };

  const handleOnboardingInstall = async (entry: CatalogEntry) => {
    setOnboardingOpen(false);
    setTab("models");
    await api.updateSettings({ onboarding_completed: true });
    await api.startDownload({
      repo_id: entry.model.repo_id,
      filename: entry.model.filename,
      total_bytes: entry.model.size_bytes,
      mmproj_filename: entry.model.mmproj_filename,
    });
    await refreshAll();
  };

  const handleSkipOnboarding = async () => {
    setOnboardingOpen(false);
    await api.updateSettings({ onboarding_completed: true });
  };

  const activeDownloads = downloads.filter((d) =>
    ["queued", "downloading", "verifying"].includes(d.status)
  ).length;

  return (
    <div className="min-h-screen flex flex-col bg-marble-100 text-obsidian-900 dark:bg-obsidian-900 dark:text-marble-100">
      {/* Top Roman Header Bar */}
      <header className="h-16 shrink-0 border-b roman-border bg-marble-50/90 dark:bg-obsidian-950/90 backdrop-blur px-4 flex items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <img src="/logo.svg" alt="Vates" className="h-9 w-9" />
          <div className="leading-tight">
            <div className="font-serif text-base sm:text-lg font-bold tracking-[0.2em] text-imperial-600 dark:text-laurel-400">
              VATES
            </div>
            <div className="hidden sm:block text-[10px] uppercase tracking-widest opacity-65">
              {t.tagline}
            </div>
          </div>
        </div>

        {/* Navigation Tabs */}
        <nav className="flex items-center gap-1 overflow-x-auto" aria-label="Primary navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setTab(item.id)}
                className={`relative inline-flex items-center gap-1.5 rounded-xl px-3 py-2 text-xs sm:text-sm font-medium transition whitespace-nowrap ${
                  active
                    ? "bg-imperial-600 text-white shadow-sm"
                    : "hover:bg-marble-200 dark:hover:bg-obsidian-800"
                }`}
              >
                <span className="hidden md:inline font-serif text-[11px] text-laurel-300 opacity-85">
                  {item.numeral}.
                </span>
                <Icon className="h-4 w-4" />
                <span className="hidden sm:inline">{t[item.key]}</span>
                {item.id === "models" && activeDownloads > 0 && (
                  <span className="rounded-full bg-laurel-400 text-obsidian-950 px-1.5 text-[10px] font-bold">
                    {activeDownloads}
                  </span>
                )}
              </button>
            );
          })}
        </nav>

        {/* Quick Actions */}
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setPaletteOpen(true)}
            className="hidden md:inline-flex items-center gap-1.5 rounded-xl border roman-border px-2.5 py-1.5 text-xs hover:bg-marble-200 dark:hover:bg-obsidian-800"
            title="Command Palette (Ctrl+K)"
          >
            <Command className="h-3.5 w-3.5 text-laurel-500" />
            <span className="font-mono text-[11px]">Ctrl+K</span>
          </button>
          <button
            type="button"
            onClick={toggleLanguage}
            className="rounded-xl border roman-border px-2.5 py-1.5 text-xs font-medium hover:bg-marble-200 dark:hover:bg-obsidian-800"
            title="Switch English / Arabic"
          >
            <span className="inline-flex items-center gap-1">
              <Languages className="h-3.5 w-3.5 text-laurel-500" />
              {lang === "en" ? "AR" : "EN"}
            </span>
          </button>
          <button
            type="button"
            onClick={toggleTheme}
            className="rounded-xl border roman-border p-2 hover:bg-marble-200 dark:hover:bg-obsidian-800"
            aria-label="Toggle theme"
          >
            {theme === "dark" ? (
              <Sun className="h-4 w-4 text-laurel-400" />
            ) : (
              <Moon className="h-4 w-4 text-imperial-600" />
            )}
          </button>
        </div>
      </header>

      {/* Main Content */}
      <div className="flex-1">
        {tab === "chat" && (
          <ChatView
            models={installed}
            loadedModel={loadedModel}
            presets={presets}
            ragDocs={ragDocs}
            t={t}
            onOpenOnboarding={() => setOnboardingOpen(true)}
            onModelLoaded={refreshAll}
            draftInput={draftInput}
            onClearDraft={() => setDraftInput("")}
          />
        )}
        {tab === "models" && (
          <ModelsView
            catalog={catalog}
            installed={installed}
            loadedModel={loadedModel}
            totalSizeBytes={totalSizeBytes}
            modelsDir={modelsDir}
            downloads={downloads}
            t={t}
            onRefresh={refreshAll}
            onJumpToChat={() => setTab("chat")}
          />
        )}
        {tab === "compare" && <CompareView models={installed} t={t} />}
        {tab === "knowledge" && (
          <KnowledgeView
            presets={presets}
            ragDocs={ragDocs}
            t={t}
            onRefresh={refreshAll}
            onUsePromptInChat={(txt) => {
              setDraftInput(txt);
              setTab("chat");
            }}
          />
        )}
        {tab === "system" && (
          <SystemView
            hardware={hardware}
            models={installed}
            settings={settings}
            t={t}
            onSettingsUpdated={(next) => {
              setSettings(next);
              setTheme(next.theme);
              setLang(next.language);
            }}
          />
        )}
      </div>

      <OnboardingModal
        open={onboardingOpen}
        hardware={hardware}
        catalog={catalog}
        t={t}
        onInstall={handleOnboardingInstall}
        onSkip={handleSkipOnboarding}
      />

      <CommandPalette
        open={paletteOpen}
        onClose={() => setPaletteOpen(false)}
        onNavigate={setTab}
        onNewDialogue={() => setTab("chat")}
        onToggleTheme={toggleTheme}
        onToggleLanguage={toggleLanguage}
        theme={theme}
        t={t}
      />
    </div>
  );
}
