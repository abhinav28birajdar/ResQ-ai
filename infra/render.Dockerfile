FROM node:26-bookworm-slim AS build
ENV NEXT_TELEMETRY_DISABLED=1 RESQ_HOSTED=1 NEXT_PUBLIC_RESQ_DEMO=1
WORKDIR /opt/resq/apps/web
COPY apps/web/package*.json ./
RUN npm ci --no-audit --no-fund
COPY . /opt/resq
RUN npm run typecheck && npm run build && npm prune --omit=dev --no-audit --no-fund

FROM python:3.12-slim-bookworm
WORKDIR /opt/resq
ENV NODE_ENV=production PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 RESQ_HOSTED=1
COPY --from=build /usr/local/bin/node /usr/local/bin/node
RUN apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 libstdc++6 \
    && rm -rf /var/lib/apt/lists/* \
    && node --version
COPY requirements.txt ./
RUN python -m pip install --disable-pip-version-check --no-cache-dir -r requirements.txt && python -m pip check && useradd -r -u 10001 resq
COPY services/ ./services/
COPY infra/render.py ./infra/render.py
COPY --from=build --chown=resq:resq /opt/resq/apps/web/.next ./apps/web/.next
COPY --from=build /opt/resq/apps/web/node_modules ./apps/web/node_modules
COPY apps/web/public/ ./apps/web/public/
COPY apps/web/package.json apps/web/next.config.mjs ./apps/web/
USER resq
RUN node apps/web/node_modules/next/dist/bin/next --version
EXPOSE 10000
CMD ["python","infra/render.py"]
