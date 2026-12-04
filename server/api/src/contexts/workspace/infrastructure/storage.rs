use crate::shared::{config::AppConfig, error::AppError};
use aws_config::BehaviorVersion;
use aws_sdk_s3::{config::Region, presigning::PresigningConfig, primitives::ByteStream, Client};
use std::time::Duration;

#[derive(Clone)]
pub struct ResumeObjectStore {
    bucket: String,
    internal_client: Client,
    public_client: Client,
}

impl ResumeObjectStore {
    /// Builds the S3 object store from application configuration.
    ///
    /// The internal client is used for server-side reads/writes; the public client
    /// (or the internal one when no public endpoint is configured) is used for
    /// presigning browser-facing URLs. Custom endpoints force path-style addressing.
    ///
    /// # Arguments
    /// * `config` - Application config with AWS region, bucket, and optional endpoints.
    ///
    /// # Returns
    /// A store bound to the configured bucket and clients.
    ///
    /// # Errors
    /// This function does not currently return errors; the `Result` is kept for
    /// future configuration validation.
    pub async fn from_config(config: &AppConfig) -> Result<Self, AppError> {
        let region = Region::new(config.aws_region.clone());
        let shared_config = aws_config::defaults(BehaviorVersion::latest())
            .region(region.clone())
            .load()
            .await;

        let make_client = |custom_endpoint: Option<&String>| -> Client {
            let mut s3_conf_builder =
                aws_sdk_s3::config::Builder::from(&shared_config).region(region.clone());

            if let Some(endpoint) = custom_endpoint {
                s3_conf_builder = s3_conf_builder
                    .endpoint_url(endpoint)
                    .force_path_style(true);
            }
            Client::from_conf(s3_conf_builder.build())
        };

        let internal_client = make_client(config.s3_endpoint_internal.as_ref());
        let public_client = match &config.s3_endpoint_public {
            Some(_) => make_client(config.s3_endpoint_public.as_ref()),
            None => internal_client.clone(),
        };

        Ok(Self {
            bucket: config.s3_bucket.clone(),
            internal_client,
            public_client,
        })
    }

    /// Creates a short-lived presigned URL for uploading an object with a given content type.
    ///
    /// The URL is signed against the public client and expires after 5 minutes.
    ///
    /// # Arguments
    /// * `key` - Object key within the configured bucket.
    /// * `content_type` - MIME type the upload must declare.
    ///
    /// # Returns
    /// The presigned PUT URL.
    ///
    /// # Errors
    /// Returns `Internal` if the expiry config is invalid, or `ExternalService` if
    /// signing fails.
    pub async fn presign_put(&self, key: &str, content_type: &str) -> Result<String, AppError> {
        let presign_config = PresigningConfig::expires_in(Duration::from_secs(300))
            .map_err(|e| AppError::Internal(format!("Failed to build presign config: {e}")))?;

        let presigned = self
            .public_client
            .put_object()
            .bucket(&self.bucket)
            .key(key)
            .content_type(content_type)
            .presigned(presign_config)
            .await
            .map_err(|e| {
                AppError::ExternalService(format!("Failed to presign PUT request: {e}"))
            })?;

        Ok(presigned.uri().to_string())
    }

    /// Creates a short-lived presigned URL for downloading an object.
    ///
    /// The URL is signed against the internal client and expires after 5 minutes.
    ///
    /// # Arguments
    /// * `key` - Object key within the configured bucket.
    ///
    /// # Returns
    /// The presigned GET URL.
    ///
    /// # Errors
    /// Returns `Internal` if the expiry config is invalid, or `ExternalService` if
    /// signing fails.
    pub async fn presign_get(&self, key: &str) -> Result<String, AppError> {
        let presign_config = PresigningConfig::expires_in(Duration::from_secs(300))
            .map_err(|e| AppError::Internal(format!("Failed to build presign config: {e}")))?;

        let presigned = self
            .internal_client
            .get_object()
            .bucket(&self.bucket)
            .key(key)
            .presigned(presign_config)
            .await
            .map_err(|e| {
                AppError::ExternalService(format!("Failed to presign GET request: {e}"))
            })?;

        Ok(presigned.uri().to_string())
    }

    /// Reads an object's size and content type without downloading its body.
    ///
    /// # Arguments
    /// * `key` - Object key within the configured bucket.
    ///
    /// # Returns
    /// A `(size_bytes, content_type)` pair; size defaults to 0 and content type to
    /// `None` when S3 omits them.
    ///
    /// # Errors
    /// Returns `NotFound` when the object does not exist, and `ExternalService` for
    /// other S3 failures.
    pub async fn head(&self, key: &str) -> Result<(u64, Option<String>), AppError> {
        let resp = self
            .internal_client
            .head_object()
            .bucket(&self.bucket)
            .key(key)
            .send()
            .await
            .map_err(|e| match e.into_service_error() {
                err if err.is_not_found() => AppError::NotFound(format!("Object not found: {key}")),
                err => AppError::ExternalService(format!("Failed to head object {key}: {err}")),
            })?;

        let size = resp.content_length().unwrap_or(0) as u64;
        let content_type = resp.content_type().map(|s| s.to_string());
        Ok((size, content_type))
    }
    /// Opens a streaming download for a PDF object.
    ///
    /// # Arguments
    /// * `key` - Object key within the configured bucket.
    ///
    /// # Returns
    /// A byte stream for the object body, suitable for streaming to a client.
    ///
    /// # Errors
    /// Returns `ExternalService` when the object cannot be opened.
    pub async fn get_pdf_stream(&self, key: &str) -> Result<ByteStream, AppError> {
        let response = self
            .internal_client
            .get_object()
            .bucket(&self.bucket)
            .key(key)
            .send()
            .await
            .map_err(|error| {
                AppError::ExternalService(format!("Failed to get object {key}: {error}"))
            })?;
        Ok(response.body)
    }

    /// Downloads the first `len` bytes of an object using an HTTP range request.
    ///
    /// Useful for validating PDF magic bytes without fetching the whole file.
    ///
    /// # Arguments
    /// * `key` - Object key within the configured bucket.
    /// * `len` - Number of leading bytes to read; `0` returns an empty vector.
    ///
    /// # Returns
    /// The requested prefix bytes (may be shorter if the object is smaller).
    ///
    /// # Errors
    /// Returns `ExternalService` when the range request or stream read fails.
    pub async fn get_prefix(&self, key: &str, len: u64) -> Result<Vec<u8>, AppError> {
        if len == 0 {
            return Ok(Vec::new());
        }
        let range = format!("bytes=0-{}", len - 1);
        let resp = self
            .internal_client
            .get_object()
            .bucket(&self.bucket)
            .key(key)
            .range(range)
            .send()
            .await
            .map_err(|e| {
                AppError::ExternalService(format!("Failed to get prefix for {key}: {e}"))
            })?;

        let data = resp.body.collect().await.map_err(|e| {
            AppError::ExternalService(format!("Failed to read stream for {key}: {e}"))
        })?;

        Ok(data.to_vec())
    }

    /// Copies an object within the same bucket.
    ///
    /// # Arguments
    /// * `from` - Source object key.
    /// * `to` - Destination object key.
    ///
    /// # Returns
    /// `Ok(())` when the copy succeeds.
    ///
    /// # Errors
    /// Returns `ExternalService` when S3 rejects the copy.
    pub async fn copy(&self, from: &str, to: &str) -> Result<(), AppError> {
        let copy_source = format!("{}/{}", self.bucket, from);
        self.internal_client
            .copy_object()
            .bucket(&self.bucket)
            .copy_source(copy_source)
            .key(to)
            .send()
            .await
            .map_err(|e| {
                AppError::ExternalService(format!("Failed to copy {from} to {to}: {e}"))
            })?;

        Ok(())
    }

    /// Deletes an object.
    ///
    /// # Arguments
    /// * `key` - Object key within the configured bucket.
    ///
    /// # Returns
    /// `Ok(())` when S3 acknowledges the delete.
    ///
    /// # Errors
    /// Returns `ExternalService` when the delete request fails.
    pub async fn delete(&self, key: &str) -> Result<(), AppError> {
        self.internal_client
            .delete_object()
            .bucket(&self.bucket)
            .key(key)
            .send()
            .await
            .map_err(|e| AppError::ExternalService(format!("Failed to delete {key}: {e}")))?;

        Ok(())
    }

    /// Uploads raw PDF bytes to an object key.
    ///
    /// # Arguments
    /// * `key` - Destination object key.
    /// * `bytes` - Complete PDF payload to store.
    ///
    /// # Returns
    /// `Ok(())` when the upload succeeds.
    ///
    /// # Errors
    /// Returns `ExternalService` when S3 rejects the upload.
    pub async fn put_pdf_bytes(&self, key: &str, bytes: Vec<u8>) -> Result<(), AppError> {
        self.internal_client
            .put_object()
            .bucket(&self.bucket)
            .key(key)
            .content_type("application/pdf")
            .body(ByteStream::from(bytes))
            .send()
            .await
            .map_err(|e| AppError::ExternalService(format!("Failed to put object {key}: {e}")))?;

        Ok(())
    }
}
