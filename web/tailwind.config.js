/** @type {import('tailwindcss').Config} */
export default {
  darkMode: "class",
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        serif: ['"Cinzel"', '"Cormorant Garamond"', "Georgia", "serif"],
        sans: ['"Inter"', "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "ui-monospace", "monospace"],
      },
      colors: {
        marble: {
          50: "#FAF8F3",
          100: "#F7F4EC",
          200: "#EFEAE0",
          300: "#E0D8C8",
        },
        obsidian: {
          950: "#0D0C11",
          900: "#111015",
          800: "#191722",
          700: "#242130",
        },
        imperial: {
          400: "#B06CC8",
          500: "#8A3FA0",
          600: "#6B2D7B",
          700: "#52205F",
        },
        laurel: {
          300: "#F0D175",
          400: "#E0B84C",
          500: "#C59B27",
          600: "#9E7817",
        },
      },
    },
  },
  plugins: [],
};
