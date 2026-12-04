#!/usr/bin/env bash
set -euo pipefail

# Upgrade an existing mensetsu database to the canonical schema without
# replaying the historical data migrations in 001-009.
#
# The API applies its own ordered MIGRATIONS table and records every version in
# schema_migration. This script uses the same inventory and the same history
# table so both paths agree:
#
#   * 001-009 are the historical baseline. They are never replayed. If
#     schema_migration is empty the script fails closed. --baseline-report
#     prints read-only 002-009 table/field/index/assertion fingerprints; a
#     baseline can be recorded only with --baseline-001-009-after-backup, and
#     only when every fingerprint passes. The flag is also the operator's
#     assertion that a verified, restorable backup exists and that this
#     database has independently reached the 001-009 schema state.
#   * 010-021 are applied in canonical order, only when missing from
#     schema_migration. The resume upload preflight, base64 backfill, and
#     submitted-application inspection are kept exactly where their migrations
#     need them.
#
# A version is recorded only after its SQL succeeds. If the process stops
# between applying a migration and recording it, the next run re-applies that
# version; every forward migration is written to be safely re-applied.
#
# Run `infra/verify_and_migrate.sh --check` for an offline inventory check that
# proves this script, the migration files, and the API's MIGRATIONS table agree.
#
# The resume-object backfill compiles a Rust binary in a temporary target
# outside the repository to avoid growing the default Cargo cache. Set
# RESUME_MIGRATION_TARGET_DIR to a managed low-space target if desired. Cargo
# uses its normal network policy here; CI/agent verification should set
# CARGO_NET_OFFLINE=true explicitly when dependency downloads are prohibited.
#
# Never run the applying mode against a shared or production database unless
# that is the intended operation. The script refuses any namespace/database
# other than mensetsu/production.

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$REPO_ROOT"

SURREAL_HOST="${SURREAL_HOST:-127.0.0.1:8000}"
SURREAL_USER="${SURREAL_USER:-root}"
SURREAL_PASS="${SURREAL_PASS:-root}"
SURREAL_NS="${SURREAL_NS:-mensetsu}"
SURREAL_DB="${SURREAL_DB:-production}"

MIGRATION_DIR="infra/migrations"
API_MIGRATIONS_FILE="server/api/src/contexts/workspace/infrastructure/migrations.rs"
FINAL_SCHEMA="server/api/src/schema.surql"

# Historical baseline: already represented by schema.surql for every
# installation this upgrade script supports. Recorded, never replayed.
BASELINE_MIGRATIONS=(
  001_initial_schema
  002_user_roles_and_llm_settings
  003_research_and_jd_intelligence
  004_workflow_ledger_and_runs
  005_converge_with_schema_surql
  006_store_workspace_run_inputs
  007_workflow_run_degraded
  008_llm_provider_routing_cutover
  009_workflow_run_hybrid_type
)

# Forward migrations: applied in this exact order when absent from history.
FORWARD_MIGRATIONS=(
  010_resume_objects
  011_drop_resume_base64
  012_token_usage_event_index
  013_run_idempotency
  014_cv_library
  015_saved_jobs_application_flow
  016_application_dispatch_and_saved_job_index
  017_oauth_identity_providers
  018_advisor_review_and_list_indexes
  019_collection_pagination_indexes
  020_pipeline_log_pagination
  021_remove_duplicate_pipeline_log_index
)

ALL_MIGRATIONS=("${BASELINE_MIGRATIONS[@]}" "${FORWARD_MIGRATIONS[@]}")
APPLIED=()
BASELINE_AFTER_BACKUP=0
BASELINE_REPORT_MODE=0
declare -A BASELINE_TABLE_INFO=()

# Read-only adoption evidence for the 001-009 baseline. Each entry is
# kind|migration|table|object|required substrings (~ separated, case-insensitive).
# Tables, fields, indexes, and assertion values are taken from the SQL of
# migrations 002-009. Objects that later migrations remove (for example
# resume.source_pdf_base64 and resume_upload.workspace_id) are deliberately not
# fingerprinted; only state that survives the forward migrations is required.
BASELINE_FINGERPRINTS=(
  "field|002|user|role|ASSERT~admin~member"
  "field|002|user|totp_enabled|bool~false"
  "table|002|user_llm_config||"
  "field|002|user_llm_config|provider|ASSERT~openai~anthropic~openrouter~ollama~custom"
  "index|002|user_llm_config|idx_user_provider|user_id~provider~UNIQUE"
  "table|002|company_research||"
  "index|002|company_research|idx_company_research_workspace|workspace_id~UNIQUE"
  "field|003|resume|experience_highlights|"
  "field|003|job_description|canonical_url|"
  "field|003|job_description|role_summary|"
  "field|003|claim|evidence_snippet|"
  "table|003|source_chunk||"
  "index|003|source_chunk|idx_chunk_source|source_id"
  "index|003|source_chunk|idx_chunk_workspace|workspace_id"
  "absent-index|003|skill|idx_skill_slug|"
  "table|004|workflow_run||"
  "field|004|workflow_run|status|ASSERT~pending~running~completed~failed~cancelled"
  "table|004|workflow_task||"
  "table|004|agent_execution||"
  "table|004|delegated_to||"
  "table|004|tool_invocation||"
  "table|004|artifact||"
  "table|004|execution_event||"
  "table|004|execution_log||"
  "index|004|workflow_run|idx_workflow_run_workspace|workspace_id"
  "index|004|execution_event|idx_execution_event_run_seq|run_id~seq~UNIQUE"
  "index|004|execution_log|idx_execution_log_run|run_id"
  "table|005|skill_relation||"
  "index|005|skill_relation|idx_skill_rel_ws|workspace_id"
  "table|005|pipeline_execution||"
  "index|005|pipeline_execution|idx_pipeline_exec_ws|workspace_id"
  "table|005|pipeline_log||"
  "field|005|pipeline_log|level|ASSERT~info~warn~error~debug"
  "index|005|pipeline_log|idx_pipeline_log_ws|workspace_id~timestamp"
  "field|005|skill|workspace_id|"
  "field|006|workspace|company_urls|"
  "field|006|resume|source_filename|"
  "field|007|workflow_run|degraded|bool~false"
  "field|007|workflow_run|degraded_reasons|array<string>"
  "table|008|system_llm_provider||"
  "index|008|system_llm_provider|idx_system_provider_key|provider_key~UNIQUE"
  "table|008|user_llm_provider||"
  "index|008|user_llm_provider|idx_user_provider_override|user_id~provider_key~UNIQUE"
  "table|008|user_model_routing||"
  "index|008|user_model_routing|idx_user_routing|user_id~UNIQUE"
  "table|008|system_config||"
  "index|008|system_config|idx_system_config_key|key~UNIQUE"
  "field|008|workspace|workflow_mode|ASSERT~hybrid~static~dynamic"
  "field|008|artifact|type|ASSERT~routing_decision"
  "field|009|workflow_run|type|ASSERT~static~dynamic~hybrid"
)

fail() {
  printf 'Error: %s\n' "$*" >&2
  exit 1
}

usage() {
  printf 'Usage: %s [--check | --baseline-report | --baseline-001-009-after-backup]\n' "$(basename "$0")" >&2
  printf '  --check   Validate the canonical migration inventory without contacting SurrealDB.\n' >&2
  printf '  --baseline-report\n' >&2
  printf '            Connect read-only and print the 002-009 schema fingerprint report.\n' >&2
  printf '  --baseline-001-009-after-backup\n' >&2
  printf '            Record 001-009 as applied for a pre-version-history installation.\n' >&2
  printf '            Requires every fingerprint in --baseline-report to pass. Use only\n' >&2
  printf '            after verifying a restorable backup. Without this flag an empty\n' >&2
  printf '            schema_migration history aborts.\n' >&2
}

# Verify that the canonical list is contiguous, contains no duplicates, covers
# exactly the migration files on disk, and matches the API's ordered MIGRATIONS
# table. This is the single source of truth for both runtime paths.
validate_inventory() {
  local version number previous=0 index
  declare -A seen=()

  if ((${#ALL_MIGRATIONS[@]} == 0)); then
    fail "Canonical migration inventory is empty."
  fi

  for index in "${!ALL_MIGRATIONS[@]}"; do
    version="${ALL_MIGRATIONS[$index]}"
    if [[ ! "$version" =~ ^([0-9]{3})_[a-z0-9_]+$ ]]; then
      fail "Canonical migration '$version' does not follow the NNN_name convention."
    fi
    number=$((10#${BASH_REMATCH[1]}))
    if ((number != previous + 1)); then
      fail "Canonical migration inventory is not contiguous at '$version' (expected version $((previous + 1)))."
    fi
    if [[ -n "${seen[$version]:-}" ]]; then
      fail "Canonical migration '$version' is listed more than once."
    fi
    seen[$version]=1
    previous=$number
  done

  if [[ ! -f "$API_MIGRATIONS_FILE" ]]; then
    fail "API migration inventory not found: $API_MIGRATIONS_FILE"
  fi
  if [[ ! -f "$FINAL_SCHEMA" ]]; then
    fail "Consolidated schema not found: $FINAL_SCHEMA"
  fi

  local -a disk=()
  while IFS= read -r path; do
    [[ -n "$path" ]] || continue
    disk+=("$(basename "$path" .surql)")
  done < <(find "$MIGRATION_DIR" -maxdepth 1 -type f -name '*.surql' -print | LC_ALL=C sort)

  local canonical_joined="${ALL_MIGRATIONS[*]}"
  local disk_joined="${disk[*]-}"
  if [[ "$canonical_joined" != "$disk_joined" ]]; then
    printf 'Canonical inventory does not match %s:\n' "$MIGRATION_DIR" >&2
    diff -u <(printf '%s\n' "${ALL_MIGRATIONS[@]}") <(printf '%s\n' "${disk[@]-}") >&2 || true
    fail "Classify every migration file as baseline or forward and keep the canonical order contiguous."
  fi

  if ! grep -qE 'infra/migrations/[0-9]{3}_[A-Za-z0-9_]+\.surql' "$API_MIGRATIONS_FILE"; then
    fail "No migration paths found in $API_MIGRATIONS_FILE."
  fi

  local -a api=()
  while IFS= read -r path; do
    [[ -n "$path" ]] || continue
    api+=("$(basename "$path" .surql)")
  done < <(grep -oE 'infra/migrations/[0-9]{3}_[A-Za-z0-9_]+\.surql' "$API_MIGRATIONS_FILE")

  local api_joined="${api[*]-}"
  if [[ "$canonical_joined" != "$api_joined" ]]; then
    printf 'Canonical inventory does not match the API MIGRATIONS include paths:\n' >&2
    diff -u <(printf '%s\n' "${ALL_MIGRATIONS[@]}") <(printf '%s\n' "${api[@]-}") >&2 || true
    fail "Update both the script inventory and $API_MIGRATIONS_FILE, in the same order, before migrating."
  fi

  if ! grep -qE 'version: "[0-9]{3}_[A-Za-z0-9_]+"' "$API_MIGRATIONS_FILE"; then
    fail "No migration version identifiers found in $API_MIGRATIONS_FILE."
  fi

  local -a api_versions=()
  while IFS= read -r version; do
    [[ -n "$version" ]] || continue
    api_versions+=("$version")
  done < <(grep -oE 'version: "[0-9]{3}_[A-Za-z0-9_]+"' "$API_MIGRATIONS_FILE" \
    | sed -E 's/^version: "([^"]+)"$/\1/')

  local api_versions_joined="${api_versions[*]-}"
  if [[ "$canonical_joined" != "$api_versions_joined" ]]; then
    printf 'Canonical inventory does not match the API MIGRATIONS version identifiers:\n' >&2
    diff -u <(printf '%s\n' "${ALL_MIGRATIONS[@]}") <(printf '%s\n' "${api_versions[@]-}") >&2 || true
    fail "Keep each API version identifier equal to its migration filename in $API_MIGRATIONS_FILE."
  fi

  local missing=()
  for version in "${ALL_MIGRATIONS[@]}"; do
    [[ -f "${MIGRATION_DIR}/${version}.surql" ]] || missing+=("$version")
  done
  if ((${#missing[@]} > 0)); then
    fail "Missing migration file(s): ${missing[*]}"
  fi
}

surreal_query() {
  local body="$1"
  curl --fail-with-body --silent --show-error -X POST "http://${SURREAL_HOST}/sql" \
    -u "${SURREAL_USER}:${SURREAL_PASS}" \
    -H "surreal-ns: ${SURREAL_NS}" -H "surreal-db: ${SURREAL_DB}" \
    -H "Accept: application/json" --data-binary "$body"
}

# Run a SQL body and fail on HTTP or statement errors. Prints the JSON response.
run_sql() {
  local body="$1" label="$2" response
  if ! response="$(surreal_query "$body")"; then
    fail "SurrealDB request failed while ${label}."
  fi
  if ! jq -e 'type == "array" and length > 0 and all(.[]; .status == "OK")' \
    >/dev/null <<< "$response"; then
    printf 'SurrealDB rejected %s.\n' "$label" >&2
    printf '%s\n' "$response" >&2
    exit 1
  fi
  printf '%s' "$response"
}

apply_sql_file() {
  local path="$1"
  [[ -f "$path" ]] || fail "Missing migration file: $path"
  run_sql "@$path" "migration $path" >/dev/null
}

# Read-only proof that the legacy database already contains the schema objects
# and assertions introduced by migrations 002-009. Prints an inspectable report
# and returns non-zero if any fingerprint fails. Performs no writes.
run_baseline_fingerprints() {
  echo "==> Reading read-only schema fingerprints for migrations 002-009..."
  local response tables_json info spec kind migration table object tokens
  response="$(run_sql "INFO FOR DB;" "baseline fingerprint database inspection")"
  if ! tables_json="$(jq -ce '.[0].result.tables // {}' <<< "$response")"; then
    echo "Error: baseline fingerprint report could not read the table inventory." >&2
    return 1
  fi

  declare -A wanted=()
  for spec in "${BASELINE_FINGERPRINTS[@]}"; do
    IFS='|' read -r kind migration table object tokens <<< "$spec"
    wanted[$table]=1
  done

  BASELINE_TABLE_INFO=()
  local table_name
  for table_name in "${!wanted[@]}"; do
    if jq -e --arg table "$table_name" 'has($table)' >/dev/null <<< "$tables_json"; then
      response="$(run_sql "INFO FOR TABLE \`${table_name}\`;" "baseline fingerprint table ${table_name}")"
      if ! info="$(jq -ce '.[0].result // {}' <<< "$response")"; then
        echo "Error: baseline fingerprint report could not parse table ${table_name}." >&2
        return 1
      fi
      BASELINE_TABLE_INFO[$table_name]="$info"
    else
      BASELINE_TABLE_INFO[$table_name]=""
    fi
  done

  local passed=0 failed=0 definition label reason token
  local -a required_tokens=()
  for spec in "${BASELINE_FINGERPRINTS[@]}"; do
    IFS='|' read -r kind migration table object tokens <<< "$spec"
    case "$kind" in
      table)
        if jq -e --arg table "$table" 'has($table)' >/dev/null <<< "$tables_json"; then
          printf '[PASS] %s table %s\n' "$migration" "$table"
          passed=$((passed + 1))
        else
          printf '[FAIL] %s table %s: table missing\n' "$migration" "$table"
          failed=$((failed + 1))
        fi
        ;;
      field|index|absent-index)
        definition=""
        label="$kind"
        if [[ "$kind" == "absent-index" ]]; then
          label="index"
        fi
        if [[ -z "${BASELINE_TABLE_INFO[$table]-}" ]]; then
          printf '[FAIL] %s %s %s.%s: table missing\n' "$migration" "$label" "$table" "$object"
          failed=$((failed + 1))
          continue
        fi
        if [[ "$kind" == "field" ]]; then
          definition="$(jq -r --arg name "$object" '.fields[$name] // ""' <<< "${BASELINE_TABLE_INFO[$table]}")"
        else
          definition="$(jq -r --arg name "$object" '.indexes[$name] // ""' <<< "${BASELINE_TABLE_INFO[$table]}")"
        fi
        if [[ "$kind" == "absent-index" ]]; then
          if [[ -z "$definition" ]]; then
            printf '[PASS] %s index %s.%s absent\n' "$migration" "$table" "$object"
            passed=$((passed + 1))
          else
            printf '[FAIL] %s index %s.%s: should be absent but is defined\n' "$migration" "$table" "$object"
            failed=$((failed + 1))
          fi
          continue
        fi
        if [[ -z "$definition" ]]; then
          printf '[FAIL] %s %s %s.%s: missing\n' "$migration" "$label" "$table" "$object"
          failed=$((failed + 1))
          continue
        fi
        reason=""
        if [[ -n "$tokens" ]]; then
          required_tokens=()
          IFS='~' read -r -a required_tokens <<< "$tokens"
          for token in "${required_tokens[@]}"; do
            if [[ "${definition,,}" != *"${token,,}"* ]]; then
              reason="missing '$token'"
              break
            fi
          done
        fi
        if [[ -z "$reason" ]]; then
          if [[ -n "$tokens" ]]; then
            printf '[PASS] %s %s %s.%s (requires: %s)\n' "$migration" "$label" "$table" "$object" "${tokens//\~/, }"
          else
            printf '[PASS] %s %s %s.%s\n' "$migration" "$label" "$table" "$object"
          fi
          passed=$((passed + 1))
        else
          printf '[FAIL] %s %s %s.%s: %s\n' "$migration" "$label" "$table" "$object" "$reason"
          failed=$((failed + 1))
        fi
        ;;
      *)
        printf '[FAIL] unknown fingerprint kind %s\n' "$kind"
        failed=$((failed + 1))
        ;;
    esac
  done
  printf 'Baseline fingerprint report: %d passed, %d failed.\n' "$passed" "$failed"
  ((failed == 0))
}

initialize_history() {
  run_sql "DEFINE TABLE IF NOT EXISTS schema_migration SCHEMAFULL; DEFINE FIELD IF NOT EXISTS version ON TABLE schema_migration TYPE string; DEFINE FIELD IF NOT EXISTS applied_at ON TABLE schema_migration TYPE datetime; DEFINE INDEX IF NOT EXISTS idx_schema_migration_version ON TABLE schema_migration COLUMNS version UNIQUE;" \
    "migration history initialization" >/dev/null
}

read_history() {
  local response
  response="$(run_sql "SELECT VALUE version FROM schema_migration;" "migration history read")"
  if ! jq -e 'type == "array" and length == 1 and (.[0].result | type) == "array"' \
    >/dev/null <<< "$response"; then
    fail "Migration history query returned an unexpected result."
  fi
  APPLIED=()
  while IFS= read -r version; do
    [[ -n "$version" ]] || continue
    APPLIED+=("$version")
  done < <(jq -r '.[0].result[] | tostring' <<< "$response" | LC_ALL=C sort)
}

validate_applied() {
  local version index
  if ((${#APPLIED[@]} > ${#ALL_MIGRATIONS[@]})); then
    fail "schema_migration contains ${#APPLIED[@]} versions but the canonical inventory only has ${#ALL_MIGRATIONS[@]}."
  fi

  declare -A known=()
  for version in "${ALL_MIGRATIONS[@]}"; do
    known[$version]=1
  done
  for version in "${APPLIED[@]}"; do
    if [[ -z "${known[$version]:-}" ]]; then
      fail "schema_migration contains unknown version '$version'; refusing to migrate a divergent database."
    fi
  done

  for index in "${!APPLIED[@]}"; do
    if [[ "${APPLIED[$index]}" != "${ALL_MIGRATIONS[$index]}" ]]; then
      fail "schema_migration history is not a canonical prefix: position $((index + 1)) is '${APPLIED[$index]}', expected '${ALL_MIGRATIONS[$index]}'. Repair the history or restore a backup before retrying."
    fi
  done
}

is_applied() {
  local version
  for version in "${APPLIED[@]}"; do
    [[ "$version" == "$1" ]] && return 0
  done
  return 1
}

record_baseline() {
  local version sql=""
  for version in "${BASELINE_MIGRATIONS[@]}"; do
    sql+="CREATE schema_migration:\`${version}\` SET version = '${version}', applied_at = time::now();"$'\n'
  done
  run_sql "BEGIN TRANSACTION;"$'\n'"${sql}COMMIT TRANSACTION;" \
    "baseline migration history" >/dev/null
}

record_migration() {
  local version="$1"
  run_sql "CREATE schema_migration:\`${version}\` SET version = '${version}', applied_at = time::now();" \
    "migration history record for ${version}" >/dev/null
}

require_existing_installation() {
  local response
  response="$(run_sql "INFO FOR DB;" "database inspection")"
  if ! jq -e '
      type == "array" and length == 1 and .[0].status == "OK"
      and (.[0].result.tables | type) == "object"
      and (.[0].result.tables | has("user") and has("workspace") and has("resume"))
    ' >/dev/null <<< "$response"; then
    fail "No migration history was found and the database does not contain the core user/workspace/resume tables. This looks like a fresh database: start the API once to install the consolidated schema and migration baseline instead of running this upgrade script."
  fi
}

preflight_attached_resume_uploads() {
  echo "==> Preflighting attached uploads before CV library migration..."
  local response unlinked
  response="$(run_sql "SELECT id FROM resume_upload WHERE status = 'attached' AND id NOT IN (SELECT VALUE source_upload_id FROM resume WHERE source_upload_id != NONE);" \
    "CV library preflight")"
  if ! unlinked="$(jq -er '.[0].result // [] | map(.id | tostring) | join("\n")' <<< "$response")"; then
    fail "CV library preflight returned an unexpected result."
  fi
  if [[ -n "$unlinked" ]]; then
    echo "Error: attached upload(s) without resume.source_upload_id: $unlinked; refusing CV library migration." >&2
    exit 1
  fi
}

run_resume_object_backfill() {
  local owned_target=0 target_dir
  if [[ -n "${RESUME_MIGRATION_TARGET_DIR:-}" ]]; then
    target_dir="$RESUME_MIGRATION_TARGET_DIR"
  else
    target_dir="$(mktemp -d "${TMPDIR:-/tmp}/mensetsu-resume-migration-target.XXXXXX")"
    owned_target=1
  fi
  echo "==> Compiling/running resume backfill with CARGO_TARGET_DIR=$target_dir"
  if ! CARGO_TARGET_DIR="$target_dir" CARGO_INCREMENTAL=0 CARGO_PROFILE_DEV_DEBUG=0 \
      cargo run --bin migrate-resume-objects --manifest-path server/api/Cargo.toml; then
    if ((owned_target)); then rm -rf -- "$target_dir"; fi
    echo "Backfill migration failed or reported unmigratable legacy records. Aborting before dropping base64." >&2
    exit 1
  fi
  if ((owned_target)); then rm -rf -- "$target_dir"; fi

  echo "==> Preflight check: ensuring zero remaining non-empty source_pdf_base64 records..."
  local response remaining
  response="$(run_sql "SELECT count() AS count FROM resume WHERE source_pdf_base64 != NONE AND source_pdf_base64 != NULL AND source_pdf_base64 != '' GROUP ALL;" \
    "legacy resume base64 preflight")"
  if ! remaining="$(jq -er '.[0].result[0].count | if type == "number" and . >= 0 then . else error("Invalid preflight count") end' <<< "$response")"; then
    fail "Could not determine the remaining legacy resume base64 count."
  fi
  if ((remaining > 0)); then
    echo "Error: $remaining legacy resume record(s) still have non-empty source_pdf_base64! Refusing to drop column." >&2
    exit 1
  fi
}

log_inconsistent_submitted_applications() {
  echo "==> Checking submitted applications for inconsistent workspace references..."
  local response lines
  response="$(run_sql "SELECT id, workspace_id FROM job_application WHERE status = 'submitted' AND (workspace_id = NONE OR workspace_id NOT IN (SELECT VALUE id FROM workspace) OR workspace_id.user_id != user_id);" \
    "submitted application preflight")"
  if ! lines="$(jq -er '.[0].result // [] | map((.id | tostring) + " (workspace " + (.workspace_id | tostring) + ")") | join("\n")' <<< "$response")"; then
    fail "Submitted application preflight returned an unexpected result."
  fi
  if [[ -n "$lines" ]]; then
    echo "Warning: submitted application(s) without an owned workspace require manual repair; no workspace or dispatch row will be invented:" >&2
    printf '%s\n' "$lines" >&2
  fi
}

case "${1:-}" in
  --check)
    validate_inventory
    printf 'Migration inventory OK: %d versions (%s .. %s); script, %s, and API MIGRATIONS agree.\n' \
      "${#ALL_MIGRATIONS[@]}" "${ALL_MIGRATIONS[0]}" "${ALL_MIGRATIONS[-1]}" "$MIGRATION_DIR"
    exit 0
    ;;
  --baseline-report)
    BASELINE_REPORT_MODE=1
    ;;
  --baseline-001-009-after-backup)
    BASELINE_AFTER_BACKUP=1
    ;;
  -h|--help)
    usage
    exit 0
    ;;
  "")
    ;;
  *)
    printf 'Unknown argument: %s\n' "$1" >&2
    usage
    exit 2
    ;;
esac

validate_inventory

if [[ "$SURREAL_NS" != mensetsu || "$SURREAL_DB" != production ]]; then
  echo "Migrations target mensetsu/production, but SURREAL_NS/SURREAL_DB is $SURREAL_NS/$SURREAL_DB; refusing to run." >&2
  exit 1
fi

echo "==> Verifying SurrealDB connectivity at http://${SURREAL_HOST}/health..."
curl -s -f "http://${SURREAL_HOST}/health" > /dev/null || {
  echo "Error: SurrealDB is not reachable at http://${SURREAL_HOST}/health"
  exit 1
}
echo "SurrealDB is healthy."

if ((BASELINE_REPORT_MODE || BASELINE_AFTER_BACKUP)); then
  if ! run_baseline_fingerprints; then
    if ((BASELINE_REPORT_MODE)); then
      fail "Baseline fingerprint evidence failed; no changes were written."
    fi
    fail "Baseline fingerprint evidence failed; refusing to record 001-009 and no baseline rows were written."
  fi
  if ((BASELINE_REPORT_MODE)); then
    echo "Baseline fingerprint report complete; no changes were written."
    exit 0
  fi
fi

echo "==> Reading schema_migration history..."
initialize_history
read_history
validate_applied

if ((${#APPLIED[@]} == 0)); then
  if ((BASELINE_AFTER_BACKUP == 0)); then
    fail "No schema_migration history found. Refusing to assume ${BASELINE_MIGRATIONS[0]} .. ${BASELINE_MIGRATIONS[-1]} were applied. Verify a restorable backup and confirm this existing installation already has the 001-009 schema state, then rerun with --baseline-001-009-after-backup. For a fresh database, start the API instead."
  fi
  echo "==> WARNING: --baseline-001-009-after-backup supplied."
  echo "    The 002-009 fingerprints passed and the operator asserts that a verified, restorable backup exists and that this database already has the ${BASELINE_MIGRATIONS[0]} .. ${BASELINE_MIGRATIONS[-1]} schema state. These migrations will not be replayed."
  require_existing_installation
  record_baseline
  read_history
  validate_applied
  echo "==> Recorded historical baseline in schema_migration (not replayed)."
fi

pending=()
for version in "${FORWARD_MIGRATIONS[@]}"; do
  if ! is_applied "$version"; then
    pending+=("$version")
  fi
done

if ((${#pending[@]} == 0)); then
  echo "==> Forward migration history is complete."
else
  echo "==> Pending forward migrations: ${pending[*]}"
fi

for version in "${pending[@]}"; do
  sql_path="${MIGRATION_DIR}/${version}.surql"
  case "$version" in
    010_resume_objects)
      echo "==> Applying additive resume object migration 010..."
      apply_sql_file "$sql_path"
      ;;
    011_drop_resume_base64)
      run_resume_object_backfill
      echo "==> Applying migration 011_drop_resume_base64.surql..."
      apply_sql_file "$sql_path"
      ;;
    014_cv_library)
      preflight_attached_resume_uploads
      echo "==> Applying CV library migration 014..."
      apply_sql_file "$sql_path"
      ;;
    016_application_dispatch_and_saved_job_index)
      log_inconsistent_submitted_applications
      echo "==> Applying application dispatch and saved job pagination index migration 016..."
      apply_sql_file "$sql_path"
      ;;
    *)
      echo "==> Applying migration ${version}..."
      apply_sql_file "$sql_path"
      ;;
  esac
  record_migration "$version"
  APPLIED+=("$version")
done

echo "==> Applying final schema..."
apply_sql_file "$FINAL_SCHEMA"

read_history
validate_applied
if ((${#APPLIED[@]} != ${#ALL_MIGRATIONS[@]})); then
  fail "Migration history is incomplete after this run: expected ${#ALL_MIGRATIONS[@]} entries, found ${#APPLIED[@]}."
fi

echo "Migration executed successfully."
echo "Migration history matches canonical inventory (${ALL_MIGRATIONS[0]} .. ${ALL_MIGRATIONS[-1]})."
echo "SurrealDB schema configured for namespace: ${SURREAL_NS}, database: ${SURREAL_DB}."
