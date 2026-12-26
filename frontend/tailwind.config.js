/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: '#1C2430',
        paper: '#F6F7F5',
        line: '#D5DAD6',
        brand: { DEFAULT: '#7A5A00', light: '#F3E7BF' },
        // Blue/orange rather than green/red: readable with colour blindness,
        // and it does not imply that a law is right or wrong.
        match: { DEFAULT: '#175A8C', light: '#DCEBF6' },
        clash: { DEFAULT: '#A34310', light: '#FBE6DA' },
      },
      fontFamily: {
        sans: ['Heebo', 'system-ui', 'sans-serif'],
        display: ['Frank Ruhl Libre', 'Heebo', 'serif'],
      },
    },
  },
  plugins: [],
}
