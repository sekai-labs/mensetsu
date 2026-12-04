<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useI18n } from 'vue-i18n'
import { useInterviewService } from '~/features/interviews/services/interview.service'
import type { UpdateCandidateProfileRequestDto } from '~/features/interviews/models/interview.model'
import AppInput from '~/components/ui/AppInput.vue'
import {
  User,
  Phone,
  Briefcase,
  CheckCircle2,
  AlertCircle,
  Plus,
  X,
  Lock,
  Loader2,
} from 'lucide-vue-next'

definePageMeta({
  layout: 'default',
})

const { t } = useI18n()
const { getUserProfile, getCandidateProfile, updateCandidateProfile } = useInterviewService()

const isLoading = ref<boolean>(true)
const isSaving = ref<boolean>(false)
const loadError = ref<string>('')
const saveSuccess = ref<boolean>(false)
const saveError = ref<string>('')

// Read-only Identity Fields
const identityName = ref<string>('')
const identityEmail = ref<string>('')
const identityRole = ref<string>('')

// Editable Contact Fields
const phone = ref<string>('')
const location = ref<string>('')
const linkedinUrl = ref<string>('')
const githubUrl = ref<string>('')
const portfolioUrl = ref<string>('')

// Editable Job Targets
const targetRole = ref<string>('')
const targetLocations = ref<string[]>([])
const requiredKeywords = ref<string[]>([])
const excludedKeywords = ref<string[]>([])

// Inputs for tag addition
const newLocationInput = ref<string>('')
const newRequiredInput = ref<string>('')
const newExcludedInput = ref<string>('')

// Validation regex & helpers
const phoneRegex = /^[\d\s+\-.()]{7,20}$/
/**
 * Validates an optional phone number as 7-20 allowed characters with at least 7 digits.
 *
 * @param val Raw phone input; blank is treated as valid because the field is optional.
 * @returns `true` when blank or well-formed, otherwise `false`.
 */
const validatePhone = (val: string): boolean => {
  if (!val.trim()) return true
  const trimmed = val.trim()
  if (!phoneRegex.test(trimmed)) return false
  const digitCount = (trimmed.match(/\d/g) || []).length
  return digitCount >= 7
}

/**
 * Validates an optional HTTPS URL, rejecting credentials and overlong input.
 *
 * @param val Raw URL input; blank is treated as valid.
 * @returns `true` when blank or a credential-free `https:` URL, else `false`.
 */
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

/**
 * Validation message for the phone field, empty when valid or blank.
 *
 * @returns Translated error text or an empty string.
 */
const phoneError = computed(() => {
  if (!phone.value.trim()) return ''
  return validatePhone(phone.value) ? '' : t('profile.errors.invalidPhone')
})

/**
 * Validation message for the location field.
 *
 * @returns Translated error text or an empty string.
 */
const locationError = computed(() => {
  return location.value.trim().length <= 120 ? '' : t('profile.errors.locationTooLong')
})

/**
 * Validation message for the LinkedIn URL field.
 *
 * @returns Translated error text or an empty string.
 */
const linkedinError = computed(() => {
  if (!linkedinUrl.value.trim()) return ''
  return validateHttpsUrl(linkedinUrl.value) ? '' : t('profile.errors.invalidHttpsUrl')
})

/**
 * Validation message for the GitHub URL field.
 *
 * @returns Translated error text or an empty string.
 */
const githubError = computed(() => {
  if (!githubUrl.value.trim()) return ''
  return validateHttpsUrl(githubUrl.value) ? '' : t('profile.errors.invalidHttpsUrl')
})

/**
 * Validation message for the portfolio URL field.
 *
 * @returns Translated error text or an empty string.
 */
const portfolioError = computed(() => {
  if (!portfolioUrl.value.trim()) return ''
  return validateHttpsUrl(portfolioUrl.value) ? '' : t('profile.errors.invalidHttpsUrl')
})

/**
 * Validation message for the target role field.
 *
 * @returns Translated error text or an empty string.
 */
const targetRoleError = computed(() => {
  return targetRole.value.trim().length <= 120 ? '' : t('profile.errors.targetRoleTooLong')
})

// Overlap validation between required and excluded keywords (case-folded)
/**
 * Detects case-folded overlap between required and excluded keywords.
 *
 * @returns Translated conflict message naming the first duplicate, or an
 * empty string when the sets are disjoint.
 */
const keywordOverlapError = computed(() => {
  const reqFolded = new Set(requiredKeywords.value.map((k) => k.trim().toLowerCase()))
  for (const ex of excludedKeywords.value) {
    if (reqFolded.has(ex.trim().toLowerCase())) {
      return t('profile.errors.keywordOverlap', { keyword: ex })
    }
  }
  return ''
})

/**
 * Whether every profile field currently passes client-side validation.
 *
 * @returns `true` when no field error is present, so the form may be saved.
 */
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

/**
 * Adds the trimmed new-location input to `targetLocations`.
 *
 * Skips blanks, values over 80 chars, lists already at 20 entries, and
 * case-insensitive duplicates. Clears the input after adding.
 */
const addTargetLocation = () => {
  const val = newLocationInput.value.trim()
  if (!val || val.length > 80 || targetLocations.value.length >= 20) return
  const folded = val.toLowerCase()
  if (!targetLocations.value.some((item) => item.toLowerCase() === folded)) {
    targetLocations.value.push(val)
  }
  newLocationInput.value = ''
}

/**
 * Removes a target location by index.
 *
 * @param idx Index into `targetLocations`.
 */
const removeTargetLocation = (idx: number) => {
  targetLocations.value.splice(idx, 1)
}

/**
 * Adds the trimmed new required-keyword input to `requiredKeywords`.
 *
 * Skips blanks, values over 80 chars, lists at 20 entries, and
 * case-insensitive duplicates. Clears the input after adding.
 */
const addRequiredKeyword = () => {
  const val = newRequiredInput.value.trim()
  if (!val || val.length > 80 || requiredKeywords.value.length >= 20) return
  const folded = val.toLowerCase()
  if (!requiredKeywords.value.some((item) => item.toLowerCase() === folded)) {
    requiredKeywords.value.push(val)
  }
  newRequiredInput.value = ''
}

/**
 * Removes a required keyword by index.
 *
 * @param idx Index into `requiredKeywords`.
 */
const removeRequiredKeyword = (idx: number) => {
  requiredKeywords.value.splice(idx, 1)
}

/**
 * Adds the trimmed new excluded-keyword input to `excludedKeywords`.
 *
 * Skips blanks, values over 80 chars, lists at 20 entries, and
 * case-insensitive duplicates. Clears the input after adding.
 */
const addExcludedKeyword = () => {
  const val = newExcludedInput.value.trim()
  if (!val || val.length > 80 || excludedKeywords.value.length >= 20) return
  const folded = val.toLowerCase()
  if (!excludedKeywords.value.some((item) => item.toLowerCase() === folded)) {
    excludedKeywords.value.push(val)
  }
  newExcludedInput.value = ''
}

/**
 * Removes an excluded keyword by index.
 *
 * @param idx Index into `excludedKeywords`.
 */
const removeExcludedKeyword = (idx: number) => {
  excludedKeywords.value.splice(idx, 1)
}

/**
 * Loads identity and candidate profile data and seeds the editable fields.
 *
 * Runs both requests in parallel, copies array fields defensively, and maps
 * API errors into `loadError`; toggles `isLoading`.
 *
 * @returns Resolves when both requests settle.
 */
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

/**
 * Validates and saves the candidate profile.
 *
 * No-ops when the form is invalid or a save is already running. Builds the
 * request DTO (trimmed strings become `null` when blank), shows success for
 * 4 seconds, and exposes API errors via `saveError`.
 *
 * @returns Resolves after the save attempt.
 */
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
  <div class="notebook-page">
    <header class="page-heading">
      <div>
        <h1>{{ $t('profile.title') }}</h1>
        <p class="page-lede">{{ $t('profile.description') }}</p>
      </div>
    </header>

    <div v-if="isLoading" class="loading-register" role="status" aria-busy="true">
      <span class="sr-only">{{ $t('profile.loading') }}</span>
      <div v-for="n in 3" :key="n" class="loading-row">
        <span class="loading-line loading-index"></span>
        <span class="loading-line loading-main"></span>
        <span class="loading-line loading-side"></span>
      </div>
    </div>

    <div v-else-if="loadError" class="state-message state-error" role="alert">
      <p>{{ loadError }}</p>
      <button type="button" class="text-button" @click="loadProfile">
        {{ $t('common.retry') }}
      </button>
    </div>

    <form v-else class="profile-form" @submit.prevent="handleSave">
      <section class="form-sheet" aria-labelledby="identity-title">
        <div class="sheet-heading">
          <div class="sheet-title">
            <User class="sheet-icon" aria-hidden="true" />
            <div>
              <h2 id="identity-title">{{ $t('profile.identityTitle') }}</h2>
            </div>
          </div>
          <span class="read-only-chip">
            <Lock class="action-icon" aria-hidden="true" />
            {{ $t('profile.readOnlyIdentity') }}
          </span>
        </div>

        <div class="field-grid">
          <AppInput
            :model-value="identityName"
            :label="$t('profile.fullName')"
            disabled
          />
          <AppInput
            :model-value="identityEmail"
            :label="$t('profile.email')"
            disabled
          />
        </div>
      </section>

      <section class="form-sheet" aria-labelledby="contact-title">
        <div class="sheet-heading">
          <div class="sheet-title">
            <Phone class="sheet-icon" aria-hidden="true" />
            <div>
              <h2 id="contact-title">{{ $t('profile.contactTitle') }}</h2>
            </div>
          </div>
        </div>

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
        </div>

        <div class="field-stack">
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
          <AppInput
            v-model="portfolioUrl"
            id="profile-portfolio"
            :label="$t('profile.portfolioUrl')"
            placeholder="https://example.com"
            :error="portfolioError"
          />
        </div>
      </section>

      <section class="form-sheet" aria-labelledby="targets-title">
        <div class="sheet-heading">
          <div class="sheet-title">
            <Briefcase class="sheet-icon" aria-hidden="true" />
            <div>
              <h2 id="targets-title">{{ $t('profile.targetsTitle') }}</h2>
            </div>
          </div>
        </div>

        <AppInput
          v-model="targetRole"
          id="profile-target-role"
          :label="$t('profile.targetRole')"
          :placeholder="$t('profile.targetRolePlaceholder')"
          :error="targetRoleError"
        />

        <div class="tag-group">
          <label class="tag-label" for="profile-new-location">
            {{ $t('profile.targetLocations') }}
            <span class="tag-count">({{ targetLocations.length }}/20)</span>
          </label>
          <div class="tag-add">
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
              class="add-button"
              :disabled="!newLocationInput.trim() || targetLocations.length >= 20"
              @click="addTargetLocation"
            >
              <Plus class="action-icon" aria-hidden="true" />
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

        <div class="tag-group">
          <label class="tag-label" for="profile-new-required">
            {{ $t('profile.requiredKeywords') }}
            <span class="tag-count">({{ requiredKeywords.length }}/20)</span>
          </label>
          <div class="tag-add">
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
              class="add-button"
              :disabled="!newRequiredInput.trim() || requiredKeywords.length >= 20"
              @click="addRequiredKeyword"
            >
              <Plus class="action-icon" aria-hidden="true" />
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

        <div class="tag-group">
          <label class="tag-label" for="profile-new-excluded">
            {{ $t('profile.excludedKeywords') }}
            <span class="tag-count">({{ excludedKeywords.length }}/20)</span>
          </label>
          <div class="tag-add">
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
              class="add-button"
              :disabled="!newExcludedInput.trim() || excludedKeywords.length >= 20"
              @click="addExcludedKeyword"
            >
              <Plus class="action-icon" aria-hidden="true" />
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

        <div v-if="keywordOverlapError" class="state-message state-error" role="alert">
          <AlertCircle class="action-icon" aria-hidden="true" />
          <span>{{ keywordOverlapError }}</span>
        </div>
      </section>

      <div v-if="saveSuccess" class="state-message state-success" role="status">
        <CheckCircle2 class="action-icon" aria-hidden="true" />
        <span>{{ $t('profile.saveSuccess') }}</span>
      </div>

      <div v-if="saveError" class="state-message state-error" role="alert">
        <AlertCircle class="action-icon" aria-hidden="true" />
        <span>{{ saveError }}</span>
      </div>

      <div class="form-actions">
        <button
          type="submit"
          class="save-button"
          :disabled="!isValid || isSaving"
          :aria-busy="isSaving"
        >
          <Loader2 v-if="isSaving" class="action-icon is-spinning" aria-hidden="true" />
          <span>{{ $t('common.save') }}</span>
        </button>
      </div>
    </form>
  </div>
</template>

<style scoped>
.notebook-page {
  display: grid;
  gap: 1.15rem;
  color: var(--ink-primary);
  max-width: 78rem;
  margin: 0 auto;
}
.page-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 1.25rem;
  border-bottom: 1px solid var(--border-hairline);
  padding-bottom: 1rem;
}
.page-heading h1 { font-size: 1.5rem; line-height: 1.2; font-weight: 650; letter-spacing: -0.02em; color: var(--ink-primary); }
.page-lede { max-width: 64ch; margin-top: 0.35rem; color: var(--ink-secondary); font-size: 0.875rem; }
.action-icon { width: 0.9rem; height: 0.9rem; flex: none; }
.profile-form { display: grid; gap: 1rem; max-width: 58rem; }
.form-sheet {
  display: grid;
  gap: 0.9rem;
  padding: 1.05rem 1.15rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
}
.sheet-heading {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 1rem;
  flex-wrap: wrap;
  padding-bottom: 0.65rem;
  border-bottom: 1px solid var(--border-hairline);
}
.sheet-title { display: flex; align-items: center; gap: 0.5rem; min-width: 0; }
.sheet-icon { width: 1rem; height: 1rem; color: var(--accent-teal); flex: none; }
.sheet-heading h2 { font-size: 1rem; line-height: 1.25; font-weight: 600; letter-spacing: -0.01em; color: var(--ink-primary); }
.read-only-chip {
  display: inline-flex;
  align-items: center;
  gap: 0.3rem;
  color: var(--ink-muted);
  font: 600 0.6875rem/1.4 var(--font-mono);
  text-transform: uppercase;
  letter-spacing: 0.03em;
}
.field-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.85rem 1rem; }
.field-stack { display: grid; gap: 0.75rem; padding-top: 0.65rem; border-top: 1px solid var(--border-hairline); }
.profile-form :deep(input) {
  min-height: 2.5rem;
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  border-color: var(--border-hairline);
  color: var(--ink-primary);
  font-size: 0.84rem;
}
.profile-form :deep(input.border-rose-300) { border-color: var(--accent-coral); }
.profile-form :deep(input:focus) { border-color: var(--accent-teal); box-shadow: none; outline: none; }
.profile-form :deep(input:disabled) { background: var(--bg-chrome); opacity: 1; color: var(--ink-muted); }
.tag-group { display: grid; gap: 0.45rem; padding-top: 0.65rem; border-top: 1px solid var(--border-hairline); }
.tag-label { color: var(--ink-primary); font-size: 0.78rem; font-weight: 600; }
.tag-count { color: var(--ink-muted); font: 500 0.6875rem/1.4 var(--font-mono); margin-left: 0.25rem; }
.tag-add { display: flex; align-items: stretch; gap: 0.5rem; }
.tag-add input {
  flex: 1;
  min-width: 0;
  min-height: 2.5rem;
  padding: 0.4rem 0.65rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font-size: 0.84rem;
}
.tag-add input::placeholder { color: var(--ink-muted); }
.tag-add input:focus { border-color: var(--accent-teal); outline: none; }
.add-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.3rem;
  flex: none;
  min-height: 2.5rem;
  padding: 0.35rem 0.7rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-sm);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
}
.add-button:hover:not(:disabled) { border-color: var(--border-strong); background: var(--bg-elevated); }
.add-button:disabled { opacity: 0.45; cursor: not-allowed; }
.tag-list { display: flex; flex-wrap: wrap; gap: 0.4rem; padding-top: 0.2rem; }
.tag {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  padding: 0.22rem 0.35rem 0.22rem 0.5rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-xs);
  background: var(--bg-canvas);
  color: var(--ink-primary);
  font-size: 0.75rem;
  line-height: 1.4;
  overflow-wrap: anywhere;
}
.tag.is-location { border-color: var(--border-strong); }
.tag.is-required { border-color: var(--accent-teal-border); background: var(--accent-teal-dim); color: var(--accent-teal); }
.tag.is-excluded { border-color: var(--accent-coral-border); background: var(--accent-coral-dim); color: var(--accent-coral); }
.tag-remove { display: inline-flex; align-items: center; justify-content: center; flex: none; min-width: 1.4rem; min-height: 1.4rem; padding: 0; border: 0; background: transparent; color: inherit; opacity: 0.75; cursor: pointer; }
.tag-remove:hover { opacity: 1; }
.tag-icon { width: 0.78rem; height: 0.78rem; }
.state-message {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 0.8rem;
  flex-wrap: wrap;
  padding: 0.85rem 1rem;
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  color: var(--ink-secondary);
  font-size: 0.84rem;
  line-height: 1.5;
}
.state-error { border-color: var(--accent-coral-border); background: var(--accent-coral-dim); color: var(--accent-coral); }
.state-success { border-color: var(--accent-teal-border); background: var(--accent-teal-dim); color: var(--accent-teal); font-weight: 600; }
.form-actions { display: flex; justify-content: flex-end; padding-top: 0.25rem; }
.save-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 0.4rem;
  min-height: 2.55rem;
  padding: 0.45rem 1rem;
  border: 1px solid var(--accent-teal);
  border-radius: var(--radius-sm);
  background: var(--accent-teal);
  color: var(--accent-teal-ink);
  font-size: 0.84rem;
  font-weight: 650;
  cursor: pointer;
}
.save-button:hover:not(:disabled) { filter: brightness(1.06); }
.save-button:disabled { opacity: 0.5; cursor: not-allowed; }
.is-spinning { animation: spin 1s linear infinite; }
.loading-register {
  border: 1px solid var(--border-hairline);
  border-radius: var(--radius-md);
  background: var(--bg-panel);
  padding: 0.85rem 1rem 0;
}
.loading-row { display: grid; grid-template-columns: 2.25rem minmax(0, 1fr) 6rem; gap: 0.85rem; align-items: center; padding: 0.95rem 0.1rem; border-bottom: 1px solid var(--border-hairline); }
.loading-line { height: 0.75rem; border-radius: var(--radius-sm); background: linear-gradient(90deg, var(--bg-chrome) 25%, var(--bg-elevated) 50%, var(--bg-chrome) 75%); background-size: 200% 100%; animation: loading-sweep 1.4s ease-in-out infinite; }
.loading-index { width: 1.4rem; }
.loading-main { width: min(100%, 26rem); }
.loading-side { width: 5rem; justify-self: end; }
.text-button { border: 0; background: none; padding: 0; color: var(--accent-teal); font-size: 0.78rem; font-weight: 600; text-decoration: underline; text-underline-offset: 3px; cursor: pointer; }
.sr-only { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0, 0, 0, 0); white-space: nowrap; border: 0; }
.notebook-page :focus-visible { outline: 2px solid var(--accent-teal); outline-offset: 2px; }
@keyframes loading-sweep { to { background-position: -200% 0; } }
@keyframes spin { to { transform: rotate(360deg); } }
@media (max-width: 700px) {
  .field-grid { grid-template-columns: minmax(0, 1fr); }
  .tag-add { align-items: stretch; flex-direction: column; }
  .add-button { min-height: 44px; }
}
@media (max-width: 560px) {
  .page-heading h1 { font-size: 1.35rem; }
  .form-sheet { padding: 0.9rem; }
  .save-button { width: 100%; min-height: 44px; }
  .tag-remove { min-width: 44px; min-height: 44px; margin: -0.55rem -0.35rem -0.55rem 0; }
}
@media (prefers-reduced-motion: reduce) { .loading-line, .is-spinning { animation: none; } }
</style>
