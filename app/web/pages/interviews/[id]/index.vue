<script setup lang="ts">
import { useRoute } from 'vue-router'

definePageMeta({
  layout: 'workspace',
})

const route = useRoute()
/** Current interview workspace id from the route, stringified for URL interpolation. */
const workspaceId = computed(() => String(route.params.id))

await navigateTo(`/interviews/${encodeURIComponent(workspaceId.value)}/overview`, { replace: true })
</script>

<template>
  <div></div>
</template>
