import { Check, Copy } from "lucide-react";
import React, { useState } from "react";
import ReactMarkdown from "react-markdown";
import rehypeHighlight from "rehype-highlight";
import rehypeKatex from "rehype-katex";
import remarkGfm from "remark-gfm";
import remarkMath from "remark-math";

function CodeBlock({
  className,
  children,
  copyLabel,
  copiedLabel,
  ...props
}: React.HTMLAttributes<HTMLElement> & {
  copyLabel: string;
  copiedLabel: string;
}) {
  const [copied, setCopied] = useState(false);
  const rawText = String(children ?? "").replace(/\n$/, "");
  const isBlock = Boolean(className?.includes("language-")) || rawText.includes("\n");

  if (!isBlock) {
    return (
      <code className={className} {...props}>
        {children}
      </code>
    );
  }

  const lang = className?.replace(/.*language-/, "") || "code";

  const onCopy = async () => {
    try {
      await navigator.clipboard.writeText(rawText);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      /* ignore */
    }
  };

  return (
    <div className="my-3 overflow-hidden rounded-xl border border-obsidian-700/70 bg-obsidian-950">
      <div className="flex items-center justify-between border-b border-obsidian-700/60 bg-obsidian-900/90 px-3 py-1.5 text-xs text-marble-300">
        <span className="font-mono uppercase tracking-wider text-laurel-400">{lang}</span>
        <button
          type="button"
          onClick={onCopy}
          className="inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs text-marble-200 hover:bg-obsidian-700/80 transition"
          aria-label={copyLabel}
        >
          {copied ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
          <span>{copied ? copiedLabel : copyLabel}</span>
        </button>
      </div>
      <pre className="!my-0 !rounded-none">
        <code className={className} {...props}>
          {children}
        </code>
      </pre>
    </div>
  );
}

export function MarkdownRenderer({
  content,
  copyLabel = "Copy",
  copiedLabel = "Copied",
}: {
  content: string;
  copyLabel?: string;
  copiedLabel?: string;
}) {
  return (
    <div className="vates-prose prose-sm max-w-none break-words leading-relaxed">
      <ReactMarkdown
        remarkPlugins={[remarkGfm, remarkMath]}
        rehypePlugins={[rehypeKatex, rehypeHighlight]}
        components={{
          code: (props) => (
            <CodeBlock {...props} copyLabel={copyLabel} copiedLabel={copiedLabel} />
          ),
          table: ({ children }) => (
            <div className="my-3 overflow-x-auto rounded-lg border border-marble-300 dark:border-obsidian-700">
              <table className="w-full border-collapse text-left text-sm">{children}</table>
            </div>
          ),
          th: ({ children }) => (
            <th className="border-b border-marble-300 dark:border-obsidian-700 bg-marble-200/70 dark:bg-obsidian-800 px-3 py-2 font-semibold">
              {children}
            </th>
          ),
          td: ({ children }) => (
            <td className="border-b border-marble-300/60 dark:border-obsidian-700/60 px-3 py-2">
              {children}
            </td>
          ),
          a: ({ href, children }) => (
            <a
              href={href}
              target="_blank"
              rel="noreferrer"
              className="text-imperial-600 dark:text-laurel-400 underline underline-offset-2"
            >
              {children}
            </a>
          ),
        }}
      >
        {content}
      </ReactMarkdown>
    </div>
  );
}
