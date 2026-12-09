FROM node:24-bookworm-slim AS web
WORKDIR /src
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
WORKDIR /app
COPY backend/requirements.txt backend/requirements.txt
RUN pip install --no-cache-dir -r backend/requirements.txt
COPY backend/ backend/
COPY --from=web /src/out/ frontend/out/
RUN mkdir -p /var/lib/bugnuke && chown 10001:10001 /var/lib/bugnuke && chmod 700 /var/lib/bugnuke
USER 10001
CMD ["sh", "-c", "alembic -c backend/alembic.ini upgrade head && exec uvicorn backend.django_app.asgi:application --host 0.0.0.0 --port 8000 --no-proxy-headers --lifespan off"]
