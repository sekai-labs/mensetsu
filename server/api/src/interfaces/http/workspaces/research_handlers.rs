use axum::{
    extract::{Path, Query, State},
    Json,
};
use serde::{Deserialize, Serialize};
use utoipa::ToSchema;

use super::auth_check::verify_workspace_owner;
use super::AppState;
use crate::interfaces::http::extractors::authenticated_user::AuthenticatedUser;
use crate::interfaces::http::pagination::{
    decode_cursor, encode_cursor, filter_fingerprint, PageCursor, PageQuery,
};
use crate::shared::error::AppError;
use crate::shared::record_id::{clean_record_id, normalize_record_fields};
#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct SourceCitationResponseDto {
    pub id: String,
    pub workspace_id: String,
    pub source_url: String,
    pub title: String,
    pub domain: String,
    pub snippet: String,
    pub source_type: String,
    pub confidence: f32,
    pub retrieved_at: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct SourcePageResponseDto {
    pub items: Vec<SourceCitationResponseDto>,
    pub next_cursor: Option<String>,
    pub total_count: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct ClaimResponseDto {
    pub id: String,
    pub workspace_id: String,
    pub statement: String,
    pub claim_type: String,
    pub confidence: f32,
    pub source_id: String,
    pub source_url: Option<String>,
    pub evidence_snippet: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct ClaimPageResponseDto {
    pub items: Vec<ClaimResponseDto>,
    pub next_cursor: Option<String>,
    pub total_count: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct CompanyTechStackItemDto {
    pub name: String,
    pub category: String,
    pub evidence_ids: Option<Vec<String>>,
    pub verified: Option<bool>,
    pub notes: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct DossierChapterResponseDto {
    pub id: String,
    pub title: String,
    pub summary: String,
    pub content_markdown: String,
    pub evidence_ids: Option<Vec<String>>,
}

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct CompanyDossierResponseDto {
    pub workspace_id: String,
    pub company_name: String,
    pub overview: Option<String>,
    pub business_model: Option<String>,
    pub engineering_culture: Option<Vec<String>>,
    pub operational_realities: Option<Vec<String>>,
    pub tech_stack: Option<Vec<CompanyTechStackItemDto>>,
    pub architecture_notes: Option<Vec<String>>,
    pub interview_process_notes: Option<Vec<String>>,
    pub chapters: Option<Vec<DossierChapterResponseDto>>,
    pub summary: Option<String>,
}

/// Normalizes a stored source row into the API response shape.
///
/// Strips the `cursor_timestamp` helper field, normalizes record ids, and maps the stored `url`
/// field to `source_url` when the latter is absent.
///
/// # Arguments
/// * `row` - Raw source row from SurrealDB.
///
/// # Returns
/// The deserialized source citation.
///
/// # Errors
/// Returns a database error when the row is not an object, lacks a URL, or cannot be deserialized.
fn source_from_row(mut row: serde_json::Value) -> Result<SourceCitationResponseDto, AppError> {
    normalize_record_fields(&mut row, &["id", "workspace_id"]);
    let object = row
        .as_object_mut()
        .ok_or_else(|| AppError::Database("Source response row is not an object".into()))?;
    object.remove("cursor_timestamp");
    if !object.contains_key("source_url") {
        let url = object
            .remove("url")
            .ok_or_else(|| AppError::Database("Source response row has no URL".into()))?;
        object.insert("source_url".into(), url);
    }
    serde_json::from_value(row)
        .map_err(|error| AppError::Database(format!("Invalid source response row: {error}")))
}

/// Normalizes a stored claim row into the API response shape.
///
/// Removes the `cursor_timestamp` helper field and normalizes id, workspace, and source references.
///
/// # Arguments
/// * `row` - Raw claim row from SurrealDB.
///
/// # Returns
/// The deserialized claim response.
///
/// # Errors
/// Returns a database error when the row cannot be deserialized.
fn claim_from_row(mut row: serde_json::Value) -> Result<ClaimResponseDto, AppError> {
    normalize_record_fields(&mut row, &["id", "workspace_id", "source_id"]);
    if let Some(object) = row.as_object_mut() {
        object.remove("cursor_timestamp");
    }
    serde_json::from_value(row)
        .map_err(|error| AppError::Database(format!("Invalid claim response row: {error}")))
}
#[utoipa::path(
    get,
    path = "/api/v1/workspaces/{id}/sources",
    params(PageQuery),
    responses((status = 200, body = SourcePageResponseDto), (status = 403))
)]
/// Lists the workspace's research source citations newest-first with search and cursor pagination.
///
/// Search matches title, URL, domain, or snippet. The cursor is bound to the workspace scope and a
/// fingerprint of the search term; ordering is descending `(retrieved_at, id)`.
///
/// # Arguments
/// * `state` - Application state providing the database and signing secret.
/// * `auth_user` - Caller used for the ownership check.
/// * `id` - Workspace id from the path.
/// * `query` - Page size, optional cursor, and optional search term.
///
/// # Returns
/// The source page, optional next cursor, and total matching count.
///
/// # Errors
/// Returns validation errors for bad limits/q/cursors, database errors, and ownership-check errors.
pub async fn get_workspace_sources(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(id): Path<String>,
    Query(query): Query<PageQuery>,
) -> std::result::Result<Json<SourcePageResponseDto>, AppError> {
    let clean_id = clean_record_id(&id);
    verify_workspace_owner(&state.db.client, &clean_id, &auth_user.user_id.0).await?;
    let limit = query.limit()?;
    let search = query.normalized_q()?.map(|value| value.to_lowercase());
    let filter_sha256 =
        filter_fingerprint(&serde_json::json!({"workspace_id": clean_id, "q": search}));
    let scope = format!("workspace:{clean_id}");
    let cursor = query
        .cursor
        .as_deref()
        .map(|token| {
            decode_cursor(
                token,
                state.config.jwt_secret.as_bytes(),
                "source",
                &scope,
                &filter_sha256,
            )
        })
        .transpose()?;
    let mut res = state
        .db
        .client
        .query(
            "LET $cur = IF !$cursor { NONE } ELSE {
                (SELECT id, retrieved_at FROM ONLY type::record('source', $cursor)
                 WHERE (workspace_id = type::record('workspace', $wid) OR workspace_id = $wid)
                   AND ($search IS NONE OR
                        string::contains(string::lowercase(title), $search) OR
                        string::contains(string::lowercase(url), $search) OR
                        string::contains(string::lowercase(domain), $search) OR
                        string::contains(string::lowercase(snippet), $search)));
             };
             RETURN !$cursor OR ($cur != NONE AND $cur.retrieved_at = type::datetime($cursor_timestamp));
             SELECT *, <string>retrieved_at AS cursor_timestamp FROM source
             WHERE (workspace_id = type::record('workspace', $wid) OR workspace_id = $wid)
               AND ($search IS NONE OR
                    string::contains(string::lowercase(title), $search) OR
                    string::contains(string::lowercase(url), $search) OR
                    string::contains(string::lowercase(domain), $search) OR
                    string::contains(string::lowercase(snippet), $search))
               AND ($cur = NONE OR retrieved_at < $cur.retrieved_at OR
                   (retrieved_at = $cur.retrieved_at AND id < $cur.id))
             ORDER BY retrieved_at DESC, id DESC
             LIMIT $fetch_limit;
             SELECT count() AS total_count FROM source
             WHERE (workspace_id = type::record('workspace', $wid) OR workspace_id = $wid)
               AND ($search IS NONE OR
                    string::contains(string::lowercase(title), $search) OR
                    string::contains(string::lowercase(url), $search) OR
                    string::contains(string::lowercase(domain), $search) OR
                    string::contains(string::lowercase(snippet), $search))
             GROUP ALL;",
        )
        .bind(("search", search.clone()))
        .bind(("wid", clean_id.clone()))
        .bind(("cursor", cursor.as_ref().map(|cursor| cursor.id.clone())))
        .bind((
            "cursor_timestamp",
            cursor.as_ref().map(|cursor| cursor.timestamp.clone()),
        ))
        .bind(("fetch_limit", limit.saturating_add(1) as i64))
        .await
        .map_err(|error| AppError::Database(error.to_string()))?;
    let cursor_valid: Option<bool> = res
        .take(1)
        .map_err(|error| AppError::Database(error.to_string()))?;
    if cursor_valid != Some(true) {
        return Err(AppError::Validation("Invalid cursor".into()));
    }
    let mut items: Vec<serde_json::Value> = res
        .take(2)
        .map_err(|error| AppError::Database(error.to_string()))?;
    let total_rows: Vec<serde_json::Value> = res
        .take(3)
        .map_err(|error| AppError::Database(error.to_string()))?;
    let total_count = total_rows
        .first()
        .and_then(|row| row.get("total_count"))
        .and_then(serde_json::Value::as_u64)
        .ok_or_else(|| AppError::Database("Source count query returned no total".into()))?;
    let has_more = items.len() > limit;
    items.truncate(limit);
    for item in &mut items {
        normalize_record_fields(item, &["id", "workspace_id"]);
    }
    let next_cursor = if has_more {
        let last = items
            .last()
            .ok_or_else(|| AppError::Database("Source page unexpectedly empty".into()))?;
        let timestamp = last
            .get("cursor_timestamp")
            .and_then(serde_json::Value::as_str)
            .ok_or_else(|| AppError::Database("Source page has no cursor timestamp".into()))?;
        let id = last
            .get("id")
            .and_then(serde_json::Value::as_str)
            .ok_or_else(|| AppError::Database("Source page has no record ID".into()))?;
        Some(encode_cursor(
            &PageCursor {
                table: "source".into(),
                scope,
                filter_sha256,
                timestamp: timestamp.to_owned(),
                id: clean_record_id(id),
            },
            state.config.jwt_secret.as_bytes(),
        )?)
    } else {
        None
    };
    for item in &mut items {
        if let Some(object) = item.as_object_mut() {
            object.remove("cursor_timestamp");
        }
    }
    let items = items
        .into_iter()
        .map(source_from_row)
        .collect::<Result<Vec<_>, _>>()?;
    Ok(Json(SourcePageResponseDto {
        items,
        next_cursor,
        total_count,
    }))
}
#[utoipa::path(
    get,
    path = "/api/v1/workspaces/{id}/sources/{source_id}",
    params(("id" = String, Path), ("source_id" = String, Path)),
    responses((status = 200, body = SourceCitationResponseDto), (status = 403), (status = 404))
)]
/// Returns a single research source belonging to the workspace.
///
/// # Arguments
/// * `state` - Application state containing the database client.
/// * `auth_user` - Caller used for the ownership check.
/// * `id` - Workspace id from the path.
/// * `source_id` - Source id from the path.
///
/// # Returns
/// The normalized source citation.
///
/// # Errors
/// Returns `NotFound` when the source is absent, database errors for query or row-shape failures,
/// and ownership-check errors.
pub async fn get_workspace_source(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path((id, source_id)): Path<(String, String)>,
) -> std::result::Result<Json<SourceCitationResponseDto>, AppError> {
    let workspace_id = clean_record_id(&id);
    let source_id = clean_record_id(&source_id);
    verify_workspace_owner(&state.db.client, &workspace_id, &auth_user.user_id.0).await?;

    let mut result = state
        .db
        .client
        .query(
            "SELECT * FROM type::record('source', $source_id)
             WHERE workspace_id = type::record('workspace', $workspace_id) OR workspace_id = $workspace_id;",
        )
        .bind(("source_id", source_id))
        .bind(("workspace_id", workspace_id))
        .await
        .map_err(|error| AppError::Database(error.to_string()))?;
    let source: Option<serde_json::Value> = result
        .take(0)
        .map_err(|error| AppError::Database(error.to_string()))?;
    let source = source.ok_or_else(|| AppError::NotFound("Source not found".into()))?;
    source_from_row(source).map(Json)
}

#[utoipa::path(
    get,
    path = "/api/v1/workspaces/{id}/claims",
    params(PageQuery),
    responses((status = 200, body = ClaimPageResponseDto), (status = 403))
)]
/// Lists the workspace's research claims newest-first with search and cursor pagination.
///
/// Search matches statement, claim type, or evidence snippet. The cursor is bound to the workspace
/// scope and a fingerprint of the search term; ordering is descending `(created_at, id)`.
///
/// # Arguments
/// * `state` - Application state providing the database and signing secret.
/// * `auth_user` - Caller used for the ownership check.
/// * `id` - Workspace id from the path.
/// * `query` - Page size, optional cursor, and optional search term.
///
/// # Returns
/// The claim page, optional next cursor, and total matching count.
///
/// # Errors
/// Returns validation errors for bad limits/q/cursors, database errors, and ownership-check errors.
pub async fn get_workspace_claims(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(id): Path<String>,
    Query(query): Query<PageQuery>,
) -> std::result::Result<Json<ClaimPageResponseDto>, AppError> {
    let clean_id = clean_record_id(&id);
    verify_workspace_owner(&state.db.client, &clean_id, &auth_user.user_id.0).await?;
    let limit = query.limit()?;
    let search = query.normalized_q()?.map(|value| value.to_lowercase());
    let filter_sha256 =
        filter_fingerprint(&serde_json::json!({"workspace_id": clean_id, "q": search}));
    let scope = format!("workspace:{clean_id}");
    let cursor = query
        .cursor
        .as_deref()
        .map(|token| {
            decode_cursor(
                token,
                state.config.jwt_secret.as_bytes(),
                "claim",
                &scope,
                &filter_sha256,
            )
        })
        .transpose()?;
    let mut res = state
        .db
        .client
        .query(
            "LET $cur = IF !$cursor { NONE } ELSE {
                (SELECT id, created_at FROM ONLY type::record('claim', $cursor)
                 WHERE (workspace_id = type::record('workspace', $wid) OR workspace_id = $wid)
                   AND ($search IS NONE OR
                        string::contains(string::lowercase(statement), $search) OR
                        string::contains(string::lowercase(claim_type), $search) OR
                        string::contains(string::lowercase(<string>evidence_snippet), $search)));
             };
             RETURN !$cursor OR ($cur != NONE AND $cur.created_at = type::datetime($cursor_timestamp));
             SELECT *, <string>created_at AS cursor_timestamp FROM claim
             WHERE (workspace_id = type::record('workspace', $wid) OR workspace_id = $wid)
               AND ($search IS NONE OR
                    string::contains(string::lowercase(statement), $search) OR
                    string::contains(string::lowercase(claim_type), $search) OR
                    string::contains(string::lowercase(<string>evidence_snippet), $search))
               AND ($cur = NONE OR created_at < $cur.created_at OR
                   (created_at = $cur.created_at AND id < $cur.id))
             ORDER BY created_at DESC, id DESC
             LIMIT $fetch_limit;
             SELECT count() AS total_count FROM claim
             WHERE (workspace_id = type::record('workspace', $wid) OR workspace_id = $wid)
               AND ($search IS NONE OR
                    string::contains(string::lowercase(statement), $search) OR
                    string::contains(string::lowercase(claim_type), $search) OR
                    string::contains(string::lowercase(<string>evidence_snippet), $search))
             GROUP ALL;",
        )
        .bind(("search", search.clone()))
        .bind(("wid", clean_id.clone()))
        .bind(("cursor", cursor.as_ref().map(|cursor| cursor.id.clone())))
        .bind((
            "cursor_timestamp",
            cursor.as_ref().map(|cursor| cursor.timestamp.clone()),
        ))
        .bind(("fetch_limit", limit.saturating_add(1) as i64))
        .await
        .map_err(|error| AppError::Database(error.to_string()))?;
    let cursor_valid: Option<bool> = res
        .take(1)
        .map_err(|error| AppError::Database(error.to_string()))?;
    if cursor_valid != Some(true) {
        return Err(AppError::Validation("Invalid cursor".into()));
    }
    let mut items: Vec<serde_json::Value> = res
        .take(2)
        .map_err(|error| AppError::Database(error.to_string()))?;
    let total_rows: Vec<serde_json::Value> = res
        .take(3)
        .map_err(|error| AppError::Database(error.to_string()))?;
    let total_count = total_rows
        .first()
        .and_then(|row| row.get("total_count"))
        .and_then(serde_json::Value::as_u64)
        .ok_or_else(|| AppError::Database("Claim count query returned no total".into()))?;
    let has_more = items.len() > limit;
    items.truncate(limit);
    for item in &mut items {
        normalize_record_fields(
            item,
            &["id", "workspace_id", "source_id", "conflicting_claim_id"],
        );
    }
    let next_cursor = if has_more {
        let last = items
            .last()
            .ok_or_else(|| AppError::Database("Claim page unexpectedly empty".into()))?;
        let timestamp = last
            .get("cursor_timestamp")
            .and_then(serde_json::Value::as_str)
            .ok_or_else(|| AppError::Database("Claim page has no cursor timestamp".into()))?;
        let id = last
            .get("id")
            .and_then(serde_json::Value::as_str)
            .ok_or_else(|| AppError::Database("Claim page has no record ID".into()))?;
        Some(encode_cursor(
            &PageCursor {
                table: "claim".into(),
                scope,
                filter_sha256,
                timestamp: timestamp.to_owned(),
                id: clean_record_id(id),
            },
            state.config.jwt_secret.as_bytes(),
        )?)
    } else {
        None
    };
    let items = items
        .into_iter()
        .map(claim_from_row)
        .collect::<Result<Vec<_>, _>>()?;
    Ok(Json(ClaimPageResponseDto {
        items,
        next_cursor,
        total_count,
    }))
}
#[utoipa::path(
    get,
    path = "/api/v1/workspaces/{id}/company",
    responses((status = 200, body = CompanyDossierResponseDto), (status = 403), (status = 404))
)]
/// Returns the company research dossier for the workspace.
///
/// Loads the stored dossier, fills `company_name` from the workspace when absent, removes the raw
/// `sources`/`claims` arrays, and stamps the workspace id onto the response.
///
/// # Arguments
/// * `state` - Application state containing the database client.
/// * `auth_user` - Caller used for the ownership check.
/// * `id` - Workspace id from the path.
///
/// # Returns
/// The structured company dossier.
///
/// # Errors
/// Returns `NotFound` when no dossier or company name exists, `Database` for malformed data or
/// query failures, and ownership-check errors.
pub async fn get_workspace_company(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(id): Path<String>,
) -> std::result::Result<Json<CompanyDossierResponseDto>, AppError> {
    let clean_id = clean_record_id(&id);
    verify_workspace_owner(&state.db.client, &clean_id, &auth_user.user_id.0).await?;
    let db = &state.db.client;

    let mut research = db
        .query("SELECT dossier FROM company_research WHERE workspace_id = type::record('workspace', $id) OR workspace_id = $id LIMIT 1;")
        .bind(("id", clean_id.clone()))
        .await
        .map_err(|error| AppError::Database(error.to_string()))?;
    let research: Option<serde_json::Value> = research
        .take(0)
        .map_err(|error| AppError::Database(error.to_string()))?;
    let mut dossier = research
        .and_then(|row| row.get("dossier").cloned())
        .ok_or_else(|| AppError::NotFound("Company research dossier not found".into()))?;

    let dossier_company_name = dossier
        .get("company_name")
        .and_then(serde_json::Value::as_str)
        .map(str::to_owned);
    let mut workspace = db
        .query("SELECT company_name FROM type::record('workspace', $id);")
        .bind(("id", clean_id.clone()))
        .await
        .map_err(|error| AppError::Database(error.to_string()))?;
    let workspace: Option<serde_json::Value> = workspace
        .take(0)
        .map_err(|error| AppError::Database(error.to_string()))?;
    let company_name = dossier_company_name
        .or_else(|| {
            workspace
                .as_ref()
                .and_then(|row| row.get("company_name"))
                .and_then(serde_json::Value::as_str)
                .map(str::to_owned)
        })
        .ok_or_else(|| AppError::NotFound("Company name not found".into()))?;

    let dossier_object = dossier
        .as_object_mut()
        .ok_or_else(|| AppError::Database("Company research dossier is not an object".into()))?;
    dossier_object.remove("sources");
    dossier_object.remove("claims");
    dossier_object.insert("workspace_id".into(), serde_json::json!(clean_id));
    dossier_object.insert("company_name".into(), serde_json::json!(company_name));

    serde_json::from_value(dossier)
        .map(Json)
        .map_err(|error| AppError::Database(format!("Invalid company research dossier: {error}")))
}

#[derive(Deserialize, utoipa::ToSchema)]
#[serde(deny_unknown_fields)]
pub struct KnowledgeQaRequestDto {
    pub query: String,
}
/// Decides whether a lowercased query token is meaningful enough to search for.
///
/// Filters common English stopwords but deliberately keeps short technical terms (`go`, `ai`,
/// `c#`, `c++`) and non-ASCII tokens such as single CJK characters.
///
/// # Arguments
/// * `term` - One whitespace-delimited, already-lowercased query token.
///
/// # Returns
/// `true` when the term should participate in matching.
fn is_research_query_term(term: &str) -> bool {
    !matches!(
        term,
        "a" | "an"
            | "and"
            | "as"
            | "at"
            | "be"
            | "by"
            | "for"
            | "from"
            | "in"
            | "is"
            | "of"
            | "on"
            | "or"
            | "the"
            | "to"
            | "with"
    )
}

/// Checks whether a query term appears in the haystack with word-aware boundaries.
///
/// Non-ASCII terms use plain substring matching (so CJK characters work without spaces). ASCII
/// terms must not be embedded inside a longer alphanumeric run, and symbol edges (`c++`, `c#`)
/// are handled by checking the neighboring characters.
///
/// # Arguments
/// * `haystack` - Lowercased text to search.
/// * `term` - Lowercased query term.
///
/// # Returns
/// `true` when the term occurs at a valid word boundary.
fn contains_research_query_term(haystack: &str, term: &str) -> bool {
    if !term.is_ascii() {
        return haystack.contains(term);
    }

    let Some(first) = term.chars().next() else {
        return false;
    };
    let last = term.chars().next_back().unwrap_or(first);

    haystack.match_indices(term).any(|(start, matched)| {
        let before = haystack[..start].chars().next_back();
        let after = haystack[start + matched.len()..].chars().next();
        (!first.is_alphanumeric() || before.map_or(true, |c| !c.is_alphanumeric()))
            && (!last.is_alphanumeric() || after.map_or(true, |c| !c.is_alphanumeric()))
    })
}

#[utoipa::path(
    post,
    path = "/api/v1/workspaces/{id}/qa",
    request_body = KnowledgeQaRequestDto,
    responses((status = 200, body = serde_json::Value), (status = 403))
)]
/// Answers a natural-language question from the workspace's stored claims and sources only.
///
/// Performs keyword retrieval over claims (up to 5) and sources (up to 3), and composes a cited
/// answer. If nothing matches, returns a refusal explaining that no verified evidence exists
/// rather than generating unsupported content.
///
/// # Arguments
/// * `state` - Application state containing the database client.
/// * `auth_user` - Caller used for the ownership check.
/// * `id` - Workspace id from the path.
/// * `payload` - Question to answer.
///
/// # Returns
/// JSON with the query, answer, cited sources/claims, and an evidence-sufficiency flag.
///
/// # Errors
/// Propagates ownership-check errors and database errors from loading claims or sources.
pub async fn ask_workspace_knowledge_qa(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(id): Path<String>,
    Json(payload): Json<KnowledgeQaRequestDto>,
) -> std::result::Result<Json<serde_json::Value>, AppError> {
    let clean_id = id.replace("workspace:", "").replace('`', "");
    verify_workspace_owner(&state.db.client, &clean_id, &auth_user.user_id.0).await?;
    let db = &state.db.client;

    let mut res_claims = db
        .query("SELECT * FROM claim WHERE workspace_id = type::record('workspace', $id) OR workspace_id = $id;")
        .bind(("id", clean_id.clone()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let mut claims: Vec<serde_json::Value> = res_claims.take(0).unwrap_or_default();
    for c in &mut claims {
        normalize_record_fields(
            c,
            &["id", "workspace_id", "source_id", "conflicting_claim_id"],
        );
    }

    let mut res_sources = db
        .query("SELECT * FROM source WHERE workspace_id = type::record('workspace', $id) OR workspace_id = $id;")
        .bind(("id", clean_id.clone()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let mut sources: Vec<serde_json::Value> = res_sources.take(0).unwrap_or_default();
    for s in &mut sources {
        normalize_record_fields(s, &["id", "workspace_id"]);
    }

    let q_lower = payload.query.to_lowercase();
    let query_terms: Vec<&str> = q_lower
        .split_whitespace()
        .filter(|term| is_research_query_term(term))
        .collect();
    let matching_claims: Vec<serde_json::Value> = claims
        .into_iter()
        .filter(|c| {
            let stmt = c["statement"].as_str().unwrap_or("").to_lowercase();
            query_terms
                .iter()
                .any(|term| contains_research_query_term(&stmt, term))
        })
        .take(5)
        .collect();

    let matching_sources: Vec<SourceCitationResponseDto> = sources
        .into_iter()
        .filter(|source| {
            let title = source["title"].as_str().unwrap_or("").to_lowercase();
            let snippet = source["snippet"].as_str().unwrap_or("").to_lowercase();
            query_terms.iter().any(|term| {
                contains_research_query_term(&title, term)
                    || contains_research_query_term(&snippet, term)
            })
        })
        .take(3)
        .map(source_from_row)
        .collect::<Result<_, _>>()?;

    if matching_claims.is_empty() && matching_sources.is_empty() {
        return Ok(Json(serde_json::json!({
            "query": payload.query,
            "answer": "No verified source evidence found in the research dossier to answer this question. Mensetsu refuses to hallucinate unsubstantiated claims.",
            "cited_sources": [],
            "cited_claims": [],
            "has_sufficient_evidence": false
        })));
    }

    let claim_bullets: Vec<String> = matching_claims
        .iter()
        .filter_map(|c| c["statement"].as_str().map(|s| format!("- {s}")))
        .collect();

    let answer = format!(
        "Based on verified research evidence:\n\n{}\n\nCited verified sources: {}.",
        claim_bullets.join("\n"),
        matching_sources
            .iter()
            .map(|source| source.title.as_str())
            .collect::<Vec<_>>()
            .join(", ")
    );

    Ok(Json(serde_json::json!({
        "query": payload.query,
        "answer": answer,
        "cited_sources": matching_sources,
        "cited_claims": matching_claims,
        "has_sufficient_evidence": true
    })))
}
#[cfg(test)]
mod research_query_term_tests {
    use super::{contains_research_query_term, is_research_query_term};

    /// Verifies short technical words and non-ASCII characters are searchable while stopwords are
    /// not.
    #[test]
    fn retains_short_technical_terms_and_single_cjk_characters() {
        for term in ["go", "ai", "qa", "c#", "c++", "架"] {
            assert!(is_research_query_term(term), "{term} should be searchable");
        }
        assert!(!is_research_query_term("the"));
    }

    /// Verifies ASCII terms match only whole words while symbol-edged and CJK terms still match.
    #[test]
    fn matches_short_terms_as_words_not_inside_longer_words() {
        assert!(contains_research_query_term("build with go and rust", "go"));
        assert!(!contains_research_query_term(
            "build mongodb services",
            "go"
        ));
        assert!(contains_research_query_term("c++ and c# experience", "c++"));
        assert!(contains_research_query_term("架构设计", "架"));
    }
}
