<script setup lang="ts">
import { useRoute } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import { filterQuestions } from '~/features/interviews/utils/interview.util'
import MarkdownRenderer from '~/components/ui/MarkdownRenderer.vue'

definePageMeta({
  layout: 'workspace',
})

const route = useRoute()
/** Current interview workspace id from the route, stringified for the data key and requests. */
const workspaceId = computed(() => String(route.params.id))
const { getWorkspaceQuestions } = useInterviewService()

const { data: questions, pending, error: questionsError, refresh: refreshQuestions } = await useAsyncData(
  `questions-${workspaceId.value}`,
  () => getWorkspaceQuestions(workspaceId.value)
)

const searchQuery = ref('')
const categoryFilter = ref('all')
const difficultyFilter = ref('all')
const expandedQuestionId = ref<string | null>(null)
const currentPage = ref(1)
const pageSize = ref(10)

/** Total pages for the filtered list, always at least 1 even when empty. */
const totalPages = computed(() => Math.max(1, Math.ceil(filteredList.value.length / pageSize.value)))

/**
 * Page buttons to render, with `'...'` ellipsis placeholders.
 * Shows every page when there are 7 or fewer; otherwise pins the first and last
 * page and a window around the current one.
 */
const visiblePages = computed(() => {
  const total = totalPages.value
  const current = currentPage.value
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1)
  const pages: (number | string)[] = [1]
  if (current > 3) pages.push('...')
  const start = Math.max(2, current - 1)
  const end = Math.min(total - 1, current + 1)
  for (let i = start; i <= end; i++) pages.push(i)
  if (current < total - 2) pages.push('...')
  pages.push(total)
  return pages
})

/**
 * Expands a question's detail panel, or collapses it when already open.
 * @param id Question id to toggle.
 */
const toggleExpand = (id: string) => {
  expandedQuestionId.value = expandedQuestionId.value === id ? null : id
}

/** Sorted, de-duplicated category names present in the loaded questions. */
const availableCategories = computed(() => {
  const set = new Set<string>()
  for (const q of questions.value || []) {
    if (q.category) set.add(q.category)
  }
  return Array.from(set).sort()
})

/**
 * Questions matching the current search text, category and difficulty filters.
 * Delegates matching semantics to {@link filterQuestions}; returns all questions
 * (or an empty array while loading) when no filter is active.
 */
const filteredList = computed(() => {
  return filterQuestions(questions.value || [], {
    searchQuery: searchQuery.value,
    category: categoryFilter.value,
    difficulty: difficultyFilter.value,
  })
})

/**
 * Slice of {@link filteredList} for the current page, assuming a fixed page size
 * of `pageSize` (10 by default).
 */
const paginatedList = computed(() => {
  const start = (currentPage.value - 1) * pageSize.value
  return filteredList.value.slice(start, start + pageSize.value)
})

watch([searchQuery, categoryFilter, difficultyFilter], () => {
  currentPage.value = 1
})
</script>

<template>
  <div class="wb-page">
    <header class="wb-page-header">
      <div>
        <h1>{{ $t('questions.title') }}</h1>
        <p class="wb-page-lede">{{ $t('questions.subtitle') }}</p>
      </div>

      <div class="count-stamp">
        <span>Available</span>
        <strong>{{ filteredList.length }}</strong>
        <small>{{ $t('questions.available', { count: filteredList.length }) }}</small>
      </div>
    </header>

    <section class="filter-bar" aria-label="Question filters">
      <div class="search-field">
        <label class="sr-only" for="question-search">{{ $t('questions.searchPlaceholder') }}</label>
        <input
          id="question-search"
          v-model="searchQuery"
          type="search"
          :placeholder="$t('questions.searchPlaceholder')"
          class="wb-input"
          autocomplete="off"
        >
      </div>

      <div class="difficulty-filter" role="group" aria-label="Filter by difficulty">
        <button
          v-for="diff in ['all', 'easy', 'medium', 'hard']"
          :key="diff"
          type="button"
          class="filter-tab"
          :class="{ 'is-active': difficultyFilter === diff }"
          :aria-pressed="difficultyFilter === diff"
          @click="difficultyFilter = diff"
        >
          {{ diff }}
        </button>
      </div>
    </section>

    <section v-if="availableCategories.length > 1" class="category-row" aria-label="Categories">
      <span class="row-caption">Category</span>
      <div class="category-tabs" role="group" aria-label="Filter by category">
        <button
          type="button"
          class="category-tab"
          :class="{ 'is-active': categoryFilter === 'all' }"
          :aria-pressed="categoryFilter === 'all'"
          @click="categoryFilter = 'all'"
        >
          All categories ({{ questions?.length || 0 }})
        </button>
        <button
          v-for="cat in availableCategories"
          :key="cat"
          type="button"
          class="category-tab"
          :class="{ 'is-active': categoryFilter === cat }"
          :aria-pressed="categoryFilter === cat"
          @click="categoryFilter = cat"
        >
          {{ cat.replace(/_/g, ' ') }} ({{ (questions || []).filter(q => q.category === cat).length }})
        </button>
      </div>
    </section>

    <section v-if="questionsError" class="wb-state wb-state-error" role="alert">
      <h2>Could not load questions</h2>
      <p>{{ questionsError.message || String(questionsError) }}</p>
      <button type="button" class="wb-btn wb-btn-outline" @click="refreshQuestions()">Retry</button>
    </section>

    <section v-else-if="pending" class="question-loading" aria-label="Loading questions" aria-busy="true">
      <div v-for="n in 3" :key="n" class="wb-panel loading-row">
        <span class="wb-skeleton loading-index" />
        <span class="wb-skeleton loading-line" />
      </div>
    </section>

    <section v-else-if="!filteredList.length" class="wb-state">
      <h2>No questions in this view</h2>
      <p>No questions match the selected category, difficulty, or search term.</p>
    </section>

    <template v-else>
      <section class="wb-panel question-register" role="region" aria-label="Questions" tabindex="0">
        <article
          v-for="(q, qIndex) in paginatedList"
          :key="q.id"
          class="question-sheet"
          :data-difficulty="q.difficulty"
        >
          <div
            role="button"
            tabindex="0"
            class="question-header"
            :aria-expanded="expandedQuestionId === q.id"
            :aria-controls="`question-panel-${q.id}`"
            @click="toggleExpand(q.id)"
            @keydown.enter.prevent="toggleExpand(q.id)"
            @keydown.space.prevent="toggleExpand(q.id)"
          >
            <span class="row-gutter" aria-hidden="true" />
            <span class="row-index" aria-hidden="true">{{ String((currentPage - 1) * pageSize + qIndex + 1).padStart(2, '0') }}</span>

            <div class="question-main">
              <div class="question-meta">
                <span class="difficulty-stamp">{{ q.difficulty }}</span>
                <span class="category-label">{{ q.category.replace(/_/g, ' ') }}</span>
              </div>
              <h2>{{ q.question }}</h2>
              <div v-if="q.skills_tested?.length" class="skill-tags">
                <span v-for="(sk, idx) in q.skills_tested" :key="idx">{{ sk }}</span>
              </div>
            </div>

            <span class="inspect-mark">
              {{ expandedQuestionId === q.id ? $t('questions.collapse') : $t('questions.inspect') }}
            </span>
          </div>

          <div
            v-if="expandedQuestionId === q.id"
            :id="`question-panel-${q.id}`"
            class="question-panel"
          >
            <div v-if="q.interviewer_intent" class="panel-section">
              <span class="panel-label">{{ $t('questions.intent') }}</span>
              <p>{{ q.interviewer_intent }}</p>
            </div>

            <div v-if="q.answer_outline" class="panel-section">
              <span class="panel-label">{{ $t('questions.outline') }}</span>
              <div v-if="Array.isArray(q.answer_outline)" class="outline-list">
                <div v-for="(pt, idx) in q.answer_outline" :key="idx" class="outline-item">
                  <span class="outline-index" aria-hidden="true">{{ String(idx + 1).padStart(2, '0') }}</span>
                  <div class="outline-text"><MarkdownRenderer :content="pt" dense /></div>
                </div>
              </div>
              <div v-else class="outline-text"><MarkdownRenderer :content="q.answer_outline" dense /></div>
            </div>

            <div v-if="q.strong_answer_rubric?.length" class="panel-section">
              <span class="panel-label is-supported">{{ $t('questions.strongAnswer') }}</span>
              <ul class="panel-list">
                <li v-for="(ru, idx) in q.strong_answer_rubric" :key="idx">{{ ru }}</li>
              </ul>
            </div>

            <div v-if="q.common_weaknesses?.length" class="panel-section">
              <span class="panel-label is-gap">{{ $t('questions.pitfalls') }}</span>
              <ul class="panel-list">
                <li v-for="(cw, idx) in q.common_weaknesses" :key="idx">{{ cw }}</li>
              </ul>
            </div>

            <div v-if="q.follow_up_questions?.length" class="panel-section">
              <span class="panel-label">{{ $t('questions.followUps') }}</span>
              <ul class="panel-list is-muted">
                <li v-for="(fu, idx) in q.follow_up_questions" :key="idx">{{ fu }}</li>
              </ul>
            </div>
          </div>
        </article>
      </section>

      <nav v-if="totalPages > 1" class="pager" aria-label="Pages">
        <span class="pager-summary">{{ $t('common.page', { current: currentPage, total: totalPages, count: filteredList.length }) }}</span>
        <div class="pager-controls">
          <button type="button" class="pager-button" :disabled="currentPage <= 1" @click="currentPage--">
            ← Previous
          </button>
          <template v-for="(p, pIdx) in visiblePages" :key="pIdx">
            <span v-if="p === '...'" class="pager-gap" aria-hidden="true">…</span>
            <button
              v-else
              type="button"
              class="pager-number"
              :class="{ 'is-active': currentPage === p }"
              :aria-current="currentPage === p ? 'page' : undefined"
              :aria-label="`Page ${p}`"
              @click="currentPage = Number(p)"
            >
              {{ p }}
            </button>
          </template>
          <button type="button" class="pager-button" :disabled="currentPage >= totalPages" @click="currentPage++">
            Next →
          </button>
        </div>
      </nav>
    </template>
  </div>
</template>

<style scoped>
.count-stamp {
  display: grid;
  gap: 0.15rem;
  flex: none;
  min-width: 8rem;
  padding: 0.45rem 0.7rem;
  border: 1px solid var(--accent-teal-border);
  border-radius: 3px;
  background: var(--accent-teal-dim);
  text-align: right;
}

.count-stamp span { color: var(--ink-muted); font: 600 0.6rem/1.2 "JetBrains Mono", ui-monospace, monospace; text-transform: uppercase; }
.count-stamp strong { color: var(--accent-teal); font: 650 1.25rem/1 "JetBrains Mono", ui-monospace, monospace; font-variant-numeric: tabular-nums; }
.count-stamp small { color: var(--ink-secondary); font: 500 0.64rem/1.3 "JetBrains Mono", ui-monospace, monospace; }

.filter-bar { display: flex; align-items: center; justify-content: space-between; gap: 0.85rem; flex-wrap: wrap; }
.search-field { flex: 1; min-width: 14rem; max-width: 24rem; }

.difficulty-filter, .category-tabs {
  display: flex;
  flex-wrap: wrap;
  border: 1px solid var(--border-hairline);
  border-radius: 3px;
  background: var(--bg-panel);
  overflow: hidden;
}

.filter-tab, .category-tab {
  min-height: 2.2rem;
  padding: 0.3rem 0.65rem;
  border: 0;
  border-right: 1px solid var(--border-hairline);
  background: transparent;
  color: var(--ink-muted);
  font: 600 0.68rem/1.2 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
  cursor: pointer;
}

.category-tab { text-transform: capitalize; font-size: 0.7rem; }
.filter-tab:last-child, .category-tab:last-child { border-right: 0; }
.filter-tab:hover, .category-tab:hover { background: var(--bg-elevated); color: var(--ink-primary); }
.filter-tab.is-active, .category-tab.is-active { background: var(--bg-active); color: var(--accent-teal); }

.category-row { display: flex; align-items: center; gap: 0.8rem; flex-wrap: wrap; }
.row-caption { color: var(--ink-muted); font: 600 0.64rem/1.2 "JetBrains Mono", ui-monospace, monospace; text-transform: uppercase; }

.question-register { max-height: min(46rem, calc(100vh - 21rem)); overflow-y: auto; overscroll-behavior: contain; }
.question-sheet { border-bottom: 1px solid var(--border-hairline); }
.question-sheet:last-child { border-bottom: 0; }

.question-header {
  display: grid;
  grid-template-columns: 3px 2rem minmax(0, 1fr) auto;
  gap: 0.75rem;
  align-items: stretch;
  padding: 0.85rem 1rem 0.85rem 0;
  cursor: pointer;
}

.question-header:hover { background: var(--bg-elevated); }

.row-gutter { background: var(--ink-muted); }
.question-sheet[data-difficulty="easy"] .row-gutter { background: var(--accent-teal); }
.question-sheet[data-difficulty="medium"] .row-gutter { background: var(--accent-amber); }
.question-sheet[data-difficulty="hard"] .row-gutter { background: var(--accent-coral); }

.row-index { color: var(--ink-muted); font: 600 0.72rem/1.45 "JetBrains Mono", ui-monospace, monospace; padding-top: 0.1rem; }
.question-main { display: grid; gap: 0.4rem; min-width: 0; }
.question-meta { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }

.difficulty-stamp {
  padding: 0.12rem 0.36rem;
  border-radius: 2px;
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
  color: var(--ink-muted);
  font: 600 0.62rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
}

.question-sheet[data-difficulty="easy"] .difficulty-stamp { border-color: var(--accent-teal-border); background: var(--accent-teal-dim); color: var(--accent-teal); }
.question-sheet[data-difficulty="medium"] .difficulty-stamp { border-color: var(--accent-amber-border); background: var(--accent-amber-dim); color: var(--accent-amber); }
.question-sheet[data-difficulty="hard"] .difficulty-stamp { border-color: var(--accent-coral-border); background: var(--accent-coral-dim); color: var(--accent-coral); }

.category-label { color: var(--ink-muted); font: 500 0.64rem/1.3 "JetBrains Mono", ui-monospace, monospace; text-transform: uppercase; }
.question-main h2 { margin: 0; font-size: 0.92rem; line-height: 1.45; font-weight: 600; color: var(--ink-primary); overflow-wrap: anywhere; }

.skill-tags { display: flex; flex-wrap: wrap; gap: 0.35rem; }
.skill-tags span {
  padding: 0.12rem 0.38rem;
  border-radius: 2px;
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
  color: var(--ink-secondary);
  font: 500 0.64rem/1.4 "JetBrains Mono", ui-monospace, monospace;
}

.inspect-mark { align-self: center; color: var(--accent-teal); font: 600 0.68rem/1.4 "JetBrains Mono", ui-monospace, monospace; white-space: nowrap; }

.question-panel {
  display: grid;
  gap: 0.85rem;
  padding: 0.95rem 1.15rem 1.1rem 2.75rem;
  border-top: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
}

.panel-section { display: grid; gap: 0.35rem; }
.panel-label { color: var(--ink-muted); font: 600 0.64rem/1.3 "JetBrains Mono", ui-monospace, monospace; text-transform: uppercase; }
.panel-label.is-supported { color: var(--accent-teal); }
.panel-label.is-gap { color: var(--accent-coral); }
.panel-section p { margin: 0; color: var(--ink-secondary); font-size: 0.825rem; line-height: 1.55; }
.outline-list { display: grid; gap: 0.35rem; }
.outline-item { display: grid; grid-template-columns: 1.7rem minmax(0, 1fr); gap: 0.45rem; align-items: start; }
.outline-index { color: var(--ink-muted); font: 600 0.66rem/1.5 "JetBrains Mono", ui-monospace, monospace; }
.outline-text { color: var(--ink-secondary); font-size: 0.825rem; min-width: 0; }
.panel-list { margin: 0; padding-left: 1.15rem; display: grid; gap: 0.3rem; color: var(--ink-secondary); font-size: 0.825rem; line-height: 1.55; }
.panel-list.is-muted { color: var(--ink-muted); }

.question-loading { display: grid; gap: 0.6rem; }
.loading-row { display: grid; grid-template-columns: 2rem minmax(0, 1fr); gap: 0.7rem; align-items: center; padding: 0.85rem 1rem; }
.loading-index { height: 0.75rem; width: 1.4rem; }
.loading-line { height: 0.75rem; width: min(100%, 38rem); }

.pager { display: flex; align-items: center; justify-content: space-between; gap: 1rem; flex-wrap: wrap; }
.pager-summary { color: var(--ink-muted); font: 500 0.7rem/1.4 "JetBrains Mono", ui-monospace, monospace; }
.pager-controls { display: flex; align-items: center; gap: 0.3rem; }
.pager-button, .pager-number {
  min-height: 2.2rem;
  padding: 0.3rem 0.6rem;
  border-radius: 3px;
  border: 1px solid var(--border-hairline);
  background: var(--bg-panel);
  color: var(--ink-secondary);
  font: 600 0.7rem/1.2 "JetBrains Mono", ui-monospace, monospace;
  cursor: pointer;
}
.pager-button:disabled { opacity: 0.4; cursor: not-allowed; }
.pager-button:hover:not(:disabled), .pager-number:hover { border-color: var(--border-strong); color: var(--ink-primary); }
.pager-number { min-width: 2.2rem; }
.pager-number.is-active { background: var(--accent-teal-dim); color: var(--accent-teal); border-color: var(--accent-teal); }
.pager-gap { color: var(--ink-muted); font: 600 0.75rem/1 "JetBrains Mono", ui-monospace, monospace; padding-inline: 0.15rem; }

@media (max-width: 760px) {
  .question-register { max-height: none; overflow: visible; }
  .question-header { grid-template-columns: 3px 1.6rem minmax(0, 1fr); position: relative; padding-right: 4rem; }
  .inspect-mark { position: absolute; right: 0.85rem; top: 0.85rem; }
  .question-panel { padding-left: 1rem; }
}

@media (max-width: 560px) {
  .filter-tab, .category-tab, .pager-button, .pager-number { min-height: 44px; }
}
</style>
