use crate::contexts::workspace::infrastructure::{db::Db, schema};
use crate::shared::error::{AppError, Result};
use serde_json::Value;

struct Migration {
    version: &'static str,
    sql: &'static str,
}

const MIGRATIONS: &[Migration] = &[
    Migration {
        version: "001_initial_schema",
        sql: include_str!("../../../../../../infra/migrations/001_initial_schema.surql"),
    },
    Migration {
        version: "002_user_roles_and_llm_settings",
        sql: include_str!(
            "../../../../../../infra/migrations/002_user_roles_and_llm_settings.surql"
        ),
    },
    Migration {
        version: "003_research_and_jd_intelligence",
        sql: include_str!(
            "../../../../../../infra/migrations/003_research_and_jd_intelligence.surql"
        ),
    },
    Migration {
        version: "004_workflow_ledger_and_runs",
        sql: include_str!("../../../../../../infra/migrations/004_workflow_ledger_and_runs.surql"),
    },
    Migration {
        version: "005_converge_with_schema_surql",
        sql: include_str!(
            "../../../../../../infra/migrations/005_converge_with_schema_surql.surql"
        ),
    },
    Migration {
        version: "006_store_workspace_run_inputs",
        sql: include_str!(
            "../../../../../../infra/migrations/006_store_workspace_run_inputs.surql"
        ),
    },
    Migration {
        version: "007_workflow_run_degraded",
        sql: include_str!("../../../../../../infra/migrations/007_workflow_run_degraded.surql"),
    },
    Migration {
        version: "008_llm_provider_routing_cutover",
        sql: include_str!(
            "../../../../../../infra/migrations/008_llm_provider_routing_cutover.surql"
        ),
    },
    Migration {
        version: "009_workflow_run_hybrid_type",
        sql: include_str!("../../../../../../infra/migrations/009_workflow_run_hybrid_type.surql"),
    },
    Migration {
        version: "010_resume_objects",
        sql: include_str!("../../../../../../infra/migrations/010_resume_objects.surql"),
    },
    Migration {
        version: "011_drop_resume_base64",
        sql: include_str!("../../../../../../infra/migrations/011_drop_resume_base64.surql"),
    },
    Migration {
        version: "012_token_usage_event_index",
        sql: include_str!("../../../../../../infra/migrations/012_token_usage_event_index.surql"),
    },
    Migration {
        version: "013_run_idempotency",
        sql: include_str!("../../../../../../infra/migrations/013_run_idempotency.surql"),
    },
    Migration {
        version: "014_cv_library",
        sql: include_str!("../../../../../../infra/migrations/014_cv_library.surql"),
    },
    Migration {
        version: "015_saved_jobs_application_flow",
        sql: include_str!(
            "../../../../../../infra/migrations/015_saved_jobs_application_flow.surql"
        ),
    },
    Migration {
        version: "016_application_dispatch_and_saved_job_index",
        sql: include_str!(
            "../../../../../../infra/migrations/016_application_dispatch_and_saved_job_index.surql"
        ),
    },
    Migration {
        version: "017_oauth_identity_providers",
        sql: include_str!("../../../../../../infra/migrations/017_oauth_identity_providers.surql"),
    },
    Migration {
        version: "018_advisor_review_and_list_indexes",
        sql: include_str!(
            "../../../../../../infra/migrations/018_advisor_review_and_list_indexes.surql"
        ),
    },
    Migration {
        version: "019_collection_pagination_indexes",
        sql: include_str!(
            "../../../../../../infra/migrations/019_collection_pagination_indexes.surql"
        ),
    },
    Migration {
        version: "020_pipeline_log_pagination",
        sql: include_str!("../../../../../../infra/migrations/020_pipeline_log_pagination.surql"),
    },
    Migration {
        version: "021_remove_duplicate_pipeline_log_index",
        sql: include_str!(
            "../../../../../../infra/migrations/021_remove_duplicate_pipeline_log_index.surql"
        ),
    },
    Migration {
        version: "022_evidence_chunk_hybrid_rag",
        sql: include_str!("../../../../../../infra/migrations/022_evidence_chunk_hybrid_rag.surql"),
    },
    Migration {
        version: "023_skill_timestamps",
        sql: include_str!("../../../../../../infra/migrations/023_skill_timestamps.surql"),
    },
    Migration {
        version: "024_learning_unit_videos_notes",
        sql: include_str!(
            "../../../../../../infra/migrations/024_learning_unit_videos_notes.surql"
        ),
    },
    Migration {
        version: "025_learning_session_table",
        sql: include_str!("../../../../../../infra/migrations/025_learning_session_table.surql"),
    },
    Migration {
        version: "026_evidence_chunk_flexible_metadata",
        sql: include_str!(
            "../../../../../../infra/migrations/026_evidence_chunk_flexible_metadata.surql"
        ),
    },
];

const MIGRATION_HISTORY_TABLE: &str = "schema_migration";

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum StartupState {
    Fresh,
    Existing { applied: usize },
}

/// Applies pending schema migrations, or bootstraps the baseline schema for a fresh database.
///
/// Startup is classified from the table inventory and recorded migration history.
/// A fresh database gets the full canonical schema plus a recorded baseline. An
/// existing database gets every migration after the recorded prefix, each wrapped
/// in a transaction. A database with application tables but no migration history
/// is refused rather than auto-adopted.
///
/// # Arguments
/// * `client` - Connected SurrealDB client.
/// * `ns` - Namespace name substituted into migration scripts.
/// * `db` - Database name substituted into migration scripts.
///
/// # Returns
/// `Ok(())` when the schema is up to date.
///
/// # Errors
/// Returns `Database` when preflight, history validation, schema application, or
/// any individual migration fails.
pub async fn apply(client: &Db, ns: &str, db: &str) -> Result<()> {
    let mut info = client
        .query("INFO FOR DB;")
        .await
        .map_err(|e| AppError::Database(format!("Migration preflight failed: {e}")))?;
    let info: Option<Value> = info
        .take(0)
        .map_err(|e| AppError::Database(format!("Migration preflight result failed: {e}")))?;
    let info = info.ok_or_else(|| {
        AppError::Database("Migration preflight returned no database information".into())
    })?;

    let tables = table_names_from_info(&info)?;
    let history_exists = tables.iter().any(|table| table == MIGRATION_HISTORY_TABLE);

    let applied: Vec<String> = if history_exists {
        let mut result = client
            .query("SELECT VALUE version FROM schema_migration;")
            .await
            .map_err(|e| AppError::Database(format!("Could not read migration history: {e}")))?;
        result
            .take(0)
            .map_err(|e| AppError::Database(format!("Could not decode migration history: {e}")))?
    } else {
        Vec::new()
    };

    match classify_startup(&tables, &applied)? {
        StartupState::Fresh => {
            initialize_history(client).await?;
            tracing::info!("Initializing current database schema and migration baseline");
            let legacy_schema = schema::SCHEMA
                .replace(
                    "DEFINE NAMESPACE IF NOT EXISTS mensetsu;",
                    &format!("DEFINE NAMESPACE IF NOT EXISTS {ns};"),
                )
                .replace("USE NS mensetsu;", &format!("USE NS {ns};"))
                .replace(
                    "DEFINE DATABASE IF NOT EXISTS production;",
                    &format!("DEFINE DATABASE IF NOT EXISTS {db};"),
                )
                .replace(
                    "USE NS mensetsu DB production;",
                    &format!("USE NS {ns} DB {db};"),
                );
            schema::apply(client, &legacy_schema, ns, db).await?;
            record_baseline(client).await?;
            Ok(())
        }
        StartupState::Existing { applied } => {
            initialize_history(client).await?;
            for migration in MIGRATIONS.iter().skip(applied) {
                if migration.version == "014_cv_library" {
                    preflight_attached_resume_uploads(client).await?;
                }
                if migration.version == "016_application_dispatch_and_saved_job_index" {
                    log_inconsistent_submitted_applications(client).await;
                }
                let sql = migration_sql(migration, ns, db)?;
                let query = format!(
                    "BEGIN TRANSACTION;\n{sql}\nCREATE schema_migration:`{}` SET version = '{}', applied_at = time::now();\nCOMMIT TRANSACTION;",
                    migration.version, migration.version
                );
                let response = client.query(query).await.map_err(|e| {
                    AppError::Database(format!(
                        "Migration {} could not be submitted: {e}",
                        migration.version
                    ))
                })?;
                response.check().map_err(|e| {
                    AppError::Database(format!("Migration {} failed: {e}", migration.version))
                })?;
                tracing::info!(version = migration.version, "Applied database migration");
            }
            Ok(())
        }
    }
}

/// Creates the migration history table, fields, and unique version index if absent.
///
/// # Arguments
/// * `client` - Connected SurrealDB client.
///
/// # Returns
/// `Ok(())` once the history table is ready.
///
/// # Errors
/// Returns `Database` when the definition query fails.
async fn initialize_history(client: &Db) -> Result<()> {
    client
        .query("DEFINE TABLE IF NOT EXISTS schema_migration SCHEMAFULL; DEFINE FIELD IF NOT EXISTS version ON TABLE schema_migration TYPE string; DEFINE FIELD IF NOT EXISTS applied_at ON TABLE schema_migration TYPE datetime; DEFINE INDEX IF NOT EXISTS idx_schema_migration_version ON TABLE schema_migration COLUMNS version UNIQUE;")
        .await
        .map_err(|e| AppError::Database(format!("Could not initialize migration history: {e}")))?
        .check()
        .map_err(|e| AppError::Database(format!("Could not initialize migration history: {e}")))?;
    Ok(())
}

/// Extracts and sorts table names from `INFO FOR DB` output.
///
/// # Arguments
/// * `info` - Parsed `INFO FOR DB` JSON value.
///
/// # Returns
/// Table names in ascending order.
///
/// # Errors
/// Returns `Database` when the value has no `tables` object.
fn table_names_from_info(info: &Value) -> Result<Vec<String>> {
    let tables = info
        .get("tables")
        .and_then(Value::as_object)
        .ok_or_else(|| {
            AppError::Database("Migration preflight returned no database table inventory".into())
        })?;
    let mut names = tables.keys().cloned().collect::<Vec<_>>();
    names.sort();
    Ok(names)
}

/// Returns sorted table names excluding the migration history table.
///
/// # Arguments
/// * `tables` - Full table inventory.
///
/// # Returns
/// References to application table names, sorted.
fn non_history_tables(tables: &[String]) -> Vec<&str> {
    let mut names = tables
        .iter()
        .map(String::as_str)
        .filter(|table| *table != MIGRATION_HISTORY_TABLE)
        .collect::<Vec<_>>();
    names.sort_unstable();
    names
}

/// Decides whether the database is fresh or already initialized, and validates history.
///
/// An empty history is fresh only when no application tables exist. A non-empty
/// history must be a canonical prefix of the known migrations.
///
/// # Arguments
/// * `tables` - Current table inventory.
/// * `applied` - Versions recorded in `schema_migration`.
///
/// # Returns
/// `Fresh` or `Existing { applied }` with the number of applied migrations.
///
/// # Errors
/// Returns `Database` when a populated database lacks history, or when the
/// recorded history is not a valid canonical prefix.
fn classify_startup(tables: &[String], applied: &[String]) -> Result<StartupState> {
    if applied.is_empty() {
        let domain_tables = non_history_tables(tables);
        if !domain_tables.is_empty() {
            return Err(AppError::Database(format!(
                "Refusing to start: schema_migration is empty but the database already contains application tables: {}. This database may predate migration history and will not be auto-adopted. Run `infra/verify_and_migrate.sh --baseline-report` to verify the legacy 001-009 baseline, restore a verified backup, then run `infra/verify_and_migrate.sh --baseline-001-009-after-backup` to record the baseline explicitly.",
                domain_tables.join(", ")
            )));
        }
        return Ok(StartupState::Fresh);
    }

    validate_applied_history(applied)?;
    Ok(StartupState::Existing {
        applied: applied.len(),
    })
}

/// Verifies that recorded versions form an exact prefix of the canonical inventory.
///
/// # Arguments
/// * `applied` - Migration versions read from `schema_migration` (any order).
///
/// # Returns
/// `Ok(())` when the sorted versions match the canonical list prefix.
///
/// # Errors
/// Returns `Database` for unknown versions, duplicates/gaps, or a history longer
/// than the canonical inventory.
fn validate_applied_history(applied: &[String]) -> Result<()> {
    let mut sorted = applied.iter().map(String::as_str).collect::<Vec<_>>();
    sorted.sort_unstable();

    if sorted.len() > MIGRATIONS.len() {
        return Err(AppError::Database(format!(
            "schema_migration contains {} versions but the canonical inventory only has {}.",
            sorted.len(),
            MIGRATIONS.len()
        )));
    }

    for version in &sorted {
        let version = *version;
        if !MIGRATIONS
            .iter()
            .any(|migration| migration.version == version)
        {
            return Err(AppError::Database(format!(
                "schema_migration contains unknown version '{version}'; refusing to migrate a divergent database."
            )));
        }
    }

    for (index, version) in sorted.iter().enumerate() {
        let version = *version;
        let expected = MIGRATIONS[index].version;
        if version != expected {
            return Err(AppError::Database(format!(
                "schema_migration history is not a canonical prefix: position {} is '{version}', expected '{expected}'. Repair the history or restore a backup before retrying.",
                index + 1
            )));
        }
    }
    Ok(())
}
/// Fails migration when an attached resume upload has no resume referencing it.
///
/// This guard runs before the CV-library migration so inconsistent attachments are
/// surfaced instead of being silently orphaned.
///
/// # Arguments
/// * `client` - Connected SurrealDB client.
///
/// # Returns
/// `Ok(())` when every attached upload is referenced.
///
/// # Errors
/// Returns `Database` when the query fails or an orphaned upload is found.
async fn preflight_attached_resume_uploads(client: &Db) -> Result<()> {
    let mut result = client
        .query("SELECT id FROM resume_upload WHERE status = 'attached' AND id NOT IN (SELECT VALUE source_upload_id FROM resume WHERE source_upload_id != NONE);")
        .await
        .map_err(|e| AppError::Database(format!("CV library migration preflight failed: {e}")))?;
    let rows: Vec<Value> = result.take(0).map_err(|e| {
        AppError::Database(format!("CV library migration preflight result failed: {e}"))
    })?;
    if let Some(row) = rows.first() {
        let id = row
            .get("id")
            .map(Value::to_string)
            .unwrap_or_else(|| "<unknown>".to_string());
        return Err(AppError::Database(format!(
            "CV library migration preflight found attached upload without resume.source_upload_id: {id}"
        )));
    }
    Ok(())
}

/// Logs submitted applications whose workspace reference is missing or owned by another user.
///
/// This is advisory only: it never blocks the migration and leaves rows for manual
/// repair, logging each affected application.
///
/// # Arguments
/// * `client` - Connected SurrealDB client.
///
/// # Returns
/// Nothing; warnings are emitted to the tracing log.
async fn log_inconsistent_submitted_applications(client: &Db) {
    let query = "SELECT id, workspace_id, user_id FROM job_application WHERE status = 'submitted' AND (workspace_id = NONE OR workspace_id NOT IN (SELECT VALUE id FROM workspace));\nSELECT id, workspace_id, user_id FROM job_application WHERE status = 'submitted' AND workspace_id != NONE AND workspace_id.user_id != user_id;";
    let mut response = match client.query(query).await {
        Ok(response) => response,
        Err(error) => {
            tracing::warn!(%error, "Could not inspect submitted applications for inconsistent workspace references");
            return;
        }
    };
    for statement in 0..2 {
        let rows: Vec<Value> = response.take(statement).unwrap_or_default();
        for row in rows {
            let application_id = row
                .get("id")
                .map(Value::to_string)
                .unwrap_or_else(|| "<unknown>".to_string());
            let workspace_id = row
                .get("workspace_id")
                .map(Value::to_string)
                .unwrap_or_else(|| "NONE".to_string());
            let user_id = row
                .get("user_id")
                .map(Value::to_string)
                .unwrap_or_else(|| "<unknown>".to_string());
            tracing::warn!(
                %application_id,
                %workspace_id,
                %user_id,
                "Submitted application has no owned workspace; leaving it for manual repair"
            );
        }
    }
}

/// Creates the configured namespace and database if they do not already exist.
///
/// Identifiers are validated before interpolation into the query.
///
/// # Arguments
/// * `client` - Connected SurrealDB client.
/// * `ns` - Namespace identifier.
/// * `db` - Database identifier.
///
/// # Returns
/// `Ok(())` once both exist.
///
/// # Errors
/// Returns `Database` for invalid identifiers or failed definitions.
pub async fn prepare_namespace_database(client: &Db, ns: &str, db: &str) -> Result<()> {
    validate_identifier(ns)?;
    validate_identifier(db)?;
    client
        .query(format!(
            "DEFINE NAMESPACE IF NOT EXISTS {ns}; USE NS {ns}; DEFINE DATABASE IF NOT EXISTS {db};"
        ))
        .await
        .map_err(|e| {
            AppError::Database(format!(
                "Could not prepare SurrealDB namespace/database: {e}"
            ))
        })?
        .check()
        .map_err(|e| {
            AppError::Database(format!(
                "Could not prepare SurrealDB namespace/database: {e}"
            ))
        })?;
    Ok(())
}

/// Rewrites a migration script to target the configured namespace/database.
///
/// Strips hard-coded `USE`/`DEFINE NAMESPACE`/`DEFINE DATABASE` statements, then
/// rejects any remaining `USE` so a script cannot redirect the connection.
///
/// # Arguments
/// * `migration` - Migration definition holding the raw SQL.
/// * `ns` - Target namespace, validated before use.
/// * `db` - Target database, validated before use.
///
/// # Returns
/// The sanitized SQL to execute.
///
/// # Errors
/// Returns `Database` for invalid identifiers or an unsupported `USE` target.
fn migration_sql(migration: &Migration, ns: &str, db: &str) -> Result<String> {
    validate_identifier(ns)?;
    validate_identifier(db)?;
    let mut sql = migration.sql.to_owned();
    sql = sql.replace("USE NS mensetsu DB production;", "");
    sql = sql.replace("USE NS mensetsu;", "");
    sql = sql.replace("DEFINE NAMESPACE IF NOT EXISTS mensetsu;", "");
    sql = sql.replace("DEFINE DATABASE IF NOT EXISTS production;", "");
    if sql.contains("USE ") {
        return Err(AppError::Database(format!(
            "Migration {} contains an unsupported database target",
            migration.version
        )));
    }
    Ok(sql)
}

/// Rejects namespace/database names that are empty or contain non-alphanumeric characters.
///
/// # Arguments
/// * `value` - Candidate identifier.
///
/// # Returns
/// `Ok(())` when the value is a safe SurrealDB identifier.
///
/// # Errors
/// Returns `Database` for empty or unsafe identifiers.
fn validate_identifier(value: &str) -> Result<()> {
    if value.is_empty()
        || !value
            .bytes()
            .all(|byte| byte.is_ascii_alphanumeric() || byte == b'_')
    {
        return Err(AppError::Database(format!(
            "Invalid SurrealDB namespace/database identifier: {value}"
        )));
    }
    Ok(())
}

/// Records every canonical migration as already applied for a pre-existing schema.
///
/// Used when bootstrapping a fresh database from the full canonical schema so the
/// history matches the schema state.
///
/// # Arguments
/// * `client` - Connected SurrealDB client.
///
/// # Returns
/// `Ok(())` once all baseline rows are committed.
///
/// # Errors
/// Returns `Database` when the transaction fails.
async fn record_baseline(client: &Db) -> Result<()> {
    let records = MIGRATIONS
        .iter()
        .map(|migration| {
            format!(
                "CREATE schema_migration:`{}` SET version = '{}', applied_at = time::now();",
                migration.version, migration.version
            )
        })
        .collect::<Vec<_>>()
        .join("\n");
    client
        .query(format!(
            "BEGIN TRANSACTION;\n{records}\nCOMMIT TRANSACTION;"
        ))
        .await
        .map_err(|e| AppError::Database(format!("Could not record existing schema baseline: {e}")))?
        .check()
        .map_err(|e| {
            AppError::Database(format!("Could not record existing schema baseline: {e}"))
        })?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::{
        classify_startup, table_names_from_info, validate_applied_history, validate_identifier,
        StartupState, MIGRATIONS,
    };
    use serde_json::json;

    /// Builds a table-name string for test inventories.
    ///
    /// # Arguments
    /// * `name` - Table name to own.
    ///
    /// # Returns
    /// An owned copy of `name`.
    fn table(name: &str) -> String {
        name.to_string()
    }

    /// Collects every canonical migration version for test fixtures.
    ///
    /// # Returns
    /// The version strings in canonical order.
    fn all_versions() -> Vec<String> {
        MIGRATIONS
            .iter()
            .map(|migration| migration.version.to_string())
            .collect()
    }

    /// Ensures identifier validation accepts safe names and rejects injection attempts.
    #[test]
    fn database_identifiers_fail_closed() {
        assert!(validate_identifier("valid_123").is_ok());
        assert!(validate_identifier("invalid; DROP DATABASE production").is_err());
    }

    /// Ensures table inventory parsing returns names sorted ascending.
    #[test]
    fn table_inventory_is_parsed_and_sorted() {
        let info = json!({
            "tables": {
                "workspace": "DEFINE TABLE workspace",
                "user": "DEFINE TABLE user",
                "schema_migration": "DEFINE TABLE schema_migration"
            }
        });
        assert_eq!(
            table_names_from_info(&info).unwrap(),
            vec!["schema_migration", "user", "workspace"]
        );
    }

    /// Ensures malformed `INFO FOR DB` payloads are rejected rather than treated as empty.
    #[test]
    fn table_inventory_requires_a_tables_object() {
        assert!(table_names_from_info(&json!({})).is_err());
        assert!(table_names_from_info(&json!({ "tables": [] })).is_err());
    }

    /// Ensures a database with no domain tables and no history is classified as fresh.
    #[test]
    fn empty_history_with_no_domain_tables_is_fresh() {
        assert_eq!(classify_startup(&[], &[]).unwrap(), StartupState::Fresh);
        assert_eq!(
            classify_startup(&[table("schema_migration")], &[]).unwrap(),
            StartupState::Fresh
        );
    }

    /// Ensures a populated database without migration history is refused with operator guidance.
    #[test]
    fn empty_history_with_application_tables_is_rejected() {
        let tables = vec![
            table("schema_migration"),
            table("resume"),
            table("user"),
            table("workspace"),
        ];
        let error = classify_startup(&tables, &[]).unwrap_err().to_string();

        assert!(error.contains("schema_migration is empty"));
        assert!(error.contains("resume, user, workspace"));
        assert!(error.contains("infra/verify_and_migrate.sh --baseline-report"));
        assert!(error.contains("infra/verify_and_migrate.sh --baseline-001-009-after-backup"));
        assert!(error.contains("verified backup"));
    }

    /// Ensures a complete, valid history is classified as existing with its length.
    #[test]
    fn non_empty_history_is_classified_as_existing() {
        let tables = vec![table("schema_migration"), table("user")];
        let history = all_versions();
        assert_eq!(
            classify_startup(&tables, &history).unwrap(),
            StartupState::Existing {
                applied: history.len()
            }
        );
    }

    /// Ensures classification validates a non-empty history before accepting it.
    #[test]
    fn classification_validates_non_empty_history_before_use() {
        let tables = vec![table("schema_migration")];
        let history = vec![
            table("001_initial_schema"),
            table("003_research_and_jd_intelligence"),
        ];
        assert!(classify_startup(&tables, &history).is_err());
    }

    /// Ensures every prefix of the canonical migration list passes validation.
    #[test]
    fn canonical_history_prefix_is_accepted() {
        let all = all_versions();
        assert!(validate_applied_history(&[]).is_ok());
        for len in 1..=all.len() {
            assert!(
                validate_applied_history(&all[..len]).is_ok(),
                "prefix of length {len} should be accepted"
            );
        }
    }

    /// Ensures history validation sorts versions rather than depending on storage order.
    #[test]
    fn history_is_validated_in_canonical_order_not_storage_order() {
        let mut all = all_versions();
        all.reverse();
        assert!(validate_applied_history(&all).is_ok());
    }

    /// Ensures versions absent from the canonical inventory are rejected.
    #[test]
    fn unknown_version_is_rejected() {
        let history = vec![table("001_initial_schema"), table("999_future_change")];
        let error = validate_applied_history(&history).unwrap_err().to_string();
        assert!(error.contains("unknown version '999_future_change'"));
    }

    /// Ensures a history with a missing middle migration is rejected as a non-prefix.
    #[test]
    fn history_with_a_gap_is_rejected_as_a_non_prefix() {
        let history = vec![
            table("001_initial_schema"),
            table("003_research_and_jd_intelligence"),
        ];
        let error = validate_applied_history(&history).unwrap_err().to_string();
        assert!(error.contains("not a canonical prefix"));
        assert!(error.contains("position 2"));
        assert!(error.contains("expected '002_user_roles_and_llm_settings'"));
    }

    /// Ensures a history longer than the canonical migration list is rejected.
    #[test]
    fn history_longer_than_the_inventory_is_rejected() {
        let mut history = all_versions();
        history.push(table("001_initial_schema"));
        let error = validate_applied_history(&history).unwrap_err().to_string();
        assert!(error.contains("canonical inventory only has"));
    }
}
