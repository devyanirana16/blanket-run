import { defineConfig } from 'vite';

const proxy = { '/api': process.env.BLANKET_LOCAL_API || 'http://127.0.0.1:8792' };
export default defineConfig({ esbuild: { jsx: 'automatic' }, server: { proxy }, preview: { proxy } });
