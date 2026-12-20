# Builds the web/ SPA and serves it with Caddy, which also routes /api, /tiles, /admin,
# /static and /healthz to the api service (docs/spec/architecture.md § Shape).
FROM node:24-alpine AS web
# Prefer IPv4: build hosts without IPv6 routing otherwise fail to reach the npm registry.
ENV NODE_OPTIONS=--dns-result-order=ipv4first
RUN corepack enable
WORKDIR /src/web
COPY web/package.json web/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY styles/ /src/styles/
COPY web/ ./
RUN pnpm run build

FROM caddy:2.11.9-alpine
COPY deploy/proxy/Caddyfile /etc/caddy/Caddyfile
COPY --from=web /src/web/dist /srv/web
