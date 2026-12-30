use std::collections::HashMap;
use std::time::Duration;

use async_trait::async_trait;
use chrono::Utc;
use jsonwebtoken::jwk::JwkSet;
use jsonwebtoken::{decode, decode_header, Algorithm, DecodingKey, Validation};
use reqwest::header::{ACCEPT, CONTENT_TYPE, USER_AGENT};
use reqwest::{Client, Url};
use serde::Deserialize;

use crate::contexts::identity::domain::oauth::{
    normalize_issuer, validate_id_token_claims, IdTokenClaims, OAuthProviderConfig,
    ValidatedIdToken,
};
use crate::shared::error::{AppError, Result};
use crate::shared::ssrf::{build_safe_client, resolve_and_verify_url};

const MAX_RESPONSE_BYTES: usize = 1024 * 1024;
const REQUEST_TIMEOUT_SECONDS: u64 = 10;
const USER_AGENT_VALUE: &str = "mensetsu-oauth/1.0";
const ALLOWED_ID_TOKEN_ALGORITHMS: &[Algorithm] = &[
    Algorithm::RS256,
    Algorithm::RS384,
    Algorithm::RS512,
    Algorithm::ES256,
    Algorithm::ES384,
    Algorithm::EdDSA,
];

/// Validates server-fetched OAuth endpoints against SSRF rules. Kept as a
/// trait so provider configuration logic is testable without live DNS.
#[async_trait]
pub trait EndpointValidator: Send + Sync {
    /// Ensures a server-fetched endpoint URL is safe against SSRF (public
    /// address, allowlist rules) without issuing a logical request.
    ///
    /// # Arguments
    /// * `url` - Endpoint URL to validate.
    ///
    /// # Returns
    /// `Ok(())` when the URL resolves only to permitted addresses.
    ///
    /// # Errors
    /// Returns a forbidden/external error when the URL is unsafe or unresolvable.
    async fn validate_endpoint(&self, url: &str) -> Result<()>;
}

#[derive(Debug, Clone)]
pub struct ResolvedOAuthEndpoints {
    pub authorization_endpoint: String,
    pub token_endpoint: String,
    pub userinfo_endpoint: String,
    pub email_endpoint: Option<String>,
    pub jwks_uri: Option<String>,
    pub issuer: Option<String>,
}

#[derive(Debug, Deserialize)]
struct OidcDiscoveryDocument {
    issuer: String,
    authorization_endpoint: String,
    token_endpoint: String,
    userinfo_endpoint: Option<String>,
    jwks_uri: Option<String>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct TokenEndpointResponse {
    pub access_token: String,
    #[serde(default)]
    pub token_type: Option<String>,
    #[serde(default)]
    pub id_token: Option<String>,
    #[serde(default)]
    pub scope: Option<String>,
}

#[derive(Clone)]
pub struct OAuthHttpClient {
    allowlist: Vec<String>,
}

impl OAuthHttpClient {
    /// Creates a client that only reaches hosts permitted by the SSRF
    /// allowlist.
    ///
    /// # Arguments
    /// * `allowlist` - Extra allowed hosts alongside the always-allowed rules.
    ///
    /// # Returns
    /// A stateless HTTP client wrapper.
    pub fn new(allowlist: Vec<String>) -> Self {
        Self { allowlist }
    }

    /// Builds a reqwest client pinned to the pre-resolved addresses of a host,
    /// preventing DNS-rebinding SSRF.
    ///
    /// # Arguments
    /// * `url` - Target URL whose host is pinned.
    /// * `addresses` - Addresses previously verified for the host.
    ///
    /// # Returns
    /// A client configured with the host-to-address override.
    ///
    /// # Errors
    /// Returns a forbidden error when the URL has no host.
    fn client_for(&self, url: &Url, addresses: &[std::net::SocketAddr]) -> Result<Client> {
        let host = url
            .host_str()
            .ok_or_else(|| AppError::Forbidden("OAuth endpoint has no host".into()))?;
        build_safe_client(host, addresses)
    }

    /// Fetches and parses a JSON document from an SSRF-validated endpoint,
    /// enforcing timeouts, content type, success status, and a size cap.
    ///
    /// # Arguments
    /// * `raw_url` - Endpoint URL to GET.
    ///
    /// # Returns
    /// The parsed JSON body.
    ///
    /// # Errors
    /// Returns external-service errors for unsafe URLs, network failures,
    /// non-success statuses, non-JSON content, oversized bodies, or invalid JSON.
    async fn fetch_json(&self, raw_url: &str) -> Result<serde_json::Value> {
        let (url, addresses) = resolve_and_verify_url(raw_url, true, &self.allowlist).await?;
        let client = self.client_for(&url, &addresses)?;
        let response = client
            .get(url)
            .timeout(Duration::from_secs(REQUEST_TIMEOUT_SECONDS))
            .header(USER_AGENT, USER_AGENT_VALUE)
            .header(ACCEPT, "application/json")
            .send()
            .await
            .map_err(|e| {
                AppError::ExternalService(format!("OAuth endpoint request failed: {e}"))
            })?;

        let status = response.status();
        if !status.is_success() {
            return Err(AppError::ExternalService(format!(
                "OAuth endpoint returned HTTP {}",
                status.as_u16()
            )));
        }
        let content_type = response
            .headers()
            .get(CONTENT_TYPE)
            .and_then(|value| value.to_str().ok())
            .unwrap_or_default()
            .to_ascii_lowercase();
        let body = self.read_limited(response).await?;

        if !content_type.contains("json") {
            return Err(AppError::ExternalService(
                "OAuth endpoint did not return JSON".into(),
            ));
        }
        serde_json::from_slice(&body)
            .map_err(|_| AppError::ExternalService("OAuth endpoint returned invalid JSON".into()))
    }

    /// POSTs an `application/x-www-form-urlencoded` body to an SSRF-validated
    /// URL and parses either a JSON or form-encoded token response.
    ///
    /// # Arguments
    /// * `raw_url` - Token endpoint URL.
    /// * `form` - Form fields to submit.
    /// * `bearer` - Optional bearer token for the request.
    ///
    /// # Returns
    /// The response body as a JSON object.
    ///
    /// # Errors
    /// Returns external-service errors for unsafe URLs, network/invalid issues,
    /// non-success statuses, or unparseable bodies.
    async fn post_form_json(
        &self,
        raw_url: &str,
        form: &[(String, String)],
        bearer: Option<&str>,
    ) -> Result<serde_json::Value> {
        let (url, addresses) = resolve_and_verify_url(raw_url, true, &self.allowlist).await?;
        let client = self.client_for(&url, &addresses)?;
        let mut request = client
            .post(url)
            .timeout(Duration::from_secs(REQUEST_TIMEOUT_SECONDS))
            .header(USER_AGENT, USER_AGENT_VALUE)
            .header(ACCEPT, "application/json")
            .form(form);
        if let Some(token) = bearer {
            request = request.bearer_auth(token);
        }
        let response = request
            .send()
            .await
            .map_err(|e| AppError::ExternalService(format!("OAuth token request failed: {e}")))?;

        let status = response.status();
        if !status.is_success() {
            return Err(AppError::ExternalService(format!(
                "OAuth token endpoint returned HTTP {}",
                status.as_u16()
            )));
        }
        let content_type = response
            .headers()
            .get(CONTENT_TYPE)
            .and_then(|value| value.to_str().ok())
            .unwrap_or_default()
            .to_ascii_lowercase();
        let body = self.read_limited(response).await?;

        if content_type.contains("json") || body.first() == Some(&b'{') {
            serde_json::from_slice(&body)
                .map_err(|_| AppError::ExternalService("OAuth token response was invalid".into()))
        } else if content_type.contains("application/x-www-form-urlencoded") {
            let text = String::from_utf8(body).map_err(|_| {
                AppError::ExternalService("OAuth token response was invalid".into())
            })?;
            let mut map = serde_json::Map::new();
            for (key, value) in parse_form_body(&text)? {
                map.insert(key, serde_json::Value::String(value));
            }
            Ok(serde_json::Value::Object(map))
        } else {
            Err(AppError::ExternalService(
                "OAuth token response was not JSON or form encoded".into(),
            ))
        }
    }

    /// GETs a JSON document with a bearer token from an SSRF-validated URL,
    /// using a caller-supplied Accept header.
    ///
    /// # Arguments
    /// * `raw_url` - Userinfo endpoint URL.
    /// * `access_token` - Provider access token.
    /// * `extra_accept` - Accept header value (GitHub media type or JSON).
    ///
    /// # Returns
    /// The parsed JSON body.
    ///
    /// # Errors
    /// Returns external-service errors for unsafe URLs, network failures,
    /// non-success statuses, or invalid JSON.
    async fn get_userinfo_json(
        &self,
        raw_url: &str,
        access_token: &str,
        extra_accept: &str,
    ) -> Result<serde_json::Value> {
        let (url, addresses) = resolve_and_verify_url(raw_url, true, &self.allowlist).await?;
        let client = self.client_for(&url, &addresses)?;
        let response = client
            .get(url)
            .timeout(Duration::from_secs(REQUEST_TIMEOUT_SECONDS))
            .header(USER_AGENT, USER_AGENT_VALUE)
            .header(ACCEPT, extra_accept)
            .bearer_auth(access_token)
            .send()
            .await
            .map_err(|e| {
                AppError::ExternalService(format!("OAuth userinfo request failed: {e}"))
            })?;

        let status = response.status();
        if !status.is_success() {
            return Err(AppError::ExternalService(format!(
                "OAuth userinfo endpoint returned HTTP {}",
                status.as_u16()
            )));
        }
        let body = self.read_limited(response).await?;
        serde_json::from_slice(&body)
            .map_err(|_| AppError::ExternalService("OAuth userinfo returned invalid JSON".into()))
    }

    /// Reads a response body while enforcing the 1 MiB maximum, rejecting
    /// oversized provider responses to bound memory use. Bytes are consumed
    /// incrementally so an oversized response is abandoned as soon as the cap
    /// is crossed instead of being buffered first.
    ///
    /// # Arguments
    /// * `response` - Reqwest response to consume.
    ///
    /// # Returns
    /// The raw body bytes.
    ///
    /// # Errors
    /// Returns external-service errors when the body cannot be read or exceeds
    /// the maximum size.
    async fn read_limited(&self, mut response: reqwest::Response) -> Result<Vec<u8>> {
        let mut body = Vec::new();
        loop {
            let chunk = response.chunk().await.map_err(|e| {
                AppError::ExternalService(format!("OAuth response read failed: {e}"))
            })?;
            let Some(chunk) = chunk else {
                break;
            };
            if body.len().saturating_add(chunk.len()) > MAX_RESPONSE_BYTES {
                return Err(AppError::ExternalService(
                    "OAuth response exceeded the maximum size".into(),
                ));
            }
            body.extend_from_slice(&chunk);
        }
        Ok(body)
    }

    /// Discovers OIDC metadata from an issuer and re-validates every endpoint
    /// returned by the discovery document. Discovery-supplied URLs are never
    /// trusted merely because the issuer was validated.
    ///
    /// # Arguments
    /// * `issuer` - Configured issuer URL, normalized before use.
    ///
    /// # Returns
    /// Resolved endpoints plus the normalized issuer.
    ///
    /// # Errors
    /// Returns validation for an empty issuer, external errors for unsafe or
    /// mismatched discovery data, and network/parse failures.
    pub async fn discover(&self, issuer: &str) -> Result<ResolvedOAuthEndpoints> {
        let normalized_issuer = normalize_issuer(issuer);
        if normalized_issuer.is_empty() {
            return Err(AppError::Validation("OIDC issuer is required".into()));
        }
        EndpointValidator::validate_endpoint(self, &normalized_issuer).await?;

        let discovery_url = format!("{normalized_issuer}/.well-known/openid-configuration");
        let document: OidcDiscoveryDocument =
            serde_json::from_value(self.fetch_json(&discovery_url).await?).map_err(|_| {
                AppError::ExternalService(
                    "OIDC discovery document is missing required fields".into(),
                )
            })?;

        if normalize_issuer(&document.issuer) != normalized_issuer {
            return Err(AppError::ExternalService(
                "OIDC discovery issuer does not match the configured issuer".into(),
            ));
        }

        let userinfo_endpoint = document.userinfo_endpoint.ok_or_else(|| {
            AppError::ExternalService("OIDC discovery is missing userinfo_endpoint".into())
        })?;
        let jwks_uri = document.jwks_uri.ok_or_else(|| {
            AppError::ExternalService("OIDC discovery is missing jwks_uri".into())
        })?;

        for (name, endpoint) in [
            ("authorization_endpoint", &document.authorization_endpoint),
            ("token_endpoint", &document.token_endpoint),
            ("userinfo_endpoint", &userinfo_endpoint),
            ("jwks_uri", &jwks_uri),
        ] {
            EndpointValidator::validate_endpoint(self, endpoint)
                .await
                .map_err(|error| {
                    AppError::ExternalService(format!(
                        "OIDC discovery returned an unsafe {name}: {error}"
                    ))
                })?;
        }

        Ok(ResolvedOAuthEndpoints {
            authorization_endpoint: document.authorization_endpoint,
            token_endpoint: document.token_endpoint,
            userinfo_endpoint,
            email_endpoint: None,
            jwks_uri: Some(jwks_uri),
            issuer: Some(normalized_issuer),
        })
    }

    /// Resolves the endpoints used for a provider. OIDC providers use live
    /// discovery; manual OAuth2 providers use admin-configured endpoints, all
    /// re-validated against SSRF rules before use.
    ///
    /// # Arguments
    /// * `provider` - Provider configuration to resolve.
    ///
    /// # Returns
    /// Concrete authorization, token, userinfo, email, JWKS, and issuer values.
    ///
    /// # Errors
    /// Returns validation when required endpoints are missing and external
    /// errors when discovery or endpoint validation fails.
    pub async fn resolve_endpoints(
        &self,
        provider: &OAuthProviderConfig,
    ) -> Result<ResolvedOAuthEndpoints> {
        if provider.is_oidc() {
            let issuer = provider
                .issuer
                .as_deref()
                .or_else(|| provider.provider_type.default_issuer())
                .ok_or_else(|| AppError::Validation("OIDC issuer is not configured".into()))?;
            return self.discover(issuer).await;
        }

        let authorization_endpoint = provider
            .authorization_endpoint
            .clone()
            .or_else(|| {
                provider
                    .provider_type
                    .default_authorization_endpoint()
                    .map(str::to_string)
            })
            .ok_or_else(|| AppError::Validation("authorization_endpoint is required".into()))?;
        let token_endpoint = provider
            .token_endpoint
            .clone()
            .or_else(|| {
                provider
                    .provider_type
                    .default_token_endpoint()
                    .map(str::to_string)
            })
            .ok_or_else(|| AppError::Validation("token_endpoint is required".into()))?;
        let userinfo_endpoint = provider
            .userinfo_endpoint
            .clone()
            .or_else(|| {
                provider
                    .provider_type
                    .default_userinfo_endpoint()
                    .map(str::to_string)
            })
            .ok_or_else(|| AppError::Validation("userinfo_endpoint is required".into()))?;
        let email_endpoint = provider.email_endpoint.clone().or_else(|| {
            provider
                .provider_type
                .default_email_endpoint()
                .map(str::to_string)
        });

        for endpoint in [&authorization_endpoint, &token_endpoint, &userinfo_endpoint] {
            EndpointValidator::validate_endpoint(self, endpoint).await?;
        }
        if let Some(email_endpoint) = &email_endpoint {
            EndpointValidator::validate_endpoint(self, email_endpoint).await?;
        }

        Ok(ResolvedOAuthEndpoints {
            authorization_endpoint,
            token_endpoint,
            userinfo_endpoint,
            email_endpoint,
            jwks_uri: provider.jwks_uri.clone(),
            issuer: provider.issuer.clone(),
        })
    }

    /// Exchanges an authorization code for provider tokens using PKCE and the
    /// client secret, surfacing provider `error` responses as external errors.
    ///
    /// # Arguments
    /// * `provider` - Provider config supplying the client id.
    /// * `client_secret` - Decrypted client secret.
    /// * `endpoints` - Resolved token endpoint.
    /// * `code` - Authorization code from the callback.
    /// * `code_verifier` - PKCE verifier matching the original challenge.
    /// * `redirect_uri` - Redirect URI used in the authorization request.
    ///
    /// # Returns
    /// The parsed token response containing at least an access token.
    ///
    /// # Errors
    /// Returns external errors when the provider rejects the exchange, the
    /// response lacks an access token, or the body is malformed.
    pub async fn exchange_code(
        &self,
        provider: &OAuthProviderConfig,
        client_secret: &str,
        endpoints: &ResolvedOAuthEndpoints,
        code: &str,
        code_verifier: &str,
        redirect_uri: &str,
    ) -> Result<TokenEndpointResponse> {
        let form = vec![
            ("grant_type".to_string(), "authorization_code".to_string()),
            ("code".to_string(), code.to_string()),
            ("redirect_uri".to_string(), redirect_uri.to_string()),
            ("client_id".to_string(), provider.client_id.clone()),
            ("client_secret".to_string(), client_secret.to_string()),
            ("code_verifier".to_string(), code_verifier.to_string()),
        ];

        let value = self
            .post_form_json(&endpoints.token_endpoint, &form, None)
            .await?;

        if let Some(error) = value.get("error").and_then(|value| value.as_str()) {
            let code = match error {
                "invalid_grant" => "invalid_grant",
                "invalid_client" => "invalid_client",
                "access_denied" => "access_denied",
                _ => "token_exchange_failed",
            };
            return Err(AppError::ExternalService(format!(
                "OAuth token exchange was rejected ({code})"
            )));
        }

        let value = match value {
            serde_json::Value::Object(map) => serde_json::Value::Object(map),
            _ => {
                return Err(AppError::ExternalService(
                    "OAuth token response was not an object".into(),
                ))
            }
        };
        let response: TokenEndpointResponse = serde_json::from_value(value)
            .map_err(|_| AppError::ExternalService("OAuth token response was invalid".into()))?;
        if response.access_token.trim().is_empty() {
            return Err(AppError::ExternalService(
                "OAuth token response was missing an access token".into(),
            ));
        }
        Ok(response)
    }

    /// Fetches the provider userinfo document, adapting the URL and Accept
    /// header for GitHub and Facebook quirks.
    ///
    /// # Arguments
    /// * `provider` - Provider config determining request shape.
    /// * `endpoints` - Resolved userinfo endpoint.
    /// * `access_token` - Provider access token.
    ///
    /// # Returns
    /// The raw userinfo JSON.
    ///
    /// # Errors
    /// Returns external errors for unsafe URLs, non-success responses, or
    /// invalid JSON.
    pub async fn fetch_userinfo(
        &self,
        provider: &OAuthProviderConfig,
        endpoints: &ResolvedOAuthEndpoints,
        access_token: &str,
    ) -> Result<serde_json::Value> {
        let url = match provider.provider_type {
            crate::contexts::identity::domain::oauth::OAuthProviderType::Facebook => {
                let separator = if endpoints.userinfo_endpoint.contains('?') {
                    '&'
                } else {
                    '?'
                };
                format!(
                    "{}{separator}fields=id,name,email",
                    endpoints.userinfo_endpoint
                )
            }
            _ => endpoints.userinfo_endpoint.clone(),
        };
        let accept = match provider.provider_type {
            crate::contexts::identity::domain::oauth::OAuthProviderType::Github => {
                "application/vnd.github+json"
            }
            _ => "application/json",
        };
        self.get_userinfo_json(&url, access_token, accept).await
    }

    /// Fetches GitHub's email list, including verification flags, for choosing
    /// a verified primary address.
    ///
    /// # Arguments
    /// * `endpoints` - Resolved endpoints including the email endpoint.
    /// * `access_token` - GitHub access token.
    ///
    /// # Returns
    /// The array of email entries.
    ///
    /// # Errors
    /// Returns validation when no email endpoint is configured and external
    /// errors when the response is not an array or the request fails.
    pub async fn fetch_github_emails(
        &self,
        endpoints: &ResolvedOAuthEndpoints,
        access_token: &str,
    ) -> Result<Vec<serde_json::Value>> {
        let endpoint = endpoints.email_endpoint.as_deref().ok_or_else(|| {
            AppError::Validation("GitHub email_endpoint is not configured".into())
        })?;
        let value = self
            .get_userinfo_json(endpoint, access_token, "application/vnd.github+json")
            .await?;
        value
            .as_array()
            .cloned()
            .ok_or_else(|| AppError::ExternalService("GitHub email response was invalid".into()))
    }

    /// Verifies an OIDC ID token against the provider JWKS with an algorithm
    /// allowlist, then validates its issuer, audience, expiry, and nonce claims.
    ///
    /// # Arguments
    /// * `provider` - Provider config supplying issuer and client id.
    /// * `endpoints` - Resolved issuer and JWKS URI.
    /// * `token` - Compact ID token from the token response.
    /// * `expected_nonce` - Nonce bound to the authorization flow.
    ///
    /// # Returns
    /// The validated subject, email, verification flag, and display name.
    ///
    /// # Errors
    /// Returns unauthorized for a bad header/algorithm/signature or failed
    /// claims, and external/validation errors for missing or invalid JWKS.
    pub async fn validate_id_token(
        &self,
        provider: &OAuthProviderConfig,
        endpoints: &ResolvedOAuthEndpoints,
        token: &str,
        expected_nonce: &str,
    ) -> Result<ValidatedIdToken> {
        let issuer = endpoints
            .issuer
            .as_deref()
            .or(provider.issuer.as_deref())
            .ok_or_else(|| AppError::Validation("OIDC issuer is not configured".into()))?;
        let jwks_uri = endpoints
            .jwks_uri
            .as_deref()
            .ok_or_else(|| AppError::Validation("OIDC jwks_uri is not configured".into()))?;

        let header = decode_header(token)
            .map_err(|_| AppError::Unauthorized("OIDC ID token header is invalid".into()))?;
        if !ALLOWED_ID_TOKEN_ALGORITHMS.contains(&header.alg) {
            return Err(AppError::Unauthorized(
                "OIDC ID token uses a disallowed algorithm".into(),
            ));
        }

        let jwks_value = self.fetch_json(jwks_uri).await?;
        let jwks: JwkSet = serde_json::from_value(jwks_value)
            .map_err(|_| AppError::ExternalService("OIDC JWKS was invalid".into()))?;

        let jwk = match header.kid.as_deref() {
            Some(kid) => jwks
                .keys
                .iter()
                .find(|jwk| jwk.common.key_id.as_deref() == Some(kid)),
            None if jwks.keys.len() == 1 => jwks.keys.first(),
            None => None,
        }
        .ok_or_else(|| AppError::Unauthorized("OIDC signing key was not found".into()))?;

        let decoding_key = DecodingKey::from_jwk(jwk)
            .map_err(|_| AppError::Unauthorized("OIDC signing key is invalid".into()))?;
        let mut validation = Validation::new(header.alg);
        validation.set_audience(&[provider.client_id.as_str()]);
        validation.set_issuer(&[issuer]);
        validation.validate_nbf = false;
        validation.leeway = 60;

        let token_data = decode::<IdTokenClaims>(token, &decoding_key, &validation)
            .map_err(|_| AppError::Unauthorized("OIDC ID token verification failed".into()))?;

        validate_id_token_claims(
            &token_data.claims,
            issuer,
            &provider.client_id,
            expected_nonce,
            Utc::now(),
            60,
        )
    }
}

#[async_trait]
impl EndpointValidator for OAuthHttpClient {
    /// Validates an endpoint by resolving it under the SSRF rules and discarding
    /// the result.
    ///
    /// # Arguments
    /// * `url` - Endpoint URL to check.
    ///
    /// # Returns
    /// `Ok(())` when the URL is permitted.
    ///
    /// # Errors
    /// Propagates the SSRF resolver's forbidden/external error.
    async fn validate_endpoint(&self, url: &str) -> Result<()> {
        let _ = resolve_and_verify_url(url, true, &self.allowlist).await?;
        Ok(())
    }
}

/// Parses an `application/x-www-form-urlencoded` body into a map, percent-
/// decoding keys and values.
///
/// # Arguments
/// * `body` - Raw form-encoded response body.
///
/// # Returns
/// The decoded key/value pairs.
///
/// # Errors
/// Returns an external-service error when a component is not valid UTF-8.
fn parse_form_body(body: &str) -> Result<HashMap<String, String>> {
    let mut pairs = HashMap::new();
    for pair in body.split('&') {
        let Some((key, value)) = pair.split_once('=') else {
            continue;
        };
        pairs.insert(percent_decode(key)?, percent_decode(value)?);
    }
    Ok(pairs)
}

/// Converts a single ASCII hex digit to its numeric value.
///
/// # Arguments
/// * `byte` - Candidate digit byte.
///
/// # Returns
/// The value 0-15, or `None` when the byte is not a hex digit.
fn hex_nibble(byte: u8) -> Option<u8> {
    match byte {
        b'0'..=b'9' => Some(byte - b'0'),
        b'a'..=b'f' => Some(byte - b'a' + 10),
        b'A'..=b'F' => Some(byte - b'A' + 10),
        _ => None,
    }
}

/// Decodes percent escapes and `+` as space in a form component. Malformed
/// escapes are preserved literally, while invalid UTF-8 is rejected.
///
/// # Arguments
/// * `raw` - Percent-encoded component.
///
/// # Returns
/// The decoded string.
///
/// # Errors
/// Returns an external-service error when the decoded bytes are not UTF-8.
fn percent_decode(raw: &str) -> Result<String> {
    let bytes = raw.as_bytes();
    let mut output = Vec::with_capacity(bytes.len());
    let mut index = 0;
    while index < bytes.len() {
        match bytes[index] {
            b'+' => {
                output.push(b' ');
                index += 1;
            }
            b'%' if index + 2 < bytes.len() => {
                match (hex_nibble(bytes[index + 1]), hex_nibble(bytes[index + 2])) {
                    (Some(high), Some(low)) => {
                        output.push((high << 4) | low);
                        index += 3;
                    }
                    _ => {
                        output.push(b'%');
                        index += 1;
                    }
                }
            }
            byte => {
                output.push(byte);
                index += 1;
            }
        }
    }
    String::from_utf8(output)
        .map_err(|_| AppError::ExternalService("OAuth token response was invalid".into()))
}

#[cfg(test)]
mod form_encoding_tests {
    use super::{parse_form_body, percent_decode};

    #[test]
    /// Verifies plus signs, percent escapes, and multi-byte UTF-8 decode
    /// correctly.
    fn decodes_plus_percent_escapes_and_utf8() {
        assert_eq!(percent_decode("a+b%20c%2Fd").unwrap(), "a b c/d");
        assert_eq!(percent_decode("caf%C3%A9").unwrap(), "café");
    }

    #[test]
    /// Ensures malformed escapes, including multi-byte input, are preserved
    /// without panicking.
    fn malformed_percent_escape_with_unicode_does_not_panic() {
        assert_eq!(percent_decode("%€x").unwrap(), "%€x");
        assert_eq!(percent_decode("%").unwrap(), "%");
    }

    #[test]
    /// Confirms invalid UTF-8 escapes error while valid form bodies parse.
    fn rejects_decoded_invalid_utf8() {
        assert!(percent_decode("%FF").is_err());
        assert!(parse_form_body("error=%FF").is_err());
        assert_eq!(
            parse_form_body("access_token=abc&token_type=Bearer").unwrap()["access_token"],
            "abc"
        );
    }
}

/// Provider HTTP surface used by the application service. A trait keeps the
/// login/link state machine testable without live provider traffic.
#[async_trait]
pub trait OAuthProviderClient: Send + Sync {
    /// Checks that an endpoint URL is safe to contact (SSRF validation).
    ///
    /// # Arguments
    /// * `url` - Endpoint URL to validate.
    ///
    /// # Returns
    /// `Ok(())` when the URL is permitted.
    ///
    /// # Errors
    /// Returns forbidden/external errors for unsafe or unresolvable URLs.
    async fn validate_endpoint(&self, url: &str) -> Result<()>;
    /// Resolves concrete endpoints for a provider, discovering OIDC metadata as
    /// needed.
    ///
    /// # Arguments
    /// * `provider` - Provider configuration.
    ///
    /// # Returns
    /// The resolved endpoint set.
    ///
    /// # Errors
    /// Returns validation/external errors when endpoints are missing or unsafe.
    async fn resolve_endpoints(
        &self,
        provider: &OAuthProviderConfig,
    ) -> Result<ResolvedOAuthEndpoints>;
    /// Exchanges an authorization code (with PKCE) for provider tokens.
    ///
    /// # Arguments
    /// * `provider` - Provider configuration.
    /// * `client_secret` - Decrypted client secret.
    /// * `endpoints` - Resolved endpoints.
    /// * `code` - Authorization code.
    /// * `code_verifier` - PKCE verifier.
    /// * `redirect_uri` - Redirect URI used in the request.
    ///
    /// # Returns
    /// The token response, including any ID token.
    ///
    /// # Errors
    /// Returns external errors when the exchange fails or the response is bad.
    async fn exchange_code(
        &self,
        provider: &OAuthProviderConfig,
        client_secret: &str,
        endpoints: &ResolvedOAuthEndpoints,
        code: &str,
        code_verifier: &str,
        redirect_uri: &str,
    ) -> Result<TokenEndpointResponse>;
    /// Fetches the provider's userinfo JSON.
    ///
    /// # Arguments
    /// * `provider` - Provider configuration.
    /// * `endpoints` - Resolved endpoints.
    /// * `access_token` - Provider access token.
    ///
    /// # Returns
    /// The raw userinfo JSON.
    ///
    /// # Errors
    /// Returns external errors on request or parse failure.
    async fn fetch_userinfo(
        &self,
        provider: &OAuthProviderConfig,
        endpoints: &ResolvedOAuthEndpoints,
        access_token: &str,
    ) -> Result<serde_json::Value>;
    /// Fetches GitHub's email list with verification flags.
    ///
    /// # Arguments
    /// * `endpoints` - Resolved endpoints including the email endpoint.
    /// * `access_token` - GitHub access token.
    ///
    /// # Returns
    /// The email entry array.
    ///
    /// # Errors
    /// Returns validation/external errors when the endpoint is missing or the
    /// response is invalid.
    async fn fetch_github_emails(
        &self,
        endpoints: &ResolvedOAuthEndpoints,
        access_token: &str,
    ) -> Result<Vec<serde_json::Value>>;
    /// Verifies and validates an OIDC ID token.
    ///
    /// # Arguments
    /// * `provider` - Provider configuration.
    /// * `endpoints` - Resolved issuer/JWKS endpoints.
    /// * `token` - Compact ID token.
    /// * `expected_nonce` - Nonce bound to the flow.
    ///
    /// # Returns
    /// The validated identity claims.
    ///
    /// # Errors
    /// Returns unauthorized/external errors when verification or claims fail.
    async fn validate_id_token(
        &self,
        provider: &OAuthProviderConfig,
        endpoints: &ResolvedOAuthEndpoints,
        token: &str,
        expected_nonce: &str,
    ) -> Result<ValidatedIdToken>;
}

#[async_trait]
impl OAuthProviderClient for OAuthHttpClient {
    /// Delegates endpoint validation to the SSRF-aware [`EndpointValidator`].
    ///
    /// # Arguments
    /// * `url` - Endpoint URL to check.
    ///
    /// # Returns
    /// `Ok(())` when permitted.
    ///
    /// # Errors
    /// Propagates SSRF validation failures.
    async fn validate_endpoint(&self, url: &str) -> Result<()> {
        <Self as EndpointValidator>::validate_endpoint(self, url).await
    }

    /// Delegates to the inherent endpoint-resolution implementation.
    ///
    /// # Arguments
    /// * `provider` - Provider configuration to resolve.
    ///
    /// # Returns
    /// The resolved endpoint set.
    ///
    /// # Errors
    /// Propagates discovery/validation failures.
    async fn resolve_endpoints(
        &self,
        provider: &OAuthProviderConfig,
    ) -> Result<ResolvedOAuthEndpoints> {
        OAuthHttpClient::resolve_endpoints(self, provider).await
    }

    /// Delegates to the inherent code-exchange implementation.
    ///
    /// # Arguments
    /// * `provider` - Provider configuration.
    /// * `client_secret` - Decrypted client secret.
    /// * `endpoints` - Resolved endpoints.
    /// * `code` - Authorization code.
    /// * `code_verifier` - PKCE verifier.
    /// * `redirect_uri` - Redirect URI used in the request.
    ///
    /// # Returns
    /// The parsed token response.
    ///
    /// # Errors
    /// Propagates exchange/parse failures.
    async fn exchange_code(
        &self,
        provider: &OAuthProviderConfig,
        client_secret: &str,
        endpoints: &ResolvedOAuthEndpoints,
        code: &str,
        code_verifier: &str,
        redirect_uri: &str,
    ) -> Result<TokenEndpointResponse> {
        OAuthHttpClient::exchange_code(
            self,
            provider,
            client_secret,
            endpoints,
            code,
            code_verifier,
            redirect_uri,
        )
        .await
    }

    /// Delegates to the inherent userinfo fetch implementation.
    ///
    /// # Arguments
    /// * `provider` - Provider configuration.
    /// * `endpoints` - Resolved endpoints.
    /// * `access_token` - Provider access token.
    ///
    /// # Returns
    /// The raw userinfo JSON.
    ///
    /// # Errors
    /// Propagates request/parse failures.
    async fn fetch_userinfo(
        &self,
        provider: &OAuthProviderConfig,
        endpoints: &ResolvedOAuthEndpoints,
        access_token: &str,
    ) -> Result<serde_json::Value> {
        OAuthHttpClient::fetch_userinfo(self, provider, endpoints, access_token).await
    }

    /// Delegates to the inherent GitHub email-list implementation.
    ///
    /// # Arguments
    /// * `endpoints` - Resolved endpoints.
    /// * `access_token` - GitHub access token.
    ///
    /// # Returns
    /// The email entry array.
    ///
    /// # Errors
    /// Propagates validation/request failures.
    async fn fetch_github_emails(
        &self,
        endpoints: &ResolvedOAuthEndpoints,
        access_token: &str,
    ) -> Result<Vec<serde_json::Value>> {
        OAuthHttpClient::fetch_github_emails(self, endpoints, access_token).await
    }

    /// Delegates to the inherent ID-token validation implementation.
    ///
    /// # Arguments
    /// * `provider` - Provider configuration.
    /// * `endpoints` - Resolved endpoints.
    /// * `token` - Compact ID token.
    /// * `expected_nonce` - Nonce bound to the flow.
    ///
    /// # Returns
    /// The validated identity claims.
    ///
    /// # Errors
    /// Propagates signature/claim validation failures.
    async fn validate_id_token(
        &self,
        provider: &OAuthProviderConfig,
        endpoints: &ResolvedOAuthEndpoints,
        token: &str,
        expected_nonce: &str,
    ) -> Result<ValidatedIdToken> {
        OAuthHttpClient::validate_id_token(self, provider, endpoints, token, expected_nonce).await
    }
}
