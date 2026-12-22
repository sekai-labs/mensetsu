use std::collections::HashMap;

use axum::{
    extract::{Path, Query, State},
    http::StatusCode,
    routing::{get, post},
    Json, Router,
};
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use sha2::Digest;
use utoipa::ToSchema;
use uuid::Uuid;

use crate::{
    contexts::workspace::domain::WorkspaceStatus,
    interfaces::http::{
        applications::{
            application_response_from_value, clean_id, completed_upload_filename,
            load_owned_application, validate_email, ApplicationMethod, ApplicationStatus,
            JobApplicationResponseDto,
        },
        extractors::authenticated_user::AuthenticatedUser,
        pagination::{decode_cursor, encode_cursor, filter_fingerprint, PageCursor, PageQuery},
        workspaces::AppState,
    },
    shared::{error::AppError, Result},
};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, ToSchema)]
#[serde(rename_all = "snake_case")]
pub enum SavedJobStatus {
    AwaitingApproval,
    Approved,
    Dismissed,
}

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct SavedJobResponseDto {
    pub id: String,
    pub source_url: String,
    pub canonical_url: String,
    pub source_site: String,
    pub status: SavedJobStatus,
    pub role_title: Option<String>,
    pub company_name: Option<String>,
    pub job_description: Option<String>,
    pub location: Option<String>,
    pub application_url: Option<String>,
    pub contact_email: Option<String>,
    pub job_application_id: Option<String>,
    #[serde(default)]
    pub application_status: Option<ApplicationStatus>,
    #[serde(default)]
    pub workspace_status: Option<WorkspaceStatus>,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct SavedJobsPageResponseDto {
    pub items: Vec<SavedJobResponseDto>,
    #[serde(default)]
    pub next_cursor: Option<String>,
    pub total_count: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
#[serde(deny_unknown_fields)]
pub struct CreateSavedJobRequestDto {
    pub source_url: String,
    pub role_title: Option<String>,
    pub company_name: Option<String>,
    pub job_description: Option<String>,
    pub location: Option<String>,
    pub application_url: Option<String>,
    pub contact_email: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
#[serde(deny_unknown_fields)]
pub struct PrepareSavedJobRequestDto {
    pub resume_upload_id: String,
    pub application_method: ApplicationMethod,
    pub contact_email: Option<String>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum SavedJobSite {
    Linkedin,
    Topcv,
}

impl SavedJobSite {
    /// Returns the stable snake_case identifier persisted in `source_site` and emitted in API
    /// responses.
    ///
    /// # Returns
    /// `"linkedin"` or `"topcv"`.
    fn as_str(self) -> &'static str {
        match self {
            Self::Linkedin => "linkedin",
            Self::Topcv => "topcv",
        }
    }

    /// Returns the hostnames accepted for this site's source URLs.
    ///
    /// # Returns
    /// The static hostname slice used for source-URL validation and canonicalization.
    fn hosts(self) -> &'static [&'static str] {
        match self {
            Self::Linkedin => &["linkedin.com", "www.linkedin.com"],
            Self::Topcv => &["topcv.vn", "www.topcv.vn"],
        }
    }
}

/// Determines which supported job site a raw source URL belongs to.
///
/// # Arguments
/// * `raw_url` — absolute URL supplied when saving a job.
///
/// # Returns
/// The matching [`SavedJobSite`] when the host is LinkedIn or TopCV.
///
/// # Errors
/// Returns a validation error when the URL cannot be parsed or its host is not supported.
fn detect_site(raw_url: &str) -> Result<SavedJobSite> {
    let url = reqwest::Url::parse(raw_url)
        .map_err(|_| AppError::Validation("Invalid source URL".into()))?;
    let host = url.host_str().unwrap_or("").to_ascii_lowercase();
    if SavedJobSite::Linkedin.hosts().contains(&host.as_str()) {
        return Ok(SavedJobSite::Linkedin);
    }
    if SavedJobSite::Topcv.hosts().contains(&host.as_str()) {
        return Ok(SavedJobSite::Topcv);
    }
    Err(AppError::Validation(
        "Source URL must be from LinkedIn or TopCV".into(),
    ))
}

/// Normalizes a saved-job source URL into its stable canonical HTTPS form for deduplication.
///
/// Query strings, fragments, credentials, ports, and trailing paths are discarded; the path is
/// reduced to `/jobs/view/{numeric id}` for LinkedIn or the stable `viec-lam` slug for TopCV.
///
/// # Arguments
/// * `site` — source site the URL must belong to.
/// * `raw` — user-supplied URL (at most 2048 characters).
///
/// # Returns
/// The canonical URL string without a trailing slash.
///
/// # Errors
/// Returns a validation error for an unparsable URL, wrong scheme, disallowed host, embedded
/// credentials or port, oversized input, or a path without a stable job identifier.
fn canonical_saved_url(site: SavedJobSite, raw: &str) -> Result<String> {
    if raw.chars().count() > 2048 {
        return Err(AppError::Validation(
            "Source URL exceeds 2048 characters".into(),
        ));
    }
    let mut url =
        reqwest::Url::parse(raw).map_err(|_| AppError::Validation("Invalid source URL".into()))?;
    let host = url.host_str().unwrap_or("").to_ascii_lowercase();
    if url.scheme() != "https"
        || !url.username().is_empty()
        || url.password().is_some()
        || url.port().is_some()
        || !site.hosts().contains(&host.as_str())
    {
        return Err(AppError::Validation("Unsupported source URL".into()));
    }
    let parts: Vec<_> = url
        .path_segments()
        .into_iter()
        .flatten()
        .filter(|p| !p.is_empty())
        .collect();
    let stable = match site {
        SavedJobSite::Linkedin => {
            if parts.len() < 3
                || parts[0] != "jobs"
                || parts[1] != "view"
                || !parts[2].chars().all(|c| c.is_ascii_digit())
            {
                return Err(AppError::Validation(
                    "LinkedIn URL must use /jobs/view/{id}".into(),
                ));
            }
            format!("/jobs/view/{}", parts[2])
        }
        SavedJobSite::Topcv => {
            let first = parts.first().copied().unwrap_or("");
            if let Some(slug) = first.strip_prefix("viec-lam-") {
                if slug.is_empty() {
                    return Err(AppError::Validation(
                        "TopCV URL must contain a stable job path or ID".into(),
                    ));
                }
                format!("/{first}")
            } else if first == "viec-lam" {
                let job = parts.get(1).copied().filter(|id| !id.is_empty());
                let job = job.ok_or_else(|| {
                    AppError::Validation("TopCV URL must contain a stable job path or ID".into())
                })?;
                format!("/viec-lam/{job}")
            } else {
                return Err(AppError::Validation(
                    "TopCV URL must contain a stable job path or ID".into(),
                ));
            }
        }
    };
    let normalized_host = match site {
        SavedJobSite::Linkedin => "linkedin.com",
        SavedJobSite::Topcv => "topcv.vn",
    };
    url.set_host(Some(normalized_host))
        .map_err(|_| AppError::Validation("Invalid canonical host".into()))?;
    url.set_path(&stable);
    url.set_query(None);
    url.set_fragment(None);
    Ok(url.to_string().trim_end_matches('/').to_string())
}

/// Reports whether a hostname looks like a public HTTPS host rather than an IP literal or an
/// internal/localhost name.
///
/// # Arguments
/// * `host` — hostname extracted from a URL (IPv6 hosts may include brackets).
///
/// # Returns
/// `true` when the host is non-empty, contains a dot, is not an IP address, and does not end in
/// `.localhost`, `.local`, or `.internal`.
fn is_public_https_host(host: &str) -> bool {
    let normalized = host.trim_end_matches('.').to_ascii_lowercase();
    let ip_candidate = normalized
        .strip_prefix('[')
        .and_then(|value| value.strip_suffix(']'))
        .unwrap_or(&normalized);
    !normalized.is_empty()
        && normalized.contains('.')
        && ip_candidate.parse::<std::net::IpAddr>().is_err()
        && !normalized.ends_with(".localhost")
        && !normalized.ends_with(".local")
        && !normalized.ends_with(".internal")
}

/// Validates an optional external application URL before it is stored on a saved job.
///
/// # Arguments
/// * `raw` — the `application_url` supplied by the caller.
///
/// # Returns
/// `Ok(())` when the URL is HTTPS, at most 2048 characters, credential-free, has no explicit port,
/// and targets a public host.
///
/// # Errors
/// Returns a validation error for oversized, unparsable, non-HTTPS, credentialed, or
/// private/internal URLs.
fn validate_application_url(raw: &str) -> Result<()> {
    if raw.chars().count() > 2048 {
        return Err(AppError::Validation(
            "application_url exceeds 2048 characters".into(),
        ));
    }
    let url = reqwest::Url::parse(raw)
        .map_err(|_| AppError::Validation("Invalid application_url".into()))?;
    let host = url.host_str().unwrap_or("");
    if url.scheme() != "https"
        || !is_public_https_host(host)
        || !url.username().is_empty()
        || url.password().is_some()
        || url.port().is_some()
    {
        return Err(AppError::Validation(
            "application_url must be a credential-free public HTTPS URL".into(),
        ));
    }
    Ok(())
}

/// Builds the JSON `prepared_fields` object used by the application automation from the user's
/// name/email plus optional candidate-profile contact details.
///
/// Only non-empty profile string fields are copied; name and email always come from the identity
/// service, so stale saved-job location data cannot leak into the prepared fields.
///
/// # Arguments
/// * `first_name` — given name resolved from the identity profile.
/// * `last_name` — remaining name parts joined by spaces.
/// * `user_email` — account email address.
/// * `profile_obj` — optional candidate profile row supplying phone, location, and links.
///
/// # Returns
/// A JSON object containing at least `first_name`, `last_name`, and `email`.
fn build_prepared_fields(
    first_name: String,
    last_name: String,
    user_email: String,
    profile_obj: Option<&serde_json::Value>,
) -> serde_json::Value {
    let mut fields = serde_json::Map::new();
    fields.insert("first_name".into(), first_name.into());
    fields.insert("last_name".into(), last_name.into());
    fields.insert("email".into(), user_email.into());
    for key in [
        "phone",
        "location",
        "linkedin_url",
        "github_url",
        "portfolio_url",
    ] {
        if let Some(value) = profile_obj
            .and_then(|profile| profile.get(key))
            .and_then(|value| value.as_str())
        {
            fields.insert(key.to_string(), value.into());
        }
    }
    serde_json::Value::Object(fields)
}

/// Deserializes a raw `saved_job` row into the response DTO and normalizes record identifiers.
///
/// # Arguments
/// * `value` — JSON object returned by a saved-job query.
///
/// # Returns
/// The DTO with `id` and `job_application_id` reduced to bare IDs.
///
/// # Errors
/// Returns a database error when the row does not match the DTO shape or contains a malformed
/// nested value.
fn saved_job_from_value(value: serde_json::Value) -> Result<SavedJobResponseDto> {
    let id_raw = value
        .get("id")
        .and_then(|v| v.as_str())
        .unwrap_or("")
        .to_string();
    let id = clean_id(&id_raw);
    let job_application_id = value
        .get("job_application_id")
        .and_then(|v| v.as_str())
        .map(clean_id);
    let mut dto: SavedJobResponseDto = serde_json::from_value(value)
        .map_err(|e| AppError::Database(format!("Malformed saved job: {e}")))?;
    dto.id = id;
    dto.job_application_id = job_application_id;
    Ok(dto)
}

/// Maps a saved-job status to the snake_case value stored in the database.
///
/// # Returns
/// `"awaiting_approval"`, `"approved"`, or `"dismissed"`.
fn saved_job_status_value(status: SavedJobStatus) -> &'static str {
    match status {
        SavedJobStatus::AwaitingApproval => "awaiting_approval",
        SavedJobStatus::Approved => "approved",
        SavedJobStatus::Dismissed => "dismissed",
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
struct MergedSavedJobFacts {
    source_url: String,
    role_title: Option<String>,
    company_name: Option<String>,
    job_description: Option<String>,
    location: Option<String>,
    application_url: Option<String>,
    contact_email: Option<String>,
}

impl MergedSavedJobFacts {
    /// Reports whether the merged facts differ from the currently stored saved job.
    ///
    /// # Returns
    /// `true` when any tracked fact (source URL, title, company, description, location,
    /// application URL, or contact email) differs from `existing`.
    fn differs_from(&self, existing: &SavedJobResponseDto) -> bool {
        self.source_url != existing.source_url
            || self.role_title != existing.role_title
            || self.company_name != existing.company_name
            || self.job_description != existing.job_description
            || self.location != existing.location
            || self.application_url != existing.application_url
            || self.contact_email != existing.contact_email
    }
}

/// Trims an optional saved-job fact and treats blank strings as absent.
///
/// # Returns
/// `Some(trimmed)` for non-blank input, otherwise `None`.
fn nonempty_saved_job_fact(value: &Option<String>) -> Option<String> {
    value
        .as_deref()
        .map(str::trim)
        .filter(|value| !value.is_empty())
        .map(str::to_string)
}

/// Merges a duplicate-save request over the stored saved job, letting non-blank incoming facts win
/// while preserving existing values for omitted or blank fields.
///
/// # Arguments
/// * `existing` — the currently stored saved job.
/// * `incoming` — the new create request that duplicated its canonical URL.
///
/// # Returns
/// The merged facts plus a flag indicating whether any material fact other than the source URL
/// changed, which drives duplicate-save status transitions.
fn merge_saved_job_facts(
    existing: &SavedJobResponseDto,
    incoming: &CreateSavedJobRequestDto,
) -> (MergedSavedJobFacts, bool) {
    let source_url = {
        let value = incoming.source_url.trim();
        if value.is_empty() {
            existing.source_url.clone()
        } else {
            value.to_string()
        }
    };
    let merged = MergedSavedJobFacts {
        source_url,
        role_title: nonempty_saved_job_fact(&incoming.role_title)
            .or_else(|| existing.role_title.clone()),
        company_name: nonempty_saved_job_fact(&incoming.company_name)
            .or_else(|| existing.company_name.clone()),
        job_description: nonempty_saved_job_fact(&incoming.job_description)
            .or_else(|| existing.job_description.clone()),
        location: nonempty_saved_job_fact(&incoming.location).or_else(|| existing.location.clone()),
        application_url: nonempty_saved_job_fact(&incoming.application_url)
            .or_else(|| existing.application_url.clone()),
        contact_email: nonempty_saved_job_fact(&incoming.contact_email)
            .or_else(|| existing.contact_email.clone()),
    };
    let material_changed = merged.role_title != existing.role_title
        || merged.company_name != existing.company_name
        || merged.job_description != existing.job_description
        || merged.location != existing.location
        || merged.application_url != existing.application_url
        || merged.contact_email != existing.contact_email;
    (merged, material_changed)
}

/// Decides the next saved-job status and review flag when a duplicate save arrives.
///
/// A dismissed job, or an approved job whose material facts changed, returns to
/// `awaiting_approval`. Non-terminal linked applications are additionally marked for review, while
/// terminal (`submitting`/`submitted`/`unknown`) applications block changes.
///
/// # Arguments
/// * `current` — stored saved-job status.
/// * `material_changed` — whether the merged facts materially changed.
/// * `application` — status of the linked application, if one exists.
///
/// # Returns
/// The next status and whether the linked application should move to `needs_review`.
///
/// # Errors
/// Returns a conflict when a change is requested while the linked application is terminal.
fn duplicate_save_transition(
    current: SavedJobStatus,
    material_changed: bool,
    application: Option<ApplicationStatus>,
) -> Result<(SavedJobStatus, bool)> {
    let terminal = matches!(
        application,
        Some(
            ApplicationStatus::Submitting
                | ApplicationStatus::Submitted
                | ApplicationStatus::Unknown
        )
    );
    let reset = current == SavedJobStatus::Dismissed
        || (current == SavedJobStatus::Approved && material_changed);
    if (material_changed || reset) && terminal {
        return Err(AppError::Conflict(
            "Saved job cannot be changed because its linked application is submitted or in progress"
                .into(),
        ));
    }
    let mark_review = matches!(
        application,
        Some(
            ApplicationStatus::Prepared
                | ApplicationStatus::Approved
                | ApplicationStatus::NeedsReview
        )
    );
    if reset {
        return Ok((SavedJobStatus::AwaitingApproval, mark_review));
    }
    if material_changed {
        return Ok((current, mark_review));
    }
    Ok((current, false))
}

/// Checks a multi-statement SurrealDB response and surfaces the first statement error.
///
/// # Arguments
/// * `response` — indexed results returned by a transactional query.
/// * `context` — human-readable label prefixed to the conflict message.
///
/// # Returns
/// `Ok(())` when every statement succeeded.
///
/// # Errors
/// Returns a conflict naming the failing statement index and error message when any statement
/// failed (for example a `THROW` used for optimistic concurrency checks).
fn transaction_result(mut response: surrealdb::IndexedResults, context: &str) -> Result<()> {
    if let Some((index, error)) = response.take_errors().into_iter().next() {
        return Err(AppError::Conflict(format!(
            "{context} (statement {index}): {error}"
        )));
    }
    Ok(())
}

/// Loads a saved job by ID, scoped to its owning user, and attaches its linked application
/// lifecycle fields.
///
/// # Arguments
/// * `state` — application state with the DB client.
/// * `id` — saved-job record ID, with or without a `saved_job:` prefix.
/// * `uid` — authenticated owner's user ID.
///
/// # Returns
/// The saved-job DTO with `application_status` and `workspace_status` populated when linked.
///
/// # Errors
/// Returns a validation error for a non-UUID ID, `NotFound` when no owned row exists, and database
/// errors from the load or lifecycle attachment queries.
async fn load_owned_saved_job(
    state: &AppState,
    id: &str,
    uid: &str,
) -> Result<SavedJobResponseDto> {
    let clean = clean_id(id);
    Uuid::parse_str(&clean).map_err(|_| AppError::Validation("Invalid saved job ID".into()))?;
    let uid_clean = clean_id(uid);
    let mut r = state
        .db
        .client
        .query("SELECT id, source_url, canonical_url, source_site, status, role_title, company_name, job_description, location, application_url, contact_email, job_application_id, created_at, updated_at FROM type::record('saved_job',$id) WHERE user_id=type::record('user',$uid);")
        .bind(("id", clean.clone()))
        .bind(("uid", uid_clean.clone()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let rows: Vec<serde_json::Value> = r.take(0).map_err(|e| AppError::Database(e.to_string()))?;
    let value = rows
        .into_iter()
        .next()
        .ok_or_else(|| AppError::NotFound("Saved job not found".into()))?;
    let dto = saved_job_from_value(value)?;
    let mut jobs = [dto];
    attach_application_lifecycle(state, &uid_clean, &mut jobs).await?;
    jobs.into_iter()
        .next()
        .ok_or_else(|| AppError::NotFound("Saved job not found".into()))
}

/// Populates `application_status` and `workspace_status` on saved jobs from their linked
/// applications in a single batched query.
///
/// Only valid, distinct `job_application` IDs owned by the user are fetched; jobs without a linked
/// or accessible application keep their existing (usually `None`) values.
///
/// # Arguments
/// * `state` — application state with the DB client.
/// * `uid` — authenticated owner's user ID.
/// * `jobs` — saved-job DTOs to enrich in place.
///
/// # Returns
/// `Ok(())` after the slice is updated.
///
/// # Errors
/// Returns a database error when the lookup fails or an application status/workspace status is
/// malformed.
async fn attach_application_lifecycle(
    state: &AppState,
    uid: &str,
    jobs: &mut [SavedJobResponseDto],
) -> Result<()> {
    let mut ids: Vec<String> = Vec::new();
    for job in jobs.iter() {
        if let Some(app_id) = job.job_application_id.as_deref() {
            let clean = clean_id(app_id);
            if Uuid::parse_str(&clean).is_ok() && !ids.contains(&clean) {
                ids.push(clean);
            }
        }
    }
    if ids.is_empty() {
        return Ok(());
    }
    let placeholders = ids
        .iter()
        .enumerate()
        .map(|(index, _)| format!("type::record('job_application',$id{index})"))
        .collect::<Vec<_>>()
        .join(",");
    let query = format!(
        "SELECT id, status, workspace_id.status AS workspace_status FROM job_application WHERE user_id=type::record('user',$uid) AND id IN [{placeholders}];"
    );
    let mut request = state.db.client.query(query).bind(("uid", clean_id(uid)));
    for (index, id) in ids.iter().enumerate() {
        request = request.bind((format!("id{index}"), id.clone()));
    }
    let mut r = request
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let rows: Vec<serde_json::Value> = r.take(0).map_err(|e| AppError::Database(e.to_string()))?;
    let mut statuses: HashMap<String, (ApplicationStatus, Option<WorkspaceStatus>)> =
        HashMap::new();
    for value in rows {
        let Some(id) = value.get("id").and_then(|v| v.as_str()).map(clean_id) else {
            continue;
        };
        let status = value
            .get("status")
            .cloned()
            .ok_or_else(|| AppError::Database("Malformed application status".into()))?;
        let status: ApplicationStatus = serde_json::from_value(status)
            .map_err(|e| AppError::Database(format!("Malformed application status: {e}")))?;
        let workspace_status = value
            .get("workspace_status")
            .cloned()
            .map(serde_json::from_value::<Option<WorkspaceStatus>>)
            .transpose()
            .map_err(|e| AppError::Database(format!("Malformed workspace status: {e}")))?
            .flatten();
        statuses.insert(id, (status, workspace_status));
    }
    for job in jobs.iter_mut() {
        if let Some(app_id) = job.job_application_id.as_deref() {
            if let Some((status, workspace_status)) = statuses.get(&clean_id(app_id)) {
                job.application_status = Some(*status);
                job.workspace_status = *workspace_status;
            }
        }
    }
    Ok(())
}

#[derive(Debug, Deserialize)]
struct LinkedApplicationRow {
    id: String,
    status: ApplicationStatus,
}

/// Loads the status of an application explicitly linked from a saved job.
///
/// # Arguments
/// * `state` — application state with the DB client.
/// * `uid` — authenticated owner's user ID.
/// * `app_id` — linked application record ID.
///
/// # Returns
/// `Some((clean id, status))` when the application exists for the user, otherwise `None`.
///
/// # Errors
/// Returns a database error for a malformed ID, a query failure, or a row whose status cannot be
/// deserialized.
async fn load_linked_application(
    state: &AppState,
    uid: &str,
    app_id: &str,
) -> Result<Option<(String, ApplicationStatus)>> {
    let app = clean_id(app_id);
    Uuid::parse_str(&app)
        .map_err(|_| AppError::Database("Malformed linked application ID".into()))?;
    let mut r = state
        .db
        .client
        .query("SELECT id, status FROM type::record('job_application',$id) WHERE user_id=type::record('user',$uid);")
        .bind(("id", app))
        .bind(("uid", clean_id(uid)))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let rows: Vec<serde_json::Value> = r.take(0).map_err(|e| AppError::Database(e.to_string()))?;
    rows.into_iter()
        .next()
        .map(|value| {
            let row: LinkedApplicationRow = serde_json::from_value(value)
                .map_err(|e| AppError::Database(format!("Malformed application status: {e}")))?;
            Ok((clean_id(&row.id), row.status))
        })
        .transpose()
}

/// Looks up an application by its canonical job URL for the given user, returning its ID and
/// status.
///
/// Used to detect an application that exists for the same job even when the saved job has no
/// explicit link yet.
///
/// # Arguments
/// * `state` — application state with the DB client.
/// * `uid` — authenticated owner's user ID.
/// * `canonical_url` — canonical job URL to match.
///
/// # Returns
/// `Some((clean application id, status))` for the first match, otherwise `None`.
///
/// # Errors
/// Returns a database error when the query fails or a row's status cannot be deserialized.
async fn load_canonical_application(
    state: &AppState,
    uid: &str,
    canonical_url: &str,
) -> Result<Option<(String, ApplicationStatus)>> {
    let mut r = state
        .db
        .client
        .query("SELECT id, status FROM job_application WHERE user_id=type::record('user',$uid) AND canonical_url=$url LIMIT 1;")
        .bind(("uid", clean_id(uid)))
        .bind(("url", canonical_url.to_string()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let rows: Vec<serde_json::Value> = r.take(0).map_err(|e| AppError::Database(e.to_string()))?;
    rows.into_iter()
        .next()
        .map(|value| {
            let row: LinkedApplicationRow = serde_json::from_value(value)
                .map_err(|e| AppError::Database(format!("Malformed application status: {e}")))?;
            Ok((clean_id(&row.id), row.status))
        })
        .transpose()
}

/// Loads the full application DTO matching a canonical job URL for the given user.
///
/// # Arguments
/// * `state` — application state with the DB client.
/// * `uid` — authenticated owner's user ID.
/// * `canonical_url` — canonical job URL to match.
///
/// # Returns
/// `Some(dto)` for the first matching application, otherwise `None`.
///
/// # Errors
/// Returns a database error when the query fails or the row cannot be converted by
/// [`application_response_from_value`].
async fn load_canonical_application_response(
    state: &AppState,
    uid: &str,
    canonical_url: &str,
) -> Result<Option<JobApplicationResponseDto>> {
    let mut r = state
        .db
        .client
        .query("SELECT id, site, canonical_url, source_url, company_name, role_title, job_description, resume_upload_id, resume_upload_id.filename AS resume_filename, prepared_fields, revision, status, application_method, contact_email, workspace_id, confirmation_url, created_at, updated_at FROM job_application WHERE user_id=type::record('user',$uid) AND canonical_url=$url LIMIT 1;")
        .bind(("uid", clean_id(uid)))
        .bind(("url", canonical_url.to_string()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let rows: Vec<serde_json::Value> = r.take(0).map_err(|e| AppError::Database(e.to_string()))?;
    rows.into_iter()
        .next()
        .map(application_response_from_value)
        .transpose()
}

/// Handles a create request whose canonical URL already exists by merging the new facts into the
/// stored saved job and applying the duplicate-save transition.
///
/// When nothing material changed and no review is required, the existing record is returned
/// unchanged. Otherwise the saved job is updated transactionally and any non-terminal linked
/// application is marked `needs_review`.
///
/// # Arguments
/// * `state` — application state with the DB client.
/// * `id` — existing saved-job record ID.
/// * `uid` — authenticated owner's user ID.
/// * `incoming` — the duplicate create request.
///
/// # Returns
/// The refreshed saved-job DTO after the merge.
///
/// # Errors
/// Returns a conflict when a linked application is terminal or a guarded statement loses a race,
/// `NotFound`/validation errors from loading, and database errors from queries.
async fn merge_existing_saved_job(
    state: &AppState,
    id: &str,
    uid: &str,
    incoming: &CreateSavedJobRequestDto,
) -> Result<SavedJobResponseDto> {
    let existing = load_owned_saved_job(state, id, uid).await?;
    let (merged, material_changed) = merge_saved_job_facts(&existing, incoming);
    let linked = if let Some(app_id) = existing.job_application_id.as_deref() {
        load_linked_application(state, uid, app_id).await?
    } else {
        None
    };
    let target = if linked.is_some() {
        linked
    } else {
        load_canonical_application(state, uid, &existing.canonical_url).await?
    };
    let (target_app_id, application_status) = match target {
        Some((app_id, status)) => (Some(app_id), Some(status)),
        None => (None, None),
    };
    let (next_status, mark_review) =
        duplicate_save_transition(existing.status, material_changed, application_status)?;
    if !merged.differs_from(&existing) && next_status == existing.status && !mark_review {
        return Ok(existing);
    }
    let review_app_id = if mark_review { target_app_id } else { None };
    let query = "
        BEGIN TRANSACTION;
        LET $saved = (UPDATE type::record('saved_job',$id) SET
            source_url=$source_url, role_title=$role_title, company_name=$company_name,
            job_description=$job_description, location=$location, application_url=$application_url,
            contact_email=$contact_email, status=$status, updated_at=time::now()
            WHERE user_id=type::record('user',$uid) AND status=$previous_status RETURN AFTER);
        IF array::len($saved) != 1 { THROW 'saved_job_state_conflict'; };
        LET $reviewed = IF $mark_review = true {
            (UPDATE type::record('job_application',$app_id) SET status='needs_review', updated_at=time::now()
                WHERE user_id=type::record('user',$uid) AND status IN ['prepared','approved','needs_review'] RETURN AFTER)
        } ELSE { [] };
        IF $mark_review = true AND array::len($reviewed) != 1 { THROW 'application_state_conflict'; };
        COMMIT TRANSACTION;
    ";
    state
        .db
        .client
        .query(query)
        .bind(("id", clean_id(id)))
        .bind(("uid", clean_id(uid)))
        .bind(("source_url", merged.source_url))
        .bind(("role_title", merged.role_title))
        .bind(("company_name", merged.company_name))
        .bind(("job_description", merged.job_description))
        .bind(("location", merged.location))
        .bind(("application_url", merged.application_url))
        .bind(("contact_email", merged.contact_email))
        .bind(("status", saved_job_status_value(next_status)))
        .bind(("previous_status", saved_job_status_value(existing.status)))
        .bind(("mark_review", mark_review))
        .bind(("app_id", review_app_id))
        .await
        .map_err(|e| AppError::Database(e.to_string()))
        .and_then(|response| transaction_result(response, "Saved job merge conflict"))?;
    load_owned_saved_job(state, id, uid).await
}

/// Checks whether a repeated prepare request is an idempotent retry of an existing application.
///
/// # Arguments
/// * `existing` — the application already created or linked for this job.
/// * `requested_upload_id` — resume upload ID from the new request.
/// * `requested_method` — application method from the new request.
/// * `requested_contact_email` — recipient from the new request, if any.
///
/// # Returns
/// `Ok(())` when the resume, method, and (for email applications) the valid recipient all match.
///
/// # Errors
/// Returns a conflict when the resume, method, or recipient differs, since the prepared
/// application must be resubmitted through the review flow instead.
fn evaluate_prepare_idempotency(
    existing: &JobApplicationResponseDto,
    requested_upload_id: &str,
    requested_method: ApplicationMethod,
    requested_contact_email: Option<&str>,
) -> Result<(), AppError> {
    let clean_upload = clean_id(requested_upload_id);
    let resume_changed = clean_id(&existing.resume_upload_id) != clean_upload;
    let existing_method = existing
        .application_method
        .unwrap_or(ApplicationMethod::Web);
    let method_changed = existing_method != requested_method;
    let recipient_changed = requested_method == ApplicationMethod::Email && {
        let existing_recipient = existing
            .contact_email
            .as_deref()
            .map(str::trim)
            .filter(|email| validate_email(email).is_ok());
        let requested_recipient = requested_contact_email
            .map(str::trim)
            .filter(|email| validate_email(email).is_ok());
        existing_recipient != requested_recipient
    };

    if resume_changed || method_changed || recipient_changed {
        return Err(AppError::Conflict(
            "Application already exists with different resume, method, or recipient".into(),
        ));
    }
    Ok(())
}

/// Determines whether approving the saved job is a real state change.
///
/// # Arguments
/// * `status` — current saved-job status.
///
/// # Returns
/// `true` when the job is awaiting approval and must transition, `false` when already approved
/// (idempotent no-op).
///
/// # Errors
/// Returns a conflict when the job is dismissed and therefore cannot be approved.
fn approve_transition(status: SavedJobStatus) -> Result<bool> {
    match status {
        SavedJobStatus::Approved => Ok(false),
        SavedJobStatus::AwaitingApproval => Ok(true),
        SavedJobStatus::Dismissed => Err(AppError::Conflict(
            "Saved job cannot be approved from current status".into(),
        )),
    }
}

/// Determines whether dismissing the saved job is a real state change.
///
/// # Arguments
/// * `status` — current saved-job status.
///
/// # Returns
/// `true` for awaiting-approval or approved jobs, `false` when already dismissed (idempotent
/// no-op).
///
/// # Errors
/// The signature is fallible for symmetry with the other transitions; this function currently
/// never returns an error.
fn dismiss_transition(status: SavedJobStatus) -> Result<bool> {
    match status {
        SavedJobStatus::Dismissed => Ok(false),
        SavedJobStatus::AwaitingApproval | SavedJobStatus::Approved => Ok(true),
    }
}

/// Ensures a saved job is approved before an application can be prepared from it.
///
/// # Arguments
/// * `status` — current saved-job status.
///
/// # Returns
/// `Ok(())` when the status is `approved`.
///
/// # Errors
/// Returns a conflict for awaiting-approval or dismissed jobs.
fn require_approved_for_prepare(status: SavedJobStatus) -> Result<()> {
    if status == SavedJobStatus::Approved {
        Ok(())
    } else {
        Err(AppError::Conflict(
            "Saved job must be approved before preparing".into(),
        ))
    }
}

/// Resolves the contact email to store on a prepared application.
///
/// The email method requires a valid address (request value preferred, then the saved job's
/// email). The web method must not have any valid email available, because a valid recipient
/// implies the email flow.
///
/// # Arguments
/// * `method` — requested application method.
/// * `request_email` — recipient from the prepare request, if any.
/// * `saved_email` — recipient previously stored on the saved job, if any.
///
/// # Returns
/// `None` for web applications, or the validated recipient for email applications.
///
/// # Errors
/// Returns a conflict when the web method is requested while a valid email exists, and a
/// validation error when the email method lacks a valid address.
fn resolve_prepare_contact_email(
    method: ApplicationMethod,
    request_email: Option<&str>,
    saved_email: Option<&str>,
) -> Result<Option<String>> {
    let req_clean = request_email.map(str::trim).filter(|e| !e.is_empty());
    let saved_clean = saved_email.map(str::trim).filter(|e| !e.is_empty());

    let valid_saved = saved_clean.filter(|e| validate_email(e).is_ok());
    let valid_request = req_clean.filter(|e| validate_email(e).is_ok());
    let has_valid_email = valid_saved.is_some() || valid_request.is_some();

    match method {
        ApplicationMethod::Web => {
            if has_valid_email {
                Err(AppError::Conflict(
                    "Email application method is required when a valid contact email is available"
                        .into(),
                ))
            } else {
                Ok(None)
            }
        }
        ApplicationMethod::Email => {
            let email = req_clean.or(saved_clean).ok_or_else(|| {
                AppError::Validation("contact_email required for email application method".into())
            })?;
            validate_email(email)?;
            Ok(Some(email.to_string()))
        }
    }
}

/// Computes the SHA-256 revision hash identifying a prepared application's exact contents.
///
/// # Arguments
/// * `canonical_url` — canonical job URL.
/// * `resume_upload_id` — selected resume upload.
/// * `company_name`, `role_title`, `job_description` — captured job text.
/// * `prepared_fields` — form fields to submit.
/// * `application_method` — `"email"` or `"web"`.
/// * `contact_email` — recipient when the method is email.
///
/// # Returns
/// A lowercase hex digest; identical inputs always yield the same revision, so retries can be
/// detected and stale approvals rejected.
fn compute_application_revision(
    canonical_url: &str,
    resume_upload_id: &str,
    company_name: &str,
    role_title: &str,
    job_description: &str,
    prepared_fields: &serde_json::Value,
    application_method: &str,
    contact_email: Option<&str>,
) -> String {
    let snapshot = serde_json::json!({
        "canonical_url": canonical_url,
        "resume_upload_id": resume_upload_id,
        "company_name": company_name,
        "role_title": role_title,
        "job_description": job_description,
        "prepared_fields": prepared_fields,
        "application_method": application_method,
        "contact_email": contact_email,
    });
    hex::encode(sha2::Sha256::digest(
        serde_json::to_vec(&snapshot).unwrap_or_default(),
    ))
}

/// Builds the Axum router for the saved-job endpoints under `/api/v1/saved-jobs`.
///
/// # Returns
/// A router wired to `state`; every route requires an authenticated user.
pub fn saved_job_routes(state: AppState) -> Router {
    Router::new()
        .route(
            "/api/v1/saved-jobs",
            get(list_saved_jobs).post(create_saved_job),
        )
        .route("/api/v1/saved-jobs/{id}/approve", post(approve_saved_job))
        .route("/api/v1/saved-jobs/{id}/dismiss", post(dismiss_saved_job))
        .route("/api/v1/saved-jobs/{id}/prepare", post(prepare_saved_job))
        .with_state(state)
}

#[utoipa::path(get, path = "/api/v1/saved-jobs", params(PageQuery), responses((status = 200, body = SavedJobsPageResponseDto), (status = 400)))]
/// `GET /api/v1/saved-jobs` — lists the authenticated user's non-dismissed saved jobs with cursor
/// pagination and optional text search.
///
/// # Arguments
/// * `State(s)` — application state with DB and JWT configuration.
/// * `a` — authenticated user; results are scoped to them.
/// * `Query(q)` — `limit`, opaque `cursor`, and free-text `q`.
///
/// # Returns
/// A page of saved-job DTOs (with linked application lifecycle fields) in descending creation
/// order, the next cursor when more rows exist, and the total non-dismissed count.
///
/// # Errors
/// Returns `400` for an invalid limit, filter, or cursor, and database errors when the page or
/// count query fails.
pub async fn list_saved_jobs(
    State(s): State<AppState>,
    a: AuthenticatedUser,
    Query(q): Query<PageQuery>,
) -> Result<Json<SavedJobsPageResponseDto>> {
    let uid = clean_id(&a.user_id.0);
    let limit = q.limit()?;
    let search = q.normalized_q()?;
    let filter_sha256 =
        filter_fingerprint(&serde_json::json!({"status": "not_dismissed", "q": search}));
    let scope = format!("user:{}", a.user_id.0);
    let decoded_cursor = q
        .cursor
        .as_deref()
        .map(|token| {
            decode_cursor(
                token,
                s.config.jwt_secret.as_bytes(),
                "saved_job",
                &scope,
                &filter_sha256,
            )
        })
        .transpose()?;
    let cursor_id = decoded_cursor.as_ref().map(|cursor| clean_id(&cursor.id));
    let cursor_timestamp = decoded_cursor
        .as_ref()
        .map(|cursor| cursor.timestamp.as_str());
    let query = "
        LET $cur = IF !$cursor_id { NONE } ELSE {
            (SELECT id, created_at FROM ONLY type::record('saved_job', $cursor_id)
             WHERE user_id = type::record('user', $uid)
               AND status != 'dismissed'
               AND ($q = NONE OR (company_name != NONE AND string::lowercase(company_name) CONTAINS string::lowercase($q))
                    OR (role_title != NONE AND string::lowercase(role_title) CONTAINS string::lowercase($q))
                    OR string::lowercase(canonical_url) CONTAINS string::lowercase($q)))
        };
        RETURN !$cursor_id OR (
            $cur != NONE AND $cur.created_at = type::datetime($cursor_timestamp)
        );
        SELECT id, source_url, canonical_url, source_site, status, role_title, company_name,
               job_description, location, application_url, contact_email, job_application_id,
               created_at, updated_at
        FROM saved_job
        WHERE user_id = type::record('user', $uid)
          AND status != 'dismissed'
          AND ($q = NONE OR (company_name != NONE AND string::lowercase(company_name) CONTAINS string::lowercase($q))
               OR (role_title != NONE AND string::lowercase(role_title) CONTAINS string::lowercase($q))
               OR string::lowercase(canonical_url) CONTAINS string::lowercase($q))
          AND ($cur = NONE OR created_at < $cur.created_at
               OR (created_at = $cur.created_at AND id < $cur.id))
        ORDER BY created_at DESC, id DESC
        LIMIT $fetch_limit;
        SELECT count() AS total_count FROM saved_job
        WHERE user_id = type::record('user', $uid)
          AND status != 'dismissed'
          AND ($q = NONE OR (company_name != NONE AND string::lowercase(company_name) CONTAINS string::lowercase($q))
               OR (role_title != NONE AND string::lowercase(role_title) CONTAINS string::lowercase($q))
               OR string::lowercase(canonical_url) CONTAINS string::lowercase($q))
        GROUP ALL;
    ";
    let mut result =
        s.db.client
            .query(query)
            .bind(("uid", uid.clone()))
            .bind(("q", search))
            .bind(("cursor_id", cursor_id))
            .bind(("cursor_timestamp", cursor_timestamp))
            .bind(("fetch_limit", limit.saturating_add(1) as i64))
            .await
            .map_err(|error| AppError::Database(error.to_string()))?;
    let cursor_valid: Option<bool> = result.take(1).map_err(|error| {
        AppError::Database(format!("Failed to resolve saved-job cursor: {error}"))
    })?;
    if cursor_valid != Some(true) {
        return Err(AppError::Validation("Invalid cursor".into()));
    }
    let rows: Vec<serde_json::Value> = result
        .take(2)
        .map_err(|error| AppError::Database(error.to_string()))?;
    let total_rows: Vec<serde_json::Value> = result
        .take(3)
        .map_err(|error| AppError::Database(error.to_string()))?;
    let total_count = total_rows
        .first()
        .and_then(|row| row.get("total_count"))
        .and_then(serde_json::Value::as_u64)
        .ok_or_else(|| AppError::Database("Saved-job count query returned no total".into()))?;
    let has_more = rows.len() > limit;
    let mut items: Vec<SavedJobResponseDto> = rows
        .into_iter()
        .take(limit)
        .map(saved_job_from_value)
        .collect::<Result<Vec<_>>>()?;
    attach_application_lifecycle(&s, &uid, &mut items).await?;
    let next_cursor = if has_more {
        items
            .last()
            .map(|last| {
                encode_cursor(
                    &PageCursor {
                        table: "saved_job".into(),
                        scope,
                        filter_sha256,
                        timestamp: last.created_at.to_rfc3339(),
                        id: last.id.clone(),
                    },
                    s.config.jwt_secret.as_bytes(),
                )
            })
            .transpose()?
    } else {
        None
    };
    Ok(Json(SavedJobsPageResponseDto {
        items,
        next_cursor,
        total_count,
    }))
}

#[utoipa::path(post, path = "/api/v1/saved-jobs", request_body = CreateSavedJobRequestDto, responses((status = 201, body = SavedJobResponseDto), (status = 200, body = SavedJobResponseDto), (status = 400), (status = 409)))]
/// `POST /api/v1/saved-jobs` — saves a job posting, or merges it into an existing saved job with
/// the same canonical URL.
///
/// Validates the source URL against LinkedIn/TopCV, canonicalizes it, validates all optional
/// fields, and either creates a new `awaiting_approval` row or delegates to
/// [`merge_existing_saved_job`].
///
/// # Arguments
/// * `State(s)` — application state with the DB client.
/// * `a` — authenticated owner of the saved job.
/// * `Json(p)` — source URL plus optional job facts and contact/application URLs.
///
/// # Returns
/// `201 Created` with the new saved job, or `200 OK` with the merged existing saved job.
///
/// # Errors
/// Returns `400` for an invalid URL, email, or oversized field, and `409` when the duplicate merge
/// conflicts with a terminal application or a write loses a race.
pub async fn create_saved_job(
    State(s): State<AppState>,
    a: AuthenticatedUser,
    Json(p): Json<CreateSavedJobRequestDto>,
) -> Result<(StatusCode, Json<SavedJobResponseDto>)> {
    let site = detect_site(&p.source_url)?;
    let canonical = canonical_saved_url(site, &p.source_url)?;
    let uid = clean_id(&a.user_id.0);

    if let Some(email) = &p.contact_email {
        validate_email(email)?;
    }
    if let Some(jd) = &p.job_description {
        if jd.chars().count() > 30000 {
            return Err(AppError::Validation(
                "job_description exceeds 30000 characters".into(),
            ));
        }
    }
    if let Some(role) = &p.role_title {
        if role.chars().count() > 200 {
            return Err(AppError::Validation(
                "role_title exceeds 200 characters".into(),
            ));
        }
    }
    if let Some(company) = &p.company_name {
        if company.chars().count() > 200 {
            return Err(AppError::Validation(
                "company_name exceeds 200 characters".into(),
            ));
        }
    }
    if let Some(loc) = &p.location {
        if loc.chars().count() > 200 {
            return Err(AppError::Validation(
                "location exceeds 200 characters".into(),
            ));
        }
    }
    if let Some(app_url) = &p.application_url {
        validate_application_url(app_url)?;
    }

    let mut existing = s
        .db
        .client
        .query("SELECT id FROM saved_job WHERE user_id=type::record('user',$uid) AND canonical_url=$url LIMIT 1;")
        .bind(("uid", uid.clone()))
        .bind(("url", canonical.clone()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let ids: Vec<serde_json::Value> = existing
        .take(0)
        .map_err(|e| AppError::Database(e.to_string()))?;
    if let Some(v) = ids.first() {
        let ident = v
            .get("id")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .to_string();
        return Ok((
            StatusCode::OK,
            Json(merge_existing_saved_job(&s, &ident, &a.user_id.0, &p).await?),
        ));
    }

    let id = Uuid::new_v4().to_string();
    let result = s
        .db
        .client
        .query("CREATE type::record('saved_job',$id) SET user_id=type::record('user',$uid), source_url=$source_url, canonical_url=$canonical_url, source_site=$source_site, status='awaiting_approval', role_title=$role_title, company_name=$company_name, job_description=$job_description, location=$location, application_url=$application_url, contact_email=$contact_email, job_application_id=NONE, created_at=time::now(), updated_at=time::now() RETURN AFTER;")
        .bind(("id", id.clone()))
        .bind(("uid", uid.clone()))
        .bind(("source_url", p.source_url.clone()))
        .bind(("canonical_url", canonical.clone()))
        .bind(("source_site", site.as_str().to_string()))
        .bind(("role_title", p.role_title.clone()))
        .bind(("company_name", p.company_name.clone()))
        .bind(("job_description", p.job_description.clone()))
        .bind(("location", p.location.clone()))
        .bind(("application_url", p.application_url.clone()))
        .bind(("contact_email", p.contact_email.clone()))
        .await;

    let r = match result {
        Ok(r) => r,
        Err(error) => {
            let mut existing2 = s
                .db
                .client
                .query("SELECT id FROM saved_job WHERE user_id=type::record('user',$uid) AND canonical_url=$url LIMIT 1;")
                .bind(("uid", uid.clone()))
                .bind(("url", canonical.clone()))
                .await
                .map_err(|e| AppError::Database(e.to_string()))?;
            let ids2: Vec<serde_json::Value> = existing2
                .take(0)
                .map_err(|e| AppError::Database(e.to_string()))?;
            if let Some(v) = ids2
                .first()
                .and_then(|v| v.get("id"))
                .and_then(|v| v.as_str())
            {
                return Ok((
                    StatusCode::OK,
                    Json(merge_existing_saved_job(&s, v, &a.user_id.0, &p).await?),
                ));
            }
            return Err(AppError::Conflict(format!(
                "Saved job write conflict: {error}"
            )));
        }
    };
    if let Err(error) = r.check() {
        let mut existing3 = s
            .db
            .client
            .query("SELECT id FROM saved_job WHERE user_id=type::record('user',$uid) AND canonical_url=$url LIMIT 1;")
            .bind(("uid", uid))
            .bind(("url", canonical))
            .await
            .map_err(|e| AppError::Database(e.to_string()))?;
        let ids3: Vec<serde_json::Value> = existing3
            .take(0)
            .map_err(|e| AppError::Database(e.to_string()))?;
        if let Some(v) = ids3
            .first()
            .and_then(|v| v.get("id"))
            .and_then(|v| v.as_str())
        {
            return Ok((
                StatusCode::OK,
                Json(merge_existing_saved_job(&s, v, &a.user_id.0, &p).await?),
            ));
        }
        return Err(AppError::Conflict(format!(
            "Saved job write conflict: {error}"
        )));
    }

    Ok((
        StatusCode::CREATED,
        Json(load_owned_saved_job(&s, &id, &a.user_id.0).await?),
    ))
}

#[utoipa::path(post, path = "/api/v1/saved-jobs/{id}/approve", params(("id" = String, Path)), responses((status = 200, body = SavedJobResponseDto), (status = 404), (status = 409)))]
/// `POST /api/v1/saved-jobs/{id}/approve` — approves a saved job so an application can be
/// prepared from it.
///
/// Idempotent: approving an already approved job returns it unchanged.
///
/// # Arguments
/// * `State(s)` — application state with the DB client.
/// * `a` — authenticated owner.
/// * `Path(id)` — saved-job record ID.
///
/// # Returns
/// `200 OK` with the approved saved job.
///
/// # Errors
/// Returns `404` when the job is missing or not owned, and `409` when it is dismissed or the state
/// changes concurrently.
pub async fn approve_saved_job(
    State(s): State<AppState>,
    a: AuthenticatedUser,
    Path(id): Path<String>,
) -> Result<Json<SavedJobResponseDto>> {
    let saved = load_owned_saved_job(&s, &id, &a.user_id.0).await?;
    if !approve_transition(saved.status)? {
        return Ok(Json(saved));
    }
    let uid = clean_id(&a.user_id.0);
    let mut r = s
        .db
        .client
        .query("UPDATE type::record('saved_job',$id) SET status='approved', updated_at=time::now() WHERE user_id=type::record('user',$uid) AND status='awaiting_approval' RETURN AFTER;")
        .bind(("id", clean_id(&id)))
        .bind(("uid", uid))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let rows: Vec<serde_json::Value> = r.take(0).map_err(|e| AppError::Database(e.to_string()))?;
    if rows.is_empty() {
        let current = load_owned_saved_job(&s, &id, &a.user_id.0).await?;
        if current.status == SavedJobStatus::Approved {
            return Ok(Json(current));
        }
        return Err(AppError::Conflict("Saved job state changed".into()));
    }
    Ok(Json(load_owned_saved_job(&s, &id, &a.user_id.0).await?))
}

#[utoipa::path(post, path = "/api/v1/saved-jobs/{id}/dismiss", params(("id" = String, Path)), responses((status = 200, body = SavedJobResponseDto), (status = 404), (status = 409)))]
/// `POST /api/v1/saved-jobs/{id}/dismiss` — dismisses a saved job that has no application.
///
/// Dismissal is rejected when any application (linked by ID or matching canonical URL) exists for
/// the job. Repeating dismissal on an already dismissed job returns it unchanged.
///
/// # Arguments
/// * `State(s)` — application state with the DB client.
/// * `a` — authenticated owner.
/// * `Path(id)` — saved-job record ID.
///
/// # Returns
/// `200 OK` with the dismissed saved job.
///
/// # Errors
/// Returns `404` when the job is missing or not owned, and `409` when an application exists or the
/// state changes concurrently.
pub async fn dismiss_saved_job(
    State(s): State<AppState>,
    a: AuthenticatedUser,
    Path(id): Path<String>,
) -> Result<Json<SavedJobResponseDto>> {
    let saved = load_owned_saved_job(&s, &id, &a.user_id.0).await?;
    if !dismiss_transition(saved.status)? {
        return Ok(Json(saved));
    }
    let uid = clean_id(&a.user_id.0);
    let query = "
        BEGIN TRANSACTION;
        LET $saved = (SELECT id, canonical_url, job_application_id FROM type::record('saved_job',$id)
            WHERE user_id=type::record('user',$uid) AND status IN ['awaiting_approval','approved'] LIMIT 1);
        IF array::len($saved) != 1 { THROW 'saved_job_state_conflict'; };
        LET $blocking = (SELECT id FROM job_application
            WHERE user_id=type::record('user',$uid)
              AND (id = $saved[0].job_application_id OR canonical_url = $saved[0].canonical_url)
            LIMIT 1);
        IF array::len($blocking) > 0 { THROW 'saved_job_has_application'; };
        LET $updated = (UPDATE type::record('saved_job',$id) SET status='dismissed', updated_at=time::now()
            WHERE user_id=type::record('user',$uid) AND status IN ['awaiting_approval','approved']
              AND job_application_id IS NONE RETURN AFTER);
        IF array::len($updated) != 1 { THROW 'saved_job_state_conflict'; };
        COMMIT TRANSACTION;
    ";
    let result =
        s.db.client
            .query(query)
            .bind(("id", clean_id(&id)))
            .bind(("uid", uid))
            .await
            .map_err(|e| AppError::Database(e.to_string()))
            .and_then(|response| transaction_result(response, "Saved job dismiss conflict"));
    if let Err(error) = result {
        let current = load_owned_saved_job(&s, &id, &a.user_id.0).await?;
        if current.status == SavedJobStatus::Dismissed {
            return Ok(Json(current));
        }
        return Err(error);
    }
    Ok(Json(load_owned_saved_job(&s, &id, &a.user_id.0).await?))
}

#[utoipa::path(post, path = "/api/v1/saved-jobs/{id}/prepare", params(("id" = String, Path)), request_body = PrepareSavedJobRequestDto, responses((status = 200, body = JobApplicationResponseDto), (status = 400), (status = 404), (status = 409)))]
/// `POST /api/v1/saved-jobs/{id}/prepare` — turns an approved saved job into a prepared job
/// application.
///
/// Requires role title, company name, and job description on the saved job, resolves the contact
/// email, validates the resume upload, and then either reuses/re-prepares an existing application
/// for the same job or creates and links a new one. Retries with identical inputs are idempotent.
///
/// # Arguments
/// * `State(s)` — application state with DB, identity, and config services.
/// * `a` — authenticated owner.
/// * `Path(id)` — saved-job record ID.
/// * `Json(p)` — resume upload, application method, and optional contact email.
///
/// # Returns
/// `200 OK` with the linked or newly created application DTO.
///
/// # Errors
/// Returns `404` when the job is missing or not owned, `400` for invalid IDs/emails/URLs, and
/// `409` when the job is not approved, lacks required details, conflicts with an existing linked
/// application, or a write loses a race.
pub async fn prepare_saved_job(
    State(s): State<AppState>,
    a: AuthenticatedUser,
    Path(id): Path<String>,
    Json(p): Json<PrepareSavedJobRequestDto>,
) -> Result<Json<JobApplicationResponseDto>> {
    let saved = load_owned_saved_job(&s, &id, &a.user_id.0).await?;
    require_approved_for_prepare(saved.status)?;
    if saved
        .role_title
        .as_ref()
        .map_or(true, |v| v.trim().is_empty())
        || saved
            .company_name
            .as_ref()
            .map_or(true, |v| v.trim().is_empty())
        || saved
            .job_description
            .as_ref()
            .map_or(true, |v| v.trim().is_empty())
    {
        return Err(AppError::Conflict(
            "Saved job must have role_title, company_name, and job_description before preparing"
                .into(),
        ));
    }

    let contact_email = resolve_prepare_contact_email(
        p.application_method,
        p.contact_email.as_deref(),
        saved.contact_email.as_deref(),
    )?;

    let uid = clean_id(&a.user_id.0);
    let upload = clean_id(&p.resume_upload_id);
    Uuid::parse_str(&upload)
        .map_err(|_| AppError::Validation("Invalid resume upload ID".into()))?;
    if p.application_method == ApplicationMethod::Web {
        if let Some(application_url) = saved.application_url.as_deref() {
            validate_application_url(application_url).map_err(|_| {
                AppError::Conflict("Saved job has an invalid application URL".into())
            })?;
        }
    }
    completed_upload_filename(&s, &a.user_id.0, &upload).await?;

    let method_str = match p.application_method {
        ApplicationMethod::Email => "email",
        ApplicationMethod::Web => "web",
    };
    let role_title = saved.role_title.clone().unwrap_or_default();
    let company_name = saved.company_name.clone().unwrap_or_default();
    let job_description = saved.job_description.clone().unwrap_or_default();

    if let Some(linked_id) = saved.job_application_id.as_deref() {
        let linked_id = clean_id(linked_id);
        let existing = load_owned_application(&s, &linked_id, &a.user_id.0).await?;
        if existing.status == ApplicationStatus::NeedsReview {
            return prepare_reviewed_application(
                &s,
                &a,
                &saved,
                &linked_id,
                &upload,
                detect_site(&saved.source_url)?.as_str(),
                method_str,
                contact_email.as_deref(),
            )
            .await
            .map(Json);
        }
        evaluate_prepare_idempotency(
            &existing,
            &upload,
            p.application_method,
            contact_email.as_deref(),
        )?;
        return Ok(Json(existing));
    }

    if let Some(existing) =
        load_canonical_application_response(&s, &uid, &saved.canonical_url).await?
    {
        if existing.status == ApplicationStatus::NeedsReview {
            return prepare_reviewed_application(
                &s,
                &a,
                &saved,
                &existing.id,
                &upload,
                detect_site(&saved.source_url)?.as_str(),
                method_str,
                contact_email.as_deref(),
            )
            .await
            .map(Json);
        }
        evaluate_prepare_idempotency(
            &existing,
            &upload,
            p.application_method,
            contact_email.as_deref(),
        )?;
        link_existing_application(&s, &id, &uid, &existing.id).await?;
        return Ok(Json(existing));
    }

    let site_str = detect_site(&saved.source_url)?.as_str();
    let prepared_fields = load_prepared_fields(&s, &a, &uid).await?;
    let revision = compute_application_revision(
        &saved.canonical_url,
        &upload,
        &company_name,
        &role_title,
        &job_description,
        &prepared_fields,
        method_str,
        contact_email.as_deref(),
    );
    let app_id = Uuid::new_v4().to_string();
    let input = SavedJobApplicationInput {
        saved_id: clean_id(&id),
        uid: uid.clone(),
        app_id: app_id.clone(),
        upload: upload.clone(),
        site: site_str,
        canonical_url: saved.canonical_url.clone(),
        source_url: saved.source_url.clone(),
        company_name: company_name.clone(),
        role_title: role_title.clone(),
        job_description: job_description.clone(),
        revision: revision.clone(),
        prepared_fields: prepared_fields.clone(),
        method: method_str,
        contact_email: contact_email.clone(),
    };
    match create_saved_job_application(&s, &input).await {
        Ok(()) => Ok(Json(
            load_owned_application(&s, &app_id, &a.user_id.0).await?,
        )),
        Err(error) => {
            if let Some(existing) =
                load_canonical_application_response(&s, &uid, &saved.canonical_url).await?
            {
                if existing.status == ApplicationStatus::NeedsReview {
                    return prepare_reviewed_application(
                        &s,
                        &a,
                        &saved,
                        &existing.id,
                        &upload,
                        site_str,
                        method_str,
                        contact_email.as_deref(),
                    )
                    .await
                    .map(Json);
                }
                evaluate_prepare_idempotency(
                    &existing,
                    &upload,
                    p.application_method,
                    contact_email.as_deref(),
                )?;
                link_existing_application(&s, &id, &uid, &existing.id).await?;
                return Ok(Json(existing));
            }
            Err(error)
        }
    }
}

struct SavedJobApplicationInput<'a> {
    saved_id: String,
    uid: String,
    app_id: String,
    upload: String,
    site: &'a str,
    canonical_url: String,
    source_url: String,
    company_name: String,
    role_title: String,
    job_description: String,
    revision: String,
    prepared_fields: serde_json::Value,
    method: &'a str,
    contact_email: Option<String>,
}

/// Builds the prepared form fields for a saved-job application from the user's identity and
/// candidate profile.
///
/// The name is split into first/last parts and combined with the account email; profile phone,
/// location, and links are added when present.
///
/// # Arguments
/// * `state` — application state providing the identity service and DB client.
/// * `auth` — authenticated user whose profile is loaded.
/// * `uid` — cleaned owner user ID used for the profile query.
///
/// # Returns
/// A JSON object of prepared fields.
///
/// # Errors
/// Returns a validation error when the profile lacks a first name, last name, or email, and a
/// database error when the profile lookup fails.
async fn load_prepared_fields(
    state: &AppState,
    auth: &AuthenticatedUser,
    uid: &str,
) -> Result<serde_json::Value> {
    let user = state.identity_service.get_user_by_id(&auth.user_id).await?;
    let mut name_parts = user.name.split_whitespace();
    let first_name = name_parts.next().unwrap_or_default().to_string();
    let last_name = name_parts.collect::<Vec<_>>().join(" ");
    if first_name.trim().is_empty() || last_name.trim().is_empty() || user.email.trim().is_empty() {
        return Err(AppError::Validation(
            "Profile lacks required application fields".into(),
        ));
    }
    let mut prof_res = state
        .db
        .client
        .query("SELECT phone,location,linkedin_url,github_url,portfolio_url FROM candidate_profile WHERE user_id=type::record('user',$uid) LIMIT 1;")
        .bind(("uid", uid.to_string()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let profiles: Vec<serde_json::Value> = prof_res
        .take(0)
        .map_err(|e| AppError::Database(e.to_string()))?;
    let profile_obj = profiles.into_iter().next();
    Ok(build_prepared_fields(
        first_name,
        last_name,
        user.email,
        profile_obj.as_ref(),
    ))
}

/// Creates a job application and links it to an approved saved job within one transaction.
///
/// The transaction re-checks that the saved job is approved and unlinked, that the resume upload
/// is completed and owned by the user, and that the application row was created.
///
/// # Arguments
/// * `state` — application state with the DB client.
/// * `input` — all columns for the new application plus its saved-job/owner identifiers.
///
/// # Returns
/// `Ok(())` once the application is created and linked.
///
/// # Errors
/// Returns a database error, or a conflict when any guarded statement fails (state conflict,
/// unavailable upload, or link conflict).
async fn create_saved_job_application(
    state: &AppState,
    input: &SavedJobApplicationInput<'_>,
) -> Result<()> {
    let query = "
        BEGIN TRANSACTION;
        LET $saved = (UPDATE type::record('saved_job',$id) SET updated_at=time::now()
            WHERE user_id=type::record('user',$uid) AND status='approved' AND job_application_id IS NONE RETURN AFTER);
        IF array::len($saved) != 1 { THROW 'saved_job_state_conflict'; };
        LET $upload_row = (SELECT id FROM type::record('resume_upload',$upload)
            WHERE user_id=type::record('user',$uid) AND status='completed');
        IF array::len($upload_row) != 1 { THROW 'resume_upload_unavailable'; };
        LET $created = (CREATE type::record('job_application',$app_id) SET
            user_id=type::record('user',$uid), resume_upload_id=type::record('resume_upload',$upload),
            site=$site, canonical_url=$canonical_url, source_url=$source_url,
            company_name=$company_name, role_title=$role_title, job_description=$job_description,
            source_title=$role_title, retrieved_at=time::now(), revision=$revision,
            status='approved', prepared_fields=$prepared_fields, application_method=$method,
            contact_email=$contact_email, reason_code=NONE, confirmation_url=NONE,
            created_at=time::now(), updated_at=time::now() RETURN AFTER);
        IF array::len($created) != 1 { THROW 'application_create_conflict'; };
        LET $linked = (UPDATE type::record('saved_job',$id) SET
            job_application_id=type::record('job_application',$app_id), updated_at=time::now()
            WHERE user_id=type::record('user',$uid) AND status='approved' AND job_application_id IS NONE RETURN AFTER);
        IF array::len($linked) != 1 { THROW 'saved_job_link_conflict'; };
        COMMIT TRANSACTION;
    ";
    state
        .db
        .client
        .query(query)
        .bind(("id", input.saved_id.clone()))
        .bind(("uid", input.uid.clone()))
        .bind(("app_id", input.app_id.clone()))
        .bind(("upload", input.upload.clone()))
        .bind(("site", input.site.to_string()))
        .bind(("canonical_url", input.canonical_url.clone()))
        .bind(("source_url", input.source_url.clone()))
        .bind(("company_name", input.company_name.clone()))
        .bind(("role_title", input.role_title.clone()))
        .bind(("job_description", input.job_description.clone()))
        .bind(("revision", input.revision.clone()))
        .bind(("prepared_fields", input.prepared_fields.clone()))
        .bind(("method", input.method.to_string()))
        .bind(("contact_email", input.contact_email.clone()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))
        .and_then(|response| transaction_result(response, "Saved job prepare conflict"))?;
    Ok(())
}

/// Re-prepares an application that is in `needs_review`, refreshing its details, resume, method,
/// and revision, then links it back to the approved saved job in one transaction.
///
/// # Arguments
/// * `state` — application state with DB and identity services.
/// * `auth` — authenticated owner.
/// * `saved` — approved saved job supplying job facts and canonical URL.
/// * `app_id` — existing application record ID to update.
/// * `upload` — validated resume upload ID.
/// * `site` — source site string to store.
/// * `method` — `"email"` or `"web"`.
/// * `contact_email` — recipient for the email method.
///
/// # Returns
/// The refreshed application DTO after the transaction commits.
///
/// # Errors
/// Returns a validation error when prepared fields cannot be built, a conflict when the saved job
/// or application is no longer in an updatable state or the upload is unavailable, and database
/// errors when a query fails.
async fn prepare_reviewed_application(
    state: &AppState,
    auth: &AuthenticatedUser,
    saved: &SavedJobResponseDto,
    app_id: &str,
    upload: &str,
    site: &str,
    method: &str,
    contact_email: Option<&str>,
) -> Result<JobApplicationResponseDto> {
    let uid = clean_id(&auth.user_id.0);
    let role_title = saved.role_title.clone().unwrap_or_default();
    let company_name = saved.company_name.clone().unwrap_or_default();
    let job_description = saved.job_description.clone().unwrap_or_default();
    let prepared_fields = load_prepared_fields(state, auth, &uid).await?;
    let revision = compute_application_revision(
        &saved.canonical_url,
        upload,
        &company_name,
        &role_title,
        &job_description,
        &prepared_fields,
        method,
        contact_email,
    );
    let query = "
        BEGIN TRANSACTION;
        LET $saved = (UPDATE type::record('saved_job',$id) SET updated_at=time::now()
            WHERE user_id=type::record('user',$uid) AND status='approved'
              AND (job_application_id IS NONE OR job_application_id=type::record('job_application',$app_id))
            RETURN AFTER);
        IF array::len($saved) != 1 { THROW 'saved_job_state_conflict'; };
        LET $upload_row = (SELECT id FROM type::record('resume_upload',$upload)
            WHERE user_id=type::record('user',$uid) AND status='completed');
        IF array::len($upload_row) != 1 { THROW 'resume_upload_unavailable'; };
        LET $updated = (UPDATE type::record('job_application',$app_id) SET
            resume_upload_id=type::record('resume_upload',$upload), site=$site,
            canonical_url=$canonical_url, source_url=$source_url, company_name=$company_name,
            role_title=$role_title, job_description=$job_description, source_title=$role_title,
            retrieved_at=time::now(), revision=$revision, status='approved',
            prepared_fields=$prepared_fields, application_method=$method, contact_email=$contact_email,
            reason_code=NONE, confirmation_url=NONE, updated_at=time::now()
            WHERE user_id=type::record('user',$uid) AND status='needs_review' RETURN AFTER);
        IF array::len($updated) != 1 { THROW 'application_state_conflict'; };
        LET $linked = (UPDATE type::record('saved_job',$id) SET
            job_application_id=type::record('job_application',$app_id), updated_at=time::now()
            WHERE user_id=type::record('user',$uid) AND status='approved' RETURN AFTER);
        IF array::len($linked) != 1 { THROW 'saved_job_link_conflict'; };
        COMMIT TRANSACTION;
    ";
    state
        .db
        .client
        .query(query)
        .bind(("id", clean_id(&saved.id)))
        .bind(("uid", uid.clone()))
        .bind(("app_id", clean_id(app_id)))
        .bind(("upload", clean_id(upload)))
        .bind(("site", site.to_string()))
        .bind(("canonical_url", saved.canonical_url.clone()))
        .bind(("source_url", saved.source_url.clone()))
        .bind(("company_name", company_name))
        .bind(("role_title", role_title))
        .bind(("job_description", job_description))
        .bind(("revision", revision))
        .bind(("prepared_fields", prepared_fields))
        .bind(("method", method.to_string()))
        .bind(("contact_email", contact_email.map(str::to_string)))
        .await
        .map_err(|e| AppError::Database(e.to_string()))
        .and_then(|response| transaction_result(response, "Saved job prepare conflict"))?;
    load_owned_application(state, app_id, &auth.user_id.0).await
}

/// Links an already prepared application to the saved job when the job is approved and unlinked.
///
/// # Arguments
/// * `state` — application state with the DB client.
/// * `saved_id` — saved-job record ID.
/// * `uid` — authenticated owner user ID.
/// * `app_id` — application record ID to link.
///
/// # Returns
/// `Ok(())` once the link is written.
///
/// # Errors
/// Returns a conflict when the saved job is not approved or already linked, and a database error
/// when the query fails.
async fn link_existing_application(
    state: &AppState,
    saved_id: &str,
    uid: &str,
    app_id: &str,
) -> Result<()> {
    let mut r = state
        .db
        .client
        .query("UPDATE type::record('saved_job',$id) SET job_application_id=type::record('job_application',$app_id), updated_at=time::now() WHERE user_id=type::record('user',$uid) AND status='approved' AND job_application_id IS NONE RETURN AFTER;")
        .bind(("id", clean_id(saved_id)))
        .bind(("app_id", clean_id(app_id)))
        .bind(("uid", clean_id(uid)))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let rows: Vec<serde_json::Value> = r.take(0).map_err(|e| AppError::Database(e.to_string()))?;
    if rows.is_empty() {
        return Err(AppError::Conflict(
            "Saved job must be approved before preparing".into(),
        ));
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Builds a minimal awaiting-approval saved job with no optional facts, for use in unit tests.
    ///
    /// # Returns
    /// A fixed LinkedIn saved job using a constant ID and current timestamps.
    fn dummy_saved_job() -> SavedJobResponseDto {
        SavedJobResponseDto {
            id: "saved_1".into(),
            source_url: "https://linkedin.com/jobs/view/123".into(),
            canonical_url: "https://linkedin.com/jobs/view/123".into(),
            source_site: "linkedin".into(),
            status: SavedJobStatus::AwaitingApproval,
            role_title: None,
            company_name: None,
            job_description: None,
            location: None,
            application_url: None,
            contact_email: None,
            job_application_id: None,
            application_status: None,
            workspace_status: None,
            created_at: Utc::now(),
            updated_at: Utc::now(),
        }
    }

    /// Builds a job-application DTO with the given resume, method, recipient, status, and optional
    /// workspace ID for use in unit tests.
    ///
    /// # Returns
    /// A LinkedIn application with fixed job details and the supplied lifecycle fields.
    fn dummy_job_application(
        upload_id: &str,
        method: Option<ApplicationMethod>,
        email: Option<&str>,
        status: crate::interfaces::http::applications::ApplicationStatus,
        workspace_id: Option<String>,
    ) -> JobApplicationResponseDto {
        JobApplicationResponseDto {
            id: "app_test_1".into(),
            site: crate::interfaces::http::applications::ApplicationSite::Linkedin,
            canonical_url: "https://linkedin.com/jobs/view/123".into(),
            source_url: "https://linkedin.com/jobs/view/123".into(),
            company_name: "Acme".into(),
            role_title: "Engineer".into(),
            job_description: "Build software".into(),
            resume_upload_id: upload_id.into(),
            resume_filename: "resume.pdf".into(),
            prepared_fields: crate::interfaces::http::applications::PreparedFieldsDto {
                first_name: "A".into(),
                last_name: "B".into(),
                email: "a@b.com".into(),
                phone: None,
                location: None,
                linkedin_url: None,
                github_url: None,
                portfolio_url: None,
            },
            revision: "rev123".into(),
            status,
            application_method: method,
            contact_email: email.map(|s| s.to_string()),
            workspace_id,
            confirmation_url: None,
            created_at: Utc::now(),
            updated_at: Utc::now(),
        }
    }

    /// Verifies saved-job detection rejects URLs that are not LinkedIn/TopCV or not parseable.
    #[test]
    fn saved_job_rejects_non_linkedin_topcv_urls() {
        assert!(detect_site("https://greenhouse.io/jobs/123").is_err());
        assert!(detect_site("https://evil.example/jobs/123").is_err());
        assert!(detect_site("not-a-url").is_err());
    }

    /// Verifies saved-job detection accepts both `www` and bare LinkedIn/TopCV hosts.
    #[test]
    fn saved_job_accepts_linkedin_and_topcv_urls() {
        assert!(detect_site("https://www.linkedin.com/jobs/view/12345").is_ok());
        assert!(detect_site("https://linkedin.com/jobs/view/12345").is_ok());
        assert!(detect_site("https://topcv.vn/viec-lam/123-ky-su-phan-mem.html").is_ok());
        assert!(detect_site("https://www.topcv.vn/viec-lam-456").is_ok());
    }

    /// Verifies LinkedIn source URLs canonicalize to `https://linkedin.com/jobs/view/{id}` without
    /// tracking parameters or fragments.
    #[test]
    fn canonical_saved_url_normalizes_linkedin() {
        assert_eq!(
            canonical_saved_url(
                SavedJobSite::Linkedin,
                "https://www.linkedin.com/jobs/view/987654?trk=feed#details"
            )
            .unwrap(),
            "https://linkedin.com/jobs/view/987654"
        );
    }

    /// Verifies TopCV source URLs canonicalize to `https://topcv.vn/viec-lam/...` without tracking
    /// parameters.
    #[test]
    fn canonical_saved_url_normalizes_topcv() {
        assert_eq!(
            canonical_saved_url(
                SavedJobSite::Topcv,
                "https://www.topcv.vn/viec-lam/12345-ky-su-phan-mem.html?ref=tracking"
            )
            .unwrap(),
            "https://topcv.vn/viec-lam/12345-ky-su-phan-mem.html"
        );
    }

    /// Verifies TopCV canonicalization drops `/apply` and other trailing path segments and rejects
    /// paths with an empty job slug.
    #[test]
    fn canonical_saved_url_reduces_topcv_trailing_paths() {
        assert_eq!(
            canonical_saved_url(
                SavedJobSite::Topcv,
                "https://www.topcv.vn/viec-lam/12345-ky-su-phan-mem.html/apply?ref=tracking"
            )
            .unwrap(),
            "https://topcv.vn/viec-lam/12345-ky-su-phan-mem.html"
        );
        assert_eq!(
            canonical_saved_url(
                SavedJobSite::Topcv,
                "https://topcv.vn/viec-lam-456/apply/now"
            )
            .unwrap(),
            "https://topcv.vn/viec-lam-456"
        );
        assert!(canonical_saved_url(SavedJobSite::Topcv, "https://topcv.vn/viec-lam/").is_err());
        assert!(canonical_saved_url(SavedJobSite::Topcv, "https://topcv.vn/viec-lam-/").is_err());
    }

    /// Verifies `validate_application_url` accepts public HTTPS URLs and rejects plain HTTP,
    /// embedded credentials, explicit ports, malformed URLs, and private/internal hosts.
    #[test]
    fn application_url_requires_credential_free_https() {
        assert!(validate_application_url("https://jobs.lever.co/acme/123?job=1").is_ok());
        assert!(validate_application_url("http://jobs.lever.co/acme/123").is_err());
        assert!(validate_application_url("https://user:pass@jobs.lever.co/acme/123").is_err());
        assert!(validate_application_url("https://user@jobs.lever.co/acme/123").is_err());
        assert!(validate_application_url("https://jobs.lever.co:8443/acme/123").is_err());
        assert!(validate_application_url("not a url").is_err());
        assert!(validate_application_url("https://").is_err());
        assert!(validate_application_url("https://127.0.0.1/apply").is_err());
        assert!(validate_application_url("https://192.168.1.1/apply").is_err());
        assert!(validate_application_url("https://[::1]/apply").is_err());
        assert!(validate_application_url("https://foo.localhost/apply").is_err());
        assert!(validate_application_url("https://intranet/apply").is_err());
        assert!(validate_application_url("https://service.local/apply").is_err());
        assert!(validate_application_url("https://service.internal/apply").is_err());
        assert!(validate_application_url("https://boards.greenhouse.io/acme/jobs/1").is_ok());
    }

    /// Verifies prepared fields take location and phone from the candidate profile rather than the
    /// saved job, and degrade to nulls when no profile exists.
    #[test]
    fn prepared_fields_location_uses_candidate_profile_only() {
        let mut saved = dummy_saved_job();
        saved.location = Some("Ho Chi Minh City".into());
        let profile = serde_json::json!({"location": "Hanoi", "phone": "123"});
        let fields = build_prepared_fields(
            "Jane".into(),
            "Doe".into(),
            "jane@example.com".into(),
            Some(&profile),
        );
        assert_eq!(fields["location"].as_str(), Some("Hanoi"));
        assert_ne!(fields["location"].as_str(), saved.location.as_deref());
        assert_eq!(fields["phone"].as_str(), Some("123"));

        let no_profile =
            build_prepared_fields("Jane".into(), "Doe".into(), "jane@example.com".into(), None);
        assert!(no_profile["location"].is_null());
    }

    /// Verifies duplicate-save merging only overwrites facts with non-blank incoming values and
    /// reports material changes, while identical requests report none.
    #[test]
    fn duplicate_merge_only_fills_nonempty_facts_and_marks_material_changes() {
        let existing = dummy_saved_job();
        let incoming = CreateSavedJobRequestDto {
            source_url: "https://linkedin.com/jobs/view/123?trk=feed".into(),
            role_title: Some("Engineer".into()),
            company_name: Some("   ".into()),
            job_description: Some("Build things".into()),
            location: None,
            application_url: Some("https://jobs.lever.co/acme/123".into()),
            contact_email: None,
        };
        let (merged, material_changed) = merge_saved_job_facts(&existing, &incoming);
        assert_eq!(merged.role_title.as_deref(), Some("Engineer"));
        assert_eq!(merged.company_name, existing.company_name);
        assert_eq!(merged.job_description.as_deref(), Some("Build things"));
        assert_eq!(merged.location, existing.location);
        assert_eq!(
            merged.source_url,
            "https://linkedin.com/jobs/view/123?trk=feed"
        );
        assert!(material_changed);

        let identical = CreateSavedJobRequestDto {
            source_url: existing.source_url.clone(),
            role_title: existing.role_title.clone(),
            company_name: existing.company_name.clone(),
            job_description: existing.job_description.clone(),
            location: existing.location.clone(),
            application_url: existing.application_url.clone(),
            contact_email: existing.contact_email.clone(),
        };
        let (merged_identical, material_identical) = merge_saved_job_facts(&existing, &identical);
        assert!(!merged_identical.differs_from(&existing));
        assert!(!material_identical);
    }

    /// Verifies duplicate-save transitions re-approve dismissed/changed jobs, mark non-terminal
    /// applications for review, and reject changes to terminal applications.
    #[test]
    fn duplicate_save_transition_reapproves_nonterminal_applications_and_blocks_terminal_ones() {
        let (status, mark_review) =
            duplicate_save_transition(SavedJobStatus::Approved, true, None).unwrap();
        assert_eq!(status, SavedJobStatus::AwaitingApproval);
        assert!(!mark_review);

        let (status, mark_review) = duplicate_save_transition(
            SavedJobStatus::Approved,
            true,
            Some(ApplicationStatus::Approved),
        )
        .unwrap();
        assert_eq!(status, SavedJobStatus::AwaitingApproval);
        assert!(mark_review);

        let (status, mark_review) = duplicate_save_transition(
            SavedJobStatus::AwaitingApproval,
            true,
            Some(ApplicationStatus::NeedsReview),
        )
        .unwrap();
        assert_eq!(status, SavedJobStatus::AwaitingApproval);
        assert!(mark_review);

        let (status, mark_review) = duplicate_save_transition(
            SavedJobStatus::Approved,
            false,
            Some(ApplicationStatus::Submitted),
        )
        .unwrap();
        assert_eq!(status, SavedJobStatus::Approved);
        assert!(!mark_review);

        assert!(matches!(
            duplicate_save_transition(
                SavedJobStatus::Approved,
                true,
                Some(ApplicationStatus::Submitted)
            ),
            Err(AppError::Conflict(_))
        ));

        let (status, mark_review) =
            duplicate_save_transition(SavedJobStatus::Dismissed, false, None).unwrap();
        assert_eq!(status, SavedJobStatus::AwaitingApproval);
        assert!(!mark_review);

        let (status, mark_review) = duplicate_save_transition(
            SavedJobStatus::Dismissed,
            false,
            Some(ApplicationStatus::Prepared),
        )
        .unwrap();
        assert_eq!(status, SavedJobStatus::AwaitingApproval);
        assert!(mark_review);

        for linked in [
            ApplicationStatus::Submitting,
            ApplicationStatus::Submitted,
            ApplicationStatus::Unknown,
        ] {
            assert!(matches!(
                duplicate_save_transition(SavedJobStatus::Dismissed, false, Some(linked)),
                Err(AppError::Conflict(_))
            ));
            assert!(matches!(
                duplicate_save_transition(SavedJobStatus::Approved, true, Some(linked)),
                Err(AppError::Conflict(_))
            ));
        }

        let (status, mark_review) =
            duplicate_save_transition(SavedJobStatus::AwaitingApproval, true, None).unwrap();
        assert_eq!(status, SavedJobStatus::AwaitingApproval);
        assert!(!mark_review);
    }

    /// Verifies canonicalization rejects HTTP, search pages, and look-alike hosts for LinkedIn
    /// URLs.
    #[test]
    fn canonical_saved_url_rejects_unsafe_urls() {
        assert!(
            canonical_saved_url(SavedJobSite::Linkedin, "http://linkedin.com/jobs/view/123")
                .is_err()
        );
        assert!(
            canonical_saved_url(SavedJobSite::Linkedin, "https://linkedin.com/jobs/search")
                .is_err()
        );
        assert!(canonical_saved_url(
            SavedJobSite::Linkedin,
            "https://linkedin.com.evil.test/jobs/view/123"
        )
        .is_err());
    }

    /// Verifies basic contact-email validation accepts common valid addresses and rejects missing
    /// local parts, missing domains, and missing TLDs.
    #[test]
    fn email_validation_accepts_valid_rejects_invalid() {
        assert!(validate_email("user@example.com").is_ok());
        assert!(validate_email("hr@company.vn").is_ok());
        assert!(validate_email("not-an-email").is_err());
        assert!(validate_email("@nodomain").is_err());
        assert!(validate_email("noatsign.com").is_err());
        assert!(validate_email("missing@tld").is_err());
        assert!(validate_email("").is_err());
    }

    /// Verifies the contact-email validation matrix covering subdomains, plus tags, whitespace,
    /// double `@`, double dots, and overlong local parts.
    #[test]
    fn email_validation_comprehensive_matrix() {
        assert!(validate_email("recruiter@tech.example.co").is_ok());
        assert!(validate_email("candidate+test@subdomain.org.vn").is_ok());
        assert!(validate_email("first.last@corporation.com").is_ok());
        assert!(validate_email("   ").is_err());
        assert!(validate_email("missing_domain@").is_err());
        assert!(validate_email("@missing_local.com").is_err());
        assert!(validate_email("spaces inside@domain.com").is_err());
        assert!(validate_email("user@domain with space.com").is_err());
        assert!(validate_email("user@@doubleat.com").is_err());
        assert!(validate_email("user@domain..double.com").is_err());
        assert!(validate_email(&format!("{}@example.com", "a".repeat(255))).is_err());
    }

    /// Verifies create-saved-job requests reject unknown JSON fields via `deny_unknown_fields`.
    #[test]
    fn create_saved_job_request_rejects_unknown_fields() {
        assert!(
            serde_json::from_value::<CreateSavedJobRequestDto>(serde_json::json!({
                "source_url": "https://linkedin.com/jobs/view/123",
                "unknown_field": true
            }))
            .is_err()
        );
    }

    /// Verifies prepare-saved-job requests reject unknown JSON fields via `deny_unknown_fields`.
    #[test]
    fn prepare_saved_job_request_rejects_unknown_fields() {
        assert!(
            serde_json::from_value::<PrepareSavedJobRequestDto>(serde_json::json!({
                "resume_upload_id": "abc",
                "application_method": "email",
                "extra": "unexpected"
            }))
            .is_err()
        );
    }

    /// Verifies contact-email resolution prefers the request for email applications, falls back to
    /// the saved address, and rejects the web method when any valid email is available.
    #[test]
    fn prepare_contact_email_uses_email_first_precedence() {
        assert_eq!(
            resolve_prepare_contact_email(ApplicationMethod::Web, None, None).unwrap(),
            None
        );
        assert_eq!(
            resolve_prepare_contact_email(ApplicationMethod::Web, None, Some("invalid")).unwrap(),
            None
        );
        assert_eq!(
            resolve_prepare_contact_email(
                ApplicationMethod::Web,
                Some("invalid"),
                Some("also-invalid")
            )
            .unwrap(),
            None
        );
        assert!(matches!(
            resolve_prepare_contact_email(ApplicationMethod::Web, None, Some("hr@company.com")),
            Err(AppError::Conflict(_))
        ));
        assert!(matches!(
            resolve_prepare_contact_email(
                ApplicationMethod::Web,
                Some("recruiter@company.com"),
                None
            ),
            Err(AppError::Conflict(_))
        ));
        assert!(matches!(
            resolve_prepare_contact_email(
                ApplicationMethod::Web,
                Some("invalid"),
                Some("hr@company.com")
            ),
            Err(AppError::Conflict(_))
        ));
        assert_eq!(
            resolve_prepare_contact_email(ApplicationMethod::Email, None, Some(" hr@company.com "))
                .unwrap()
                .as_deref(),
            Some("hr@company.com")
        );
        assert_eq!(
            resolve_prepare_contact_email(
                ApplicationMethod::Email,
                Some("recruiter@company.com"),
                Some("hr@company.com")
            )
            .unwrap()
            .as_deref(),
            Some("recruiter@company.com")
        );
        assert!(resolve_prepare_contact_email(
            ApplicationMethod::Email,
            Some("invalid"),
            Some("hr@company.com")
        )
        .is_err());
        assert!(resolve_prepare_contact_email(ApplicationMethod::Email, None, None).is_err());
    }

    /// Verifies approve/dismiss transitions are idempotent and that preparation requires the
    /// approved status.
    #[test]
    fn saved_job_transitions_enforce_approval_and_dismissal_rules() {
        assert!(approve_transition(SavedJobStatus::AwaitingApproval).unwrap());
        assert!(!approve_transition(SavedJobStatus::Approved).unwrap());
        assert!(matches!(
            approve_transition(SavedJobStatus::Dismissed),
            Err(AppError::Conflict(_))
        ));

        assert!(dismiss_transition(SavedJobStatus::AwaitingApproval).unwrap());
        assert!(dismiss_transition(SavedJobStatus::Approved).unwrap());
        assert!(!dismiss_transition(SavedJobStatus::Dismissed).unwrap());

        assert!(require_approved_for_prepare(SavedJobStatus::Approved).is_ok());
        assert!(matches!(
            require_approved_for_prepare(SavedJobStatus::AwaitingApproval),
            Err(AppError::Conflict(_))
        ));
        assert!(matches!(
            require_approved_for_prepare(SavedJobStatus::Dismissed),
            Err(AppError::Conflict(_))
        ));
    }

    /// Verifies an identical prepare retry succeeds for email, web, legacy contact-email, and
    /// legacy methodless applications.
    #[test]
    fn prepare_saved_job_identical_retry_succeeds() {
        let app = dummy_job_application(
            "upload_123",
            Some(ApplicationMethod::Email),
            Some("hr@company.com"),
            crate::interfaces::http::applications::ApplicationStatus::Approved,
            None,
        );
        let result = evaluate_prepare_idempotency(
            &app,
            "upload_123",
            ApplicationMethod::Email,
            Some("hr@company.com"),
        );
        assert!(result.is_ok());

        let app_web = dummy_job_application(
            "upload_123",
            Some(ApplicationMethod::Web),
            None,
            crate::interfaces::http::applications::ApplicationStatus::Approved,
            None,
        );
        let result_web =
            evaluate_prepare_idempotency(&app_web, "upload_123", ApplicationMethod::Web, None);
        assert!(result_web.is_ok());
        let app_web_with_legacy_contact = dummy_job_application(
            "upload_123",
            Some(ApplicationMethod::Web),
            Some("invalid"),
            crate::interfaces::http::applications::ApplicationStatus::Approved,
            None,
        );
        assert!(evaluate_prepare_idempotency(
            &app_web_with_legacy_contact,
            "upload_123",
            ApplicationMethod::Web,
            None
        )
        .is_ok());
        let app_web_with_valid_legacy_contact = dummy_job_application(
            "upload_123",
            Some(ApplicationMethod::Web),
            Some("legacy@company.com"),
            crate::interfaces::http::applications::ApplicationStatus::Approved,
            None,
        );
        assert!(evaluate_prepare_idempotency(
            &app_web_with_valid_legacy_contact,
            "upload_123",
            ApplicationMethod::Web,
            None
        )
        .is_ok());

        let app_legacy = dummy_job_application(
            "upload_123",
            None,
            None,
            crate::interfaces::http::applications::ApplicationStatus::Prepared,
            None,
        );
        let result_legacy =
            evaluate_prepare_idempotency(&app_legacy, "upload_123", ApplicationMethod::Web, None);
        assert!(result_legacy.is_ok());
    }

    /// Verifies preparing with a different resume upload conflicts with the existing application.
    #[test]
    fn prepare_saved_job_changed_resume_conflicts() {
        let app = dummy_job_application(
            "upload_123",
            Some(ApplicationMethod::Email),
            Some("hr@company.com"),
            crate::interfaces::http::applications::ApplicationStatus::Approved,
            None,
        );
        let result = evaluate_prepare_idempotency(
            &app,
            "upload_different_456",
            ApplicationMethod::Email,
            Some("hr@company.com"),
        );
        assert!(result.is_err());
        match result {
            Err(AppError::Conflict(_)) => {}
            _ => panic!("Expected conflict error on changed resume"),
        }
    }

    /// Verifies switching the application method (email↔web) conflicts with the existing
    /// application.
    #[test]
    fn prepare_saved_job_changed_method_conflicts() {
        let app = dummy_job_application(
            "upload_123",
            Some(ApplicationMethod::Email),
            Some("hr@company.com"),
            crate::interfaces::http::applications::ApplicationStatus::Approved,
            None,
        );
        let result = evaluate_prepare_idempotency(&app, "upload_123", ApplicationMethod::Web, None);
        assert!(result.is_err());
        match result {
            Err(AppError::Conflict(_)) => {}
            _ => panic!("Expected conflict error on changed method"),
        }

        let app_web = dummy_job_application(
            "upload_123",
            Some(ApplicationMethod::Web),
            None,
            crate::interfaces::http::applications::ApplicationStatus::Approved,
            None,
        );
        let result_web_to_email = evaluate_prepare_idempotency(
            &app_web,
            "upload_123",
            ApplicationMethod::Email,
            Some("hr@company.com"),
        );
        assert!(result_web_to_email.is_err());
    }

    /// Verifies changing the email recipient of an existing email application conflicts.
    #[test]
    fn prepare_saved_job_changed_recipient_for_email_conflicts() {
        let app = dummy_job_application(
            "upload_123",
            Some(ApplicationMethod::Email),
            Some("hr@company.com"),
            crate::interfaces::http::applications::ApplicationStatus::Approved,
            None,
        );
        let result = evaluate_prepare_idempotency(
            &app,
            "upload_123",
            ApplicationMethod::Email,
            Some("other_hr@company.com"),
        );
        assert!(result.is_err());
        match result {
            Err(AppError::Conflict(_)) => {}
            _ => panic!("Expected conflict error on changed email recipient"),
        }
    }

    /// Verifies an already submitted application is preserved and returned for an identical
    /// prepare retry, while a changed resume still conflicts.
    #[test]
    fn prepare_saved_job_preserves_submitted_application() {
        let app_submitted = dummy_job_application(
            "upload_123",
            Some(ApplicationMethod::Email),
            Some("hr@company.com"),
            crate::interfaces::http::applications::ApplicationStatus::Submitted,
            Some("ws_submitted_999".into()),
        );

        let result = evaluate_prepare_idempotency(
            &app_submitted,
            "upload_123",
            ApplicationMethod::Email,
            Some("hr@company.com"),
        );
        assert!(result.is_ok());
        assert_eq!(
            app_submitted.status,
            crate::interfaces::http::applications::ApplicationStatus::Submitted
        );
        assert_eq!(app_submitted.workspace_id, Some("ws_submitted_999".into()));

        let changed_attempt = evaluate_prepare_idempotency(
            &app_submitted,
            "upload_new",
            ApplicationMethod::Email,
            Some("hr@company.com"),
        );
        assert!(changed_attempt.is_err());
        assert_eq!(
            app_submitted.status,
            crate::interfaces::http::applications::ApplicationStatus::Submitted
        );
    }

    /// Verifies the revision hash is stable for identical inputs and changes when the recipient or
    /// application method changes.
    #[test]
    fn revision_snapshot_includes_method_and_recipient() {
        let fields = serde_json::json!({
            "first_name": "Jane",
            "last_name": "Doe",
            "email": "jane@example.com"
        });

        let rev_email_1 = compute_application_revision(
            "https://linkedin.com/jobs/view/123",
            "upload_1",
            "Acme",
            "Engineer",
            "JD text",
            &fields,
            "email",
            Some("hr1@company.com"),
        );

        let rev_email_2 = compute_application_revision(
            "https://linkedin.com/jobs/view/123",
            "upload_1",
            "Acme",
            "Engineer",
            "JD text",
            &fields,
            "email",
            Some("hr2@company.com"),
        );

        let rev_web = compute_application_revision(
            "https://linkedin.com/jobs/view/123",
            "upload_1",
            "Acme",
            "Engineer",
            "JD text",
            &fields,
            "web",
            None,
        );

        let rev_email_1_retry = compute_application_revision(
            "https://linkedin.com/jobs/view/123",
            "upload_1",
            "Acme",
            "Engineer",
            "JD text",
            &fields,
            "email",
            Some("hr1@company.com"),
        );

        assert_eq!(rev_email_1, rev_email_1_retry);
        assert_ne!(rev_email_1, rev_email_2);
        assert_ne!(rev_email_1, rev_web);
    }

    /// Verifies recipients are immutable across retries: identical retries pass, changed or missing
    /// recipients conflict, and web applications ignore the recipient argument.
    #[test]
    fn recipient_immutability_across_idempotent_retries() {
        let app_email = dummy_job_application(
            "upload_123",
            Some(ApplicationMethod::Email),
            Some("hr@company.com"),
            crate::interfaces::http::applications::ApplicationStatus::Approved,
            None,
        );

        let identical_retry = evaluate_prepare_idempotency(
            &app_email,
            "upload_123",
            ApplicationMethod::Email,
            Some("hr@company.com"),
        );
        assert!(identical_retry.is_ok());

        let changed_recipient = evaluate_prepare_idempotency(
            &app_email,
            "upload_123",
            ApplicationMethod::Email,
            Some("other_hr@company.com"),
        );
        assert!(matches!(changed_recipient, Err(AppError::Conflict(_))));

        let missing_recipient =
            evaluate_prepare_idempotency(&app_email, "upload_123", ApplicationMethod::Email, None);
        assert!(matches!(missing_recipient, Err(AppError::Conflict(_))));

        let app_web = dummy_job_application(
            "upload_123",
            Some(ApplicationMethod::Web),
            None,
            crate::interfaces::http::applications::ApplicationStatus::Approved,
            None,
        );

        let web_retry =
            evaluate_prepare_idempotency(&app_web, "upload_123", ApplicationMethod::Web, None);
        assert!(web_retry.is_ok());

        let web_ignores_recipient_argument = evaluate_prepare_idempotency(
            &app_web,
            "upload_123",
            ApplicationMethod::Web,
            Some("hr@company.com"),
        );
        assert!(web_ignores_recipient_argument.is_ok());
    }
}
