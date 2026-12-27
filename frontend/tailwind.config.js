/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        brand: "#4F46E5",
        ink: "#334155",
      },
    },
  },
  plugins: [],
};
