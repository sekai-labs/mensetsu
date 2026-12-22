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
          label: 'Get started',
          items: [
            { label: 'Overview', slug: 'docs' },
            { label: 'Install and configure', slug: 'docs/setup' },
          ],
        },
        {
          label: 'Using Mensetsu',
          items: [
            { label: 'Prepare an interview', slug: 'docs/prepare' },
            { label: 'Review results', slug: 'docs/results' },
            { label: 'Account and profile', slug: 'docs/account' },
          ],
        },
        {
          label: 'Operations',
          items: [
            { label: 'Operate and maintain', slug: 'docs/operations' },
            { label: 'Authentication and OAuth', slug: 'docs/auth' },
            { label: 'Metrics and usage', slug: 'docs/metrics' },
            { label: 'Security boundaries', slug: 'docs/security' },
          ],
        },
        {
          label: 'Architecture & development',
          items: [
            { label: 'System architecture', slug: 'docs/architecture' },
            { label: 'API reference', slug: 'docs/api-reference' },
            { label: 'Database and storage', slug: 'docs/database' },
            { label: 'Workflows and pipelines', slug: 'docs/workflows' },
            { label: 'Modules', slug: 'docs/modules' },
            { label: 'Contributing', slug: 'docs/contributing' },
          ],
        },
      ],
    }),
  ],
  vite: {
    plugins: [tailwindcss()],
  },
});
