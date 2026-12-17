import daisyui from 'daisyui'

/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: { extend: {} },
  plugins: [daisyui],
  daisyui: {
    themes: [
      {
        dark: {
          "primary": "#a855f7",
          "secondary": "#ec4899",
          "accent": "#f97316",
          "neutral": "#1a1a2e",
          "base-100": "#0a0a0a",
          "base-200": "#111111",
          "base-300": "#1a1a1a",
          "base-content": "#f4f4f5",
          "info": "#38bdf8",
          "success": "#4ade80",
          "warning": "#fbbf24",
          "error": "#f87171",
          "--rounded-box": "1rem",
          "--rounded-btn": "0.75rem",
        },
      },
      {
        light: {
          "primary": "#7c3aed",
          "secondary": "#db2777",
          "accent": "#ea580c",
          "neutral": "#e5e5e5",
          "base-100": "#ffffff",
          "base-200": "#f5f5f5",
          "base-300": "#e5e5e5",
          "base-content": "#18181b",
          "info": "#0ea5e9",
          "success": "#22c55e",
          "warning": "#f59e0b",
          "error": "#ef4444",
          "--rounded-box": "1rem",
          "--rounded-btn": "0.75rem",
        },
      },
    ],
  },
}
