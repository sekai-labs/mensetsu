# Build context: repository root (see infra/docker-compose.demo.yml)
FROM oven/bun:1-slim AS builder

WORKDIR /build

ENV NUXT_PUBLIC_DEMO_MODE=true
ENV NUXT_TELEMETRY_DISABLED=1

COPY app/web/package.json app/web/bun.lock ./app/web/
WORKDIR /build/app/web
RUN bun install --frozen-lockfile

WORKDIR /build
COPY contracts/rest/src ./contracts/rest/src
COPY app/web ./app/web

WORKDIR /build/app/web
RUN bun run build

FROM node:22-slim AS runner

WORKDIR /app

ENV NODE_ENV=production
ENV HOST=0.0.0.0
ENV PORT=3000
# Public runtime config is read by server/utils + middleware/demo.ts.
# NUXT_PUBLIC_* overrides work at runtime without a rebuild.
ENV NUXT_PUBLIC_DEMO_MODE=true

COPY --from=builder /build/app/web/.output ./

# Nitro's traced node_modules contains an incomplete `vue` package (only
# package.json/server-renderer, no dist). Replace it with the full package so
# `import 'vue'` from server/index.mjs resolves.
RUN rm -rf /app/server/node_modules/vue
COPY --from=builder /build/app/web/node_modules/vue ./server/node_modules/vue

# Safety net: jsdom (isomorphic-dompurify) lazily requires `undici`, which
# @vercel/nft cannot discover statically. nuxt.config.ts traceInclude pulls it
# in; copying the top-level package guarantees the runtime resolution path
# `/app/server/node_modules/undici` exists.
COPY --from=builder /build/app/web/node_modules/undici ./server/node_modules/undici

EXPOSE 3000

CMD ["node", "server/index.mjs"]
