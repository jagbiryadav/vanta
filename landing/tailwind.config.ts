import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./app/**/*.{ts,tsx}",
    "./components/**/*.{ts,tsx}"
  ],
  theme: {
    extend: {
      colors: {
        ink: "#070809",
        graphite: "#111315",
        panel: "#171a1d",
        line: "#292d31",
        mist: "#eef0ed",
        muted: "#9da3a8",
        silver: "#c9cece",
        sage: "#9aa79b"
      },
      fontFamily: {
        sans: ["var(--font-geist-sans)", "Inter", "system-ui", "sans-serif"],
        mono: ["var(--font-geist-mono)", "SFMono-Regular", "Consolas", "monospace"]
      },
      boxShadow: {
        terminal: "0 40px 120px rgba(0, 0, 0, 0.38)"
      }
    }
  },
  plugins: []
};

export default config;
