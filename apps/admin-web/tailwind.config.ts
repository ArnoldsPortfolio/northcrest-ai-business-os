import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: "class",
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./features/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        display: ["Outfit", "ui-sans-serif", "system-ui", "sans-serif"],
        sans: ["Outfit", "ui-sans-serif", "system-ui", "sans-serif"],
      },
      colors: {
        paper: "var(--paper)",
        ink: "var(--ink)",
        muted: "var(--muted)",
        copper: "#6366f1",
        pine: "#2dd4bf",
        line: "var(--line)",
        indigo: { DEFAULT: "#818cf8" },
        teal: { DEFAULT: "#2dd4bf" },
        danger: "#f87171",
        warn: "#fbbf24",
      },
      borderRadius: { "2xl": "1rem", "3xl": "1.5rem" },
      transitionDuration: { DEFAULT: "200ms" },
    },
  },
  plugins: [],
};

export default config;
