FROM node:24-bookworm-slim AS dependencies
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --omit=dev && npm cache clean --force

FROM node:24-bookworm-slim AS runtime
ENV NODE_ENV=production
ENV PORT=3004
LABEL org.opencontainers.image.title="RecallMind Social Microservice" org.opencontainers.image.version="1.2.1" org.opencontainers.image.description="Social relationships, group chat, and peer teach-back sessions"
WORKDIR /app
COPY --from=dependencies --chown=node:node /app/node_modules ./node_modules
COPY --chown=node:node package.json ./
COPY --chown=node:node src ./src
COPY --chown=node:node scripts/migrate.js ./scripts/migrate.js
COPY --chown=node:node scripts/healthcheck.js ./scripts/healthcheck.js
COPY --chown=node:node sql ./sql
COPY --chown=node:node BACKEND.md ./BACKEND.md
COPY --chown=node:node docs ./docs
USER node
EXPOSE 3004
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 CMD ["node", "scripts/healthcheck.js"]
CMD ["node", "src/server.js"]
