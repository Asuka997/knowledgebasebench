import { defineConfig } from 'astro/config';
import mdx from '@astrojs/mdx';
import sitemap from '@astrojs/sitemap';

// Static output on purpose. Everything on this site is a published
// measurement, so there is nothing to render per-request — and a plain HTML
// document is the cheapest thing for a crawler or a retrieval system to read.
export default defineConfig({
  site: 'https://knowledgebasebench.com',
  output: 'static',
  integrations: [mdx(), sitemap()],
  build: {
    inlineStylesheets: 'auto',
  },
  markdown: {
    shikiConfig: { theme: 'github-light' },
  },
});
