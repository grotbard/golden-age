/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        ink: { DEFAULT: '#1B1A17', soft: '#57534A' },
        paper: '#FFFFFF',
        wash: '#F4F2EC',
        line: '#D9D5CA',
        // The identity colour. Never used for a verdict.
        gold: { DEFAULT: '#E2B13C', deep: '#7A5A00' },
        // Blue/orange rather than green/red: readable with colour blindness,
        // and it does not imply that a law is right or wrong.
        match: { DEFAULT: '#175A8C', light: '#E0EDF7' },
        clash: { DEFAULT: '#A34310', light: '#FBE8DD' },
      },
      fontFamily: {
        // The site speaks in sans; words quoted from the law are in serif.
        sans: ['"IBM Plex Sans Hebrew"', 'system-ui', 'sans-serif'],
        law: ['"Frank Ruhl Libre"', 'David', 'serif'],
      },
      fontSize: {
        display: ['clamp(2rem, 5.2vw, 3.5rem)', { lineHeight: '1.08', fontWeight: '700' }],
        title: ['clamp(1.75rem, 3.6vw, 2.5rem)', { lineHeight: '1.15', fontWeight: '700' }],
        heading: ['1.5rem', { lineHeight: '1.25', fontWeight: '600' }],
      },
    },
  },
  plugins: [],
}
