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
  <div class="wb-page">
    <header class="wb-page-header">
      <div>
        <h1>Study Chat</h1>
        <p class="wb-page-lede">
          Ask questions across your entire study plan, CV gaps, and target company evidence.
        </p>
      </div>
    </header>

    <WorkspaceChatPanel :workspace-id="workspaceId" />
  </div>
</template>
