#!/bin/sh
set -e
export MC_CONFIG_DIR=/tmp/minio-client

echo "Configuring MinIO client alias..."
attempt=0
until mc alias set local http://minio:9000 "${AWS_ACCESS_KEY_ID:-minioadmin}" "${AWS_SECRET_ACCESS_KEY:-minioadmin}"; do
  attempt=$((attempt + 1))
  if [ "$attempt" -ge 30 ]; then
    echo "MinIO did not accept credentials after 30 attempts" >&2
    exit 1
  fi
  sleep 2
done

BUCKET_NAME="${S3_BUCKET:-mensetsu-resumes}"
echo "Ensuring private bucket ${BUCKET_NAME} exists..."
mc mb --ignore-existing "local/${BUCKET_NAME}"

echo "Enforcing private access (no anonymous read/download)..."
mc anonymous set none "local/${BUCKET_NAME}"

echo "Ensuring lifecycle rule expires abandoned staging uploads after 1 day..."
STAGING_PREFIX="resumes/staging/"
STAGING_EXPIRE_DAYS=1
if mc ilm rule ls --json "local/${BUCKET_NAME}" 2>/dev/null \
  | jq -e --arg prefix "${STAGING_PREFIX}" --argjson days "${STAGING_EXPIRE_DAYS}" \
      '.config.Rules[]? | select(.Filter.Prefix == $prefix and .Status == "Enabled" and .Expiration.Days == $days)' >/dev/null 2>&1; then
  echo "Lifecycle rule already configured."
else
  # Remove any stale rules for the prefix (e.g. different expiry), then add the desired rule.
  mc ilm rule ls --json "local/${BUCKET_NAME}" 2>/dev/null \
    | jq -r --arg prefix "${STAGING_PREFIX}" '.config.Rules[]? | select(.Filter.Prefix == $prefix) | .ID' 2>/dev/null \
    | while IFS= read -r rule_id; do
        [ -n "${rule_id}" ] && mc ilm rule remove --id "${rule_id}" "local/${BUCKET_NAME}"
      done
  mc ilm rule add --expire-days "${STAGING_EXPIRE_DAYS}" --prefix "${STAGING_PREFIX}" "local/${BUCKET_NAME}"
fi

echo "Private bucket initialized; MinIO CORS is configured at the server origin."
