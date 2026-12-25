/** @type {import('tailwindcss').Config} */
// Design tokens shared with Quasar (see quasar.config.js > framework.config.brand).
export default {
  content: ['./index.html', './src/**/*.{vue,js}'],
  prefix: 'tw-',
  corePlugins: {
    // Quasar ships its own base styles; Tailwind's reset would fight them.
    preflight: false
  },
  theme: {
    extend: {
      colors: {
        brand: {
          50: '#eef4ff',
          100: '#dbe6fe',
          200: '#bfd3fe',
          300: '#93b4fd',
          400: '#608bfa',
          500: '#3b65f5',
          600: '#2547ea',
          700: '#1d35d7',
          800: '#1e2eae',
          900: '#1e2d89'
        },
        ink: {
          900: '#0b1220', // sidebar
          800: '#111a2e',
          700: '#1b2740',
          600: '#2a3753'
        }
      },
      fontFamily: {
        sans: ['Roboto', '-apple-system', 'Segoe UI', 'sans-serif']
      },
      borderRadius: {
        card: '14px',
        control: '10px'
      },
      boxShadow: {
        // Elevation scale: card < raised < overlay
        card: '0 1px 2px rgba(16,24,40,0.05), 0 1px 3px rgba(16,24,40,0.08)',
        raised: '0 10px 24px -6px rgba(16,24,40,0.14), 0 4px 8px -4px rgba(16,24,40,0.08)',
        overlay: '0 24px 48px -12px rgba(16,24,40,0.25)',
        // Inner highlight that gives icon tiles a slight 3D bevel
        bevel: 'inset 0 1px 0 rgba(255,255,255,0.35), inset 0 -2px 0 rgba(0,0,0,0.12)'
      }
    }
  },
  plugins: []
}
