use axum::{
    extract::{Path, Query, State},
    Json,
};
use std::collections::{BTreeMap, HashMap};

use super::auth_check::verify_workspace_owner;
use super::AppState;
use crate::contexts::knowledge::domain::{KnowledgeEdge, KnowledgeSkillNode};
use crate::contexts::learning::domain::LearningUnit;
use crate::contexts::practice::domain::InterviewQuestion;
use crate::interfaces::http::extractors::authenticated_user::AuthenticatedUser;
use crate::interfaces::http::pagination::{
    decode_cursor, encode_cursor, filter_fingerprint, PageCursor, PageQuery,
};
use crate::shared::error::AppError;
use crate::shared::record_id::{clean_record_id, normalize_record_fields};

/// Deserializes query rows into typed values, reporting the offending table and record id on
/// malformed data.
///
/// # Arguments
/// * `table` - Table name used in error messages.
/// * `rows` - Raw JSON rows returned by a query.
///
/// # Returns
/// The successfully deserialized values in input order.
///
/// # Errors
/// Returns a database error identifying the row when any row fails to deserialize.
fn parse_rows<T: serde::de::DeserializeOwned>(
    table: &str,
    rows: Vec<serde_json::Value>,
) -> std::result::Result<Vec<T>, AppError> {
    rows.into_iter()
        .map(|row| {
            let record_id = row
                .get("id")
                .and_then(|value| value.as_str())
                .unwrap_or("<missing id>")
                .to_owned();
            serde_json::from_value::<T>(row).map_err(|error| {
                AppError::Database(format!("Invalid {table} response row {record_id}: {error}"))
            })
        })
        .collect()
}
#[derive(Debug, Clone, serde::Serialize, serde::Deserialize, utoipa::ToSchema)]
pub struct LearningUnitPageResponseDto {
    pub items: Vec<LearningUnit>,
    pub next_cursor: Option<String>,
    pub total_count: u64,
}

#[derive(Debug, Clone, serde::Serialize, serde::Deserialize, utoipa::ToSchema)]
pub struct InterviewQuestionPageResponseDto {
    pub items: Vec<InterviewQuestion>,
    pub next_cursor: Option<String>,
    pub total_count: u64,
}
#[derive(Debug, Clone, serde::Serialize, serde::Deserialize, utoipa::ToSchema)]
pub struct LearningStatsDto {
    pub total: u64,
    pub completed: u64,
}

#[derive(Debug, Clone, serde::Serialize, serde::Deserialize, utoipa::ToSchema)]
pub struct QuestionStatsDto {
    pub total: u64,
    pub by_category: BTreeMap<String, u64>,
    pub by_difficulty: BTreeMap<String, u64>,
}

#[derive(serde::Deserialize)]
struct SkillRow {
    name: String,
    slug: String,
    category: String,
    candidate_status: String,
    importance: String,
    #[serde(default)]
    description: Option<String>,
    #[serde(default)]
    created_at: Option<String>,
    #[serde(default)]
    updated_at: Option<String>,
}

#[derive(serde::Deserialize)]
struct SkillRelationRow {
    source: String,
    target: String,
    relation: String,
}

#[derive(Debug, serde::Deserialize, utoipa::IntoParams)]
#[into_params(parameter_in = Query)]
pub struct KnowledgeGraphPageQuery {
    pub limit: Option<u32>,
    pub nodes_cursor: Option<String>,
    pub edges_cursor: Option<String>,
    pub nodes_done: Option<bool>,
    pub edges_done: Option<bool>,
}

#[derive(Debug, Clone, serde::Serialize, serde::Deserialize, utoipa::ToSchema)]
pub struct KnowledgeGraphPageResponseDto {
    pub nodes: Vec<KnowledgeSkillNode>,
    pub edges: Vec<KnowledgeEdge>,
    pub next_nodes_cursor: Option<String>,
    pub next_edges_cursor: Option<String>,
    pub nodes_done: bool,
    pub edges_done: bool,
}

#[utoipa::path(
    get,
    path = "/api/v1/workspaces/{id}/match",
    responses((status = 200, body = serde_json::Value), (status = 403))
)]
/// Returns the workspace's match analysis, or an empty zero-match analysis when none exists.
///
/// Record id fields are normalized before returning so stored references serialize as plain ids.
///
/// # Arguments
/// * `state` - Application state containing the database client.
/// * `auth_user` - Caller used for the ownership check.
/// * `id` - Workspace id from the path.
///
/// # Returns
/// JSON containing the match ratios, strengths, gaps, risks, and wording improvements.
///
/// # Errors
/// Propagates ownership-check errors and database errors from the match-analysis query.
pub async fn get_workspace_match(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(id): Path<String>,
) -> std::result::Result<Json<serde_json::Value>, AppError> {
    let clean_id = clean_record_id(&id);
    verify_workspace_owner(&state.db.client, &clean_id, &auth_user.user_id.0).await?;
    let db = &state.db.client;
    let mut res = db
        .query("SELECT * FROM match_analysis WHERE workspace_id = type::record('workspace', $id) OR workspace_id = $id;")
        .bind(("id", clean_id.clone()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let item: Option<serde_json::Value> =
        res.take(0).map_err(|e| AppError::Database(e.to_string()))?;
    if let Some(mut match_data) = item {
        normalize_record_fields(&mut match_data, &["id", "workspace_id"]);
        Ok(Json(match_data))
    } else {
        Ok(Json(serde_json::json!({
            "workspace_id": clean_id,
            "overall_match_ratio": 0.0,
            "strengths": [],
            "gaps": [],
            "risks": [],
            "wording_improvements": []
        })))
    }
}

#[utoipa::path(
    get,
    path = "/api/v1/workspaces/{id}/knowledge",
    params(KnowledgeGraphPageQuery),
    responses((status = 200, body = KnowledgeGraphPageResponseDto), (status = 403))
)]
/// Returns the workspace knowledge graph, paginating skills (nodes) and skill relations (edges)
/// independently by record id.
///
/// Each stream uses a cursor bound to the workspace scope and a fixed filter fingerprint, an
/// ascending id order, and one-row lookahead to decide completion. Clients track
/// `nodes_done`/`edges_done`; supplying a cursor together with its "done" flag is rejected.
///
/// # Arguments
/// * `state` - Application state providing the database and signing secret.
/// * `auth_user` - Caller used for the ownership check.
/// * `id` - Workspace id from the path.
/// * `query` - Page size, independent node/edge cursors, and completion flags.
///
/// # Returns
/// A page of nodes and edges with next cursors and per-stream completion flags.
///
/// # Errors
/// Returns validation errors for out-of-range limits, cursors supplied with a completed stream, or
/// invalid/mismatched cursors; database errors for failed queries or malformed rows; and
/// ownership-check errors.
pub async fn get_workspace_knowledge(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(id): Path<String>,
    Query(query): Query<KnowledgeGraphPageQuery>,
) -> std::result::Result<Json<KnowledgeGraphPageResponseDto>, AppError> {
    let clean_id = clean_record_id(&id);
    verify_workspace_owner(&state.db.client, &clean_id, &auth_user.user_id.0).await?;
    let limit = query.limit.unwrap_or(20);
    if !(1..=100).contains(&limit) {
        return Err(AppError::Validation(
            "limit must be between 1 and 100".into(),
        ));
    }
    let limit = limit as usize;
    let scope = format!("workspace:{clean_id}");
    let filter_sha256 = filter_fingerprint(&serde_json::json!({
        "workspace_id": clean_id,
        "order_by": "id",
    }));
    let key = state.config.jwt_secret.as_bytes();
    let nodes_done = query.nodes_done.unwrap_or(false);
    let edges_done = query.edges_done.unwrap_or(false);
    if (nodes_done && query.nodes_cursor.is_some()) || (edges_done && query.edges_cursor.is_some())
    {
        return Err(AppError::Validation("Invalid cursor".into()));
    }

    let node_cursor = if nodes_done {
        None
    } else {
        query
            .nodes_cursor
            .as_deref()
            .map(|token| decode_cursor(token, key, "skill", &scope, &filter_sha256))
            .transpose()?
    };
    let (nodes, next_nodes_cursor, nodes_done) = if nodes_done {
        (Vec::new(), None, true)
    } else {
        let mut response = state
            .db
            .client
            .query(
                "LET $cur = IF !$cursor { NONE } ELSE {
                    (SELECT id FROM ONLY type::record('skill', $cursor)
                     WHERE workspace_id = type::record('workspace', $wid) OR workspace_id = $wid);
                 };
                 RETURN !$cursor OR $cur != NONE;
                 SELECT *, <string>id AS cursor_id FROM skill
                 WHERE (workspace_id = type::record('workspace', $wid) OR workspace_id = $wid)
                   AND ($cur = NONE OR id > $cur.id)
                 ORDER BY id ASC
                 LIMIT $fetch_limit;",
            )
            .bind(("wid", clean_id.clone()))
            .bind((
                "cursor",
                node_cursor.as_ref().map(|cursor| cursor.id.clone()),
            ))
            .bind(("fetch_limit", limit.saturating_add(1) as i64))
            .await
            .map_err(|error| AppError::Database(error.to_string()))?;
        let cursor_valid: Option<bool> = response.take(1).map_err(|error| {
            AppError::Database(format!("Failed to resolve skill cursor: {error}"))
        })?;
        if cursor_valid != Some(true) {
            return Err(AppError::Validation("Invalid cursor".into()));
        }
        let mut rows: Vec<serde_json::Value> = response
            .take(2)
            .map_err(|error| AppError::Database(error.to_string()))?;
        let has_more = rows.len() > limit;
        let next_cursor = if has_more {
            let row = rows
                .get(limit - 1)
                .ok_or_else(|| AppError::Database("Skill page cursor row is missing".into()))?;
            let id = row
                .get("cursor_id")
                .and_then(serde_json::Value::as_str)
                .ok_or_else(|| AppError::Database("Skill page cursor id is missing".into()))?;
            Some(encode_cursor(
                &PageCursor {
                    table: "skill".into(),
                    scope: scope.clone(),
                    filter_sha256: filter_sha256.clone(),
                    timestamp: "1970-01-01T00:00:00Z".into(),
                    id: clean_record_id(id),
                },
                key,
            )?)
        } else {
            None
        };
        rows.truncate(limit);
        for row in &mut rows {
            normalize_record_fields(row, &["id", "workspace_id"]);
        }
        let nodes = parse_rows::<SkillRow>("skill", rows)?
            .into_iter()
            .map(|skill| KnowledgeSkillNode {
                id: skill.slug.clone(),
                name: skill.name,
                slug: skill.slug,
                category: skill.category,
                candidate_status: skill.candidate_status,
                importance: skill.importance,
                description: skill.description,
                created_at: skill.created_at,
                updated_at: skill.updated_at,
            })
            .collect();
        (nodes, next_cursor, !has_more)
    };

    let edge_cursor = if edges_done {
        None
    } else {
        query
            .edges_cursor
            .as_deref()
            .map(|token| decode_cursor(token, key, "skill_relation", &scope, &filter_sha256))
            .transpose()?
    };
    let (edges, next_edges_cursor, edges_done) = if edges_done {
        (Vec::new(), None, true)
    } else {
        let mut response = state
            .db
            .client
            .query(
                "LET $cur = IF !$cursor { NONE } ELSE {
                    (SELECT id FROM ONLY type::record('skill_relation', $cursor)
                     WHERE workspace_id = type::record('workspace', $wid) OR workspace_id = $wid);
                 };
                 RETURN !$cursor OR $cur != NONE;
                 SELECT *, <string>id AS cursor_id FROM skill_relation
                 WHERE (workspace_id = type::record('workspace', $wid) OR workspace_id = $wid)
                   AND ($cur = NONE OR id > $cur.id)
                 ORDER BY id ASC
                 LIMIT $fetch_limit;",
            )
            .bind(("wid", clean_id.clone()))
            .bind((
                "cursor",
                edge_cursor.as_ref().map(|cursor| cursor.id.clone()),
            ))
            .bind(("fetch_limit", limit.saturating_add(1) as i64))
            .await
            .map_err(|error| AppError::Database(error.to_string()))?;
        let cursor_valid: Option<bool> = response.take(1).map_err(|error| {
            AppError::Database(format!("Failed to resolve skill relation cursor: {error}"))
        })?;
        if cursor_valid != Some(true) {
            return Err(AppError::Validation("Invalid cursor".into()));
        }
        let mut rows: Vec<serde_json::Value> = response
            .take(2)
            .map_err(|error| AppError::Database(error.to_string()))?;
        let has_more = rows.len() > limit;
        let next_cursor = if has_more {
            let row = rows.get(limit - 1).ok_or_else(|| {
                AppError::Database("Skill relation page cursor row is missing".into())
            })?;
            let id = row
                .get("cursor_id")
                .and_then(serde_json::Value::as_str)
                .ok_or_else(|| {
                    AppError::Database("Skill relation page cursor id is missing".into())
                })?;
            Some(encode_cursor(
                &PageCursor {
                    table: "skill_relation".into(),
                    scope: scope.clone(),
                    filter_sha256: filter_sha256.clone(),
                    timestamp: "1970-01-01T00:00:00Z".into(),
                    id: clean_record_id(id),
                },
                key,
            )?)
        } else {
            None
        };
        rows.truncate(limit);
        for row in &mut rows {
            normalize_record_fields(row, &["id", "workspace_id"]);
        }
        let edges = parse_rows::<SkillRelationRow>("skill_relation", rows)?
            .into_iter()
            .map(|edge| KnowledgeEdge {
                source: edge.source,
                target: edge.target,
                relation: edge.relation,
            })
            .collect();
        (edges, next_cursor, !has_more)
    };

    Ok(Json(KnowledgeGraphPageResponseDto {
        nodes,
        edges,
        next_nodes_cursor,
        next_edges_cursor,
        nodes_done,
        edges_done,
    }))
}

#[utoipa::path(
    get,
    path = "/api/v1/workspaces/{id}/learning",
    params(PageQuery),
    responses((status = 200, body = LearningUnitPageResponseDto), (status = 403))
)]
/// Lists the workspace's learning units in creation order with search and cursor pagination.
///
/// Search matches the lowercased title or skill. The cursor is bound to the workspace scope and a
/// fingerprint of the search term; a one-row lookahead and a total-count query accompany the page.
///
/// # Arguments
/// * `state` - Application state providing the database and signing secret.
/// * `auth_user` - Caller used for the ownership check.
/// * `id` - Workspace id from the path.
/// * `query` - Page size, optional cursor, and optional search term.
///
/// # Returns
/// The learning-unit page, optional next cursor, and total matching count.
///
/// # Errors
/// Returns validation errors for bad limits/q/cursors, database errors, and ownership-check errors.
pub async fn get_workspace_learning(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(id): Path<String>,
    Query(query): Query<PageQuery>,
) -> std::result::Result<Json<LearningUnitPageResponseDto>, AppError> {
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
                "learning_unit",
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
                (SELECT id, created_at FROM ONLY type::record('learning_unit', $cursor)
                 WHERE workspace_id = type::record('workspace', $wid)
                   AND ($search IS NONE OR
                        string::contains(string::lowercase(title), $search) OR
                        string::contains(string::lowercase(skill), $search)));
             };
             RETURN !$cursor OR ($cur != NONE AND $cur.created_at = type::datetime($cursor_timestamp));
             SELECT * FROM learning_unit
             WHERE workspace_id = type::record('workspace', $wid)
               AND ($search IS NONE OR
                    string::contains(string::lowercase(title), $search) OR
                    string::contains(string::lowercase(skill), $search))
               AND ($cur = NONE OR created_at > $cur.created_at OR
                   (created_at = $cur.created_at AND id > $cur.id))
             ORDER BY created_at ASC, id ASC
             LIMIT $fetch_limit;
             SELECT count() AS total_count FROM learning_unit
             WHERE workspace_id = type::record('workspace', $wid)
               AND ($search IS NONE OR
                    string::contains(string::lowercase(title), $search) OR
                    string::contains(string::lowercase(skill), $search))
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
    let cursor_valid: Option<bool> = res.take(1).map_err(|error| {
        AppError::Database(format!("Failed to resolve learning cursor: {error}"))
    })?;
    if cursor_valid != Some(true) {
        return Err(AppError::Validation("Invalid cursor".into()));
    }
    let mut units: Vec<serde_json::Value> = res
        .take(2)
        .map_err(|error| AppError::Database(error.to_string()))?;
    let total_rows: Vec<serde_json::Value> = res
        .take(3)
        .map_err(|error| AppError::Database(error.to_string()))?;
    let total_count = total_rows
        .first()
        .and_then(|row| row.get("total_count"))
        .and_then(serde_json::Value::as_u64)
        .ok_or_else(|| AppError::Database("Learning unit count query returned no total".into()))?;
    let has_more = units.len() > limit;
    units.truncate(limit);
    for unit in &mut units {
        normalize_record_fields(unit, &["id", "workspace_id"]);
    }
    if !units.is_empty() {
        let unit_ids: Vec<String> = units
            .iter()
            .filter_map(|u| u.get("id").and_then(serde_json::Value::as_str))
            .map(clean_record_id)
            .filter(|id| !id.is_empty())
            .collect();
        if !unit_ids.is_empty() {
            let mut ses_res = state
                .db
                .client
                .query(
                    "SELECT *, <string>id AS raw_id, <string>learning_unit_id AS raw_unit_id \
                     FROM learning_session \
                     WHERE workspace_id = type::record('workspace', $wid) \
                       AND array::any($unit_ids, |$uid| learning_unit_id = type::record('learning_unit', $uid)) \
                     ORDER BY created_at ASC, id ASC;",
                )
                .bind(("wid", clean_id.clone()))
                .bind(("unit_ids", unit_ids))
                .await
                .map_err(|error| AppError::Database(error.to_string()))?;
            let session_rows: Vec<serde_json::Value> = ses_res.take(0).unwrap_or_default();
            let mut by_unit: HashMap<String, Vec<serde_json::Value>> = HashMap::new();
            for row in session_rows {
                let unit_id = row
                    .get("raw_unit_id")
                    .and_then(serde_json::Value::as_str)
                    .map(clean_record_id)
                    .unwrap_or_default();
                if !unit_id.is_empty() {
                    by_unit
                        .entry(unit_id)
                        .or_default()
                        .push(map_learning_session_row(row));
                }
            }
            for unit in &mut units {
                if let Some(uid) = unit
                    .get("id")
                    .and_then(serde_json::Value::as_str)
                    .map(clean_record_id)
                {
                    if let Some(sessions) = by_unit.remove(&uid) {
                        if !sessions.is_empty() {
                            unit["chapters"] = serde_json::Value::Array(sessions);
                        }
                    }
                }
            }
        }
    }
    let items = parse_rows::<LearningUnit>("learning_unit", units)?;
    let next_cursor = if has_more {
        items
            .last()
            .map(|unit| {
                encode_cursor(
                    &PageCursor {
                        table: "learning_unit".into(),
                        scope,
                        filter_sha256,
                        timestamp: unit.created_at.to_rfc3339(),
                        id: clean_record_id(&unit.id),
                    },
                    state.config.jwt_secret.as_bytes(),
                )
            })
            .transpose()?
    } else {
        None
    };
    Ok(Json(LearningUnitPageResponseDto {
        items,
        next_cursor,
        total_count,
    }))
}

/// Maps a `learning_session` SurrealDB row into the chapter/session API shape.
fn map_learning_session_row(row: serde_json::Value) -> serde_json::Value {
    let raw_id = row
        .get("raw_id")
        .and_then(|v| v.as_str())
        .map(clean_record_id)
        .unwrap_or_default();
    let est = row
        .get("estimated_minutes")
        .and_then(|v| v.as_u64())
        .unwrap_or(15);
    let dur = row
        .get("duration_label")
        .and_then(|v| v.as_str())
        .map(ToString::to_string)
        .unwrap_or_else(|| format!("{est}m"));
    serde_json::json!({
        "id": raw_id,
        "session_id": row.get("session_key").cloned().unwrap_or(serde_json::json!(raw_id)),
        "title": row.get("title").cloned().unwrap_or(serde_json::json!("")),
        "timestamp": dur,
        "estimated_minutes": est,
        "focus_area": row.get("focus_area").cloned().unwrap_or(serde_json::Value::Null),
        "summary": row.get("summary").cloned().unwrap_or(serde_json::Value::Null),
        "content": row.get("content_markdown").cloned().unwrap_or(serde_json::json!("")),
        "content_markdown": row.get("content_markdown").cloned().unwrap_or(serde_json::json!("")),
        "completed": row.get("completed").and_then(|v| v.as_bool()).unwrap_or(false),
    })
}

#[utoipa::path(
    get,
    path = "/api/v1/workspaces/{id}/learning/{lesson_id}",
    responses((status = 200, body = LearningUnit), (status = 403), (status = 404))
)]
/// Returns one learning unit belonging to the workspace.
///
/// # Arguments
/// * `state` - Application state containing the database client.
/// * `auth_user` - Caller used for the ownership check.
/// * `id` - Workspace id from the path.
/// * `lesson_id` - Learning-unit id from the path.
///
/// # Returns
/// The normalized learning unit.
///
/// # Errors
/// Returns `NotFound` when the unit is absent from the workspace, `Database` for malformed rows or
/// query failures, and ownership-check errors.
pub async fn get_workspace_learning_unit(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path((id, lesson_id)): Path<(String, String)>,
) -> std::result::Result<Json<LearningUnit>, AppError> {
    let clean_workspace_id = clean_record_id(&id);
    verify_workspace_owner(&state.db.client, &clean_workspace_id, &auth_user.user_id.0).await?;
    let clean_lesson_id = clean_record_id(&lesson_id);
    let mut res = state
        .db
        .client
        .query(
            "SELECT * FROM type::record('learning_unit', $lid) \
             WHERE workspace_id = type::record('workspace', $wid);",
        )
        .bind(("lid", clean_lesson_id.clone()))
        .bind(("wid", clean_workspace_id))
        .await
        .map_err(|error| AppError::Database(error.to_string()))?;
    let item: Option<serde_json::Value> = res.take(0).unwrap_or_default();
    let mut item = item.ok_or_else(|| AppError::NotFound("Learning unit not found".into()))?;
    normalize_record_fields(&mut item, &["id", "workspace_id"]);

    let mut ses_res = state
        .db
        .client
        .query(
            "SELECT *, <string>id AS raw_id FROM learning_session \
             WHERE learning_unit_id = type::record('learning_unit', $lid) \
             ORDER BY created_at ASC, id ASC;",
        )
        .bind(("lid", clean_lesson_id))
        .await
        .map_err(|error| AppError::Database(error.to_string()))?;
    let session_rows: Vec<serde_json::Value> = ses_res.take(0).unwrap_or_default();
    if !session_rows.is_empty() {
        let mapped: Vec<serde_json::Value> = session_rows
            .into_iter()
            .map(map_learning_session_row)
            .collect();
        item["chapters"] = serde_json::Value::Array(mapped);
    }

    let unit = serde_json::from_value(item)
        .map_err(|error| AppError::Database(format!("Invalid learning unit response: {error}")))?;
    Ok(Json(unit))
}

#[utoipa::path(
    get,
    path = "/api/v1/workspaces/{id}/learning/{lesson_id}/sessions/{session_id}",
    responses(
        (status = 200, description = "Single learning session detail", body = serde_json::Value),
        (status = 404, description = "Learning session not found")
    )
)]
/// Returns a single `learning_session` (or legacy chapter fallback) with prev/next navigation ids.
pub async fn get_workspace_learning_session(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path((id, lesson_id, session_id)): Path<(String, String, String)>,
) -> std::result::Result<Json<serde_json::Value>, AppError> {
    let clean_workspace_id = clean_record_id(&id);
    verify_workspace_owner(&state.db.client, &clean_workspace_id, &auth_user.user_id.0).await?;
    let clean_lesson_id = clean_record_id(&lesson_id);
    let clean_session_id = clean_record_id(&session_id);

    let mut lu_res = state
        .db
        .client
        .query(
            "SELECT * FROM type::record('learning_unit', $lid) \
             WHERE workspace_id = type::record('workspace', $wid);",
        )
        .bind(("lid", clean_lesson_id.clone()))
        .bind(("wid", clean_workspace_id))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let lu_opt: Option<serde_json::Value> = lu_res.take(0).unwrap_or_default();
    let lu = lu_opt.ok_or_else(|| AppError::NotFound("Learning unit not found".into()))?;

    let mut ses_res = state
        .db
        .client
        .query(
            "SELECT *, <string>id AS raw_id FROM learning_session \
             WHERE learning_unit_id = type::record('learning_unit', $lid) \
             ORDER BY created_at ASC, id ASC;",
        )
        .bind(("lid", clean_lesson_id.clone()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let session_rows: Vec<serde_json::Value> = ses_res.take(0).unwrap_or_default();

    let mut items: Vec<serde_json::Value> = if !session_rows.is_empty() {
        session_rows
            .into_iter()
            .map(map_learning_session_row)
            .collect()
    } else {
        lu.get("chapters")
            .and_then(|v| v.as_array())
            .cloned()
            .unwrap_or_default()
    };

    for (idx, item) in items.iter_mut().enumerate() {
        if item.get("id").and_then(|v| v.as_str()).unwrap_or("").is_empty() {
            let fallback_id = item
                .get("session_id")
                .and_then(|v| v.as_str())
                .map(ToString::to_string)
                .unwrap_or_else(|| format!("ses_{}", idx + 1));
            item["id"] = serde_json::json!(fallback_id);
        }
    }

    let pos = items
        .iter()
        .position(|item| {
            let id_match = item.get("id").and_then(|v| v.as_str()) == Some(clean_session_id.as_str());
            let key_match =
                item.get("session_id").and_then(|v| v.as_str()) == Some(clean_session_id.as_str());
            id_match || key_match
        })
        .ok_or_else(|| AppError::NotFound("Learning session not found".into()))?;

    let prev_session_id = if pos > 0 {
        items[pos - 1]
            .get("id")
            .and_then(|v| v.as_str())
            .map(ToString::to_string)
    } else {
        None
    };
    let next_session_id = if pos + 1 < items.len() {
        items[pos + 1]
            .get("id")
            .and_then(|v| v.as_str())
            .map(ToString::to_string)
    } else {
        None
    };

    Ok(Json(serde_json::json!({
        "session": items[pos],
        "lesson_id": clean_lesson_id,
        "lesson_title": lu.get("title").cloned().unwrap_or(serde_json::json!("")),
        "skill": lu.get("skill").cloned().unwrap_or(serde_json::Value::Null),
        "video_resources": lu.get("video_resources").cloned().unwrap_or(serde_json::Value::Null),
        "video_url": lu.get("video_url").cloned().unwrap_or(serde_json::Value::Null),
        "video_title": lu.get("video_title").cloned().unwrap_or(serde_json::Value::Null),
        "position": pos + 1,
        "total_sessions": items.len(),
        "prev_session_id": prev_session_id,
        "next_session_id": next_session_id,
    })))
}

#[utoipa::path(
    put,
    path = "/api/v1/workspaces/{id}/learning/{lesson_id}/sessions/{session_id}/toggle",
    responses(
        (status = 200, description = "Learning session completion toggled", body = serde_json::Value),
        (status = 404, description = "Learning session not found")
    )
)]
/// Toggles a `learning_session` record's `completed` flag within the workspace.
pub async fn toggle_learning_session_completed(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path((id, lesson_id, session_id)): Path<(String, String, String)>,
) -> std::result::Result<Json<serde_json::Value>, AppError> {
    let clean_workspace_id = clean_record_id(&id);
    verify_workspace_owner(&state.db.client, &clean_workspace_id, &auth_user.user_id.0).await?;
    let clean_lesson_id = clean_record_id(&lesson_id);
    let clean_session_id = clean_record_id(&session_id);
    let db = &state.db.client;

    let mut res = db
        .query(
            "SELECT id, <string>id AS raw_id, completed FROM learning_session \
             WHERE workspace_id = type::record('workspace', $wid) \
               AND learning_unit_id = type::record('learning_unit', $lid) \
               AND (id = type::record('learning_session', $sid) OR session_key = $sid) \
             LIMIT 1;",
        )
        .bind(("sid", clean_session_id.clone()))
        .bind(("wid", clean_workspace_id.clone()))
        .bind(("lid", clean_lesson_id.clone()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;

    let item: Option<serde_json::Value> = res.take(0).unwrap_or_default();
    let Some(item) = item else {
        return Err(AppError::NotFound("Learning session not found".into()));
    };
    let target_session_id = item
        .get("raw_id")
        .and_then(|v| v.as_str())
        .map(clean_record_id)
        .filter(|s| !s.is_empty())
        .unwrap_or(clean_session_id);
    let next_completed = !item
        .get("completed")
        .and_then(|v| v.as_bool())
        .unwrap_or(false);

    db.query(
        "UPDATE type::record('learning_session', $sid) SET completed = $completed, updated_at = time::now();",
    )
    .bind(("sid", target_session_id.clone()))
    .bind(("completed", next_completed))
    .await
    .map_err(|e| AppError::Database(e.to_string()))?;

    Ok(Json(serde_json::json!({
        "id": target_session_id,
        "learning_unit_id": clean_lesson_id,
        "completed": next_completed,
    })))
}

#[utoipa::path(
    put,
    path = "/api/v1/workspaces/{id}/learning/{lesson_id}/toggle",
    responses(
        (status = 200, description = "Learning unit completion toggled", body = serde_json::Value),
        (status = 404, description = "Learning unit not found")
    )
)]
/// Toggles a learning unit's `completed` flag within the workspace and returns the new state.
///
/// Reads the current value, flips it, and applies a conditional update scoped to the workspace.
///
/// # Arguments
/// * `state` - Application state containing the database client.
/// * `auth_user` - Caller used for the ownership check.
/// * `id` - Workspace id from the path.
/// * `lesson_id` - Learning-unit id from the path.
///
/// # Returns
/// JSON with the lesson id and its new `completed` value.
///
/// # Errors
/// Returns `NotFound` when the unit is missing before or after the update, and database errors for
/// read/update failures; also propagates ownership-check errors.
pub async fn toggle_learning_unit_completed(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path((id, lesson_id)): Path<(String, String)>,
) -> std::result::Result<Json<serde_json::Value>, AppError> {
    let clean_workspace_id = clean_record_id(&id);
    verify_workspace_owner(&state.db.client, &clean_workspace_id, &auth_user.user_id.0).await?;
    let clean_lesson_id = clean_record_id(&lesson_id);
    let db = &state.db.client;

    let mut res = db
        .query("SELECT * FROM type::record('learning_unit', $lid) WHERE workspace_id = type::record('workspace', $wid);")
        .bind(("lid", clean_lesson_id.clone()))
        .bind(("wid", clean_workspace_id.clone()))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;

    let item: Option<serde_json::Value> = res.take(0).unwrap_or_default();
    let Some(item) = item else {
        return Err(AppError::NotFound("Learning unit not found".into()));
    };
    let current_completed = item
        .get("completed")
        .and_then(serde_json::Value::as_bool)
        .unwrap_or(false);
    let new_completed = !current_completed;

    let mut updated = db
        .query("UPDATE type::record('learning_unit', $lid) SET completed = $completed WHERE workspace_id = type::record('workspace', $wid) RETURN AFTER;")
        .bind(("lid", clean_lesson_id.clone()))
        .bind(("wid", clean_workspace_id))
        .bind(("completed", new_completed))
        .await
        .map_err(|e| AppError::Database(e.to_string()))?;
    let updated_rows: Vec<serde_json::Value> = updated
        .take(0)
        .map_err(|e| AppError::Database(e.to_string()))?;
    if updated_rows.is_empty() {
        return Err(AppError::NotFound("Learning unit not found".into()));
    }

    Ok(Json(serde_json::json!({
        "lesson_id": clean_lesson_id,
        "completed": new_completed
    })))
}

#[derive(Debug, Clone, serde::Deserialize, serde::Serialize, utoipa::ToSchema)]
pub struct WorkspaceChatTurnDto {
    pub role: String,
    pub content: String,
}

#[derive(Debug, Clone, serde::Deserialize, utoipa::ToSchema)]
pub struct WorkspaceChatRequestDto {
    pub message: String,
    #[serde(default)]
    pub history: Vec<WorkspaceChatTurnDto>,
    pub lesson_id: Option<String>,
    pub session_title: Option<String>,
    pub section_context: Option<String>,
    pub provider_key: Option<String>,
    pub model: Option<String>,
    pub mode: Option<String>,
}

#[derive(Debug, Clone, serde::Serialize, serde::Deserialize, utoipa::ToSchema)]
pub struct WorkspaceChatCitationDto {
    pub id: String,
    pub title: String,
    pub snippet: String,
}

#[derive(Debug, Clone, serde::Serialize, serde::Deserialize, utoipa::ToSchema)]
pub struct WorkspaceChatVideoDto {
    pub video_id: String,
    pub title: String,
    pub url: String,
    pub channel: String,
    pub duration: String,
}

#[derive(Debug, Clone, serde::Serialize, serde::Deserialize, utoipa::ToSchema)]
pub struct WorkspaceChatResponseDto {
    pub reply: String,
    #[serde(default)]
    pub citations: Vec<WorkspaceChatCitationDto>,
    #[serde(default)]
    pub videos: Vec<WorkspaceChatVideoDto>,
    #[serde(default)]
    pub tool_events: Vec<String>,
    #[serde(default)]
    pub provider_used: String,
    #[serde(default)]
    pub model_used: String,
}

#[utoipa::path(
    post,
    path = "/api/v1/workspaces/{id}/learning/{lesson_id}/deepen",
    responses((status = 200, body = serde_json::Value), (status = 403), (status = 404))
)]
/// Expands a single learning unit on-demand with deeper sessions and RAG evidence.
pub async fn deepen_workspace_learning_unit(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path((id, lesson_id)): Path<(String, String)>,
) -> std::result::Result<Json<serde_json::Value>, AppError> {
    let clean_workspace_id = clean_record_id(&id);
    verify_workspace_owner(&state.db.client, &clean_workspace_id, &auth_user.user_id.0).await?;
    let clean_lesson_id = clean_record_id(&lesson_id);
    let llm_config = super::resolve_llm_config(&state, &auth_user.user_id).await?;
    let llm_config_json = llm_config.and_then(|v| serde_json::to_string(&v).ok());
    let unit = state
        .grpc_client
        .deepen_learning_unit(&clean_workspace_id, &clean_lesson_id, llm_config_json)
        .await?;
    Ok(Json(unit))
}

#[utoipa::path(
    post,
    path = "/api/v1/workspaces/{id}/chat",
    request_body = WorkspaceChatRequestDto,
    responses((status = 200, body = serde_json::Value), (status = 400), (status = 403))
)]
/// Answers a candidate's study question grounded in the active lesson or workspace RAG context.
pub async fn workspace_tutor_chat(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(id): Path<String>,
    Json(payload): Json<WorkspaceChatRequestDto>,
) -> std::result::Result<Json<serde_json::Value>, AppError> {
    let clean_workspace_id = clean_record_id(&id);
    verify_workspace_owner(&state.db.client, &clean_workspace_id, &auth_user.user_id.0).await?;
    let trimmed = payload.message.trim();
    if trimmed.is_empty() {
        return Err(AppError::Validation("Message cannot be empty".into()));
    }
    let history_json =
        serde_json::to_string(&payload.history).unwrap_or_else(|_| "[]".to_string());
    let llm_config = super::resolve_llm_config(&state, &auth_user.user_id).await?;
    let llm_config_json = llm_config.and_then(|v| serde_json::to_string(&v).ok());
    let clean_lesson = payload
        .lesson_id
        .as_deref()
        .map(clean_record_id)
        .filter(|s| !s.is_empty());
    let res = state
        .grpc_client
        .tutor_workspace_chat(
            &clean_workspace_id,
            trimmed,
            &history_json,
            clean_lesson,
            payload.session_title,
            payload.section_context,
            llm_config_json,
            payload.provider_key,
            payload.model,
            payload.mode,
        )
        .await?;
    Ok(Json(res))
}

#[utoipa::path(
    get,
    path = "/api/v1/llm/providers",
    responses((status = 200, body = serde_json::Value))
)]
/// Lists configured LLM providers for Tutor/Study Chat using backend credentials.
pub async fn list_tutor_providers(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
) -> std::result::Result<Json<serde_json::Value>, AppError> {
    let llm_config = super::resolve_llm_config(&state, &auth_user.user_id).await?;
    let llm_config_json = llm_config.and_then(|v| serde_json::to_string(&v).ok());
    let res = state
        .grpc_client
        .tutor_list_providers(llm_config_json)
        .await?;
    Ok(Json(res))
}

#[utoipa::path(
    get,
    path = "/api/v1/llm/providers/{provider_key}/models",
    responses((status = 200, body = serde_json::Value))
)]
/// Fetches available models for a configured LLM provider from the backend.
pub async fn list_tutor_provider_models(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(provider_key): Path<String>,
) -> std::result::Result<Json<serde_json::Value>, AppError> {
    let llm_config = super::resolve_llm_config(&state, &auth_user.user_id).await?;
    let llm_config_json = llm_config.and_then(|v| serde_json::to_string(&v).ok());
    let res = state
        .grpc_client
        .tutor_list_provider_models(&provider_key, llm_config_json)
        .await?;
    Ok(Json(res))
}

#[utoipa::path(
    get,
    path = "/api/v1/workspaces/{id}/questions",
    params(PageQuery),
    responses((status = 200, body = InterviewQuestionPageResponseDto), (status = 403))
)]
/// Lists the workspace's interview questions newest-first with search and cursor pagination.
///
/// Search matches the lowercased question text or category. The cursor is bound to the workspace
/// scope and a fingerprint of the search term, with descending `(created_at, id)` ordering.
///
/// # Arguments
/// * `state` - Application state providing the database and signing secret.
/// * `auth_user` - Caller used for the ownership check.
/// * `id` - Workspace id from the path.
/// * `query` - Page size, optional cursor, and optional search term.
///
/// # Returns
/// The question page, optional next cursor, and total matching count.
///
/// # Errors
/// Returns validation errors for bad limits/q/cursors, database errors, and ownership-check errors.
pub async fn get_workspace_questions(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(id): Path<String>,
    Query(query): Query<PageQuery>,
) -> std::result::Result<Json<InterviewQuestionPageResponseDto>, AppError> {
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
                "interview_question",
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
                (SELECT id, created_at FROM ONLY type::record('interview_question', $cursor)
                 WHERE (workspace_id = type::record('workspace', $wid) OR workspace_id = $wid)
                   AND ($search IS NONE OR
                        string::contains(string::lowercase(question), $search) OR
                        string::contains(string::lowercase(<string>category), $search)));
             };
             RETURN !$cursor OR ($cur != NONE AND $cur.created_at = type::datetime($cursor_timestamp));
             SELECT * FROM interview_question
             WHERE (workspace_id = type::record('workspace', $wid) OR workspace_id = $wid)
               AND ($search IS NONE OR
                    string::contains(string::lowercase(question), $search) OR
                    string::contains(string::lowercase(<string>category), $search))
               AND ($cur = NONE OR created_at < $cur.created_at OR
                   (created_at = $cur.created_at AND id < $cur.id))
             ORDER BY created_at DESC, id DESC
             LIMIT $fetch_limit;
             SELECT count() AS total_count FROM interview_question
             WHERE (workspace_id = type::record('workspace', $wid) OR workspace_id = $wid)
               AND ($search IS NONE OR
                    string::contains(string::lowercase(question), $search) OR
                    string::contains(string::lowercase(<string>category), $search))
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
    let cursor_valid: Option<bool> = res.take(1).map_err(|error| {
        AppError::Database(format!("Failed to resolve question cursor: {error}"))
    })?;
    if cursor_valid != Some(true) {
        return Err(AppError::Validation("Invalid cursor".into()));
    }
    let mut questions: Vec<serde_json::Value> = res
        .take(2)
        .map_err(|error| AppError::Database(error.to_string()))?;
    let total_rows: Vec<serde_json::Value> = res
        .take(3)
        .map_err(|error| AppError::Database(error.to_string()))?;
    let total_count = total_rows
        .first()
        .and_then(|row| row.get("total_count"))
        .and_then(serde_json::Value::as_u64)
        .ok_or_else(|| {
            AppError::Database("Interview question count query returned no total".into())
        })?;
    let has_more = questions.len() > limit;
    questions.truncate(limit);
    for question in &mut questions {
        normalize_record_fields(question, &["id", "workspace_id"]);
    }
    let items = parse_rows::<InterviewQuestion>("interview_question", questions)?;
    let next_cursor = if has_more {
        items
            .last()
            .map(|question| {
                encode_cursor(
                    &PageCursor {
                        table: "interview_question".into(),
                        scope,
                        filter_sha256,
                        timestamp: question.created_at.to_rfc3339(),
                        id: clean_record_id(&question.id),
                    },
                    state.config.jwt_secret.as_bytes(),
                )
            })
            .transpose()?
    } else {
        None
    };
    Ok(Json(InterviewQuestionPageResponseDto {
        items,
        next_cursor,
        total_count,
    }))
}

#[utoipa::path(
    get,
    path = "/api/v1/workspaces/{id}/questions/{question_id}",
    responses((status = 200, body = InterviewQuestion), (status = 403), (status = 404))
)]
/// Returns a single interview question belonging to the workspace.
///
/// # Arguments
/// * `state` - Application state containing the database client.
/// * `auth_user` - Caller used for the ownership check.
/// * `id` - Workspace id from the path.
/// * `question_id` - Interview-question id from the path.
///
/// # Returns
/// The normalized interview question.
///
/// # Errors
/// Returns `NotFound` when the question is absent, `Database` for malformed rows or query failures,
/// and ownership-check errors.
pub async fn get_workspace_question(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path((id, question_id)): Path<(String, String)>,
) -> std::result::Result<Json<InterviewQuestion>, AppError> {
    let clean_workspace_id = clean_record_id(&id);
    verify_workspace_owner(&state.db.client, &clean_workspace_id, &auth_user.user_id.0).await?;
    let clean_question_id = clean_record_id(&question_id);
    let mut res = state
        .db
        .client
        .query(
            "SELECT * FROM type::record('interview_question', $qid) \
             WHERE workspace_id = type::record('workspace', $wid) OR workspace_id = $wid;",
        )
        .bind(("qid", clean_question_id))
        .bind(("wid", clean_workspace_id))
        .await
        .map_err(|error| AppError::Database(error.to_string()))?;
    let item: Option<serde_json::Value> = res.take(0).unwrap_or_default();
    let mut item = item.ok_or_else(|| AppError::NotFound("Interview question not found".into()))?;
    normalize_record_fields(&mut item, &["id", "workspace_id"]);
    let question = serde_json::from_value(item).map_err(|error| {
        AppError::Database(format!("Invalid interview question response: {error}"))
    })?;
    Ok(Json(question))
}
#[utoipa::path(
    get,
    path = "/api/v1/workspaces/{id}/learning/stats",
    responses((status = 200, body = LearningStatsDto), (status = 403))
)]
/// Counts the workspace's learning units in total and how many are completed.
///
/// # Arguments
/// * `state` - Application state containing the database client.
/// * `auth_user` - Caller used for the ownership check.
/// * `id` - Workspace id from the path.
///
/// # Returns
/// Totals in `total` and `completed` fields.
///
/// # Errors
/// Returns database errors for failed aggregation or malformed rows, and ownership-check errors.
pub async fn get_workspace_learning_stats(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(id): Path<String>,
) -> std::result::Result<Json<LearningStatsDto>, AppError> {
    let clean_id = clean_record_id(&id);
    verify_workspace_owner(&state.db.client, &clean_id, &auth_user.user_id.0).await?;
    let mut response = state
        .db
        .client
        .query(
            "SELECT completed, count() AS count FROM learning_unit
             WHERE workspace_id = type::record('workspace', $wid)
             GROUP BY completed;",
        )
        .bind(("wid", clean_id))
        .await
        .map_err(|error| AppError::Database(error.to_string()))?;
    let rows: Vec<serde_json::Value> = response
        .take(0)
        .map_err(|error| AppError::Database(error.to_string()))?;
    let mut stats = LearningStatsDto {
        total: 0,
        completed: 0,
    };
    for row in rows {
        let completed = row
            .get("completed")
            .and_then(serde_json::Value::as_bool)
            .ok_or_else(|| {
                AppError::Database("Learning stats row has no completion state".into())
            })?;
        let count = row
            .get("count")
            .and_then(serde_json::Value::as_u64)
            .ok_or_else(|| AppError::Database("Learning stats row has no count".into()))?;
        stats.total += count;
        if completed {
            stats.completed += count;
        }
    }
    Ok(Json(stats))
}

#[utoipa::path(
    get,
    path = "/api/v1/workspaces/{id}/questions/stats",
    responses((status = 200, body = QuestionStatsDto), (status = 403))
)]
/// Counts the workspace's interview questions in total and grouped by category and difficulty.
///
/// # Arguments
/// * `state` - Application state containing the database client.
/// * `auth_user` - Caller used for the ownership check.
/// * `id` - Workspace id from the path.
///
/// # Returns
/// Total counts plus maps keyed by category and difficulty.
///
/// # Errors
/// Returns database errors for failed aggregation or malformed rows (missing category,
/// difficulty, or count), and ownership-check errors.
pub async fn get_workspace_question_stats(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Path(id): Path<String>,
) -> std::result::Result<Json<QuestionStatsDto>, AppError> {
    let clean_id = clean_record_id(&id);
    verify_workspace_owner(&state.db.client, &clean_id, &auth_user.user_id.0).await?;
    let mut response = state
        .db
        .client
        .query(
            "SELECT category, difficulty, count() AS count FROM interview_question
             WHERE workspace_id = type::record('workspace', $wid)
             GROUP BY category, difficulty;",
        )
        .bind(("wid", clean_id))
        .await
        .map_err(|error| AppError::Database(error.to_string()))?;
    let rows: Vec<serde_json::Value> = response
        .take(0)
        .map_err(|error| AppError::Database(error.to_string()))?;
    let mut stats = QuestionStatsDto {
        total: 0,
        by_category: BTreeMap::new(),
        by_difficulty: BTreeMap::new(),
    };
    for row in rows {
        let category = row
            .get("category")
            .and_then(serde_json::Value::as_str)
            .ok_or_else(|| AppError::Database("Question stats row has no category".into()))?;
        let difficulty = row
            .get("difficulty")
            .and_then(serde_json::Value::as_str)
            .ok_or_else(|| AppError::Database("Question stats row has no difficulty".into()))?;
        let count = row
            .get("count")
            .and_then(serde_json::Value::as_u64)
            .ok_or_else(|| AppError::Database("Question stats row has no count".into()))?;
        stats.total += count;
        *stats.by_category.entry(category.to_owned()).or_default() += count;
        *stats
            .by_difficulty
            .entry(difficulty.to_owned())
            .or_default() += count;
    }
    Ok(Json(stats))
}

#[cfg(test)]
mod learning_handler_tests {
    use super::{map_learning_session_row, WorkspaceChatResponseDto};
    use crate::contexts::learning::domain::LearningUnit;

    #[test]
    fn learning_unit_preserves_hydrated_learning_session_fields() {
        let mapped_session = map_learning_session_row(serde_json::json!({
            "raw_id": "learning_session:ls_1",
            "session_key": "ses_1",
            "title": "Deep Dive Session",
            "duration_label": "20m",
            "estimated_minutes": 20,
            "focus_area": "Concurrency",
            "summary": "Session summary",
            "content_markdown": "# Deep Dive\nDetails",
            "completed": true
        }));

        let unit: LearningUnit = serde_json::from_value(serde_json::json!({
            "id": "lu_1",
            "workspace_id": "ws_1",
            "skill": "Rust",
            "title": "Async Rust",
            "prerequisites": [],
            "estimated_minutes": 45,
            "summary": "Unit summary",
            "content_markdown": "# Async",
            "diagram": null,
            "video_url": null,
            "video_title": null,
            "chapters": [mapped_session],
            "completed": false,
            "created_at": "2026-12-25T00:00:00Z"
        }))
        .expect("LearningUnit should deserialize with hydrated session fields");

        let chapters = unit.chapters.expect("chapters should be present");
        assert_eq!(chapters.len(), 1);
        let ch = &chapters[0];
        assert_eq!(ch.id.as_deref(), Some("ls_1"));
        assert_eq!(ch.session_id.as_deref(), Some("ses_1"));
        assert_eq!(ch.estimated_minutes, Some(20));
        assert_eq!(ch.content_markdown.as_deref(), Some("# Deep Dive\nDetails"));
        assert_eq!(ch.completed, Some(true));
    }

    #[test]
    fn workspace_chat_response_dto_deserializes_tutor_fields_and_defaults() {
        let full: WorkspaceChatResponseDto = serde_json::from_value(serde_json::json!({
            "reply": "Here is an explanation.",
            "citations": [{"id": "c1", "title": "Doc", "snippet": "Text"}],
            "videos": [{"video_id": "v1", "title": "Vid", "url": "https://example.com", "channel": "Ch", "duration": "5:00"}],
            "tool_events": ["search_docs"],
            "provider_used": "openai",
            "model_used": "gpt-4o"
        }))
        .expect("full WorkspaceChatResponseDto should deserialize");
        assert_eq!(full.videos.len(), 1);
        assert_eq!(full.tool_events, vec!["search_docs"]);
        assert_eq!(full.provider_used, "openai");
        assert_eq!(full.model_used, "gpt-4o");

        let minimal: WorkspaceChatResponseDto = serde_json::from_value(serde_json::json!({
            "reply": "Minimal"
        }))
        .expect("minimal WorkspaceChatResponseDto should deserialize with defaults");
        assert!(minimal.citations.is_empty());
        assert!(minimal.videos.is_empty());
        assert!(minimal.tool_events.is_empty());
        assert_eq!(minimal.provider_used, "");
    }
}
