<script setup lang="ts">
import { computed, ref } from 'vue'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import type { InterviewQuestionResponse } from '~/features/interviews/models/interview.model'
import MarkdownRenderer from '~/components/ui/MarkdownRenderer.vue'
import { ChevronDown, HelpCircle } from 'lucide-vue-next'

const props = defineProps<{
  workspaceId: string
  skill?: string
}>()

const { getWorkspaceQuestions } = useInterviewService()

const { data: questions, pending } = await useAsyncData(
  () => `skill-questions-${props.workspaceId}-${props.skill || 'all'}`,
  () => getWorkspaceQuestions(props.workspaceId)
)

const revealed = ref<Record<string, boolean>>({})

const matchingQuestions = computed<InterviewQuestionResponse[]>(() => {
  const all = questions.value || []
  const target = (props.skill || '').trim().toLowerCase()
  if (!target) return all.slice(0, 4)
  const exact = all.filter((q) =>
    (q.skills_tested || []).some((s) => s.trim().toLowerCase() === target) ||
    q.question.toLowerCase().includes(target)
  )
  return (exact.length ? exact : all).slice(0, 5)
})

const toggleReveal = (id: string) => {
  revealed.value[id] = !revealed.value[id]
}

const formatAnswerOutline = (outline?: string | string[]): string => {
  if (!outline) return ''
  return Array.isArray(outline) ? outline.map((item) => `- ${item}`).join('\n') : outline
}

const getPitfalls = (q: InterviewQuestionResponse): string[] => {
  return q.common_pitfalls?.length ? q.common_pitfalls : (q.common_weaknesses || [])
}
</script>

<template>
  <div class="practice-panel">
    <p v-if="pending" class="practice-muted">Loading related practice questions…</p>
    <p v-else-if="!matchingQuestions.length" class="practice-muted">
      No interview questions generated for this workspace yet.
    </p>
    <div v-else class="question-cards">
      <article v-for="(q, idx) in matchingQuestions" :key="q.id" class="q-card">
        <div class="q-head">
          <span class="q-index">Q{{ idx + 1 }}</span>
          <span v-if="q.category" class="q-cat">{{ q.category.replace(/_/g, ' ') }}</span>
        </div>
        <p class="q-prompt">{{ q.question }}</p>

        <button
          type="button"
          class="wb-btn wb-btn-outline reveal-btn"
          :aria-expanded="Boolean(revealed[q.id])"
          @click="toggleReveal(q.id)"
        >
          <HelpCircle class="btn-icon" aria-hidden="true" />
          <span>{{ revealed[q.id] ? 'Hide answer outline' : 'Show answer outline & pitfalls' }}</span>
          <ChevronDown class="btn-icon" :class="{ 'is-open': revealed[q.id] }" aria-hidden="true" />
        </button>

        <div v-if="revealed[q.id]" class="q-answer">
          <div v-if="formatAnswerOutline(q.answer_outline)">
            <h5>Answer outline</h5>
            <MarkdownRenderer :content="formatAnswerOutline(q.answer_outline)" dense />
          </div>
          <div v-if="getPitfalls(q).length" class="q-pitfalls">
            <h5>Common pitfalls</h5>
            <ul>
              <li v-for="(p, pIdx) in getPitfalls(q)" :key="pIdx">{{ p }}</li>
            </ul>
          </div>
        </div>
      </article>
    </div>
  </div>
</template>

<style scoped>
.practice-panel { display: grid; gap: 0.75rem; }
.practice-muted { margin: 0; font-size: 0.85rem; color: var(--ink-muted); }
.question-cards { display: grid; gap: 0.75rem; }
.q-card {
  padding: 0.9rem 1rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-canvas);
  display: grid;
  gap: 0.55rem;
}
.q-head { display: flex; align-items: center; gap: 0.45rem; }
.q-index { font-family: var(--font-mono); font-size: 0.72rem; font-weight: 700; color: var(--brand-blue); }
.q-cat {
  padding: 0.12rem 0.48rem;
  border-radius: var(--radius-pill);
  background: var(--bg-panel);
  border: 1px solid var(--border-hairline);
  font-size: 0.7rem;
  text-transform: capitalize;
  color: var(--ink-secondary);
}
.q-prompt { margin: 0; font-size: 0.9rem; font-weight: 600; color: var(--ink-primary); line-height: 1.5; }
.reveal-btn { width: fit-content; font-size: 0.78rem; }
.btn-icon { width: 0.85rem; height: 0.85rem; transition: transform 150ms ease; }
.btn-icon.is-open { transform: rotate(180deg); }
.q-answer {
  padding-top: 0.65rem;
  border-top: 1px solid var(--border-hairline);
  display: grid;
  gap: 0.65rem;
}
.q-answer h5 { margin: 0 0 0.25rem; font-size: 0.74rem; text-transform: uppercase; letter-spacing: 0.05em; color: var(--ink-muted); }
.q-pitfalls ul { margin: 0; padding-left: 1.15rem; font-size: 0.83rem; color: var(--ink-secondary); display: grid; gap: 0.25rem; }
</style>
