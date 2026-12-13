import { fileURLToPath } from 'node:url';
import react from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

const here = (p) => fileURLToPath(new URL(p, import.meta.url));

// DigitalTwin kodu kopyalanmadan ../digitalTwin klasöründen içe aktarılır. digitalTwin'in kendi
// node_modules'u yoktur; react, react-dom ve maplibre-gl yalnızca bu projeden (tek kopya) çözümlenir.
export default defineConfig({
  plugins: [react()],
  resolve: {
    dedupe: ['react', 'react-dom', 'maplibre-gl'],
    alias: {
      '@digitalTwin': here('../digitalTwin'),
    },
  },
  server: {
    port: 5173,
    strictPort: true,
    host: '127.0.0.1',
    fs: { allow: [here('..')] },
  },
  preview: { port: 5173, strictPort: true, host: '127.0.0.1' },
});
