use base64::{engine::general_purpose::URL_SAFE_NO_PAD, Engine};
use hmac::{Hmac, Mac};
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use utoipa::IntoParams;

use crate::shared::error::AppError;

type HmacSha256 = Hmac<Sha256>;

#[derive(Debug, Clone, Deserialize, IntoParams)]
#[into_params(parameter_in = Query)]
pub struct PageQuery {
    pub limit: Option<u32>,
    pub cursor: Option<String>,
    pub q: Option<String>,
}

impl PageQuery {
    /// Resolves the effective page size, defaulting to 20 items and enforcing the allowed range.
    ///
    /// # Returns
    /// The validated page size as the number of rows to fetch.
    ///
    /// # Errors
    /// Returns a validation error when the requested limit is outside the inclusive `1..=100`
    /// range.
    pub fn limit(&self) -> Result<usize, AppError> {
        let limit = self.limit.unwrap_or(20);
        if !(1..=100).contains(&limit) {
            return Err(AppError::Validation(
                "limit must be between 1 and 100".into(),
            ));
        }
        Ok(limit as usize)
    }

    /// Trims the optional free-text search term and caps its length at 128 characters.
    ///
    /// # Returns
    /// `None` when the search term is empty after trimming, otherwise the trimmed term.
    ///
    /// # Errors
    /// Returns a validation error when the trimmed term exceeds 128 Unicode scalar values.
    pub fn normalized_q(&self) -> Result<Option<String>, AppError> {
        let query = self.q.as_deref().unwrap_or_default().trim();
        if query.chars().count() > 128 {
            return Err(AppError::Validation(
                "q must be at most 128 characters".into(),
            ));
        }
        Ok((!query.is_empty()).then(|| query.to_owned()))
    }
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct PageCursor {
    pub table: String,
    pub scope: String,
    pub filter_sha256: String,
    pub timestamp: String,
    pub id: String,
}

/// Computes a stable fingerprint of the applied filters so a cursor cannot be reused with
/// different filter criteria.
///
/// # Arguments
/// * `filters` - JSON representation of the filters; serialization order determines the hash.
///
/// # Returns
/// Lowercase hexadecimal SHA-256 digest of the serialized filters.
pub fn filter_fingerprint(filters: &serde_json::Value) -> String {
    let bytes = serde_json::to_vec(filters).expect("JSON values always serialize");
    hex::encode(Sha256::digest(bytes))
}

/// Serializes and HMAC-signs a page cursor into an opaque, URL-safe token.
///
/// # Arguments
/// * `cursor` - Position marker containing table, scope, filter fingerprint, RFC 3339 timestamp,
///   and record id.
/// * `key` - HMAC-SHA256 signing key; must be usable as an HMAC key.
///
/// # Returns
/// A base64url (no padding) envelope wrapping the base64url payload and its signature.
///
/// # Errors
/// Returns an internal error if the cursor cannot be serialized or the key is rejected by HMAC.
pub fn encode_cursor(cursor: &PageCursor, key: &[u8]) -> Result<String, AppError> {
    let payload = serde_json::to_vec(cursor)
        .map_err(|e| AppError::Internal(format!("Could not encode page cursor: {e}")))?;
    let mut mac = HmacSha256::new_from_slice(key)
        .map_err(|_| AppError::Internal("Invalid pagination signing key".into()))?;
    mac.update(&payload);
    let signature = mac.finalize().into_bytes();
    let token = serde_json::to_vec(&serde_json::json!({
        "payload": URL_SAFE_NO_PAD.encode(payload),
        "signature": URL_SAFE_NO_PAD.encode(signature),
    }))
    .map_err(|e| AppError::Internal(format!("Could not encode page cursor: {e}")))?;
    Ok(URL_SAFE_NO_PAD.encode(token))
}

/// Verifies and decodes a cursor token previously produced by [`encode_cursor`].
///
/// The signature must validate, the cursor's table, scope, and filter fingerprint must match the
/// caller's expectations, and the cursor must carry a parseable RFC 3339 timestamp and a non-empty
/// id. Tokens longer than 4096 bytes are rejected before decoding.
///
/// # Arguments
/// * `token` - Opaque base64url cursor string from the client.
/// * `key` - HMAC-SHA256 signing key used to verify the payload.
/// * `expected_table` - Table the cursor must belong to.
/// * `expected_scope` - Ownership/scope string the cursor must be bound to.
/// * `expected_filter_sha256` - Fingerprint of the filters the cursor must match.
///
/// # Returns
/// The verified [`PageCursor`] describing the last-seen row.
///
/// # Errors
/// Returns a validation error for any malformed, tampered, expired-scope, or mismatched cursor.
pub fn decode_cursor(
    token: &str,
    key: &[u8],
    expected_table: &str,
    expected_scope: &str,
    expected_filter_sha256: &str,
) -> Result<PageCursor, AppError> {
    let invalid = || AppError::Validation("Invalid cursor".into());
    if token.len() > 4096 {
        return Err(invalid());
    }
    let envelope_bytes = URL_SAFE_NO_PAD.decode(token).map_err(|_| invalid())?;
    let envelope: serde_json::Value =
        serde_json::from_slice(&envelope_bytes).map_err(|_| invalid())?;
    let payload = envelope
        .get("payload")
        .and_then(serde_json::Value::as_str)
        .and_then(|value| URL_SAFE_NO_PAD.decode(value).ok())
        .ok_or_else(invalid)?;
    let signature = envelope
        .get("signature")
        .and_then(serde_json::Value::as_str)
        .and_then(|value| URL_SAFE_NO_PAD.decode(value).ok())
        .ok_or_else(invalid)?;
    let mut mac = HmacSha256::new_from_slice(key).map_err(|_| invalid())?;
    mac.update(&payload);
    mac.verify_slice(&signature).map_err(|_| invalid())?;
    let cursor: PageCursor = serde_json::from_slice(&payload).map_err(|_| invalid())?;
    if cursor.table != expected_table
        || cursor.scope != expected_scope
        || cursor.filter_sha256 != expected_filter_sha256
        || chrono::DateTime::parse_from_rfc3339(&cursor.timestamp).is_err()
        || cursor.id.trim().is_empty()
    {
        return Err(invalid());
    }
    Ok(cursor)
}

#[cfg(test)]
mod tests {
    use super::{decode_cursor, encode_cursor, filter_fingerprint, PageCursor, PageQuery};

    /// Confirms cursors are bound to their owner, table, and filters, and that tampering,
    /// scope changes, and oversized tokens are rejected.
    #[test]
    fn cursor_binds_owner_table_and_filters_and_rejects_tampering() {
        let key = b"test-pagination-signing-key";
        let filter = filter_fingerprint(&serde_json::json!({"q": "Rust"}));
        let cursor = PageCursor {
            table: "workspace".into(),
            scope: "user:alice".into(),
            filter_sha256: filter.clone(),
            timestamp: "2025-03-01T12:00:00Z".into(),
            id: "workspace:ws_1".into(),
        };
        let token = encode_cursor(&cursor, key).unwrap();
        assert_eq!(
            decode_cursor(&token, key, "workspace", "user:alice", &filter).unwrap(),
            cursor
        );
        assert!(decode_cursor(&token, key, "workspace", "user:bob", &filter).is_err());
        assert!(decode_cursor(&token, key, "workspace", "user:alice", "changed").is_err());
        assert!(decode_cursor(
            &format!("{token}x"),
            key,
            "workspace",
            "user:alice",
            &filter
        )
        .is_err());
        assert!(decode_cursor(&"x".repeat(4097), key, "workspace", "user:alice", &filter).is_err());
    }

    /// Checks default page size, search-term trimming, and rejection of limits above 100 and
    /// search terms longer than 128 characters.
    #[test]
    fn page_query_defaults_and_rejects_invalid_limits_and_long_search() {
        let query = PageQuery {
            limit: None,
            cursor: None,
            q: Some("  Rust ".into()),
        };
        assert_eq!(query.limit().unwrap(), 20);
        assert_eq!(query.normalized_q().unwrap().as_deref(), Some("Rust"));
        assert!(PageQuery {
            limit: Some(101),
            cursor: None,
            q: None
        }
        .limit()
        .is_err());
        assert!(PageQuery {
            limit: None,
            cursor: None,
            q: Some("界".repeat(129))
        }
        .normalized_q()
        .is_err());
    }
}
