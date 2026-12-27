# Mensetsu Helm Chart

Kubernetes deployment chart for [Mensetsu](https://codeberg.org/sekai-labs/mensetsu), an evidence-backed AI interview preparation workspace.

## Prerequisites

- Kubernetes 1.26+
- Helm 3.12+
- A default `StorageClass` (or disable persistence in `values.yaml`)

## Install from OCI Registry

```bash
helm install mensetsu oci://ghcr.io/sekai-labs/charts/mensetsu \
  --namespace mensetsu --create-namespace \
  --set secrets.llmOpenaiApiKey="sk-..."
```

## Components

- **api**: Rust Axum HTTP + gRPC core backend
- **intelligence**: Python gRPC research & orchestration server
- **worker**: Python background research & graph assembly worker
- **retrieval**: Local ONNX + SurrealDB BM25 hybrid retrieval service
- **tutor**: Isolated gRPC tutor & study chat service
- **web**: Nuxt 3 workspace frontend
- **landing**: Astro landing & documentation site
- **surrealdb**, **redis**, **searxng**, **minio**: Backing state, cache, search, and object storage

## Configuration

Provide an existing Secret via `secrets.existingSecret` or supply `secrets.*` values directly. Any unset `jwtSecret`, `encryptionKey`, `internalServiceToken`, or `searxngSecret` is auto-generated on install.
