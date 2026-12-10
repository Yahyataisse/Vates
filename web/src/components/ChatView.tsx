import {
  Activity,
  BookOpen,
  Download,
  Edit3,
  GitBranch,
  ImagePlus,
  Menu,
  MessageSquarePlus,
  Mic,
  MicOff,
  PanelRight,
  Pin,
  RefreshCw,
  Search,
  Send,
  Sliders,
  Square,
  Trash2,
  Volume2,
  X,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api } from "../api";
import type { TranslationDict } from "../i18n";
import type {
  Citation,
  Conversation,
  GenerationParams,
  InstalledModel,
  LoadedModelInfo,
  Message,
  PromptPreset,
  RagDocument,
} from "../types";
import { MarkdownRenderer } from "./MarkdownRenderer";

export function ChatView({
  models,
  loadedModel,
  presets,
  ragDocs,
  t,
  onOpenOnboarding,
  onModelLoaded,
  draftInput,
  onClearDraft,
}: {
  models: InstalledModel[];
  loadedModel: LoadedModelInfo | null;
  presets: PromptPreset[];
  ragDocs: RagDocument[];
  t: TranslationDict;
  onOpenOnboarding: () => void;
  onModelLoaded: () => void;
  draftInput: string;
  onClearDraft: () => void;
}) {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConv, setActiveConv] = useState<Conversation | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [input, setInput] = useState("");
  const [images, setImages] = useState<string[]>([]);
  const [streaming, setStreaming] = useState(false);
  const [streamBuffer, setStreamBuffer] = useState("");
  const [streamId, setStreamId] = useState<string | null>(null);
  const [liveStats, setLiveStats] = useState<{ tps?: number; tokens?: number }>({});
  const [liveCitations, setLiveCitations] = useState<Citation[]>([]);
  const [sidebarOpen, setSidebarOpen] = useState(true);
  const [paramsOpen, setParamsOpen] = useState(false);
  const [useRag, setUseRag] = useState(false);
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([]);
  const [useMemory, setUseMemory] = useState(true);
  const [editingMsgId, setEditingMsgId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState("");
  const [listening, setListening] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [params, setParams] = useState<GenerationParams>({
    temperature: 0.7,
    top_p: 0.9,
    top_k: 40,
    max_tokens: 1024,
    context_length: 4096,
    repeat_penalty: 1.1,
    seed: null,
  });

  const endRef = useRef<HTMLDivElement | null>(null);
  const recognitionRef = useRef<any>(null);

  const loadConversations = async (q = searchQuery) => {
    const list = await api.conversations(q);
    setConversations(list);
    if (!activeConv && list.length > 0) {
      const full = await api.getConversation(list[0].id);
      setActiveConv(full);
    }
  };

  useEffect(() => {
    loadConversations();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (draftInput) {
      setInput(draftInput);
      onClearDraft();
    }
  }, [draftInput, onClearDraft]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [activeConv?.messages?.length, streamBuffer]);

  const createNewDialogue = async () => {
    const conv = await api.createConversation({
      title: "New Dialogue",
      model_id: loadedModel?.model_id || models[0]?.id || null,
      system_prompt: presets[0]?.system_prompt || "",
    });
    setActiveConv(conv);
    await loadConversations();
  };

  const selectDialogue = async (id: string) => {
    const full = await api.getConversation(id);
    setActiveConv(full);
  };

  const handleDeleteConv = async (id: string) => {
    await api.deleteConversation(id);
    if (activeConv?.id === id) setActiveConv(null);
    await loadConversations();
  };

  const handleRenameConv = async (conv: Conversation) => {
    const nextTitle = window.prompt("Rename dialogue:", conv.title);
    if (!nextTitle || !nextTitle.trim()) return;
    const updated = await api.updateConversation(conv.id, { title: nextTitle.trim() });
    if (activeConv?.id === conv.id) setActiveConv(updated);
    await loadConversations();
  };

  const handlePinConv = async (conv: Conversation) => {
    const updated = await api.updateConversation(conv.id, { pinned: !conv.pinned });
    if (activeConv?.id === conv.id) setActiveConv(updated);
    await loadConversations();
  };

  const handleBranch = async (upToMessageId?: string) => {
    if (!activeConv) return;
    const branched = await api.branchConversation(activeConv.id, upToMessageId);
    setActiveConv(branched);
    await loadConversations();
  };

  const handleExport = (fmt: "markdown" | "json") => {
    if (!activeConv) return;
    window.open(`/api/conversations/${activeConv.id}/export?fmt=${fmt}`, "_blank");
  };

  const handleModelSwitch = async (modelId: string) => {
    if (!activeConv) return;
    const updated = await api.updateConversation(activeConv.id, { model_id: modelId });
    setActiveConv(updated);
    try {
      await api.loadModel(modelId);
      onModelLoaded();
    } catch (e: any) {
      setErrorMsg(e.message);
    }
  };

  const sendMessage = async (opts?: {
    overrideText?: string;
    regenerate?: boolean;
    editMessageId?: string;
  }) => {
    if (streaming) return;
    setErrorMsg(null);

    let conv = activeConv;
    if (!conv) {
      conv = await api.createConversation({
        title: "New Dialogue",
        model_id: loadedModel?.model_id || models[0]?.id || null,
        system_prompt: presets[0]?.system_prompt || "",
      });
      setActiveConv(conv);
    }

    const msgText = (opts?.overrideText ?? input).trim();
    if (!opts?.regenerate && !msgText && images.length === 0) return;

    const currentImages = [...images];
    if (!opts?.overrideText && !opts?.regenerate) {
      setInput("");
      setImages([]);
    }

    // Optimistically show user message
    if (!opts?.regenerate && !opts?.editMessageId) {
      const optimisticUser: Message = {
        id: `temp-${Date.now()}`,
        conversation_id: conv.id,
        role: "user",
        content: msgText,
        images: currentImages,
        stats: {},
        created_at: Date.now() / 1000,
      };
      setActiveConv((prev) =>
        prev ? { ...prev, messages: [...(prev.messages || []), optimisticUser] } : prev
      );
    }

    setStreaming(true);
    setStreamBuffer("");
    setLiveCitations([]);
    setLiveStats({});

    try {
      const resp = await fetch("/api/chat/stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          conversation_id: conv.id,
          message: msgText,
          images: currentImages,
          model_id: conv.model_id || loadedModel?.model_id || models[0]?.id || null,
          system_prompt: conv.system_prompt,
          params,
          rag_doc_ids: selectedDocIds,
          use_rag: useRag,
          use_memory: useMemory,
          regenerate: Boolean(opts?.regenerate),
          edit_message_id: opts?.editMessageId || null,
        }),
      });

      if (!resp.ok || !resp.body) {
        throw new Error(`Stream error (${resp.status})`);
      }

      const reader = resp.body.getReader();
      const decoder = new TextDecoder();
      let buf = "";

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const lines = buf.split("\n\n");
        buf = lines.pop() || "";
        for (const chunk of lines) {
          const line = chunk.trim();
          if (!line.startsWith("data:")) continue;
          const payload = JSON.parse(line.slice(5).trim());
          if (payload.type === "meta") {
            setStreamId(payload.stream_id);
          } else if (payload.type === "citations") {
            setLiveCitations(payload.citations || []);
          } else if (payload.type === "token") {
            setStreamBuffer((prev) => prev + payload.delta);
            setLiveStats({ tokens: payload.tokens, tps: payload.tps });
          } else if (payload.type === "error") {
            setErrorMsg(payload.error);
          } else if (payload.type === "done") {
            onModelLoaded();
          }
        }
      }

      const refreshed = await api.getConversation(conv.id);
      setActiveConv(refreshed);
      await loadConversations();
    } catch (err: any) {
      setErrorMsg(err.message || "Generation failed.");
    } finally {
      setStreaming(false);
      setStreamBuffer("");
      setStreamId(null);
    }
  };

  const handleStop = async () => {
    if (streamId) {
      await api.stopChat(streamId);
    }
  };

  const handleImagePick = (file: File | undefined) => {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === "string") {
        setImages((prev) => [...prev, reader.result as string]);
      }
    };
    reader.readAsDataURL(file);
  };

  const toggleVoiceInput = () => {
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SR) {
      setErrorMsg("Speech recognition is not supported in this browser.");
      return;
    }
    if (listening && recognitionRef.current) {
      recognitionRef.current.stop();
      setListening(false);
      return;
    }
    const rec = new SR();
    rec.lang = document.documentElement.lang === "ar" ? "ar-SA" : "en-US";
    rec.interimResults = false;
    rec.onresult = (ev: any) => {
      const transcript = ev.results?.[0]?.[0]?.transcript || "";
      if (transcript) setInput((prev) => (prev ? `${prev} ${transcript}` : transcript));
    };
    rec.onend = () => setListening(false);
    recognitionRef.current = rec;
    setListening(true);
    rec.start();
  };

  const speakText = (text: string) => {
    if (!("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text.slice(0, 1200));
    window.speechSynthesis.speak(utter);
  };

  const messages = activeConv?.messages || [];
  const estContextTokens = messages.reduce((acc, m) => acc + Math.ceil(m.content.length / 4), 0);
  const contextPct = Math.min(100, Math.round((estContextTokens / params.context_length) * 100));

  return (
    <div className="flex h-[calc(100vh-4rem)] overflow-hidden">
      {/* Left Conversation Sidebar */}
      {sidebarOpen && (
        <aside className="w-72 shrink-0 border-e roman-border bg-marble-200/70 dark:bg-obsidian-800/80 flex flex-col">
          <div className="p-3 space-y-2.5 border-b roman-border">
            <button
              type="button"
              onClick={createNewDialogue}
              className="w-full flex items-center justify-center gap-2 rounded-xl bg-imperial-600 hover:bg-imperial-500 text-white py-2.5 px-3 text-sm font-medium transition shadow-sm"
            >
              <MessageSquarePlus className="h-4 w-4" />
              {t.newDialogue}
            </button>
            <div className="flex items-center gap-2 rounded-xl border roman-border bg-marble-50 dark:bg-obsidian-900 px-3 py-1.5">
              <Search className="h-3.5 w-3.5 opacity-60" />
              <input
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  loadConversations(e.target.value);
                }}
                placeholder={t.searchDialogues}
                className="w-full bg-transparent text-xs outline-none"
              />
            </div>
          </div>

          <div className="flex-1 overflow-y-auto p-2 space-y-1">
            {conversations.map((c) => {
              const isActive = activeConv?.id === c.id;
              return (
                <div
                  key={c.id}
                  onClick={() => selectDialogue(c.id)}
                  role="button"
                  tabIndex={0}
                  onKeyDown={(e) => e.key === "Enter" && selectDialogue(c.id)}
                  className={`group flex items-center justify-between rounded-xl px-3 py-2 text-sm cursor-pointer transition ${
                    isActive
                      ? "bg-imperial-600/15 dark:bg-imperial-500/20 border border-imperial-500/40"
                      : "hover:bg-marble-300/50 dark:hover:bg-obsidian-700/50"
                  }`}
                >
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center gap-1.5 truncate font-medium">
                      {c.pinned && <Pin className="h-3 w-3 shrink-0 text-laurel-500" />}
                      <span className="truncate">{c.title}</span>
                    </div>
                  </div>
                  <div className="hidden group-hover:flex items-center gap-1 ms-1">
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        handlePinConv(c);
                      }}
                      title={t.pin}
                      className="p-1 rounded hover:bg-black/10 dark:hover:bg-white/10"
                    >
                      <Pin className="h-3 w-3" />
                    </button>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleRenameConv(c);
                      }}
                      title={t.rename}
                      className="p-1 rounded hover:bg-black/10 dark:hover:bg-white/10"
                    >
                      <Edit3 className="h-3 w-3" />
                    </button>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        handleDeleteConv(c.id);
                      }}
                      title={t.delete}
                      className="p-1 rounded text-rose-500 hover:bg-rose-500/10"
                    >
                      <Trash2 className="h-3 w-3" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </aside>
      )}

      {/* Center Chat Pane */}
      <main className="flex-1 flex flex-col min-w-0">
        {/* Top Context Bar */}
        <div className="flex items-center justify-between gap-3 border-b roman-border px-4 py-2.5 bg-marble-50/70 dark:bg-obsidian-900/70">
          <div className="flex items-center gap-2 min-w-0">
            <button
              type="button"
              onClick={() => setSidebarOpen((s) => !s)}
              className="rounded-lg p-1.5 hover:bg-marble-200 dark:hover:bg-obsidian-800"
              aria-label="Toggle sidebar"
            >
              <Menu className="h-4 w-4" />
            </button>

            <select
              value={activeConv?.model_id || loadedModel?.model_id || ""}
              onChange={(e) => handleModelSwitch(e.target.value)}
              aria-label="Active Model"
              className="max-w-[230px] rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-800 px-3 py-1.5 text-xs font-medium outline-none"
            >
              {models.length === 0 && <option value="">No models installed</option>}
              {models.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name} ({m.quant})
                </option>
              ))}
            </select>

            {loadedModel && (
              <span className="hidden md:inline-flex items-center gap-1.5 rounded-full bg-emerald-500/10 border border-emerald-500/30 px-2.5 py-0.5 text-[11px] text-emerald-600 dark:text-emerald-300">
                <Activity className="h-3 w-3" />
                {loadedModel.rss_mb} MB RAM · ctx {contextPct}%
              </span>
            )}
          </div>

          <div className="flex items-center gap-1.5">
            {activeConv && (
              <>
                <button
                  type="button"
                  onClick={() => handleBranch()}
                  className="hidden sm:inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs hover:bg-marble-200 dark:hover:bg-obsidian-800"
                >
                  <GitBranch className="h-3.5 w-3.5" /> {t.branch}
                </button>
                <button
                  type="button"
                  onClick={() => handleExport("markdown")}
                  className="hidden sm:inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs hover:bg-marble-200 dark:hover:bg-obsidian-800"
                >
                  <Download className="h-3.5 w-3.5" /> MD
                </button>
                <button
                  type="button"
                  onClick={() => handleExport("json")}
                  className="hidden sm:inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-xs hover:bg-marble-200 dark:hover:bg-obsidian-800"
                >
                  JSON
                </button>
              </>
            )}
            <button
              type="button"
              onClick={() => setParamsOpen((p) => !p)}
              className="inline-flex items-center gap-1 rounded-lg border roman-border px-2.5 py-1 text-xs hover:bg-marble-200 dark:hover:bg-obsidian-800"
            >
              <Sliders className="h-3.5 w-3.5 text-laurel-500" />
              <span className="hidden sm:inline">{t.parameters}</span>
              <PanelRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        {/* Missing model warning banner */}
        {models.length === 0 && (
          <div className="mx-4 mt-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-laurel-500/40 bg-laurel-500/10 px-4 py-2.5 text-sm">
            <span>{t.noModelBanner}</span>
            <button
              type="button"
              onClick={onOpenOnboarding}
              className="rounded-lg bg-imperial-600 px-3 py-1 text-xs font-medium text-white hover:bg-imperial-500"
            >
              {t.openSetup}
            </button>
          </div>
        )}

        {/* Messages Stream */}
        <div className="flex-1 overflow-y-auto px-4 py-6 space-y-5">
          {messages.length === 0 && !streaming && (
            <div className="mx-auto max-w-xl text-center py-14 space-y-4">
              <img src="/logo.svg" alt="Vates" className="mx-auto h-16 w-16 opacity-90" />
              <h2 className="font-serif text-2xl font-bold tracking-wide text-imperial-600 dark:text-laurel-400">
                VATES
              </h2>
              <p className="text-sm opacity-75">
                {t.tagline} · {t.subtitle}
              </p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-2 text-start">
                {[
                  "Explain Stoic philosophy of Marcus Aurelius in 3 practical lessons.",
                  "Write a clean Python async rate limiter with type hints.",
                  "Summarize the benefits of quantized GGUF inference on local hardware.",
                  "Translate 'Knowledge is the light of the mind' into Latin and Arabic.",
                ].map((sample) => (
                  <button
                    key={sample}
                    type="button"
                    onClick={() => setInput(sample)}
                    className="rounded-xl border roman-border bg-marble-50 dark:bg-obsidian-800/80 p-3 text-xs hover:border-laurel-500/60 transition text-start"
                  >
                    {sample}
                  </button>
                ))}
              </div>
            </div>
          )}

          {messages.map((msg, idx) => {
            const isUser = msg.role === "user";
            const isLastAssistant = !isUser && idx === messages.length - 1;
            return (
              <div
                key={msg.id}
                className={`mx-auto max-w-3xl flex flex-col ${isUser ? "items-end" : "items-start"}`}
              >
                <div
                  className={`w-full rounded-2xl px-4 py-3 ${
                    isUser
                      ? "max-w-[85%] bg-imperial-600/15 dark:bg-imperial-500/20 border border-imperial-500/35"
                      : "bg-marble-50 dark:bg-obsidian-800/90 border roman-border"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2 mb-1.5 text-[11px] opacity-70">
                    <span className="font-serif font-semibold tracking-wider uppercase text-laurel-600 dark:text-laurel-400">
                      {isUser ? "Civis" : "Vates"}
                    </span>
                    <div className="flex items-center gap-2">
                      {msg.stats?.tokens_per_second ? (
                        <span className="font-mono">
                          {msg.stats.tokens_per_second} tok/s · {msg.stats.completion_tokens} tok
                        </span>
                      ) : null}
                      {!isUser && (
                        <button
                          type="button"
                          onClick={() => speakText(msg.content)}
                          title={t.readAloud}
                          className="hover:text-laurel-400"
                        >
                          <Volume2 className="h-3.5 w-3.5" />
                        </button>
                      )}
                      {isUser && (
                        <button
                          type="button"
                          onClick={() => {
                            setEditingMsgId(msg.id);
                            setEditDraft(msg.content);
                          }}
                          title={t.edit}
                          className="hover:text-laurel-400"
                        >
                          <Edit3 className="h-3.5 w-3.5" />
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => handleBranch(msg.id)}
                        title={t.branch}
                        className="hover:text-laurel-400"
                      >
                        <GitBranch className="h-3.5 w-3.5" />
                      </button>
                      {isLastAssistant && !streaming && (
                        <button
                          type="button"
                          onClick={() => sendMessage({ regenerate: true })}
                          title={t.regenerate}
                          className="hover:text-laurel-400"
                        >
                          <RefreshCw className="h-3.5 w-3.5" />
                        </button>
                      )}
                    </div>
                  </div>

                  {editingMsgId === msg.id ? (
                    <div className="space-y-2">
                      <textarea
                        value={editDraft}
                        onChange={(e) => setEditDraft(e.target.value)}
                        rows={3}
                        className="w-full rounded-xl border roman-border bg-marble-100 dark:bg-obsidian-900 p-2 text-sm outline-none"
                      />
                      <div className="flex gap-2 justify-end">
                        <button
                          type="button"
                          onClick={() => setEditingMsgId(null)}
                          className="px-3 py-1 text-xs rounded-lg border roman-border"
                        >
                          Cancel
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            const txt = editDraft;
                            setEditingMsgId(null);
                            sendMessage({ overrideText: txt, editMessageId: msg.id });
                          }}
                          className="px-3 py-1 text-xs rounded-lg bg-imperial-600 text-white"
                        >
                          Save & Regenerate
                        </button>
                      </div>
                    </div>
                  ) : (
                    <>
                      {msg.images?.length > 0 && (
                        <div className="flex flex-wrap gap-2 mb-2">
                          {msg.images.map((src, i) => (
                            <img
                              key={i}
                              src={src}
                              alt="Attachment"
                              className="max-h-40 rounded-lg border roman-border"
                            />
                          ))}
                        </div>
                      )}
                      <MarkdownRenderer
                        content={msg.content}
                        copyLabel={t.copyCode}
                        copiedLabel={t.copied}
                      />
                      {msg.stats?.citations && msg.stats.citations.length > 0 && (
                        <div className="mt-3 pt-2 border-t roman-border flex flex-wrap gap-1.5">
                          {msg.stats.citations.map((c, i) => (
                            <span
                              key={`${c.document_id}-${i}`}
                              title={c.excerpt}
                              className="inline-flex items-center gap-1 rounded-md bg-laurel-500/15 px-2 py-0.5 text-[11px] text-laurel-600 dark:text-laurel-300"
                            >
                              <BookOpen className="h-3 w-3" /> [{i + 1}] {c.filename}
                            </span>
                          ))}
                        </div>
                      )}
                    </>
                  )}
                </div>
              </div>
            );
          })}

          {streaming && (
            <div className="mx-auto max-w-3xl">
              <div className="rounded-2xl border border-laurel-500/40 bg-marble-50 dark:bg-obsidian-800/90 px-4 py-3 roman-glow">
                <div className="flex items-center justify-between text-[11px] mb-1.5">
                  <span className="font-serif font-semibold uppercase tracking-wider text-laurel-500">
                    Vates · Streaming
                  </span>
                  <span className="font-mono opacity-80">
                    {liveStats.tps || 0} tok/s · {liveStats.tokens || 0} tok
                  </span>
                </div>
                {liveCitations.length > 0 && (
                  <div className="mb-2 flex flex-wrap gap-1.5">
                    {liveCitations.map((c, i) => (
                      <span
                        key={i}
                        className="rounded-md bg-laurel-500/15 px-2 py-0.5 text-[11px] text-laurel-400"
                      >
                        [{i + 1}] {c.filename}
                      </span>
                    ))}
                  </div>
                )}
                <MarkdownRenderer
                  content={streamBuffer || "_Consulting the local weights…_"}
                  copyLabel={t.copyCode}
                  copiedLabel={t.copied}
                />
              </div>
            </div>
          )}

          {errorMsg && (
            <div className="mx-auto max-w-3xl rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-2.5 text-sm text-rose-500 dark:text-rose-300">
              {errorMsg}
            </div>
          )}

          <div ref={endRef} />
        </div>

        {/* Composer */}
        <div className="border-t roman-border p-3 bg-marble-50/80 dark:bg-obsidian-900/90">
          <div className="mx-auto max-w-3xl space-y-2">
            {images.length > 0 && (
              <div className="flex flex-wrap gap-2">
                {images.map((src, i) => (
                  <div key={i} className="relative">
                    <img src={src} alt="Pending" className="h-14 w-14 rounded-lg object-cover border roman-border" />
                    <button
                      type="button"
                      onClick={() => setImages((prev) => prev.filter((_, idx) => idx !== i))}
                      className="absolute -top-1.5 -end-1.5 rounded-full bg-obsidian-900 text-white p-0.5"
                    >
                      <X className="h-3 w-3" />
                    </button>
                  </div>
                ))}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2 text-xs">
              <button
                type="button"
                onClick={() => setUseRag((r) => !r)}
                className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 transition ${
                  useRag
                    ? "border-laurel-500 bg-laurel-500/15 text-laurel-600 dark:text-laurel-300"
                    : "roman-border opacity-75 hover:opacity-100"
                }`}
              >
                <BookOpen className="h-3.5 w-3.5" />
                {t.ragToggle} ({ragDocs.length})
              </button>
              <button
                type="button"
                onClick={() => setUseMemory((m) => !m)}
                className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1 transition ${
                  useMemory
                    ? "border-imperial-500 bg-imperial-500/15 text-imperial-600 dark:text-imperial-400"
                    : "roman-border opacity-75 hover:opacity-100"
                }`}
              >
                {t.memoryToggle}
              </button>
              {useRag && ragDocs.length > 0 && (
                <select
                  value={selectedDocIds[0] || ""}
                  onChange={(e) => setSelectedDocIds(e.target.value ? [e.target.value] : [])}
                  className="rounded-lg border roman-border bg-marble-100 dark:bg-obsidian-800 px-2 py-1 text-xs"
                >
                  <option value="">All RAG Docs</option>
                  {ragDocs.map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.filename}
                    </option>
                  ))}
                </select>
              )}
            </div>

            <div className="flex items-end gap-2 rounded-2xl border roman-border bg-marble-100 dark:bg-obsidian-800 p-2 focus-within:border-imperial-500">
              <label className="cursor-pointer rounded-xl p-2 hover:bg-marble-200 dark:hover:bg-obsidian-700" title={t.attachImage}>
                <ImagePlus className="h-4 w-4 opacity-75" />
                <input
                  type="file"
                  accept="image/*"
                  className="hidden"
                  onChange={(e) => handleImagePick(e.target.files?.[0])}
                />
              </label>

              <button
                type="button"
                onClick={toggleVoiceInput}
                title={t.voiceInput}
                className={`rounded-xl p-2 hover:bg-marble-200 dark:hover:bg-obsidian-700 ${
                  listening ? "text-rose-500" : "opacity-75"
                }`}
              >
                {listening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
              </button>

              <textarea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    sendMessage();
                  }
                }}
                rows={1}
                placeholder={t.placeholderPrompt}
                className="flex-1 resize-none bg-transparent py-2 text-sm outline-none max-h-40"
              />

              {streaming ? (
                <button
                  type="button"
                  onClick={handleStop}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-rose-600 hover:bg-rose-500 text-white px-4 py-2 text-sm font-medium"
                >
                  <Square className="h-3.5 w-3.5" /> {t.stop}
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => sendMessage()}
                  disabled={models.length === 0}
                  className="inline-flex items-center gap-1.5 rounded-xl bg-imperial-600 hover:bg-imperial-500 disabled:opacity-40 text-white px-4 py-2 text-sm font-medium transition"
                >
                  <Send className="h-3.5 w-3.5" /> {t.send}
                </button>
              )}
            </div>
          </div>
        </div>
      </main>

      {/* Right Parameters & Persona Drawer */}
      {paramsOpen && (
        <aside className="w-80 shrink-0 border-s roman-border bg-marble-200/70 dark:bg-obsidian-800/90 p-4 overflow-y-auto space-y-5">
          <div>
            <h3 className="font-serif text-sm font-semibold uppercase tracking-wider text-laurel-600 dark:text-laurel-400 mb-2">
              {t.persona}
            </h3>
            <select
              value=""
              onChange={async (e) => {
                const p = presets.find((x) => x.id === e.target.value);
                if (!p || !activeConv) return;
                const updated = await api.updateConversation(activeConv.id, {
                  system_prompt: p.system_prompt,
                });
                setActiveConv(updated);
              }}
              className="w-full mb-2 rounded-xl border roman-border bg-marble-50 dark:bg-obsidian-900 px-3 py-2 text-xs"
            >
              <option value="">Apply Persona Preset…</option>
              {presets
                .filter((p) => p.is_system_persona)
                .map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
            </select>
            <textarea
              value={activeConv?.system_prompt || ""}
              onChange={(e) =>
                setActiveConv((prev) =>
                  prev ? { ...prev, system_prompt: e.target.value } : prev
                )
              }
              onBlur={() =>
                activeConv &&
                api.updateConversation(activeConv.id, { system_prompt: activeConv.system_prompt })
              }
              rows={4}
              placeholder="Custom system instructions…"
              className="w-full rounded-xl border roman-border bg-marble-50 dark:bg-obsidian-900 p-2.5 text-xs outline-none"
            />
          </div>

          <div className="roman-divider" />

          <div className="space-y-3">
            <h3 className="font-serif text-sm font-semibold uppercase tracking-wider text-laurel-600 dark:text-laurel-400">
              {t.parameters}
            </h3>

            {(
              [
                ["Temperature", "temperature", 0, 2, 0.05],
                ["Top-P", "top_p", 0, 1, 0.05],
                ["Top-K", "top_k", 0, 200, 1],
                ["Max Tokens", "max_tokens", 64, 8192, 64],
                ["Context Length", "context_length", 512, 32768, 512],
                ["Repeat Penalty", "repeat_penalty", 0.8, 1.8, 0.05],
              ] as const
            ).map(([label, key, min, max, step]) => (
              <div key={key} className="space-y-1">
                <div className="flex justify-between text-xs">
                  <span>{label}</span>
                  <span className="font-mono text-laurel-500">{params[key]}</span>
                </div>
                <input
                  type="range"
                  min={min}
                  max={max}
                  step={step}
                  value={params[key] as number}
                  onChange={(e) =>
                    setParams((prev) => ({
                      ...prev,
                      [key]: Number(e.target.value),
                    }))
                  }
                  className="w-full accent-imperial-500"
                />
              </div>
            ))}

            <div className="space-y-1">
              <label className="text-xs">Seed (optional)</label>
              <input
                type="number"
                value={params.seed ?? ""}
                onChange={(e) =>
                  setParams((prev) => ({
                    ...prev,
                    seed: e.target.value ? Number(e.target.value) : null,
                  }))
                }
                placeholder="Random"
                className="w-full rounded-xl border roman-border bg-marble-50 dark:bg-obsidian-900 px-3 py-1.5 text-xs font-mono"
              />
            </div>
          </div>
        </aside>
      )}
    </div>
  );
}
