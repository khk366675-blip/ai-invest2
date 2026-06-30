import type { Config } from "tailwindcss";

const config: Config = {
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}", "./lib/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        panel: "#111827",
        panelSoft: "#172033",
        borderSoft: "rgba(148, 163, 184, 0.18)",
      },
      boxShadow: {
        glow: "0 0 0 1px rgba(148, 163, 184, 0.12), 0 24px 80px rgba(0,0,0,0.28)",
      },
    },
  },
  plugins: [],
};

export default config;
