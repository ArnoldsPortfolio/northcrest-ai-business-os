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
        copper: "var(--copper)",
        pine: "var(--pine)",
        line: "var(--line)",
        indigo: { DEFAULT: "var(--indigo)" },
        teal: { DEFAULT: "var(--teal)" },
        danger: "var(--danger)",
        warn: "var(--warn)",
      },
      borderRadius: { "2xl": "1rem", "3xl": "1.5rem" },
      transitionDuration: { DEFAULT: "200ms" },
    },
  },
  plugins: [],
};

export default config;
