<script setup lang="ts">
import { useRoute } from 'vue-router'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import type { SourceCitationResponseDto } from '~/features/interviews/models/interview.model'
import EvidenceDrawer from '~/components/ui/EvidenceDrawer.vue'
import MarkdownRenderer from '~/components/ui/MarkdownRenderer.vue'

definePageMeta({
  layout: 'workspace',
})

const route = useRoute()
/** Current interview workspace id from the route, stringified for the data keys and URLs. */
const workspaceId = computed(() => String(route.params.id))
const { getWorkspaceCompany, getWorkspaceSources } = useInterviewService()

const {
  data: companyData,
  pending: companyPending,
  error: companyError,
  refresh: refreshCompany,
} = await useAsyncData(
  () => `company-dossier-${workspaceId.value}`,
  () => getWorkspaceCompany(workspaceId.value),
  { watch: [workspaceId] }
)
const {
  data: sourcePage,
  pending: sourcesPending,
  error: sourcesError,
  refresh: refreshSources,
} = await useAsyncData(
  () => `company-sources-${workspaceId.value}`,
  () => getWorkspaceSources(workspaceId.value, { limit: 25 }),
  { watch: [workspaceId] }
)
const sources = ref<SourceCitationResponseDto[]>(sourcePage.value?.items ?? [])
const nextSourceCursor = ref<string | null>(sourcePage.value?.next_cursor ?? null)
const isLoadingMoreSources = ref(false)
const sourceLoadError = ref<string>('')

watch(
  sourcePage,
  (page) => {
    sources.value = page?.items ?? []
    nextSourceCursor.value = page?.next_cursor ?? null
  },
  { immediate: true }
)

/**
 * Refetches the first page of workspace sources and resyncs the local list and
 * `nextSourceCursor` from the async-data payload. Clears `sourceLoadError` first.
 */
const reloadSources = async () => {
  sourceLoadError.value = ''
  await refreshSources()
  sources.value = sourcePage.value?.items ?? []
  nextSourceCursor.value = sourcePage.value?.next_cursor ?? null
}

/**
 * Appends the next page of sources (25 per page) using the stored cursor.
 * No-op while a load is in flight or when the cursor is exhausted; sets
 * `isLoadingMoreSources` for the trigger button and records any API message in
 * `sourceLoadError` without discarding already-loaded rows.
 */
const loadMoreSources = async () => {
  if (!nextSourceCursor.value || isLoadingMoreSources.value) return
  isLoadingMoreSources.value = true
  sourceLoadError.value = ''
  try {
    const page = await getWorkspaceSources(workspaceId.value, {
      limit: 25,
      cursor: nextSourceCursor.value,
    })
    sources.value = [...sources.value, ...page.items]
    nextSourceCursor.value = page.next_cursor ?? null
  } catch (err: unknown) {
    if (err && typeof err === 'object') {
      const apiErr = err as { data?: { error?: { message?: string } }; message?: string }
      sourceLoadError.value = apiErr.data?.error?.message || apiErr.message || 'Failed to load more sources.'
    } else {
      sourceLoadError.value = 'Failed to load more sources.'
    }
  } finally {
    isLoadingMoreSources.value = false
  }
}

const activeChapterId = ref<string>('profile')
const fontSize = ref<'sm' | 'base' | 'lg'>('base')
const selectedSource = ref<SourceCitationResponseDto | null>(null)
const isDrawerOpen = ref<boolean>(false)

const defaultChapters = [
  { id: 'profile', title: '1. Executive Profile', slug: 'profile' },
  { id: 'architecture', title: '2. Architecture Notes', slug: 'architecture' },
  { id: 'tech-stack', title: '3. Verified Technology Stack', slug: 'tech-stack' },
  { id: 'culture', title: '4. Engineering Culture & Reliability', slug: 'culture' },
  { id: 'interview', title: '5. Interview Process & Rubrics', slug: 'interview' },
  { id: 'citations', title: '6. Citation Index & Provenance', slug: 'citations' },
]

/**
 * Chapters rendered in the dossier index.
 * Prefers author-supplied custom chapters, numbering them; appends a
 * "Verified Technology Stack" chapter when tech-stack data exists and a
 * "Citation Index" chapter when the source page has entries, each only if the
 * corresponding slug is not already present. Falls back to `defaultChapters`.
 */
const displayedChapters = computed(() => {
  const custom = companyData.value?.chapters || []
  if (custom.length > 0) {
    const list: {
      id: string
      title: string
      slug: string
      custom: boolean
      summary: string | undefined
      content_markdown: string | undefined
    }[] = custom.map((chapter, index) => ({
      id: chapter.id || `chapter_${index + 1}`,
      title: `${index + 1}. ${chapter.title}`,
      slug: chapter.id || `chapter_${index + 1}`,
      custom: true,
      summary: chapter.summary,
      content_markdown: chapter.content_markdown,
    }))
    if (companyData.value?.tech_stack?.length && !list.some((chapter) => chapter.slug === 'tech-stack')) {
      list.push({
        id: 'tech-stack',
        title: `${list.length + 1}. Verified Technology Stack`,
        slug: 'tech-stack',
        custom: false,
        summary: 'Production runtime technologies with citations.',
        content_markdown: undefined,
      })
    }
    if ((sourcePage.value?.total_count ?? 0) > 0 && !list.some((chapter) => chapter.slug === 'citations')) {
      list.push({
        id: 'citations',
        title: `${list.length + 1}. Citation Index & Provenance`,
        slug: 'citations',
        custom: false,
        summary: 'Indexed engineering sources and retrieval confidence scores.',
        content_markdown: undefined,
      })
    }
    return list
  }
  return defaultChapters.map((chapter) => ({
    ...chapter,
    custom: false,
    summary: undefined,
    content_markdown: undefined,
  }))
})

watchEffect(() => {
  if (displayedChapters.value.length > 0 && !displayedChapters.value.some((chapter) => chapter.id === activeChapterId.value)) {
    activeChapterId.value = displayedChapters.value[0].id
  }
})

/** Active chapter when it is one of the custom (author-written) chapters; otherwise `undefined`. */
const activeCustomChapter = computed(() => {
  return displayedChapters.value.find((chapter) => chapter.id === activeChapterId.value && chapter.custom)
})

/**
 * Opens the evidence drawer for a cited source.
 * @param source Citation to show; becomes `selectedSource` while the drawer is open.
 */
const openCitation = (source: SourceCitationResponseDto) => {
  selectedSource.value = source
  isDrawerOpen.value = true
}

type CitationSegment =
  | { type: 'text'; value: string }
  | { type: 'citation'; label: string; source: SourceCitationResponseDto | null }

const findSourceForArtifactId = (artId: string): { source: SourceCitationResponseDto; index: number } | null => {
  const idx = sources.value.findIndex((s) => s.id === artId || s.id.includes(artId))
  if (idx >= 0) {
    return { source: sources.value[idx], index: idx }
  }
  return null
}

const parseCitationSegments = (raw: string): CitationSegment[] => {
  if (!raw) return []
  const pattern = /[\[\(]?(art_[a-f0-9]{6,})[\]\)]?/gi
  const segments: CitationSegment[] = []
  let lastIndex = 0
  let match: RegExpExecArray | null
  while ((match = pattern.exec(raw)) !== null) {
    if (match.index > lastIndex) {
      segments.push({ type: 'text', value: raw.slice(lastIndex, match.index) })
    }
    const artId = match[1]
    const found = findSourceForArtifactId(artId)
    const label = found
      ? `[${String(found.index + 1).padStart(2, '0')} · ${found.source.domain || found.source.title}]`
      : '[Verified Source]'
    segments.push({ type: 'citation', label, source: found?.source ?? null })
    lastIndex = match.index + match[0].length
  }
  if (lastIndex < raw.length) {
    segments.push({ type: 'text', value: raw.slice(lastIndex) })
  }
  return segments
}

const resolveArtifactMarkdown = (raw: string): string => {
  if (!raw) return ''
  return raw.replace(/[\[\(]?(art_[a-f0-9]{6,})[\]\)]?/gi, (_full, artId: string) => {
    const found = findSourceForArtifactId(artId)
    if (found) {
      const idx = String(found.index + 1).padStart(2, '0')
      const name = found.source.domain || found.source.title
      return `[${idx} · ${name}](${found.source.source_url})`
    }
    return '`Verified Source`'
  })
}

const handleInlineCitationClick = (seg: Extract<CitationSegment, { type: 'citation' }>) => {
  if (seg.source) {
    openCitation(seg.source)
  } else {
    activeChapterId.value = 'citations'
  }
}
</script>

<template>
  <div class="wb-page">
    <header class="wb-page-header">
      <div>
        <h1>{{ $t('company.title') }}</h1>
        <p class="wb-page-lede">
          {{ companyData?.company_name || 'Target Organization' }}: company research built from indexed sources, with each chapter linking back to its sources.
        </p>
      </div>

      <div class="reader-controls">
        <span id="dossier-font-size-label" class="control-label">{{ $t('company.fontSize') }}</span>
        <div class="font-group" role="group" aria-labelledby="dossier-font-size-label">
          <button
            type="button"
            class="font-button"
            :class="{ 'is-active': fontSize === 'sm' }"
            :aria-pressed="fontSize === 'sm'"
            aria-label="Smaller text"
            @click="fontSize = 'sm'"
          >
            A-
          </button>
          <button
            type="button"
            class="font-button"
            :class="{ 'is-active': fontSize === 'base' }"
            :aria-pressed="fontSize === 'base'"
            aria-label="Default text size"
            @click="fontSize = 'base'"
          >
            A
          </button>
          <button
            type="button"
            class="font-button"
            :class="{ 'is-active': fontSize === 'lg' }"
            :aria-pressed="fontSize === 'lg'"
            aria-label="Larger text"
            @click="fontSize = 'lg'"
          >
            A+
          </button>
        </div>
      </div>
    </header>

    <section v-if="companyPending" class="dossier-loading" role="status" aria-label="Loading company research">
      <div class="wb-skeleton loading-sheet tall" />
      <div class="wb-skeleton loading-sheet" />
    </section>

    <section v-else-if="companyError" class="wb-state wb-state-error" role="alert">
      <h2>Could not load company research.</h2>
      <p>{{ companyError.message || String(companyError) }}</p>
      <button type="button" class="wb-btn wb-btn-outline" @click="refreshCompany()">Retry</button>
    </section>

    <section v-else-if="!companyData" class="wb-state empty-dossier">
      <h2>No company research is available for this workspace.</h2>
      <p>There is no research to display yet.</p>
      <NuxtLink :to="`/interviews/${encodeURIComponent(workspaceId)}/sources`" class="text-link">
        Review indexed sources
      </NuxtLink>
    </section>

    <section v-else class="reader-grid">
      <aside class="wb-panel chapter-index">
        <div class="wb-section-head">
          <h2>Chapters</h2>
          <span class="index-meta">{{ displayedChapters.length }} · {{ sourcePage?.total_count ?? sources.length }} src</span>
        </div>
        <nav aria-label="Research chapters" class="chapter-nav">
          <button
            v-for="chap in displayedChapters"
            :key="chap.id"
            type="button"
            class="chapter-tab"
            :class="{ 'is-active': activeChapterId === chap.id }"
            :aria-current="activeChapterId === chap.id ? 'true' : undefined"
            @click="activeChapterId = chap.id"
          >
            <span>{{ chap.title }}</span>
          </button>
        </nav>
      </aside>

      <article class="wb-panel dossier-sheet" :data-size="fontSize">
        <section v-if="activeCustomChapter" class="chapter-body">
          <header class="chapter-header">
            <h2>{{ activeCustomChapter.title }}</h2>
            <p v-if="activeCustomChapter.summary" class="chapter-summary">{{ activeCustomChapter.summary }}</p>
          </header>

          <div v-if="activeCustomChapter.content_markdown">
            <MarkdownRenderer :content="resolveArtifactMarkdown(activeCustomChapter.content_markdown)" />
          </div>
          <p v-else class="empty-note">No content recorded for this chapter.</p>
        </section>

        <section v-else-if="activeChapterId === 'profile' || activeChapterId === '1'" class="chapter-body">
          <header class="chapter-header">
            <h2>Chapter 1: Company Profile and Business</h2>
            <p class="chapter-summary">Company mission, business model, and known operational constraints.</p>
          </header>

          <div class="overview-block">
            <h3>Company overview</h3>
            <p v-if="companyData?.overview">
              <template v-for="(seg, sIdx) in parseCitationSegments(companyData.overview)" :key="sIdx">
                <template v-if="seg.type === 'text'">{{ seg.value }}</template>
                <button v-else type="button" class="inline-citation-pill" @click="handleInlineCitationClick(seg)">
                  {{ seg.label }}
                </button>
              </template>
            </p>
            <p v-else class="empty-note">No company overview yet.</p>
          </div>

          <div class="chapter-section">
            <h3>Business model and monetization</h3>
            <p v-if="companyData?.business_model">
              <template v-for="(seg, sIdx) in parseCitationSegments(companyData.business_model)" :key="sIdx">
                <template v-if="seg.type === 'text'">{{ seg.value }}</template>
                <button v-else type="button" class="inline-citation-pill" @click="handleInlineCitationClick(seg)">
                  {{ seg.label }}
                </button>
              </template>
            </p>
            <p v-else class="empty-note">No business model yet.</p>
          </div>

          <div v-if="companyData?.operational_realities?.length" class="chapter-section">
            <h3>Operational realities</h3>
            <ol class="note-register">
              <li v-for="(op, idx) in companyData.operational_realities" :key="idx">
                <span class="note-index" aria-hidden="true">{{ String(idx + 1).padStart(2, '0') }}</span>
                <p>
                  <template v-for="(seg, sIdx) in parseCitationSegments(op)" :key="sIdx">
                    <template v-if="seg.type === 'text'">{{ seg.value }}</template>
                    <button v-else type="button" class="inline-citation-pill" @click="handleInlineCitationClick(seg)">
                      {{ seg.label }}
                    </button>
                  </template>
                </p>
              </li>
            </ol>
          </div>
        </section>

        <section v-else-if="activeChapterId === 'architecture' || activeChapterId === '2'" class="chapter-body">
          <header class="chapter-header">
            <h2>Chapter 2: Architecture Notes</h2>
            <p class="chapter-summary">Architecture notes drawn from sources.</p>
          </header>

          <ol v-if="companyData?.architecture_notes?.length" class="note-register">
            <li v-for="(note, idx) in companyData.architecture_notes" :key="idx">
              <span class="note-index" aria-hidden="true">{{ String(idx + 1).padStart(2, '0') }}</span>
              <p>
                <template v-for="(seg, sIdx) in parseCitationSegments(note)" :key="sIdx">
                  <template v-if="seg.type === 'text'">{{ seg.value }}</template>
                  <button v-else type="button" class="inline-citation-pill" @click="handleInlineCitationClick(seg)">
                    {{ seg.label }}
                  </button>
                </template>
              </p>
            </li>
          </ol>
          <p v-else class="empty-note">No architecture notes have been recorded.</p>
        </section>

        <section v-else-if="activeChapterId === 'tech-stack' || activeChapterId === '3'" class="chapter-body">
          <header class="chapter-header">
            <h2>Chapter 3: Technology Stack and Tools</h2>
            <p class="chapter-summary">Technologies used in production, with links to engineering posts and public repositories.</p>
          </header>

          <div v-if="companyData?.tech_stack?.length" class="tech-register">
            <div
              v-for="(tech, idx) in companyData.tech_stack"
              :key="idx"
              class="tech-row"
              :data-verified="tech.verified === true ? 'true' : tech.verified === false ? 'false' : 'unknown'"
            >
              <span class="note-index" aria-hidden="true">{{ String(idx + 1).padStart(2, '0') }}</span>
              <div class="tech-body">
                <div class="tech-top">
                  <strong>{{ tech.name }}</strong>
                  <span class="category-stamp">{{ tech.category }}</span>
                </div>
                <p v-if="tech.notes">{{ tech.notes }}</p>
              </div>
              <span class="verify-stamp">
                {{ tech.verified === true ? 'VERIFIED' : tech.verified === false ? 'UNVERIFIED' : 'NOT SPECIFIED' }}
              </span>
            </div>
          </div>
          <p v-else class="empty-note">No technology stack recorded yet.</p>
        </section>

        <section v-else-if="activeChapterId === 'culture' || activeChapterId === '4'" class="chapter-body">
          <header class="chapter-header">
            <h2>Chapter 4: Engineering Culture and Reliability</h2>
            <p class="chapter-summary">Code review standards, incident response philosophy, and testing requirements.</p>
          </header>

          <ol v-if="companyData?.engineering_culture?.length" class="note-register">
            <li v-for="(cult, idx) in companyData.engineering_culture" :key="idx">
              <span class="note-index" aria-hidden="true">{{ String(idx + 1).padStart(2, '0') }}</span>
              <p>
                <template v-for="(seg, sIdx) in parseCitationSegments(cult)" :key="sIdx">
                  <template v-if="seg.type === 'text'">{{ seg.value }}</template>
                  <button v-else type="button" class="inline-citation-pill" @click="handleInlineCitationClick(seg)">
                    {{ seg.label }}
                  </button>
                </template>
              </p>
            </li>
          </ol>
          <p v-else class="empty-note">No engineering culture notes have been recorded.</p>
        </section>

        <section v-else-if="activeChapterId === 'interview' || activeChapterId === '5'" class="chapter-body">
          <header class="chapter-header">
            <h2>Chapter 5: Interview Process</h2>
            <p class="chapter-summary">Reported interview stages, system design focus, coding bar, and interviewer expectations.</p>
          </header>

          <ol v-if="companyData?.interview_process_notes?.length" class="note-register">
            <li v-for="(note, idx) in companyData.interview_process_notes" :key="idx">
              <span class="note-index" aria-hidden="true">{{ String(idx + 1).padStart(2, '0') }}</span>
              <p>
                <template v-for="(seg, sIdx) in parseCitationSegments(note)" :key="sIdx">
                  <template v-if="seg.type === 'text'">{{ seg.value }}</template>
                  <button v-else type="button" class="inline-citation-pill" @click="handleInlineCitationClick(seg)">
                    {{ seg.label }}
                  </button>
                </template>
              </p>
            </li>
          </ol>
          <p v-else class="empty-note">No interview process notes have been recorded.</p>
        </section>

        <section v-else-if="activeChapterId === 'citations' || activeChapterId === '6'" class="chapter-body">
          <header class="chapter-header">
            <h2>Chapter 6: Sources</h2>
            <p class="chapter-summary">Sources load in pages.</p>
          </header>

          <p v-if="sourceLoadError" class="state-error-text" role="alert">{{ sourceLoadError }}</p>

          <div v-if="sourcesPending" class="citation-loading" role="status" aria-label="Loading sources">
            <div v-for="n in 3" :key="n" class="wb-skeleton loading-row" />
          </div>

          <div v-else-if="sourcesError" class="wb-state wb-state-error" role="alert">
            <p>Sources could not be loaded.</p>
            <button type="button" class="wb-btn wb-btn-outline" @click="reloadSources">Retry</button>
          </div>

          <ol v-else-if="sources.length" class="citation-register">
            <li v-for="(src, idx) in sources" :key="src.id">
              <button type="button" class="citation-button" @click="openCitation(src)">
                <span class="note-index" aria-hidden="true">{{ String(idx + 1).padStart(2, '0') }}</span>
                <span class="citation-body">
                  <span class="citation-top">
                    <strong>{{ src.title }}</strong>
                    <span class="confidence-stamp">{{ Math.round(src.confidence * 100) }}% confidence</span>
                  </span>
                  <span class="citation-snippet">“{{ src.snippet }}”</span>
                  <span class="citation-url">{{ src.source_url }}</span>
                </span>
              </button>
            </li>
          </ol>
          <p v-else class="empty-note">No sources have been recorded.</p>

          <button
            v-if="nextSourceCursor"
            type="button"
            class="wb-btn wb-btn-outline"
            :disabled="isLoadingMoreSources"
            @click="loadMoreSources"
          >
            {{ isLoadingMoreSources ? 'Loading…' : 'Load more sources' }}
          </button>
        </section>
      </article>
    </section>

    <EvidenceDrawer
      :is-open="isDrawerOpen"
      :citation="selectedSource"
      @close="isDrawerOpen = false"
    />
  </div>
</template>

<style scoped>
.reader-controls {
  display: flex;
  align-items: center;
  gap: 0.55rem;
  flex: none;
}

.control-label {
  color: var(--ink-muted);
  font: 600 0.65rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  letter-spacing: 0.05em;
  text-transform: uppercase;
}

.font-group {
  display: flex;
  border: 1px solid var(--border-hairline);
  border-radius: 3px;
  background: var(--bg-panel);
  overflow: hidden;
}

.font-button {
  min-width: 2.3rem;
  min-height: 2.1rem;
  padding: 0.2rem 0.45rem;
  border: 0;
  border-right: 1px solid var(--border-hairline);
  background: transparent;
  color: var(--ink-muted);
  font: 600 0.7rem/1 "JetBrains Mono", ui-monospace, monospace;
  cursor: pointer;
}

.font-button:last-child { border-right: 0; }
.font-button:hover { background: var(--bg-elevated); color: var(--ink-primary); }
.font-button.is-active { background: var(--bg-active); color: var(--accent-teal); }

.dossier-loading { display: grid; gap: 0.85rem; }
.loading-sheet { height: 9rem; }
.loading-sheet.tall { height: 20rem; }

.empty-dossier { display: grid; gap: 0.45rem; justify-items: start; }
.text-link { color: var(--accent-teal); font-size: 0.8rem; font-weight: 600; text-decoration: underline; }
.state-error-text { color: var(--accent-coral); font-size: 0.8rem; }

.reader-grid {
  display: grid;
  grid-template-columns: 16rem minmax(0, 1fr);
  gap: 1.15rem;
  align-items: start;
}

.chapter-index {
  position: sticky;
  top: 4rem;
  max-height: calc(100dvh - 5rem);
  overflow-y: auto;
  overscroll-behavior: contain;
}

.inline-citation-pill {
  display: inline-flex;
  align-items: center;
  margin: 0 0.2rem;
  padding: 0.08rem 0.45rem;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border-strong);
  background: var(--bg-elevated);
  color: var(--accent-teal);
  font-family: var(--font-mono);
  font-size: 0.7rem;
  font-weight: 600;
  cursor: pointer;
  vertical-align: baseline;
}

.inline-citation-pill:hover {
  border-color: var(--accent-teal);
  background: var(--bg-active);
}

.index-meta {
  color: var(--ink-muted);
  font: 500 0.65rem/1 "JetBrains Mono", ui-monospace, monospace;
}

.chapter-nav {
  display: grid;
}

.chapter-tab {
  display: flex;
  align-items: center;
  width: 100%;
  min-height: 2.55rem;
  padding: 0.5rem 0.85rem;
  border: 0;
  border-left: 2px solid transparent;
  border-bottom: 1px solid var(--border-hairline);
  background: transparent;
  color: var(--ink-muted);
  text-align: left;
  font-size: 0.78rem;
  line-height: 1.35;
  cursor: pointer;
}

.chapter-tab:last-child { border-bottom: 0; }
.chapter-tab:hover { background: var(--bg-elevated); color: var(--ink-primary); }
.chapter-tab.is-active {
  border-left-color: var(--accent-teal);
  background: var(--bg-active);
  color: var(--ink-primary);
  font-weight: 600;
}

.dossier-sheet {
  padding: 1.35rem clamp(1rem, 2.5vw, 1.85rem);
  min-height: 28rem;
}

.chapter-body {
  display: grid;
  gap: 1.1rem;
  max-width: 70ch;
}

.chapter-header {
  padding-bottom: 0.75rem;
  border-bottom: 1px solid var(--border-hairline);
}

.chapter-header h2 {
  margin: 0;
  font-size: 1.18rem;
  line-height: 1.25;
  font-weight: 650;
  color: var(--ink-primary);
}

.chapter-summary {
  margin: 0.35rem 0 0;
  color: var(--ink-muted);
  font-size: 0.82rem;
  line-height: 1.5;
}

.chapter-section { display: grid; gap: 0.45rem; }
.chapter-section h3, .overview-block h3 {
  margin: 0;
  color: var(--ink-primary);
  font-size: 0.88rem;
  font-weight: 600;
}

.overview-block {
  display: grid;
  gap: 0.4rem;
  padding: 0.85rem 1rem;
  border: 1px solid var(--border-hairline);
  border-radius: 3px;
  background: var(--bg-canvas);
}

.overview-block p, .chapter-section > p {
  margin: 0;
  color: var(--ink-secondary);
  line-height: 1.6;
}

.empty-note { color: var(--ink-muted); font-size: 0.82rem; font-style: italic; }

.note-register {
  margin: 0;
  padding: 0;
  list-style: none;
  border-top: 1px solid var(--border-hairline);
}

.note-register li {
  display: grid;
  grid-template-columns: 2rem minmax(0, 1fr);
  gap: 0.6rem;
  padding: 0.65rem 0.25rem;
  border-bottom: 1px solid var(--border-hairline);
}

.note-register p { margin: 0; color: var(--ink-secondary); line-height: 1.6; }
.note-index { color: var(--accent-teal); font: 600 0.68rem/1.6 "JetBrains Mono", ui-monospace, monospace; }

.tech-register { border-top: 1px solid var(--border-hairline); }

.tech-row {
  display: grid;
  grid-template-columns: 2rem minmax(0, 1fr) auto;
  gap: 0.6rem;
  align-items: start;
  padding: 0.7rem 0.25rem;
  border-bottom: 1px solid var(--border-hairline);
}

.tech-body { display: grid; gap: 0.25rem; min-width: 0; }
.tech-top { display: flex; align-items: center; gap: 0.5rem; flex-wrap: wrap; }
.tech-top strong { font: 600 0.84rem/1.35 "JetBrains Mono", ui-monospace, monospace; color: var(--ink-primary); }

.category-stamp {
  padding: 0.1rem 0.35rem;
  border-radius: 2px;
  border: 1px solid var(--border-hairline);
  background: var(--bg-canvas);
  color: var(--ink-muted);
  font: 500 0.6rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  text-transform: uppercase;
}

.tech-body p { margin: 0; color: var(--ink-muted); font-size: 0.78rem; line-height: 1.5; }

.verify-stamp {
  flex: none;
  padding: 0.16rem 0.42rem;
  border-radius: 2px;
  border: 1px solid var(--accent-teal-border);
  background: var(--accent-teal-dim);
  color: var(--accent-teal);
  font: 600 0.6rem/1.3 "JetBrains Mono", ui-monospace, monospace;
  letter-spacing: 0.04em;
}

.tech-row[data-verified="false"] .verify-stamp {
  border-color: var(--border-hairline);
  background: var(--bg-elevated);
  color: var(--ink-muted);
}

.tech-row[data-verified="unknown"] .verify-stamp {
  border-color: var(--accent-amber-border);
  background: var(--accent-amber-dim);
  color: var(--accent-amber);
}

.citation-loading { display: grid; gap: 0.5rem; }
.loading-row { height: 4rem; }

.citation-register {
  margin: 0;
  padding: 0;
  list-style: none;
  border-top: 1px solid var(--border-hairline);
}

.citation-register li { border-bottom: 1px solid var(--border-hairline); }

.citation-button {
  display: grid;
  grid-template-columns: 2rem minmax(0, 1fr);
  gap: 0.6rem;
  width: 100%;
  padding: 0.75rem 0.4rem;
  border: 0;
  background: transparent;
  text-align: left;
  cursor: pointer;
}

.citation-button:hover { background: var(--bg-elevated); }
.citation-body { display: grid; gap: 0.3rem; min-width: 0; }
.citation-top { display: flex; align-items: flex-start; justify-content: space-between; gap: 0.6rem; flex-wrap: wrap; }
.citation-top strong { font-size: 0.84rem; line-height: 1.4; color: var(--ink-primary); }
.confidence-stamp { flex: none; color: var(--accent-teal); font: 600 0.65rem/1.4 "JetBrains Mono", ui-monospace, monospace; }
.citation-snippet { color: var(--ink-secondary); font-size: 0.78rem; line-height: 1.5; }
.citation-url { color: var(--ink-muted); font: 500 0.66rem/1.4 "JetBrains Mono", ui-monospace, monospace; overflow-wrap: anywhere; }

.dossier-sheet[data-size="sm"] { font-size: 0.82rem; }
.dossier-sheet[data-size="base"] { font-size: 0.9rem; }
.dossier-sheet[data-size="lg"] { font-size: 1rem; }

@media (max-width: 900px) {
  .reader-grid { grid-template-columns: minmax(0, 1fr); }
  .chapter-index { position: static; }
  .chapter-nav { display: flex; overflow-x: auto; }
  .chapter-tab {
    flex: none;
    border-left: 0;
    border-bottom: 2px solid transparent;
    border-right: 1px solid var(--border-hairline);
    white-space: nowrap;
  }
  .chapter-tab.is-active {
    border-left-color: transparent;
    border-bottom-color: var(--accent-teal);
  }
}

@media (max-width: 620px) {
  .font-button { min-height: 44px; min-width: 2.75rem; }
  .tech-row { grid-template-columns: 1.6rem minmax(0, 1fr); }
  .verify-stamp { grid-column: 2; justify-self: start; }
}
</style>
