use axum::{
    extract::{Query, State},
    routing::get,
    Json, Router,
};
use chrono::{DateTime, SecondsFormat, Utc};
use serde::{Deserialize, Serialize};
use utoipa::{IntoParams, ToSchema};

use crate::{
    contexts::workspace::infrastructure::db::DatabasePool,
    interfaces::http::{extractors::authenticated_user::AuthenticatedUser, workspaces::AppState},
    shared::error::AppError,
};

pub const TOKEN_USAGE_EVENT: &str = "agent.model_usage";
pub const DEFAULT_LIMIT: usize = 25;
pub const MAX_LIMIT: usize = 100;

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct TokenUsageRowDto {
    pub id: String,
    pub run_id: String,
    pub execution_id: Option<String>,
    pub agent_id: String,
    pub model_provider: String,
    pub model_name: String,
    pub input_tokens: u64,
    pub output_tokens: u64,
    pub total_tokens: u64,
    pub timestamp: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub user_id: Option<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct TokenUsageTotalsDto {
    /// Scope-wide total count of model usage requests
    pub request_count: u64,
    /// Scope-wide total input tokens
    pub input_tokens: u64,
    /// Scope-wide total output tokens
    pub output_tokens: u64,
    /// Scope-wide total tokens (input + output)
    pub total_tokens: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct TokenUsageCursorDto {
    pub before_timestamp: String,
    pub before_event_id: String,
}

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct DailyTokenUsageDto {
    /// Date of recorded usage in YYYY-MM-DD format
    pub date: String,
    pub input_tokens: u64,
    pub output_tokens: u64,
    pub total_tokens: u64,
    pub request_count: u64,
}

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct DailyTokenUsageResponseDto {
    /// Daily token usage items sorted in ascending chronological order
    pub items: Vec<DailyTokenUsageDto>,
    /// Aggregate totals over the 30-day analytics period
    pub totals: TokenUsageTotalsDto,
}

#[derive(Debug, Default, Deserialize, IntoParams)]
#[into_params(parameter_in = Query)]
pub struct TokenUsageQuery {
    pub before_timestamp: Option<String>,
    pub before_event_id: Option<String>,
    pub limit: Option<usize>,
    pub q: Option<String>,
    pub search: Option<String>,
    pub provider: Option<String>,
    pub model_provider: Option<String>,
    pub agent: Option<String>,
    pub agent_id: Option<String>,
    pub from: Option<String>,
    pub from_date: Option<String>,
    pub start_date: Option<String>,
    pub to: Option<String>,
    pub to_date: Option<String>,
    pub end_date: Option<String>,
    pub user_id: Option<String>,
}

pub type TokenUsageCursorQuery = TokenUsageQuery;

impl TokenUsageQuery {
    /// Validates and normalizes the cursor pair into a typed cursor.
    ///
    /// Both `before_timestamp` and `before_event_id` must be supplied together; the
    /// timestamp is parsed as RFC 3339 and normalized to UTC with nanosecond precision.
    ///
    /// # Returns
    /// `Ok(None)` when no cursor is supplied, otherwise the normalized cursor.
    ///
    /// # Errors
    /// Returns [`AppError::Validation`] when only one cursor field is supplied, the event
    /// id is empty, or the timestamp is not RFC 3339.
    fn into_cursor(&self) -> Result<Option<TokenUsageCursorDto>, AppError> {
        match (&self.before_timestamp, &self.before_event_id) {
            (None, None) => Ok(None),
            (Some(timestamp), Some(event_id)) if !event_id.is_empty() => {
                let parsed = DateTime::parse_from_rfc3339(timestamp)
                    .map_err(|_| {
                        AppError::Validation("Invalid token-usage cursor timestamp".into())
                    })?
                    .with_timezone(&Utc);
                Ok(Some(TokenUsageCursorDto {
                    before_timestamp: parsed.to_rfc3339_opts(SecondsFormat::Nanos, true),
                    before_event_id: event_id.clone(),
                }))
            }
            _ => Err(AppError::Validation(
                "Token-usage cursor requires a timestamp and event id".into(),
            )),
        }
    }
}

/// Parses a date filter into a normalized RFC 3339 UTC timestamp.
///
/// Accepts either an RFC 3339 timestamp or a `YYYY-MM-DD` date. Plain dates expand to
/// the start of the day, or the final nanosecond of the day when `is_end_of_day` is set.
///
/// # Arguments
/// * `val` - Raw filter value; blank or missing yields no bound.
/// * `is_end_of_day` - Whether a plain date should expand to end-of-day.
///
/// # Returns
/// `Ok(None)` when absent/blank, otherwise the normalized timestamp.
///
/// # Errors
/// Returns [`AppError::Validation`] when the value matches neither accepted format.
fn parse_date_filter(val: Option<&str>, is_end_of_day: bool) -> Result<Option<String>, AppError> {
    let val = match val {
        Some(v) if !v.trim().is_empty() => v.trim(),
        _ => return Ok(None),
    };
    if let Ok(dt) = DateTime::parse_from_rfc3339(val) {
        return Ok(Some(
            dt.with_timezone(&Utc)
                .to_rfc3339_opts(SecondsFormat::Nanos, true),
        ));
    }
    if let Ok(naive_date) = chrono::NaiveDate::parse_from_str(val, "%Y-%m-%d") {
        let naive_dt = if is_end_of_day {
            naive_date
                .and_hms_nano_opt(23, 59, 59, 999_999_999)
                .unwrap()
        } else {
            naive_date.and_hms_nano_opt(0, 0, 0, 0).unwrap()
        };
        let dt = DateTime::<Utc>::from_naive_utc_and_offset(naive_dt, Utc);
        return Ok(Some(dt.to_rfc3339_opts(SecondsFormat::Nanos, true)));
    }
    Err(AppError::Validation(format!(
        "Invalid date format: '{}'. Expected RFC3339 timestamp or YYYY-MM-DD",
        val
    )))
}

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct TokenUsageResponseDto {
    pub items: Vec<TokenUsageRowDto>,
    /// Scope-wide token totals across all requests in the user or platform scope (independent of page cursor or filters)
    pub totals: TokenUsageTotalsDto,
    pub next_cursor: Option<TokenUsageCursorDto>,
}

/// Builds the token-usage and analytics router for user and admin endpoints.
///
/// # Arguments
/// * `state` - Application state shared by the handlers.
///
/// # Returns
/// A [`Router`] with the usage/analytics routes attached and state applied.
pub fn token_usage_routes(state: AppState) -> Router {
    Router::new()
        .route("/api/v1/usage/tokens", get(user_token_usage))
        .route("/api/v1/admin/usage/tokens", get(admin_token_usage))
        .route(
            "/api/v1/analytics/tokens/daily",
            get(user_daily_token_usage),
        )
        .route(
            "/api/v1/admin/analytics/tokens/daily",
            get(admin_daily_token_usage),
        )
        .with_state(state)
}

/// Returns paginated token-usage records for the authenticated user.
///
/// Requires authentication. Filter aliases (`q`/`search`, `provider`/`model_provider`,
/// `agent`/`agent_id`, and the date aliases) are resolved, dates normalized, and the
/// limit clamped to `1..=100` (default 25). Results are ordered newest-first with a
/// keyset cursor; totals cover the whole user scope independently of page and cursor.
///
/// # Arguments
/// * `state` - Application state providing the database.
/// * `auth_user` - Authenticated caller whose usage is returned.
/// * `query` - Pagination, search, and filter parameters.
///
/// # Returns
/// A page of usage rows with scope-wide totals and the next cursor.
///
/// # Errors
/// Returns [`AppError::Validation`] for malformed cursors/dates and
/// [`AppError::Database`] on query failures.
#[utoipa::path(
    get,
    path = "/api/v1/usage/tokens",
    params(TokenUsageQuery),
    responses(
        (status = 200, description = "Token usage for the authenticated user", body = TokenUsageResponseDto),
        (status = 401, description = "Unauthenticated")
    ),
    security(("bearerAuth" = []))
)]
pub async fn user_token_usage(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Query(query): Query<TokenUsageQuery>,
) -> Result<Json<TokenUsageResponseDto>, AppError> {
    let cursor = query.into_cursor()?;
    let limit = query.limit.unwrap_or(DEFAULT_LIMIT).clamp(1, MAX_LIMIT);
    let search = query
        .q
        .as_deref()
        .or(query.search.as_deref())
        .map(str::trim)
        .filter(|s| !s.is_empty());
    let provider = query
        .provider
        .as_deref()
        .or(query.model_provider.as_deref())
        .map(str::trim)
        .filter(|s| !s.is_empty());
    let agent = query
        .agent
        .as_deref()
        .or(query.agent_id.as_deref())
        .map(str::trim)
        .filter(|s| !s.is_empty());
    let from_date = parse_date_filter(
        query
            .from
            .as_deref()
            .or(query.from_date.as_deref())
            .or(query.start_date.as_deref()),
        false,
    )?;
    let to_date = parse_date_filter(
        query
            .to
            .as_deref()
            .or(query.to_date.as_deref())
            .or(query.end_date.as_deref()),
        true,
    )?;

    load_token_usage(
        &state,
        Some(&auth_user.user_id.0),
        false,
        cursor,
        limit,
        search,
        provider,
        agent,
        from_date.as_deref(),
        to_date.as_deref(),
        None,
    )
    .await
}

/// Returns paginated token-usage records across all users.
///
/// Requires authentication and re-checks the admin role from the database, returning
/// 403 for non-admins. Filter aliases and dates are resolved like the user endpoint,
/// with an optional `user_id` filter; totals cover the platform scope.
///
/// # Arguments
/// * `state` - Application state providing the database.
/// * `auth_user` - Authenticated caller whose admin role is verified.
/// * `query` - Pagination, search, and filter parameters.
///
/// # Returns
/// A page of usage rows with platform-wide totals and the next cursor.
///
/// # Errors
/// Returns [`AppError::Forbidden`] for non-admins, [`AppError::Validation`] for bad
/// cursors/dates, and [`AppError::Database`] on query failures.
#[utoipa::path(
    get,
    path = "/api/v1/admin/usage/tokens",
    params(TokenUsageQuery),
    responses(
        (status = 200, description = "Token usage across all users", body = TokenUsageResponseDto),
        (status = 403, description = "Administrator privileges required")
    ),
    security(("bearerAuth" = []))
)]
pub async fn admin_token_usage(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
    Query(query): Query<TokenUsageQuery>,
) -> Result<Json<TokenUsageResponseDto>, AppError> {
    let cursor = query.into_cursor()?;
    let mut role_result = state
        .db
        .client
        .query("SELECT role FROM type::record('user', $user_id);")
        .bind(("user_id", auth_user.user_id.0.clone()))
        .await
        .map_err(|error| AppError::Database(error.to_string()))?;
    let role: Option<serde_json::Value> = role_result.take(0).unwrap_or_default();
    if role
        .as_ref()
        .and_then(|row| row.get("role"))
        .and_then(|role| role.as_str())
        != Some("admin")
    {
        return Err(AppError::Forbidden(
            "Administrator privileges required".into(),
        ));
    }

    let limit = query.limit.unwrap_or(DEFAULT_LIMIT).clamp(1, MAX_LIMIT);
    let search = query
        .q
        .as_deref()
        .or(query.search.as_deref())
        .map(str::trim)
        .filter(|s| !s.is_empty());
    let provider = query
        .provider
        .as_deref()
        .or(query.model_provider.as_deref())
        .map(str::trim)
        .filter(|s| !s.is_empty());
    let agent = query
        .agent
        .as_deref()
        .or(query.agent_id.as_deref())
        .map(str::trim)
        .filter(|s| !s.is_empty());
    let from_date = parse_date_filter(
        query
            .from
            .as_deref()
            .or(query.from_date.as_deref())
            .or(query.start_date.as_deref()),
        false,
    )?;
    let to_date = parse_date_filter(
        query
            .to
            .as_deref()
            .or(query.to_date.as_deref())
            .or(query.end_date.as_deref()),
        true,
    )?;
    let filter_user_id = query
        .user_id
        .as_deref()
        .map(str::trim)
        .filter(|s| !s.is_empty());

    load_token_usage(
        &state,
        None,
        true,
        cursor,
        limit,
        search,
        provider,
        agent,
        from_date.as_deref(),
        to_date.as_deref(),
        filter_user_id,
    )
    .await
}

/// Returns per-day token usage for the authenticated user over the last 30 days.
///
/// Requires authentication. Items are ordered chronologically and include aggregate
/// totals over the period.
///
/// # Arguments
/// * `state` - Application state providing the database.
/// * `auth_user` - Authenticated caller whose daily usage is returned.
///
/// # Returns
/// Daily usage items plus period totals.
///
/// # Errors
/// Returns [`AppError::Database`] on query failures or malformed aggregate rows.
#[utoipa::path(
    get,
    path = "/api/v1/analytics/tokens/daily",
    responses(
        (status = 200, description = "Daily token usage analytics for the last 30 days for authenticated user", body = DailyTokenUsageResponseDto),
        (status = 401, description = "Unauthenticated")
    ),
    security(("bearerAuth" = []))
)]
pub async fn user_daily_token_usage(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
) -> Result<Json<DailyTokenUsageResponseDto>, AppError> {
    load_daily_token_usage(&state, Some(&auth_user.user_id.0)).await
}

/// Returns per-day token usage across all users over the last 30 days.
///
/// Requires authentication and re-checks the admin role from the database, returning
/// 403 for non-admins.
///
/// # Arguments
/// * `state` - Application state providing the database.
/// * `auth_user` - Authenticated caller whose admin role is verified.
///
/// # Returns
/// Daily usage items plus platform-wide period totals.
///
/// # Errors
/// Returns [`AppError::Forbidden`] for non-admins and [`AppError::Database`] on failures.
#[utoipa::path(
    get,
    path = "/api/v1/admin/analytics/tokens/daily",
    responses(
        (status = 200, description = "Daily token usage analytics for the last 30 days across all users", body = DailyTokenUsageResponseDto),
        (status = 403, description = "Administrator privileges required")
    ),
    security(("bearerAuth" = []))
)]
pub async fn admin_daily_token_usage(
    State(state): State<AppState>,
    auth_user: AuthenticatedUser,
) -> Result<Json<DailyTokenUsageResponseDto>, AppError> {
    let mut role_result = state
        .db
        .client
        .query("SELECT role FROM type::record('user', $user_id);")
        .bind(("user_id", auth_user.user_id.0.clone()))
        .await
        .map_err(|error| AppError::Database(error.to_string()))?;
    let role: Option<serde_json::Value> = role_result.take(0).unwrap_or_default();
    if role
        .as_ref()
        .and_then(|row| row.get("role"))
        .and_then(|role| role.as_str())
        != Some("admin")
    {
        return Err(AppError::Forbidden(
            "Administrator privileges required".into(),
        ));
    }
    load_daily_token_usage(&state, None).await
}

/// Computes scope-wide token totals matching the supplied filters.
///
/// Builds a `GROUP ALL` aggregate over `execution_event`; user scoping and an explicit
/// user filter are mutually exclusive, with the scope taking precedence. Totals are
/// independent of pagination.
///
/// # Arguments
/// * `db` - Database pool to query.
/// * `user_id` - Scope user id, restricting to that user's runs.
/// * `include_user` - Whether search may match user ids (platform scope).
/// * `search` - Case-insensitive search term across ids, agent, and model fields.
/// * `provider` - Optional model-provider filter.
/// * `agent` - Optional agent-id filter.
/// * `from_date` - Optional inclusive lower timestamp bound.
/// * `to_date` - Optional inclusive upper timestamp bound.
/// * `filter_user_id` - Optional explicit user filter for platform scope.
///
/// # Returns
/// Aggregated request and token counts; missing values default to zero.
///
/// # Errors
/// Returns [`AppError::Database`] when the aggregate query fails.
pub async fn load_scope_totals(
    db: &DatabasePool,
    user_id: Option<&str>,
    include_user: bool,
    search: Option<&str>,
    provider: Option<&str>,
    agent: Option<&str>,
    from_date: Option<&str>,
    to_date: Option<&str>,
    filter_user_id: Option<&str>,
) -> Result<TokenUsageTotalsDto, AppError> {
    let mut conditions = vec!["type = $event_type".to_string()];
    if user_id.is_some() {
        conditions.push("run_id.user_id = $scoped_user_id".to_string());
    } else if filter_user_id.is_some() {
        conditions.push("run_id.user_id = $filter_user_id".to_string());
    }
    if provider.is_some() {
        conditions.push("payload.model_provider = $filter_provider".to_string());
    }
    if agent.is_some() {
        conditions.push("payload.agent_id = $filter_agent".to_string());
    }
    if from_date.is_some() {
        conditions.push("ts >= <datetime>$from_date".to_string());
    }
    if to_date.is_some() {
        conditions.push("ts <= <datetime>$to_date".to_string());
    }
    if search.is_some() {
        let user_search = if include_user {
            " OR (run_id.user_id != NONE AND string::lowercase(type::string(run_id.user_id)) CONTAINS $search_lower)"
        } else {
            ""
        };
        conditions.push(format!(
            "(string::lowercase(type::string(event_id)) CONTAINS $search_lower OR string::lowercase(type::string(run_id.id)) CONTAINS $search_lower OR (execution_id != NONE AND string::lowercase(type::string(execution_id)) CONTAINS $search_lower) OR string::lowercase(type::string(payload.agent_id)) CONTAINS $search_lower OR string::lowercase(type::string(payload.model_provider)) CONTAINS $search_lower OR string::lowercase(type::string(payload.model_name)) CONTAINS $search_lower{user_search})"
        ));
    }
    let totals_query = format!(
        "SELECT count() AS request_count, math::sum(payload.input_tokens) AS input_tokens, math::sum(payload.output_tokens) AS output_tokens, math::sum(payload.total_tokens) AS total_tokens FROM execution_event WHERE {} GROUP ALL;",
        conditions.join(" AND ")
    );
    let mut q = db
        .client
        .query(&totals_query)
        .bind(("event_type", TOKEN_USAGE_EVENT));
    if let Some(uid) = user_id {
        q = q.bind(("scoped_user_id", uid.to_string()));
    }
    if let Some(uid) = filter_user_id {
        q = q.bind(("filter_user_id", uid.to_string()));
    }
    if let Some(provider) = provider {
        q = q.bind(("filter_provider", provider.to_string()));
    }
    if let Some(agent) = agent {
        q = q.bind(("filter_agent", agent.to_string()));
    }
    if let Some(from_date) = from_date {
        q = q.bind(("from_date", from_date.to_string()));
    }
    if let Some(to_date) = to_date {
        q = q.bind(("to_date", to_date.to_string()));
    }
    if let Some(search) = search {
        q = q.bind(("search_lower", search.to_lowercase()));
    }
    let mut totals_result = q
        .await
        .map_err(|error| AppError::Database(error.to_string()))?;
    let totals_row: Option<serde_json::Value> = totals_result.take(0).unwrap_or_default();
    let number = |key: &str| {
        totals_row
            .as_ref()
            .and_then(|row| row.get(key))
            .and_then(serde_json::Value::as_u64)
            .unwrap_or_default()
    };

    Ok(TokenUsageTotalsDto {
        request_count: number("request_count"),
        input_tokens: number("input_tokens"),
        output_tokens: number("output_tokens"),
        total_tokens: number("total_tokens"),
    })
}

/// Loads one keyset-paginated page of token-usage rows plus scope totals.
///
/// Queries one extra row to detect a next page, truncates to the requested limit, and
/// derives the next cursor from the last returned row. Rows missing an id are skipped.
///
/// # Arguments
/// * `state` - Application state providing the database.
/// * `user_id` - Scope user id; `None` means platform scope.
/// * `include_user` - Whether to include and search the owning user id.
/// * `cursor` - Keyset cursor marking where the previous page ended.
/// * `limit` - Maximum rows to return.
/// * `search` - Optional case-insensitive search term.
/// * `provider` - Optional model-provider filter.
/// * `agent` - Optional agent-id filter.
/// * `from_date` - Optional inclusive lower timestamp bound.
/// * `to_date` - Optional inclusive upper timestamp bound.
/// * `filter_user_id` - Optional explicit user filter for admin queries.
///
/// # Returns
/// A JSON page of rows, scope-wide totals, and the next cursor if more rows exist.
///
/// # Errors
/// Returns [`AppError::Database`] when the row or totals queries fail.
async fn load_token_usage(
    state: &AppState,
    user_id: Option<&str>,
    include_user: bool,
    cursor: Option<TokenUsageCursorDto>,
    limit: usize,
    search: Option<&str>,
    provider: Option<&str>,
    agent: Option<&str>,
    from_date: Option<&str>,
    to_date: Option<&str>,
    filter_user_id: Option<&str>,
) -> Result<Json<TokenUsageResponseDto>, AppError> {
    let db = &state.db;

    let mut conditions = vec!["type = $event_type".to_string()];
    if user_id.is_some() {
        conditions.push("run_id.user_id = $scoped_user_id".to_string());
    } else if filter_user_id.is_some() {
        conditions.push("run_id.user_id = $filter_user_id".to_string());
    }

    if cursor.is_some() {
        conditions.push("(ts < <datetime>$before_timestamp OR (ts = <datetime>$before_timestamp AND event_id < $before_event_id))".to_string());
    }

    if provider.is_some() {
        conditions.push("payload.model_provider = $filter_provider".to_string());
    }

    if agent.is_some() {
        conditions.push("payload.agent_id = $filter_agent".to_string());
    }

    if from_date.is_some() {
        conditions.push("ts >= <datetime>$from_date".to_string());
    }

    if to_date.is_some() {
        conditions.push("ts <= <datetime>$to_date".to_string());
    }

    if search.is_some() {
        if include_user {
            conditions.push("(string::lowercase(type::string(event_id)) CONTAINS $search_lower OR string::lowercase(type::string(run_id.id)) CONTAINS $search_lower OR (execution_id != NONE AND string::lowercase(type::string(execution_id)) CONTAINS $search_lower) OR string::lowercase(type::string(payload.agent_id)) CONTAINS $search_lower OR string::lowercase(type::string(payload.model_provider)) CONTAINS $search_lower OR string::lowercase(type::string(payload.model_name)) CONTAINS $search_lower OR (run_id.user_id != NONE AND string::lowercase(type::string(run_id.user_id)) CONTAINS $search_lower))".to_string());
        } else {
            conditions.push("(string::lowercase(type::string(event_id)) CONTAINS $search_lower OR string::lowercase(type::string(run_id.id)) CONTAINS $search_lower OR (execution_id != NONE AND string::lowercase(type::string(execution_id)) CONTAINS $search_lower) OR string::lowercase(type::string(payload.agent_id)) CONTAINS $search_lower OR string::lowercase(type::string(payload.model_provider)) CONTAINS $search_lower OR string::lowercase(type::string(payload.model_name)) CONTAINS $search_lower)".to_string());
        }
    }

    let where_clause = conditions.join(" AND ");
    let select_user = if include_user {
        ", run_id.user_id AS user_id"
    } else {
        ""
    };
    let rows_query = format!(
        "SELECT event_id AS id, event_id, run_id.id AS run_id, execution_id, payload.agent_id AS agent_id, payload.model_provider AS model_provider, payload.model_name AS model_name, payload.input_tokens AS input_tokens, payload.output_tokens AS output_tokens, payload.total_tokens AS total_tokens, ts, <string>ts AS timestamp{} FROM execution_event WHERE {} ORDER BY ts DESC, event_id DESC LIMIT $limit_plus_one;",
        select_user, where_clause
    );

    let mut q = db
        .client
        .query(&rows_query)
        .bind(("event_type", TOKEN_USAGE_EVENT))
        .bind(("limit_plus_one", (limit + 1) as i64));

    if let Some(uid) = user_id {
        q = q.bind(("scoped_user_id", uid.to_string()));
    }
    if let Some(f_uid) = filter_user_id {
        q = q.bind(("filter_user_id", f_uid.to_string()));
    }
    if let Some(c) = &cursor {
        q = q
            .bind(("before_timestamp", c.before_timestamp.clone()))
            .bind(("before_event_id", c.before_event_id.clone()));
    }
    if let Some(p) = provider {
        q = q.bind(("filter_provider", p.to_string()));
    }
    if let Some(a) = agent {
        q = q.bind(("filter_agent", a.to_string()));
    }
    if let Some(fd) = from_date {
        q = q.bind(("from_date", fd.to_string()));
    }
    if let Some(td) = to_date {
        q = q.bind(("to_date", td.to_string()));
    }
    if let Some(s) = search {
        q = q.bind(("search_lower", s.to_lowercase()));
    }

    let mut rows_result = q
        .await
        .map_err(|error| AppError::Database(error.to_string()))?;
    let rows: Vec<serde_json::Value> = rows_result.take(0).unwrap_or_default();
    let mut items: Vec<TokenUsageRowDto> = rows
        .into_iter()
        .filter_map(|row| {
            let id = row.get("id")?.as_str()?.to_owned();
            let value = |key: &str| {
                row.get(key)
                    .and_then(serde_json::Value::as_str)
                    .unwrap_or_default()
                    .to_owned()
            };
            Some(TokenUsageRowDto {
                id,
                run_id: value("run_id"),
                execution_id: row
                    .get("execution_id")
                    .and_then(serde_json::Value::as_str)
                    .map(str::to_owned),
                agent_id: value("agent_id"),
                model_provider: value("model_provider"),
                model_name: value("model_name"),
                input_tokens: row
                    .get("input_tokens")
                    .and_then(serde_json::Value::as_u64)
                    .unwrap_or_default(),
                output_tokens: row
                    .get("output_tokens")
                    .and_then(serde_json::Value::as_u64)
                    .unwrap_or_default(),
                total_tokens: row
                    .get("total_tokens")
                    .and_then(serde_json::Value::as_u64)
                    .unwrap_or_default(),
                timestamp: value("timestamp"),
                user_id: include_user.then(|| value("user_id")),
            })
        })
        .collect();

    let has_more = items.len() > limit;
    items.truncate(limit);
    let next_cursor = if has_more {
        items.last().map(|item| TokenUsageCursorDto {
            before_timestamp: item.timestamp.clone(),
            before_event_id: item.id.clone(),
        })
    } else {
        None
    };

    // Scope-wide totals across user or platform scope
    let totals = load_scope_totals(
        db,
        user_id,
        include_user,
        search,
        provider,
        agent,
        from_date,
        to_date,
        filter_user_id,
    )
    .await?;

    Ok(Json(TokenUsageResponseDto {
        items,
        totals,
        next_cursor,
    }))
}

/// Aggregates token usage per day for the last 30 days.
///
/// Groups `execution_event` rows by UTC day, ordered ascending, and folds the items into
/// period totals. When `user_id` is supplied the query is restricted to that user's runs.
///
/// # Arguments
/// * `state` - Application state providing the database.
/// * `user_id` - Scope user id; `None` aggregates across all users.
///
/// # Returns
/// Daily usage items with period totals.
///
/// # Errors
/// Returns [`AppError::Database`] when the query fails or a row has an invalid
/// date/count field.
async fn load_daily_token_usage(
    state: &AppState,
    user_id: Option<&str>,
) -> Result<Json<DailyTokenUsageResponseDto>, AppError> {
    let db = &state.db.client;
    let since = Utc::now() - chrono::Duration::days(30);
    let since_str = since.to_rfc3339_opts(SecondsFormat::Nanos, true);
    let user_filter = if user_id.is_some() {
        " AND run_id.user_id = $scoped_user_id"
    } else {
        ""
    };
    let query_str = format!(
        "SELECT date, math::sum(input_tokens) AS input_tokens, math::sum(output_tokens) AS output_tokens, math::sum(total_tokens) AS total_tokens, count() AS request_count FROM (SELECT time::group(ts, \"day\") AS date, payload.input_tokens AS input_tokens, payload.output_tokens AS output_tokens, payload.total_tokens AS total_tokens FROM execution_event WHERE type = $event_type AND ts >= <datetime>$since{}) GROUP BY date ORDER BY date ASC;",
        user_filter
    );

    let mut q = db
        .query(&query_str)
        .bind(("event_type", TOKEN_USAGE_EVENT))
        .bind(("since", since_str));
    if let Some(uid) = user_id {
        q = q.bind(("scoped_user_id", uid.to_string()));
    }
    let mut res = q
        .await
        .map_err(|error| AppError::Database(error.to_string()))?;
    let rows: Vec<serde_json::Value> = res
        .take(0)
        .map_err(|error| AppError::Database(error.to_string()))?;
    let items: Vec<DailyTokenUsageDto> = rows
        .into_iter()
        .map(|row| {
            let number = |field: &str| {
                row.get(field)
                    .and_then(serde_json::Value::as_u64)
                    .ok_or_else(|| {
                        AppError::Database(format!("Invalid daily token field: {field}"))
                    })
            };
            let date = row
                .get("date")
                .and_then(serde_json::Value::as_str)
                .and_then(|date| date.get(..10))
                .map(str::to_owned)
                .ok_or_else(|| AppError::Database("Invalid daily token date".into()))?;
            Ok(DailyTokenUsageDto {
                date,
                input_tokens: number("input_tokens")?,
                output_tokens: number("output_tokens")?,
                total_tokens: number("total_tokens")?,
                request_count: number("request_count")?,
            })
        })
        .collect::<Result<_, AppError>>()?;
    let totals = items.iter().fold(
        TokenUsageTotalsDto {
            request_count: 0,
            input_tokens: 0,
            output_tokens: 0,
            total_tokens: 0,
        },
        |mut totals, item| {
            totals.request_count += item.request_count;
            totals.input_tokens += item.input_tokens;
            totals.output_tokens += item.output_tokens;
            totals.total_tokens += item.total_tokens;
            totals
        },
    );

    Ok(Json(DailyTokenUsageResponseDto { items, totals }))
}
