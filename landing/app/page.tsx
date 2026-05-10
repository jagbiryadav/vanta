import { CopyCommand } from "@/components/copy-command";
import { LandingMotion } from "@/components/landing-motion";
import { TerminalMockup } from "@/components/terminal-mockup";

const features = [
  {
    title: "Voice interaction",
    text: "Speak into a persistent Gemini CLI session without losing the native terminal experience."
  },
  {
    title: "Semantic narration",
    text: "Vanta translates activity into concise speech instead of reading terminal chrome or raw tool logs."
  },
  {
    title: "Interruptible flow",
    text: "Stop speech, narration, or generation naturally when the conversation changes direction."
  },
  {
    title: "Gemini CLI native",
    text: "Prompts are injected into Gemini CLI while its rendering, context, and approvals stay intact."
  },
  {
    title: "Approval aware",
    text: "Shell and file approval states are detected and surfaced as simple interaction moments."
  },
  {
    title: "Local speech pipeline",
    text: "faster-whisper, OpenWakeWord, and Piper keep the core voice loop local-first."
  }
];

const limitations = [
  "Windows-first alpha release.",
  "Wake-word model is transitional; push-to-talk is recommended.",
  "First launch downloads local speech assets and can take several minutes.",
  "Gemini auth, sandboxing, and tool permissions remain controlled by Gemini CLI."
];

export default function Home() {
  return (
    <main className="min-h-screen overflow-hidden bg-ink text-mist">
      <LandingMotion />
      <div className="grain" />
      <nav className="mx-auto flex max-w-7xl items-center justify-between px-6 py-6 md:px-10">
        <a href="#top" className="font-mono text-sm uppercase tracking-[0.24em] text-mist">
          Vanta
        </a>
        <div className="hidden items-center gap-8 text-sm text-muted md:flex">
          <a href="#features" className="transition hover:text-mist">Features</a>
          <a href="#demo" className="transition hover:text-mist">Demo</a>
          <a href="#install" className="transition hover:text-mist">Install</a>
          <a href="#open-source" className="transition hover:text-mist">Open source</a>
        </div>
        <a
          href="https://github.com/jagbiryadav/vanta"
          className="rounded-full border border-white/12 px-4 py-2 text-sm text-silver transition hover:border-white/24 hover:text-white"
        >
          GitHub
        </a>
      </nav>

      <section id="top" className="mx-auto grid max-w-7xl gap-12 px-6 pb-24 pt-16 md:px-10 lg:grid-cols-[0.92fr_1.08fr] lg:items-center lg:pb-32 lg:pt-24">
        <div className="reveal">
          <p className="mb-6 font-mono text-xs uppercase tracking-[0.28em] text-sage">
            Open-source alpha for Gemini CLI
          </p>
          <h1 className="max-w-4xl text-balance text-5xl font-medium leading-[0.98] tracking-[-0.04em] text-white md:text-7xl">
            Voice-native AI terminal.
          </h1>
          <p className="mt-8 max-w-2xl text-balance text-lg leading-8 text-muted md:text-xl">
            Vanta adds a local voice layer to Gemini CLI: push-to-talk input, semantic narration, interruption-aware conversation, and terminal-native overlays without replacing the CLI you already use.
          </p>
          <div className="mt-10 flex flex-col gap-3 sm:flex-row">
            <a
              href="https://github.com/jagbiryadav/vanta/releases/tag/v0.1-alpha"
              className="rounded-full bg-mist px-5 py-3 text-center text-sm font-medium text-ink transition hover:bg-white"
            >
              Download Alpha
            </a>
            <a
              href="https://github.com/jagbiryadav/vanta"
              className="rounded-full border border-white/12 px-5 py-3 text-center text-sm font-medium text-silver transition hover:border-white/24 hover:text-white"
            >
              View on GitHub
            </a>
            <a
              href="#demo"
              className="rounded-full px-5 py-3 text-center text-sm font-medium text-muted transition hover:text-white"
            >
              Watch Demo
            </a>
          </div>
        </div>
        <div className="reveal">
          <TerminalMockup />
        </div>
      </section>

      <section id="features" className="border-y border-white/[0.07] bg-white/[0.025]">
        <div className="mx-auto max-w-7xl px-6 py-24 md:px-10">
          <div className="reveal max-w-2xl">
            <p className="font-mono text-xs uppercase tracking-[0.24em] text-sage">Capabilities</p>
            <h2 className="mt-5 text-3xl font-medium tracking-[-0.03em] text-white md:text-5xl">
              Built for conversational terminal workflows.
            </h2>
          </div>
          <div className="mt-12 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
            {features.map((feature) => (
              <article key={feature.title} className="reveal soft-border rounded-lg bg-graphite/60 p-6">
                <h3 className="text-base font-medium text-white">{feature.title}</h3>
                <p className="mt-3 leading-7 text-muted">{feature.text}</p>
              </article>
            ))}
          </div>
        </div>
      </section>

      <section id="demo" className="mx-auto max-w-7xl px-6 py-24 md:px-10">
        <div className="reveal grid gap-12 lg:grid-cols-[0.8fr_1.2fr] lg:items-center">
          <div>
            <p className="font-mono text-xs uppercase tracking-[0.24em] text-sage">Demo-ready</p>
            <h2 className="mt-5 text-3xl font-medium tracking-[-0.03em] text-white md:text-5xl">
              Terminal visuals first. Speech becomes semantic.
            </h2>
            <p className="mt-6 leading-8 text-muted">
              Vanta keeps Gemini CLI visually intact while a semantic parser filters PTY output for speech. It avoids code, quota text, redraw noise, and raw tool internals.
            </p>
          </div>
          <div className="soft-border rounded-lg bg-panel p-4 shadow-terminal">
            <div className="aspect-video rounded-md border border-white/[0.08] bg-[#090b0d] p-5 font-mono text-sm text-silver">
              <p className="text-muted">demo placeholder</p>
              <p className="mt-10 terminal-line">vanta --push-to-talk</p>
              <p className="mt-6 text-sage">[listening]</p>
              <p className="mt-3">"Create a small login page and open it."</p>
              <p className="mt-6 text-sage">[approval required]</p>
              <p className="mt-3 text-muted">Say "allow once" or "cancel".</p>
            </div>
          </div>
        </div>
      </section>

      <section id="install" className="border-y border-white/[0.07] bg-white/[0.025]">
        <div className="mx-auto max-w-7xl px-6 py-24 md:px-10">
          <div className="reveal mx-auto max-w-3xl text-center">
            <p className="font-mono text-xs uppercase tracking-[0.24em] text-sage">Install</p>
            <h2 className="mt-5 text-3xl font-medium tracking-[-0.03em] text-white md:text-5xl">
              One command, then run Vanta.
            </h2>
            <p className="mt-6 leading-8 text-muted">
              The installer prepares the runtime, configures PATH, and launches the quiet first-time setup flow.
            </p>
          </div>
          <div className="reveal mx-auto mt-10 max-w-3xl">
            <CopyCommand command="iwr https://vanta.run/install.ps1 | iex" />
            <div className="mt-4 grid gap-3 text-sm text-muted sm:grid-cols-3">
              <code className="rounded-md border border-white/[0.08] bg-black/20 px-3 py-3">vanta</code>
              <code className="rounded-md border border-white/[0.08] bg-black/20 px-3 py-3">vanta --push-to-talk</code>
              <code className="rounded-md border border-white/[0.08] bg-black/20 px-3 py-3">vanta doctor</code>
            </div>
            <p className="mt-5 text-sm leading-6 text-muted">
              Portable ZIP builds are available from the GitHub release for users who prefer an extracted folder workflow.
            </p>
          </div>
        </div>
      </section>

      <section id="open-source" className="mx-auto grid max-w-7xl gap-8 px-6 py-24 md:px-10 lg:grid-cols-2">
        <div className="reveal soft-border rounded-lg bg-panel p-8">
          <p className="font-mono text-xs uppercase tracking-[0.24em] text-sage">Open source</p>
          <h2 className="mt-5 text-3xl font-medium tracking-[-0.03em] text-white">
            MIT licensed alpha.
          </h2>
          <p className="mt-5 leading-8 text-muted">
            Vanta is built in public for developers who want voice-native terminal workflows without a heavy GUI layer.
          </p>
          <a
            href="https://github.com/jagbiryadav/vanta"
            className="mt-8 inline-flex rounded-full border border-white/12 px-5 py-3 text-sm font-medium text-silver transition hover:border-white/24 hover:text-white"
          >
            Star on GitHub
          </a>
        </div>
        <div className="reveal soft-border rounded-lg bg-panel p-8">
          <p className="font-mono text-xs uppercase tracking-[0.24em] text-sage">Limitations</p>
          <h2 className="mt-5 text-3xl font-medium tracking-[-0.03em] text-white">
            Honest alpha boundaries.
          </h2>
          <ul className="mt-6 space-y-4 text-muted">
            {limitations.map((item) => (
              <li key={item} className="flex gap-3 leading-7">
                <span className="mt-3 h-px w-5 shrink-0 bg-sage/70" />
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <footer className="border-t border-white/[0.07] px-6 py-10 md:px-10">
        <div className="mx-auto flex max-w-7xl flex-col justify-between gap-6 text-sm text-muted md:flex-row md:items-center">
          <p>Vanta - voice-native AI terminal environment.</p>
          <div className="flex flex-wrap gap-5">
            <a href="https://github.com/jagbiryadav/vanta" className="hover:text-white">GitHub</a>
            <a href="https://github.com/jagbiryadav/vanta/releases" className="hover:text-white">Releases</a>
            <a href="https://github.com/jagbiryadav/vanta#readme" className="hover:text-white">Docs</a>
            <a href="https://github.com/jagbiryadav/vanta/blob/main/LICENSE" className="hover:text-white">License</a>
            <a href="mailto:hello@vanta.run" className="hover:text-white">Contact</a>
          </div>
        </div>
      </footer>
    </main>
  );
}
