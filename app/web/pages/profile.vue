<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import type { UpdateCandidateProfileRequestDto } from '~/features/interviews/models/interview.model'
import { getUserInitials } from '~/utils/user-initials'
import AppInput from '~/components/ui/AppInput.vue'
import AppButton from '~/components/ui/AppButton.vue'
import {
  CheckCircle2,
  AlertCircle,
  Plus,
  X,
  Lock,
  Loader2,
} from 'lucide-vue-next'

definePageMeta({
  layout: 'settings',
})

const { t } = useI18n()
const { getUserProfile, getCandidateProfile, updateCandidateProfile } = useInterviewService()

const isLoading = ref<boolean>(true)
const isSaving = ref<boolean>(false)
const loadError = ref<string>('')
const saveSuccess = ref<boolean>(false)
const saveError = ref<string>('')

const identityName = ref<string>('')
const identityEmail = ref<string>('')
const identityRole = ref<string>('')

const phone = ref<string>('')
const location = ref<string>('')
const linkedinUrl = ref<string>('')
const githubUrl = ref<string>('')
const portfolioUrl = ref<string>('')

const targetRole = ref<string>('')
const targetLocations = ref<string[]>([])
const requiredKeywords = ref<string[]>([])
const excludedKeywords = ref<string[]>([])

const newLocationInput = ref<string>('')
const newRequiredInput = ref<string>('')
const newExcludedInput = ref<string>('')

const initials = computed(() => getUserInitials(identityName.value, identityEmail.value))

const phoneRegex = /^[\d\s+\-.()]{7,20}$/
const validatePhone = (val: string): boolean => {
  if (!val.trim()) return true
  const trimmed = val.trim()
  if (!phoneRegex.test(trimmed)) return false
  const digitCount = (trimmed.match(/\d/g) || []).length
  return digitCount >= 7
}

const validateHttpsUrl = (val: string): boolean => {
  if (!val.trim()) return true
  const trimmed = val.trim()
  if (trimmed.length > 2048) return false
  try {
    const parsed = new URL(trimmed)
    return parsed.protocol === 'https:' && !parsed.username && !parsed.password
  } catch {
    return false
  }
}

const phoneError = computed(() => {
  if (!phone.value.trim()) return ''
  return validatePhone(phone.value) ? '' : t('profile.errors.invalidPhone')
})

const locationError = computed(() => {
  return location.value.trim().length <= 120 ? '' : t('profile.errors.locationTooLong')
})

const linkedinError = computed(() => {
  if (!linkedinUrl.value.trim()) return ''
  return validateHttpsUrl(linkedinUrl.value) ? '' : t('profile.errors.invalidHttpsUrl')
})

const githubError = computed(() => {
  if (!githubUrl.value.trim()) return ''
  return validateHttpsUrl(githubUrl.value) ? '' : t('profile.errors.invalidHttpsUrl')
})

const portfolioError = computed(() => {
  if (!portfolioUrl.value.trim()) return ''
  return validateHttpsUrl(portfolioUrl.value) ? '' : t('profile.errors.invalidHttpsUrl')
})

const targetRoleError = computed(() => {
  return targetRole.value.trim().length <= 120 ? '' : t('profile.errors.targetRoleTooLong')
})

const keywordOverlapError = computed(() => {
  const reqFolded = new Set(requiredKeywords.value.map((k) => k.trim().toLowerCase()))
  for (const ex of excludedKeywords.value) {
    if (reqFolded.has(ex.trim().toLowerCase())) {
      return t('profile.errors.keywordOverlap', { keyword: ex })
    }
  }
  return ''
})

const isValid = computed(() => {
  return (
    !phoneError.value &&
    !locationError.value &&
    !linkedinError.value &&
    !githubError.value &&
    !portfolioError.value &&
    !targetRoleError.value &&
    !keywordOverlapError.value
  )
})

const addTagToList = (list: string[], rawInput: string): string => {
  const parts = rawInput
    .split(',')
    .map((p) => p.trim())
    .filter((p) => p.length > 0 && p.length <= 80)

  for (const val of parts) {
    if (list.length >= 20) break
    const folded = val.toLowerCase()
    if (!list.some((item) => item.toLowerCase() === folded)) {
      list.push(val)
    }
  }
  return ''
}

const addTargetLocation = () => {
  newLocationInput.value = addTagToList(targetLocations.value, newLocationInput.value)
}

const removeTargetLocation = (idx: number) => {
  targetLocations.value.splice(idx, 1)
}

const addRequiredKeyword = () => {
  newRequiredInput.value = addTagToList(requiredKeywords.value, newRequiredInput.value)
}

const removeRequiredKeyword = (idx: number) => {
  requiredKeywords.value.splice(idx, 1)
}

const addExcludedKeyword = () => {
  newExcludedInput.value = addTagToList(excludedKeywords.value, newExcludedInput.value)
}

const removeExcludedKeyword = (idx: number) => {
  excludedKeywords.value.splice(idx, 1)
}

const loadProfile = async () => {
  isLoading.value = true
  loadError.value = ''
  try {
    const [identity, profile] = await Promise.all([getUserProfile(), getCandidateProfile()])
    identityName.value = identity.name || ''
    identityEmail.value = identity.email || ''
    identityRole.value = identity.role || ''

    phone.value = profile.phone || ''
    location.value = profile.location || ''
    linkedinUrl.value = profile.linkedin_url || ''
    githubUrl.value = profile.github_url || ''
    portfolioUrl.value = profile.portfolio_url || ''
    targetRole.value = profile.target_role || ''

    targetLocations.value = [...profile.target_locations]
    requiredKeywords.value = [...profile.required_keywords]
    excludedKeywords.value = [...profile.excluded_keywords]
  } catch (err: unknown) {
    if (err && typeof err === 'object') {
      const apiErr = err as { data?: { error?: { message?: string } }; message?: string }
      loadError.value = apiErr.data?.error?.message || apiErr.message || t('profile.loadError')
    } else {
      loadError.value = t('profile.loadError')
    }
  } finally {
    isLoading.value = false
  }
}

const handleSave = async () => {
  if (!isValid.value || isSaving.value) return

  isSaving.value = true
  saveError.value = ''
  saveSuccess.value = false

  const payload: UpdateCandidateProfileRequestDto = {
    phone: phone.value.trim() || null,
    location: location.value.trim() || null,
    linkedin_url: linkedinUrl.value.trim() || null,
    github_url: githubUrl.value.trim() || null,
    portfolio_url: portfolioUrl.value.trim() || null,
    target_role: targetRole.value.trim() || null,
    required_keywords: requiredKeywords.value,
    excluded_keywords: excludedKeywords.value,
    target_locations: targetLocations.value,
  }

  try {
    await updateCandidateProfile(payload)
    saveSuccess.value = true
    setTimeout(() => {
      saveSuccess.value = false
    }, 4000)
  } catch (err: unknown) {
    if (err && typeof err === 'object') {
      const apiErr = err as { data?: { error?: { message?: string } }; message?: string }
      saveError.value = apiErr.data?.error?.message || apiErr.message || t('profile.saveError')
    } else {
      saveError.value = t('profile.saveError')
    }
  } finally {
    isSaving.value = false
  }
}

onMounted(() => {
  loadProfile()
})
</script>

<template>
  <div class="profile-page">
    <header class="page-head">
      <div>
        <h1>{{ $t('profile.title') }}</h1>
        <p class="page-subtitle">{{ $t('profile.description') }}</p>
      </div>

      <AppButton
        v-if="!isLoading && !loadError"
        variant="primary"
        size="md"
        :disabled="!isValid || isSaving"
        :loading="isSaving"
        @click="handleSave"
      >
        <span>{{ $t('common.save') }}</span>
      </AppButton>
    </header>

    <div v-if="saveSuccess" class="banner banner-success" role="status">
      <CheckCircle2 class="banner-icon" aria-hidden="true" />
      <span>{{ $t('profile.saveSuccess') }}</span>
    </div>

    <div v-if="saveError" class="banner banner-error" role="alert">
      <AlertCircle class="banner-icon" aria-hidden="true" />
      <span>{{ saveError }}</span>
    </div>

    <div v-if="isLoading" class="skeleton-list" role="status" aria-busy="true">
      <span class="sr-only">{{ $t('profile.loading') }}</span>
      <div v-for="n in 3" :key="n" class="skeleton-row">
        <div class="skeleton-left" />
        <div class="skeleton-right" />
      </div>
    </div>

    <div v-else-if="loadError" class="banner banner-error" role="alert">
      <span>{{ loadError }}</span>
      <button type="button" class="retry-btn" @click="loadProfile">
        {{ $t('common.retry') }}
      </button>
    </div>

    <form v-else class="profile-sections" @submit.prevent="handleSave">
      <section class="profile-section" aria-labelledby="identity-title">
        <div class="section-aside">
          <h2 id="identity-title">{{ $t('profile.identityTitle') }}</h2>
          <p class="section-note">
            <Lock class="inline-icon" aria-hidden="true" />
            <span>{{ $t('profile.readOnlyIdentity') }}</span>
          </p>
        </div>

        <div class="section-content">
          <div class="identity-card">
            <span class="identity-avatar" aria-hidden="true">{{ initials }}</span>
            <div class="identity-meta">
              <div class="identity-name-row">
                <strong class="identity-name">{{ identityName || 'Engineer' }}</strong>
                <span v-if="identityRole" class="identity-role">{{ identityRole }}</span>
              </div>
              <span class="identity-email">{{ identityEmail }}</span>
            </div>
          </div>
        </div>
      </section>

      <section class="profile-section" aria-labelledby="contact-title">
        <div class="section-aside">
          <h2 id="contact-title">{{ $t('profile.contactTitle') }}</h2>
          <p class="section-hint">Used for application pre-fill and resume headers.</p>
        </div>

        <div class="section-content">
          <div class="field-grid">
            <AppInput
              v-model="phone"
              id="profile-phone"
              :label="$t('profile.phone')"
              :placeholder="$t('profile.phonePlaceholder')"
              :error="phoneError"
              :hint="$t('profile.phoneHint')"
            />
            <AppInput
              v-model="location"
              id="profile-location"
              :label="$t('profile.location')"
              :placeholder="$t('profile.locationPlaceholder')"
              :error="locationError"
            />
            <AppInput
              v-model="linkedinUrl"
              id="profile-linkedin"
              :label="$t('profile.linkedinUrl')"
              placeholder="https://linkedin.com/in/username"
              :error="linkedinError"
            />
            <AppInput
              v-model="githubUrl"
              id="profile-github"
              :label="$t('profile.githubUrl')"
              placeholder="https://github.com/username"
              :error="githubError"
            />
            <div class="field-span-2">
              <AppInput
                v-model="portfolioUrl"
                id="profile-portfolio"
                :label="$t('profile.portfolioUrl')"
                placeholder="https://example.com"
                :error="portfolioError"
              />
            </div>
          </div>
        </div>
      </section>

      <section class="profile-section" aria-labelledby="targets-title">
        <div class="section-aside">
          <h2 id="targets-title">{{ $t('profile.targetsTitle') }}</h2>
          <p class="section-hint">Guides role matching and job discovery filters. Separate multiple entries with commas or Enter.</p>
        </div>

        <div class="section-content">
          <AppInput
            v-model="targetRole"
            id="profile-target-role"
            :label="$t('profile.targetRole')"
            :placeholder="$t('profile.targetRolePlaceholder')"
            :error="targetRoleError"
          />

          <div class="tag-block">
            <div class="tag-header">
              <label class="tag-label" for="profile-new-location">
                {{ $t('profile.targetLocations') }}
              </label>
              <span class="tag-count">{{ targetLocations.length }}/20</span>
            </div>
            <div class="tag-input-row">
              <input
                id="profile-new-location"
                v-model="newLocationInput"
                type="text"
                maxlength="80"
                :placeholder="$t('profile.addLocationPlaceholder')"
                @keydown.enter.prevent="addTargetLocation"
              />
              <button
                type="button"
                class="add-btn"
                :disabled="!newLocationInput.trim() || targetLocations.length >= 20"
                @click="addTargetLocation"
              >
                <Plus class="btn-icon" aria-hidden="true" />
                <span>{{ $t('common.add') }}</span>
              </button>
            </div>
            <div v-if="targetLocations.length > 0" class="tag-list">
              <span v-for="(loc, idx) in targetLocations" :key="idx" class="tag is-location">
                <span>{{ loc }}</span>
                <button
                  type="button"
                  class="tag-remove"
                  :aria-label="`Remove ${loc}`"
                  @click="removeTargetLocation(idx)"
                >
                  <X class="tag-icon" aria-hidden="true" />
                </button>
              </span>
            </div>
          </div>

          <div class="tag-block">
            <div class="tag-header">
              <label class="tag-label" for="profile-new-required">
                {{ $t('profile.requiredKeywords') }}
              </label>
              <span class="tag-count">{{ requiredKeywords.length }}/20</span>
            </div>
            <div class="tag-input-row">
              <input
                id="profile-new-required"
                v-model="newRequiredInput"
                type="text"
                maxlength="80"
                :placeholder="$t('profile.addKeywordPlaceholder')"
                @keydown.enter.prevent="addRequiredKeyword"
              />
              <button
                type="button"
                class="add-btn"
                :disabled="!newRequiredInput.trim() || requiredKeywords.length >= 20"
                @click="addRequiredKeyword"
              >
                <Plus class="btn-icon" aria-hidden="true" />
                <span>{{ $t('common.add') }}</span>
              </button>
            </div>
            <div v-if="requiredKeywords.length > 0" class="tag-list">
              <span v-for="(kw, idx) in requiredKeywords" :key="idx" class="tag is-required">
                <span>{{ kw }}</span>
                <button
                  type="button"
                  class="tag-remove"
                  :aria-label="`Remove ${kw}`"
                  @click="removeRequiredKeyword(idx)"
                >
                  <X class="tag-icon" aria-hidden="true" />
                </button>
              </span>
            </div>
          </div>

          <div class="tag-block">
            <div class="tag-header">
              <label class="tag-label" for="profile-new-excluded">
                {{ $t('profile.excludedKeywords') }}
              </label>
              <span class="tag-count">{{ excludedKeywords.length }}/20</span>
            </div>
            <div class="tag-input-row">
              <input
                id="profile-new-excluded"
                v-model="newExcludedInput"
                type="text"
                maxlength="80"
                :placeholder="$t('profile.addExcludedPlaceholder')"
                @keydown.enter.prevent="addExcludedKeyword"
              />
              <button
                type="button"
                class="add-btn"
                :disabled="!newExcludedInput.trim() || excludedKeywords.length >= 20"
                @click="addExcludedKeyword"
              >
                <Plus class="btn-icon" aria-hidden="true" />
                <span>{{ $t('common.add') }}</span>
              </button>
            </div>
            <div v-if="excludedKeywords.length > 0" class="tag-list">
              <span v-for="(kw, idx) in excludedKeywords" :key="idx" class="tag is-excluded">
                <span>{{ kw }}</span>
                <button
                  type="button"
                  class="tag-remove"
                  :aria-label="`Remove ${kw}`"
                  @click="removeExcludedKeyword(idx)"
                >
                  <X class="tag-icon" aria-hidden="true" />
                </button>
              </span>
            </div>
          </div>

          <div v-if="keywordOverlapError" class="banner banner-error" role="alert">
            <AlertCircle class="banner-icon" aria-hidden="true" />
            <span>{{ keywordOverlapError }}</span>
          </div>
        </div>
      </section>

      <div class="bottom-bar">
        <AppButton
          type="submit"
          variant="primary"
          size="md"
          :disabled="!isValid || isSaving"
          :loading="isSaving"
        >
          <span>{{ $t('common.save') }}</span>
        </AppButton>
      </div>
    </form>
  </div>
</template>

<style scoped>
.profile-page {
  display: grid;
  gap: 1.5rem;
  max-width: 64rem;
  margin: 0 auto;
  color: var(--ink-primary);
}

.page-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1rem;
  padding-bottom: 1.1rem;
  border-bottom: 1px solid var(--border-hairline);
}

.page-head h1 {
  margin: 0;
  font-size: 1.5rem;
  line-height: 1.2;
  font-weight: 700;
  letter-spacing: -0.025em;
}

.page-subtitle {
  margin: 0.3rem 0 0;
  color: var(--ink-muted);
  font-size: 0.875rem;
  max-width: 58ch;
}

.save-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.45rem;
  height: 2.35rem;
  padding: 0 1rem;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  background: var(--btn-primary-bg);
  color: var(--btn-primary-fg);
  font-size: 0.83rem;
  font-weight: 600;
  cursor: pointer;
  flex: none;
  transition: background-color 140ms ease;
}

.save-btn:hover:not(:disabled) {
  background: var(--btn-primary-hover);
}

.save-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.btn-icon {
  width: 0.9rem;
  height: 0.9rem;
  flex: none;
}

.is-spinning {
  animation: spin 0.8s linear infinite;
}

.banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.75rem;
  padding: 0.7rem 0.9rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  font-size: 0.84rem;
}

.banner-icon {
  width: 1rem;
  height: 1rem;
  flex: none;
}

.banner-success {
  border-color: var(--accent-green-border);
  background: var(--accent-green-dim);
  color: var(--accent-green);
  justify-content: flex-start;
  font-weight: 500;
}

.banner-error {
  border-color: var(--accent-coral-border);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
  justify-content: flex-start;
}

.retry-btn {
  margin-left: auto;
  border: 0;
  background: transparent;
  color: inherit;
  font-size: 0.8rem;
  font-weight: 600;
  text-decoration: underline;
  cursor: pointer;
}

.profile-sections {
  display: grid;
}

.profile-section {
  display: grid;
  grid-template-columns: minmax(13rem, 17rem) minmax(0, 1fr);
  gap: 1.5rem 2.25rem;
  padding: 1.5rem 0;
  border-bottom: 1px solid var(--border-hairline);
  align-items: start;
}

.profile-section:first-child {
  padding-top: 0.25rem;
}

.section-aside h2 {
  margin: 0;
  font-size: 0.95rem;
  font-weight: 650;
  color: var(--ink-primary);
}

.section-hint,
.section-note {
  margin: 0.3rem 0 0;
  color: var(--ink-muted);
  font-size: 0.8rem;
  line-height: 1.5;
}

.section-note {
  display: flex;
  align-items: center;
  gap: 0.35rem;
}

.inline-icon {
  width: 0.8rem;
  height: 0.8rem;
  flex: none;
}

.section-content {
  display: grid;
  gap: 1rem;
  min-width: 0;
}

.identity-card {
  display: flex;
  align-items: center;
  gap: 0.85rem;
  padding: 0.85rem 1rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
}

.identity-avatar {
  display: grid;
  place-items: center;
  width: 2.5rem;
  height: 2.5rem;
  border-radius: var(--radius-sm);
  background: var(--bg-active);
  color: var(--brand-secondary-ink);
  font-size: 0.85rem;
  font-weight: 700;
  flex: none;
}

.identity-meta {
  display: grid;
  gap: 0.12rem;
  min-width: 0;
}

.identity-name-row {
  display: flex;
  align-items: center;
  gap: 0.5rem;
  flex-wrap: wrap;
}

.identity-name {
  font-size: 0.92rem;
  font-weight: 650;
  color: var(--ink-primary);
}

.identity-role {
  padding: 0.1rem 0.45rem;
  border-radius: var(--radius-pill);
  background: var(--bg-elevated);
  color: var(--ink-secondary);
  font-size: 0.66rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.identity-email {
  font-size: 0.8rem;
  color: var(--ink-muted);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.field-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 0.9rem 1rem;
}

.field-span-2 {
  grid-column: span 2;
}

.section-content :deep(input) {
  min-height: 2.4rem;
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  border-color: var(--border-strong);
  color: var(--ink-primary);
  font-size: 0.85rem;
}

.section-content :deep(input.border-rose-300) {
  border-color: var(--accent-coral);
}

.section-content :deep(input:focus) {
  border-color: var(--brand-blue);
  box-shadow: 0 0 0 3px var(--accent-teal-dim);
  outline: none;
}

.tag-block {
  display: grid;
  gap: 0.45rem;
  padding-top: 0.5rem;
}

.tag-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.5rem;
}

.tag-label {
  font-size: 0.8rem;
  font-weight: 600;
  color: var(--ink-secondary);
}

.tag-count {
  font-family: var(--font-mono);
  font-size: 0.7rem;
  color: var(--ink-muted);
}

.tag-input-row {
  display: flex;
  gap: 0.5rem;
}

.tag-input-row input {
  flex: 1;
  min-width: 0;
  height: 2.4rem;
  padding: 0 0.75rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  color: var(--ink-primary);
  font-size: 0.85rem;
}

.tag-input-row input::placeholder {
  color: var(--ink-muted);
}

.tag-input-row input:focus {
  border-color: var(--brand-blue);
  box-shadow: 0 0 0 3px var(--accent-teal-dim);
  outline: none;
}

.add-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.3rem;
  height: 2.4rem;
  padding: 0 0.85rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-sm);
  background: var(--bg-panel);
  color: var(--ink-primary);
  font-size: 0.8rem;
  font-weight: 600;
  cursor: pointer;
  flex: none;
}

.add-btn:hover:not(:disabled) {
  background: var(--bg-elevated);
}

.add-btn:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.tag-list {
  display: flex;
  flex-wrap: wrap;
  gap: 0.4rem;
  margin-top: 0.15rem;
}

.tag {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  padding: 0.22rem 0.4rem 0.22rem 0.55rem;
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-xs);
  background: var(--bg-panel);
  color: var(--ink-primary);
  font-size: 0.78rem;
  line-height: 1.35;
}

.tag.is-required {
  border-color: var(--accent-teal-border);
  background: var(--accent-teal-dim);
  color: var(--brand-blue);
}

.tag.is-excluded {
  border-color: var(--accent-coral-border);
  background: var(--accent-coral-dim);
  color: var(--accent-coral);
}

.tag-remove {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 1.25rem;
  height: 1.25rem;
  padding: 0;
  border: 0;
  border-radius: var(--radius-xs);
  background: transparent;
  color: inherit;
  opacity: 0.75;
  cursor: pointer;
}

.tag-remove:hover {
  opacity: 1;
}

.tag-icon {
  width: 0.78rem;
  height: 0.78rem;
}

.bottom-bar {
  display: flex;
  justify-content: flex-end;
  padding-top: 1.25rem;
}

.skeleton-list {
  display: grid;
  gap: 1.5rem;
}

.skeleton-row {
  display: grid;
  grid-template-columns: 15rem minmax(0, 1fr);
  gap: 2rem;
  padding: 1.25rem 0;
  border-bottom: 1px solid var(--border-hairline);
}

.skeleton-left,
.skeleton-right {
  height: 3.5rem;
  border-radius: var(--radius-sm);
  background: linear-gradient(90deg, var(--bg-elevated) 25%, var(--bg-panel) 50%, var(--bg-elevated) 75%);
  background-size: 200% 100%;
  animation: sweep 1.4s ease-in-out infinite;
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
}

@keyframes sweep {
  to {
    background-position: -200% 0;
  }
}

@keyframes spin {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 820px) {
  .profile-section,
  .skeleton-row {
    grid-template-columns: minmax(0, 1fr);
    gap: 1rem;
  }
}

@media (max-width: 600px) {
  .page-head {
    flex-direction: column;
    align-items: stretch;
  }
  .field-grid {
    grid-template-columns: minmax(0, 1fr);
  }
  .field-span-2 {
    grid-column: span 1;
  }
  .save-btn {
    width: 100%;
    height: 2.75rem;
  }
}
</style>
