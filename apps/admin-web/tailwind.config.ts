import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./features/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        display: ["var(--font-ui)"],
        sans: ["var(--font-ui)"],
        serif: ["ui-serif", "New York", "Georgia", "serif"],
      },
      colors: {
        paper: "rgb(var(--bg) / <alpha-value>)",
        ink: "rgb(var(--fg) / <alpha-value>)",
        muted: "rgb(var(--muted) / <alpha-value>)",
        copper: "rgb(var(--fg) / <alpha-value>)",
        pine: "rgb(var(--fg) / <alpha-value>)",
        accent: "rgb(var(--accent) / <alpha-value>)",
        "accent-strong": "rgb(var(--accent-strong) / <alpha-value>)",
        line: "var(--line)",
      },
      borderRadius: { "2xl": "1.25rem", "3xl": "1.75rem" },
      transitionDuration: { DEFAULT: "200ms" },
    },
  },
  plugins: [],
};

export default config;
