"use client";

import { useEffect, useState } from "react";

const states = ["[ready]", "[listening]", "[transcribing]", "[thinking]", "[approval required]"];

export function TerminalMockup() {
  const [index, setIndex] = useState(0);

  useEffect(() => {
    const interval = window.setInterval(() => {
      setIndex((current) => (current + 1) % states.length);
    }, 1800);

    return () => window.clearInterval(interval);
  }, []);

  return (
    <div className="soft-border relative rounded-xl bg-panel p-3 shadow-terminal">
      <div className="rounded-lg border border-white/[0.08] bg-[#080a0c]">
        <div className="flex items-center gap-2 border-b border-white/[0.07] px-4 py-3">
          <span className="h-2.5 w-2.5 rounded-full bg-[#555b60]" />
          <span className="h-2.5 w-2.5 rounded-full bg-[#43484d]" />
          <span className="h-2.5 w-2.5 rounded-full bg-[#34393e]" />
          <span className="ml-3 font-mono text-xs text-muted">vanta / gemini cli</span>
        </div>
        <div className="space-y-5 p-5 font-mono text-sm leading-7 md:p-7">
          <p className="text-muted">Gemini CLI v0.41.2</p>
          <p className="terminal-line text-silver">Create a compact release checklist.</p>
          <div className="rounded-md border border-white/[0.07] bg-white/[0.025] p-4">
            <p className="text-sage">Vanta semantic overlay</p>
            <p className="mt-2 text-white">
              <span className="inline-block transition-opacity duration-300">{states[index]}</span>
            </p>
          </div>
          <p className="text-silver">I’ll check the release assets, verify the install command, and keep the notes concise.</p>
          <p className="text-muted">WriteFile approval requested</p>
          <p className="text-sage">Say “allow once” or “cancel”.</p>
        </div>
      </div>
    </div>
  );
}
