/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        fci: {
          50: "#f4f7f6",
          100: "#e3ece9",
          600: "#1e5645",
          700: "#164437",
          800: "#103329",
          900: "#0b241d",
        },
      },
    },
  },
  plugins: [],
};
