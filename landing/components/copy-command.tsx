"use client";

import { useState } from "react";

export function CopyCommand({ command }: { command: string }) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    await navigator.clipboard.writeText(command);
    setCopied(true);
    window.setTimeout(() => setCopied(false), 1400);
  }

  return (
    <div className="flex flex-col gap-3 rounded-lg border border-white/[0.09] bg-[#0b0d0f] p-3 sm:flex-row sm:items-center">
      <code className="min-w-0 flex-1 overflow-x-auto whitespace-nowrap px-2 py-2 font-mono text-sm text-silver">
        {command}
      </code>
      <button
        type="button"
        onClick={copy}
        className="rounded-md bg-mist px-4 py-2 text-sm font-medium text-ink transition hover:bg-white"
      >
        {copied ? "Copied" : "Copy"}
      </button>
    </div>
  );
}
