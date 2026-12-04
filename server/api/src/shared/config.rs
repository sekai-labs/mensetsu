use std::env;

#[derive(Clone, Debug)]
pub struct AppConfig {
    pub host: String,
    pub port: u16,
    pub surreal_url: String,
    pub surreal_user: String,
    pub surreal_pass: String,
    pub surreal_ns: String,
    pub surreal_db: String,
    pub intelligence_grpc_url: String,
    pub cors_origins: Vec<String>,
    pub jwt_secret: String,
    pub access_token_ttl_seconds: i64,
    pub refresh_token_ttl_seconds: i64,
    pub encryption_key: String,
    pub internal_service_token: String,
    pub s3_bucket: String,
    pub aws_region: String,
    pub s3_endpoint_internal: Option<String>,
    pub s3_endpoint_public: Option<String>,
    pub api_grpc_bind: String,
    pub prometheus_metrics_token: Option<String>,
    pub allowed_private_hosts: Vec<String>,
    pub oauth_web_callback_url: Option<String>,
    pub oauth_state_ttl_seconds: i64,
    pub oauth_handoff_ttl_seconds: i64,
}

impl AppConfig {
    /// Loads all runtime configuration from environment variables, applying safe
    /// development defaults for optional settings while leaving secrets empty.
    ///
    /// Defaults: `HOST=0.0.0.0`, `PORT=3000`, `SURREAL_URL=ws://127.0.0.1:8000`,
    /// `SURREAL_USER=root`, `SURREAL_PASS=root`, `SURREAL_NS=mensetsu`,
    /// `SURREAL_DB=production`, `INTELLIGENCE_GRPC_ENDPOINT=http://127.0.0.1:50051`,
    /// `CORS_ORIGIN` as a comma-separated list, `ACCESS_TOKEN_TTL_SECONDS=900`,
    /// `REFRESH_TOKEN_TTL_SECONDS=2592000`, `S3_BUCKET=mensetsu-resumes`,
    /// `AWS_REGION=us-east-1`, `API_GRPC_BIND=127.0.0.1:50052`,
    /// `OAUTH_STATE_TTL_SECONDS=600`, `OAUTH_HANDOFF_TTL_SECONDS=60`. Empty or
    /// unset values yield `None` for optional endpoint/token/callback settings and
    /// empty strings for `JWT_SECRET`/`ENCRYPTION_KEY`, which `validate` rejects.
    ///
    /// # Returns
    /// A fully populated configuration; values are not validated here.
    pub fn from_env() -> Self {
        Self {
            host: env::var("HOST").unwrap_or_else(|_| "0.0.0.0".to_string()),
            port: env::var("PORT")
                .ok()
                .and_then(|p| p.parse().ok())
                .unwrap_or(3000),
            surreal_url: env::var("SURREAL_URL")
                .unwrap_or_else(|_| "ws://127.0.0.1:8000".to_string()),
            surreal_user: env::var("SURREAL_USER").unwrap_or_else(|_| "root".to_string()),
            surreal_pass: env::var("SURREAL_PASS").unwrap_or_else(|_| "root".to_string()),
            surreal_ns: env::var("SURREAL_NS").unwrap_or_else(|_| "mensetsu".to_string()),
            surreal_db: env::var("SURREAL_DB").unwrap_or_else(|_| "production".to_string()),
            intelligence_grpc_url: env::var("INTELLIGENCE_GRPC_ENDPOINT")
                .unwrap_or_else(|_| "http://127.0.0.1:50051".to_string()),
            cors_origins: env::var("CORS_ORIGIN")
                .unwrap_or_else(|_| "http://localhost:3000,http://localhost:3001".to_string())
                .split(',')
                .map(|s| s.trim().to_string())
                .collect(),
            jwt_secret: env::var("JWT_SECRET").unwrap_or_default(),
            access_token_ttl_seconds: env::var("ACCESS_TOKEN_TTL_SECONDS")
                .ok()
                .and_then(|v| v.parse().ok())
                .unwrap_or(900),
            refresh_token_ttl_seconds: env::var("REFRESH_TOKEN_TTL_SECONDS")
                .ok()
                .and_then(|v| v.parse().ok())
                .unwrap_or(2_592_000),
            encryption_key: env::var("ENCRYPTION_KEY").unwrap_or_default(),
            internal_service_token: env::var("INTERNAL_SERVICE_TOKEN")
                .map(|t| t.trim().to_string())
                .unwrap_or_default(),
            s3_bucket: env::var("S3_BUCKET").unwrap_or_else(|_| "mensetsu-resumes".to_string()),
            aws_region: env::var("AWS_REGION").unwrap_or_else(|_| "us-east-1".to_string()),
            s3_endpoint_internal: env::var("S3_ENDPOINT_INTERNAL")
                .ok()
                .filter(|s| !s.is_empty()),
            s3_endpoint_public: env::var("S3_ENDPOINT_PUBLIC")
                .ok()
                .filter(|s| !s.is_empty()),
            api_grpc_bind: env::var("API_GRPC_BIND")
                .unwrap_or_else(|_| "127.0.0.1:50052".to_string()),
            prometheus_metrics_token: env::var("PROMETHEUS_METRICS_TOKEN")
                .ok()
                .map(|s| s.trim().to_string())
                .filter(|s| !s.is_empty()),
            allowed_private_hosts: env::var("ALLOWED_PRIVATE_HOSTS")
                .unwrap_or_default()
                .split(',')
                .map(|s| s.trim().to_lowercase())
                .filter(|s| !s.is_empty())
                .collect(),
            oauth_web_callback_url: env::var("OAUTH_WEB_CALLBACK_URL")
                .ok()
                .map(|value| value.trim().to_string())
                .filter(|value| !value.is_empty()),
            oauth_state_ttl_seconds: env::var("OAUTH_STATE_TTL_SECONDS")
                .ok()
                .and_then(|value| value.parse().ok())
                .unwrap_or(600),
            oauth_handoff_ttl_seconds: env::var("OAUTH_HANDOFF_TTL_SECONDS")
                .ok()
                .and_then(|value| value.parse().ok())
                .unwrap_or(60),
        }
    }

    /// Enforces security-critical startup invariants so the process refuses to
    /// run with weak or contradictory configuration.
    ///
    /// `JWT_SECRET` and `ENCRYPTION_KEY` must both be set, at least 32 bytes long,
    /// distinct from each other, and not equal to either historical insecure
    /// fallback value. `INTERNAL_SERVICE_TOKEN` must be non-blank. OAuth state and
    /// handoff TTLs must be positive, and `OAUTH_WEB_CALLBACK_URL`, when present,
    /// must be an absolute HTTP(S) URL with a host and no embedded credentials.
    ///
    /// # Returns
    /// `Ok(())` when every invariant holds.
    ///
    /// # Errors
    /// Returns a human-readable message identifying the first violated invariant.
    pub fn validate(&self) -> Result<(), String> {
        for (name, value) in [
            ("JWT_SECRET", self.jwt_secret.as_str()),
            ("ENCRYPTION_KEY", self.encryption_key.as_str()),
        ] {
            if value.trim().is_empty() {
                return Err(format!("{name} is unset or blank; refusing to start"));
            }
            if value.as_bytes().len() < 32 {
                return Err(format!(
                    "{name} must be at least 32 bytes; refusing to start"
                ));
            }
        }

        let former_fallbacks = [
            "mensetsu_dev_super_secret_jwt_key_at_least_32_bytes!",
            "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
        ];
        if former_fallbacks
            .iter()
            .any(|fallback| self.jwt_secret == *fallback || self.encryption_key == *fallback)
        {
            return Err("A known insecure fallback secret is configured; refusing to start".into());
        }
        if self.jwt_secret == self.encryption_key {
            return Err(
                "JWT_SECRET and ENCRYPTION_KEY must be different; refusing to start".into(),
            );
        }

        if self.internal_service_token.trim().is_empty() {
            return Err("INTERNAL_SERVICE_TOKEN is unset or empty; refusing to start".into());
        }
        if self.oauth_state_ttl_seconds <= 0 || self.oauth_handoff_ttl_seconds <= 0 {
            return Err("OAuth state and handoff TTLs must be positive".into());
        }
        if let Some(callback) = self.oauth_web_callback_url.as_deref() {
            let url = reqwest::Url::parse(callback)
                .map_err(|_| "OAUTH_WEB_CALLBACK_URL must be a valid absolute URL".to_string())?;
            if !matches!(url.scheme(), "http" | "https")
                || url.host_str().is_none()
                || !url.username().is_empty()
                || url.password().is_some()
            {
                return Err(
                    "OAUTH_WEB_CALLBACK_URL must be an HTTP(S) URL without embedded credentials"
                        .into(),
                );
            }
        }
        Ok(())
    }
}

#[cfg(test)]
mod tests {
    use super::AppConfig;

    /// Builds a configuration from the environment, then overrides the secrets and
    /// internal token so validation tests start from known values.
    ///
    /// # Arguments
    /// - `jwt_secret`: JWT signing secret to install.
    /// - `encryption_key`: encryption key to install.
    ///
    /// # Returns
    /// A configuration with the supplied secrets and a fixed non-blank internal token.
    fn config(jwt_secret: &str, encryption_key: &str) -> AppConfig {
        let mut config = AppConfig::from_env();
        config.jwt_secret = jwt_secret.to_string();
        config.encryption_key = encryption_key.to_string();
        config.internal_service_token = "test-internal-token".to_string();
        config
    }

    /// Verifies validation rejects a missing or whitespace-only JWT secret and
    /// encryption key.
    #[test]
    fn validate_rejects_missing_or_blank_secrets() {
        assert!(config("", "distinct-encryption-key-123456789")
            .validate()
            .is_err());
        assert!(config("jwt-secret-value-123456789012345", " \t ")
            .validate()
            .is_err());
    }

    /// Verifies validation rejects any secret shorter than 32 bytes.
    #[test]
    fn validate_rejects_secrets_shorter_than_32_bytes() {
        assert!(config("short", "distinct-encryption-key-123456789")
            .validate()
            .is_err());
        assert!(config("jwt-secret-value-123456789012345", "short")
            .validate()
            .is_err());
    }

    /// Verifies validation rejects the historical insecure fallback secrets in
    /// either the JWT or encryption slot.
    #[test]
    fn validate_rejects_known_fallback_secrets() {
        assert!(config(
            "mensetsu_dev_super_secret_jwt_key_at_least_32_bytes!",
            "different-encryption-secret-value-123456789"
        )
        .validate()
        .is_err());
        assert!(config(
            "different-jwt-secret-value-123456789012",
            "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
        )
        .validate()
        .is_err());
    }

    /// Verifies validation rejects reusing one value for both JWT and encryption secrets.
    #[test]
    fn validate_rejects_reused_secrets() {
        let secret = "same-secret-value-with-at-least-32-bytes";
        assert!(config(secret, secret).validate().is_err());
    }

    /// Verifies distinct 32-byte secrets pass validation and that a blank internal
    /// service token is still rejected.
    #[test]
    fn validate_accepts_distinct_secrets_and_requires_internal_token() {
        assert!(config(
            "a-valid-jwt-secret-value-with-32-bytes",
            "a-valid-encryption-key-with-32-bytes"
        )
        .validate()
        .is_ok());
        let mut missing_token = config(
            "a-valid-jwt-secret-value-with-32-bytes",
            "a-valid-encryption-key-with-32-bytes",
        );
        missing_token.internal_service_token = "  ".to_string();
        assert!(missing_token.validate().is_err());
    }
}
