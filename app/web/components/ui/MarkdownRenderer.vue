<script setup lang="ts">
import { computed } from 'vue'
import { renderMarkdown } from '~/features/interviews/utils/markdown.util'

interface Props {
  content?: string | null
  dense?: boolean
}

const props = withDefaults(defineProps<Props>(), {
  content: '',
  dense: false,
})

/**
 * Sanitized HTML produced from the `content` prop by the shared Markdown
 * renderer.
 */
const renderedHtml = computed(() => renderMarkdown(props.content))
</script>

<template>
  <div
    class="markdown-content"
    :class="{ 'dense-markdown': dense }"
    v-html="renderedHtml"
  />
</template>

<style scoped>
.markdown-content {
  font-family: "IBM Plex Sans", ui-sans-serif, system-ui, sans-serif;
  color: var(--ink-secondary, #b1bac4);
  line-height: 1.65;
}

.markdown-content :deep(h1) {
  font-size: 1.25rem;
  font-weight: 650;
  letter-spacing: -0.02em;
  color: var(--ink-primary, #e6edf3);
  margin: 1.5rem 0 0.75rem;
}

.markdown-content :deep(h2) {
  font-size: 1.0625rem;
  font-weight: 650;
  letter-spacing: -0.015em;
  color: var(--ink-primary, #e6edf3);
  margin: 1.35rem 0 0.65rem;
  padding-bottom: 0.4rem;
  border-bottom: 1px solid var(--border-hairline, #252a34);
}

.markdown-content :deep(h3) {
  font-size: 0.9375rem;
  font-weight: 600;
  color: var(--ink-primary, #e6edf3);
  margin: 1.1rem 0 0.5rem;
}

.markdown-content :deep(h4),
.markdown-content :deep(h5),
.markdown-content :deep(h6) {
  font: 600 0.72rem/1.4 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-muted, #8b949e);
  margin: 0.9rem 0 0.4rem;
}

.markdown-content :deep(p) {
  font-size: 0.875rem;
  line-height: 1.65;
  margin-bottom: 0.85rem;
  color: var(--ink-secondary, #b1bac4);
}

.markdown-content :deep(ul) {
  list-style: disc outside;
  padding-left: 1.25rem;
  margin-bottom: 0.85rem;
  display: grid;
  gap: 0.3rem;
  font-size: 0.875rem;
  color: var(--ink-secondary, #b1bac4);
}

.markdown-content :deep(ol) {
  list-style: decimal outside;
  padding-left: 1.25rem;
  margin-bottom: 0.85rem;
  display: grid;
  gap: 0.3rem;
  font-size: 0.875rem;
  color: var(--ink-secondary, #b1bac4);
}

.markdown-content :deep(li) {
  line-height: 1.6;
}

.markdown-content :deep(blockquote) {
  border-left: 1px solid var(--accent-teal, #2dd4bf);
  padding: 0.45rem 0.85rem;
  margin: 0.85rem 0;
  background: var(--bg-panel, #14171c);
  font-size: 0.84rem;
  color: var(--ink-secondary, #b1bac4);
}

.markdown-content :deep(pre) {
  margin: 0.9rem 0;
  padding: 0.85rem 1rem;
  border-radius: 3px;
  background: var(--bg-terminal, #0b0d11);
  color: var(--ink-primary, #e6edf3);
  font-family: "JetBrains Mono", ui-monospace, monospace;
  font-size: 0.78rem;
  line-height: 1.55;
  overflow-x: auto;
  border: 1px solid var(--border-hairline, #252a34);
}

.markdown-content :deep(code) {
  font-family: "JetBrains Mono", ui-monospace, monospace;
  font-size: 0.78rem;
  padding: 0.1rem 0.35rem;
  border-radius: 2px;
  background: var(--bg-elevated, #1b1f26);
  color: var(--accent-teal, #2dd4bf);
  border: 1px solid var(--border-hairline, #252a34);
}

.markdown-content :deep(pre code) {
  padding: 0;
  background: transparent;
  color: inherit;
  border: 0;
}

.markdown-content :deep(table) {
  width: 100%;
  text-align: left;
  border-collapse: collapse;
  margin: 0.9rem 0;
  font-size: 0.8rem;
}

.markdown-content :deep(th) {
  border-bottom: 1px solid var(--border-strong, #363e4d);
  font-weight: 600;
  padding: 0.5rem 0.6rem;
  background: var(--bg-elevated, #1b1f26);
  color: var(--ink-primary, #e6edf3);
}

.markdown-content :deep(td) {
  border-bottom: 1px solid var(--border-hairline, #252a34);
  padding: 0.5rem 0.6rem;
  color: var(--ink-secondary, #b1bac4);
}

.markdown-content :deep(hr) {
  margin: 1.25rem 0;
  border: 0;
  border-top: 1px solid var(--border-hairline, #252a34);
}

.markdown-content :deep(a) {
  color: var(--accent-teal, #2dd4bf);
  text-decoration: underline;
  text-underline-offset: 3px;
  font-weight: 500;
}

.markdown-content :deep(a:hover) {
  color: var(--accent-teal-hover, #26bfa9);
}

.markdown-content :deep(strong) {
  font-weight: 600;
  color: var(--ink-primary, #e6edf3);
}

.dense-markdown :deep(h1),
.dense-markdown :deep(h2),
.dense-markdown :deep(h3) {
  font-size: 0.82rem;
  margin: 0.6rem 0 0.35rem;
}

.dense-markdown :deep(p) {
  font-size: 0.78rem;
  line-height: 1.5;
  margin-bottom: 0.45rem;
}

.dense-markdown :deep(ul),
.dense-markdown :deep(ol) {
  padding-left: 1rem;
  margin-bottom: 0.45rem;
  gap: 0.2rem;
  font-size: 0.78rem;
}
</style>
