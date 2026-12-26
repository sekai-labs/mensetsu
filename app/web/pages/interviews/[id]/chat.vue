<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import WorkspaceChatPanel from '~/components/learning/WorkspaceChatPanel.vue'

definePageMeta({
  layout: 'workspace',
})

const route = useRoute()
const workspaceId = computed(() => String(route.params.id))
</script>

<template>
  <div class="wb-page study-chat-page">
    <header class="wb-page-header">
      <div>
        <h1>Study Agent Chat</h1>
        <p class="wb-page-lede">
          Full workspace agent with direct access to your CV, JD, Role-Fit gaps, Hybrid RAG evidence, Lesson Notes, Quizzes, and YouTube lookup.
        </p>
      </div>

      <div class="agent-capabilities" aria-label="Agent capabilities">
        <span class="cap-pill">CV &amp; JD</span>
        <span class="cap-pill">Role-Fit Gaps</span>
        <span class="cap-pill">Hybrid RAG</span>
        <span class="cap-pill">Lesson Notes</span>
        <span class="cap-pill">YouTube &amp; Web</span>
      </div>
    </header>

    <WorkspaceChatPanel :workspace-id="workspaceId" mode="study_agent" />
  </div>
</template>

<style scoped>
.study-chat-page { display: grid; gap: 1rem; }
.agent-capabilities { display: flex; flex-wrap: wrap; gap: 0.4rem; align-items: center; }
.cap-pill { padding: 0.25rem 0.6rem; border-radius: var(--radius-pill); border: 1px solid var(--border-hairline); background: var(--bg-elevated); font-family: var(--font-mono); font-size: 0.68rem; color: var(--ink-secondary); }
</style>
