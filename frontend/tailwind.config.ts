import type { Config } from "tailwindcss";

const v = (name: string) => `rgb(var(--${name}) / <alpha-value>)`;

const config: Config = {
  darkMode: "class",
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: v("ink"),
        canvas: v("canvas"),
        surface: v("surface"),
        border: v("border"),
        muted: v("muted"),
        fg: v("fg"),
        amber: v("amber"),
        success: v("success"),
        warning: v("warning"),
        danger: v("danger"),
        info: v("info"),
        slate: v("slate"),
      },
      fontFamily: {
        sans: ["var(--font-inter)", "system-ui", "sans-serif"],
        mono: ["var(--font-mono)", "ui-monospace", "monospace"],
      },
      fontSize: {
        display: ["40px", "48px"],
        h1: ["28px", "34px"],
        h2: ["20px", "26px"],
        body: ["15px", "22px"],
        caption: ["13px", "18px"],
      },
      borderRadius: { card: "16px", input: "12px" },
      boxShadow: {
        soft: "0 1px 2px rgb(11 18 32 / 0.04), 0 4px 16px rgb(11 18 32 / 0.05)",
      },
    },
  },
  plugins: [],
};
export default config;
