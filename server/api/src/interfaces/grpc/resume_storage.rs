use std::sync::Arc;

use subtle::ConstantTimeEq;
use tonic::{Request, Response, Status};
use uuid::Uuid;

use super::client::proto::resume::{
    resume_storage_service_server::ResumeStorageService, GetResumeDownloadUrlRequest,
    GetResumeDownloadUrlResponse,
};
use crate::contexts::workspace::infrastructure::{db::DatabasePool, storage::ResumeObjectStore};

#[derive(Clone)]
pub struct ResumeStorageGrpcService {
    db: DatabasePool,
    storage: Arc<ResumeObjectStore>,
    authorization: Arc<str>,
}

impl ResumeStorageGrpcService {
    /// Builds the internal gRPC service from its database, object storage, and shared secret.
    ///
    /// # Arguments
    /// - `db`: SurrealDB pool used to verify workspace ownership and resume linkage.
    /// - `storage`: object store used to presign private resume downloads.
    /// - `service_token`: plaintext service token; it is stored as `Bearer <token>` and
    ///   compared in constant time against incoming `authorization` metadata.
    ///
    /// # Returns
    /// A new service instance with the bearer credential precomputed.
    pub fn new(db: DatabasePool, storage: Arc<ResumeObjectStore>, service_token: &str) -> Self {
        Self {
            db,
            storage,
            authorization: format!("Bearer {service_token}").into(),
        }
    }
}

/// Strips an optional `table:` prefix and surrounding backticks from a record ID,
/// accepting both bare and table-qualified forms.
///
/// # Arguments
/// - `raw`: identifier as received in the gRPC request.
/// - `table`: table name the qualifier must match, if present.
///
/// # Returns
/// The bare identifier with backticks trimmed.
///
/// # Errors
/// Returns `Status::invalid_argument` when the qualifier names a different table
/// or the remaining identifier is empty or still contains a colon.
fn unqualified_record_id<'a>(raw: &'a str, table: &str) -> Result<&'a str, Status> {
    let raw = raw.trim().trim_matches('`');
    let id = match raw.split_once(':') {
        Some((prefix, id)) if prefix == table => id.trim_matches('`'),
        Some(_) => return Err(Status::invalid_argument("Invalid record ID")),
        None => raw,
    };
    if id.is_empty() || id.contains(':') {
        return Err(Status::invalid_argument("Invalid record ID"));
    }
    Ok(id)
}

/// Parses a table-qualified record ID and normalizes it to canonical UUID text.
///
/// # Arguments
/// - `raw`: identifier that must be the given table's record and contain a UUID.
/// - `table`: expected table name of the record.
///
/// # Returns
/// The canonical hyphenated UUID string.
///
/// # Errors
/// Returns `Status::invalid_argument` if the qualifier or format is wrong, or the
/// key is not a valid UUID.
fn parse_record_uuid(raw: &str, table: &str) -> Result<String, Status> {
    let id = unqualified_record_id(raw, table)?;
    Uuid::parse_str(id)
        .map(|id| id.to_string())
        .map_err(|_| Status::invalid_argument("Invalid record ID"))
}

/// Parses a user record ID, accepting both UUID and named (`[A-Za-z0-9_-]+`) keys.
///
/// # Arguments
/// - `raw`: identifier expected to be the `user` table's record.
///
/// # Returns
/// The owned bare user key.
///
/// # Errors
/// Returns `Status::invalid_argument` if the qualifier is not `user` or the key
/// contains characters outside the allowed alphanumeric/underscore/hyphen set.
fn parse_user_record_id(raw: &str) -> Result<String, Status> {
    let id = unqualified_record_id(raw, "user")?;
    if !id
        .bytes()
        .all(|byte| byte.is_ascii_alphanumeric() || byte == b'_' || byte == b'-')
    {
        return Err(Status::invalid_argument("Invalid record ID"));
    }
    Ok(id.to_owned())
}

#[cfg(test)]
mod tests {
    use super::{parse_record_uuid, parse_user_record_id};

    const ID: &str = "550e8400-e29b-41d4-a716-446655440000";

    /// Verifies that bare, table-qualified, and backtick-quoted record IDs parse
    /// to the same canonical UUID.
    #[test]
    fn accepts_bare_and_table_qualified_record_ids() {
        assert_eq!(parse_record_uuid(ID, "workspace").unwrap(), ID);
        assert_eq!(
            parse_record_uuid(&format!("workspace:{ID}"), "workspace").unwrap(),
            ID
        );
        assert_eq!(
            parse_record_uuid(&format!("resume_upload:`{ID}`"), "resume_upload").unwrap(),
            ID
        );
    }

    /// Verifies user IDs accept both UUID keys and named keys across record-ID forms.
    #[test]
    fn accepts_uuid_and_named_user_record_ids() {
        assert_eq!(parse_user_record_id(ID).unwrap(), ID);
        assert_eq!(
            parse_user_record_id("admin_mensetsu").unwrap(),
            "admin_mensetsu"
        );
        assert_eq!(
            parse_user_record_id("user:`admin_mensetsu`").unwrap(),
            "admin_mensetsu"
        );
    }

    /// Verifies wrong-table qualifiers, malformed UUIDs, and invalid user key
    /// characters are rejected.
    #[test]
    fn rejects_wrong_table_and_malformed_record_ids() {
        assert!(parse_record_uuid(&format!("user:{ID}"), "workspace").is_err());
        assert!(parse_record_uuid("workspace:not-a-uuid", "workspace").is_err());
        assert!(parse_user_record_id("workspace:admin_mensetsu").is_err());
        assert!(parse_user_record_id("user:bad/id").is_err());
    }
}

#[tonic::async_trait]
impl ResumeStorageService for ResumeStorageGrpcService {
    /// Serves a presigned download URL for a completed resume upload after
    /// authenticating the calling service and verifying ownership and linkage.
    ///
    /// The presented `authorization` metadata must equal the configured bearer
    /// token in constant time. The request must reference a workspace owned by
    /// the given user, a completed upload owned by that user, and a linked resume
    /// whose object key starts with `resumes/final/` and whose size is 1 byte to
    /// 5 MiB. Only then is a short-lived presigned URL generated.
    ///
    /// # Arguments
    /// - `request`: gRPC request carrying the auth metadata and the workspace, user,
    ///   and resume-upload record IDs.
    ///
    /// # Returns
    /// A response containing the presigned URL, original filename, and size in bytes.
    ///
    /// # Errors
    /// Returns `unauthenticated` for bad credentials, `invalid_argument` for malformed
    /// record IDs, `not_found` when ownership or linkage is missing, `failed_precondition`
    /// for an unavailable/invalid object or size, `internal` on database errors, and
    /// `unavailable` when presigning fails.
    async fn get_resume_download_url(
        &self,
        request: Request<GetResumeDownloadUrlRequest>,
    ) -> Result<Response<GetResumeDownloadUrlResponse>, Status> {
        let presented = request
            .metadata()
            .get("authorization")
            .and_then(|header| header.to_str().ok())
            .unwrap_or("");
        if !bool::from(presented.as_bytes().ct_eq(self.authorization.as_bytes())) {
            return Err(Status::unauthenticated("Invalid service credentials"));
        }

        let input = request.into_inner();
        let workspace_id = parse_record_uuid(&input.workspace_id, "workspace")?;
        let user_id = parse_user_record_id(&input.user_id)?;
        let upload_id = parse_record_uuid(&input.resume_upload_id, "resume_upload")?;

        let mut owned = self.db.client
            .query("SELECT id FROM type::record('workspace', $workspace_id) WHERE user_id = type::record('user', $user_id);")
            .bind(("workspace_id", workspace_id.clone()))
            .bind(("user_id", user_id.clone()))
            .await
            .map_err(|_| Status::internal("Workspace lookup failed"))?;
        let owned: Vec<serde_json::Value> = owned
            .take(0)
            .map_err(|_| Status::internal("Workspace lookup failed"))?;
        if owned.is_empty() {
            return Err(Status::not_found("Resume not found"));
        }

        let mut upload = self.db.client
            .query("SELECT filename, size_bytes, object_key FROM type::record('resume_upload', $upload_id) WHERE user_id = type::record('user', $user_id) AND status = 'completed';")
            .bind(("upload_id", upload_id.clone()))
            .bind(("user_id", user_id.clone()))
            .await
            .map_err(|_| Status::internal("Upload lookup failed"))?;
        let rows: Vec<serde_json::Value> = upload
            .take(0)
            .map_err(|_| Status::internal("Upload lookup failed"))?;
        let row = rows
            .first()
            .ok_or_else(|| Status::not_found("Resume not found"))?;
        let key = row["object_key"]
            .as_str()
            .filter(|key| key.starts_with("resumes/final/"))
            .ok_or_else(|| Status::failed_precondition("Resume object unavailable"))?;
        let filename = row["filename"]
            .as_str()
            .ok_or_else(|| Status::failed_precondition("Resume filename unavailable"))?;
        let size_bytes = row["size_bytes"]
            .as_u64()
            .filter(|size| (1..=5 * 1024 * 1024).contains(size))
            .ok_or_else(|| Status::failed_precondition("Invalid resume size"))?;

        let resume_id = format!("res_{workspace_id}");
        let mut resume = self.db.client
            .query("SELECT id FROM type::record('resume', $resume_id) WHERE workspace_id = type::record('workspace', $workspace_id) AND source_upload_id = type::record('resume_upload', $upload_id) AND source_object_key = $key;")
            .bind(("resume_id", resume_id))
            .bind(("workspace_id", workspace_id))
            .bind(("upload_id", upload_id))
            .bind(("key", key.to_owned()))
            .await
            .map_err(|_| Status::internal("Resume lookup failed"))?;
        let linked: Vec<serde_json::Value> = resume
            .take(0)
            .map_err(|_| Status::internal("Resume lookup failed"))?;
        if linked.is_empty() {
            return Err(Status::not_found("Resume not found"));
        }

        let url = self.storage.presign_get(key).await.map_err(|error| {
            tracing::error!(error = %error, "Unable to sign private resume download");
            Status::unavailable("Resume download unavailable")
        })?;
        Ok(Response::new(GetResumeDownloadUrlResponse {
            url,
            filename: filename.to_owned(),
            size_bytes,
        }))
    }
}
