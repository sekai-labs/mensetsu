import { defineConfig } from 'astro/config';
import starlight from '@astrojs/starlight';
import mermaid from 'astro-mermaid';
import tailwindcss from '@tailwindcss/vite';

const site = process.env.PUBLIC_SITE_URL || 'http://localhost:9090';

export default defineConfig({
  site,
  output: 'static',
  trailingSlash: 'always',
  compressHTML: true,
  server: {
    host: '0.0.0.0',
    port: 3000,
  },
  integrations: [
    mermaid({
      theme: 'neutral',
      autoTheme: true,
    }),
    starlight({
      title: 'Mensetsu',
      description: 'Guides for installing, operating, and using Mensetsu.',
      disable404Route: true,
      head: [
        {
          tag: 'link',
          attrs: { rel: 'preconnect', href: 'https://fonts.googleapis.com' },
        },
        {
          tag: 'link',
          attrs: { rel: 'preconnect', href: 'https://fonts.gstatic.com', crossorigin: true },
        },
        {
          tag: 'link',
          attrs: {
            rel: 'stylesheet',
            href: 'https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@500;600&family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap',
          },
        },
      ],
      customCss: ['./src/styles/docs.css'],
      components: {
        Header: './src/components/docs/StarlightHeader.astro',
        Footer: './src/components/docs/StarlightFooter.astro',
      },
      sidebar: [
        {
          label: 'For candidates',
          items: [
            { label: 'Start here', slug: 'docs' },
            { label: 'Prepare an interview', slug: 'docs/prepare' },
            { label: 'Review your results', slug: 'docs/results' },
            { label: 'Account and privacy', slug: 'docs/account' },
          ],
        },
        {
          label: 'Self-hosting & privacy',
          items: [
            { label: 'Run your own instance', slug: 'docs/setup' },
            { label: 'Sign-in & accounts', slug: 'docs/auth' },
            { label: 'Privacy & source trust', slug: 'docs/security' },
            { label: 'Operate & back up', slug: 'docs/operations' },
            { label: 'Usage & limits', slug: 'docs/metrics' },
          ],
        },
        {
          label: 'For developers',
          collapsed: true,
          items: [
            { label: 'Contributing & development', slug: 'docs/contributing' },
            { label: 'System architecture', slug: 'docs/architecture' },
            { label: 'Workflows & pipelines', slug: 'docs/workflows' },
            { label: 'API reference', slug: 'docs/api-reference' },
            { label: 'Database & storage', slug: 'docs/database' },
          ],
        },
      ],
    }),
  ],
  vite: {
    plugins: [tailwindcss()],
  },
});
