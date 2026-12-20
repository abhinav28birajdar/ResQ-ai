FROM node:26-bookworm-slim AS build
WORKDIR /opt/resq/apps/web
ENV NEXT_TELEMETRY_DISABLED=1
COPY apps/web/package.json apps/web/package-lock.json ./
RUN npm ci --no-fund --no-audit
COPY . /opt/resq
RUN npm run typecheck && npm run build && npm prune --omit=dev --no-fund --no-audit

FROM node:26-bookworm-slim
ENV NEXT_TELEMETRY_DISABLED=1 NODE_ENV=production
WORKDIR /opt/resq/apps/web
COPY --from=build --chown=node:node /opt/resq/apps/web/.next ./.next
COPY --from=build --chown=node:node /opt/resq/apps/web/public ./public
COPY --from=build --chown=node:node /opt/resq/apps/web/node_modules ./node_modules
COPY --from=build --chown=node:node /opt/resq/apps/web/package.json /opt/resq/apps/web/next.config.mjs ./
USER node
EXPOSE 3000
CMD ["node","node_modules/next/dist/bin/next","start","--hostname","0.0.0.0","--port","3000"]
