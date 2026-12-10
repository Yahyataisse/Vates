import {
  BookOpen,
  GitCompare,
  Languages,
  MessageSquarePlus,
  Moon,
  Search,
  Settings,
  Sparkles,
  Sun,
} from "lucide-react";
import { useEffect, useState } from "react";
import type { TranslationDict } from "../i18n";
import type { NavTab, ThemeMode } from "../types";

interface PaletteAction {
  id: string;
  label: string;
  hint: string;
  icon: any;
  run: () => void;
}

export function CommandPalette({
  open,
  onClose,
  onNavigate,
  onNewDialogue,
  onToggleTheme,
  onToggleLanguage,
  theme,
  t,
}: {
  open: boolean;
  onClose: () => void;
  onNavigate: (tab: NavTab) => void;
  onNewDialogue: () => void;
  onToggleTheme: () => void;
  onToggleLanguage: () => void;
  theme: ThemeMode;
  t: TranslationDict;
}) {
  const [query, setQuery] = useState("");

  useEffect(() => {
    if (open) setQuery("");
  }, [open]);

  if (!open) return null;

  const actions: PaletteAction[] = [
    { id: "new", label: t.newDialogue, hint: "Ctrl+Shift+N", icon: MessageSquarePlus, run: onNewDialogue },
    { id: "chat", label: t.navChat, hint: "I", icon: Sparkles, run: () => onNavigate("chat") },
    { id: "models", label: t.navModels, hint: "II", icon: Search, run: () => onNavigate("models") },
    { id: "compare", label: t.navCompare, hint: "III", icon: GitCompare, run: () => onNavigate("compare") },
    { id: "knowledge", label: t.navKnowledge, hint: "IV", icon: BookOpen, run: () => onNavigate("knowledge") },
    { id: "system", label: t.navSystem, hint: "V", icon: Settings, run: () => onNavigate("system") },
    {
      id: "theme",
      label: theme === "dark" ? "Switch to Roman Marble (Light)" : "Switch to Obsidian Forum (Dark)",
      hint: "Theme",
      icon: theme === "dark" ? Sun : Moon,
      run: onToggleTheme,
    },
    {
      id: "lang",
      label: "Toggle Language (English / العربية)",
      hint: "i18n",
      icon: Languages,
      run: onToggleLanguage,
    },
  ];

  const filtered = actions.filter((a) =>
    a.label.toLowerCase().includes(query.toLowerCase())
  );

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center bg-black/65 backdrop-blur-sm pt-20 p-4"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
    >
      <div
        className="w-full max-w-lg rounded-2xl border border-laurel-500/40 bg-marble-50 dark:bg-obsidian-800 shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2 border-b border-marble-300 dark:border-obsidian-700 px-4 py-3">
          <Search className="h-4 w-4 text-laurel-500" />
          <input
            autoFocus
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={t.commandPalettePlaceholder}
            className="w-full bg-transparent text-sm outline-none"
          />
          <kbd className="rounded bg-marble-200 dark:bg-obsidian-700 px-1.5 py-0.5 text-[10px] font-mono">
            ESC
          </kbd>
        </div>
        <div className="max-h-80 overflow-y-auto p-2 space-y-1">
          {filtered.map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  item.run();
                  onClose();
                }}
                className="w-full flex items-center justify-between rounded-xl px-3 py-2.5 text-sm hover:bg-imperial-600/15 dark:hover:bg-imperial-500/20 transition"
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4 text-laurel-500" />
                  <span>{item.label}</span>
                </span>
                <span className="font-mono text-xs opacity-60">{item.hint}</span>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );
}
