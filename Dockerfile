FROM node:22-bookworm-slim AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM node:22-bookworm-slim AS build
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
# rewrites() bakes API_ORIGIN into the standalone routes-manifest at build time
ARG API_ORIGIN=http://api:8000
ENV API_ORIGIN=${API_ORIGIN}
# small servers (1 GB): skip lint/type-check in the image build (next.config.ts)
ENV SKIP_BUILD_CHECKS=1
ENV NEXT_TELEMETRY_DISABLED=1
# public/ may be empty (and then absent from a git checkout); the run stage copies it
RUN mkdir -p public && npm run build

FROM node:22-bookworm-slim AS run
WORKDIR /app
ENV NODE_ENV=production
ENV PORT=3000
ENV HOSTNAME=0.0.0.0
# run as the unprivileged "node" user that ships with the official image
COPY --from=build --chown=node:node /app/.next/standalone ./
COPY --from=build --chown=node:node /app/.next/static ./.next/static
COPY --from=build --chown=node:node /app/public ./public
USER node
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD node -e "fetch('http://127.0.0.1:3000/').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
CMD ["node", "server.js"]
