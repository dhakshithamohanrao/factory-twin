FROM node:24-alpine AS dashboard
WORKDIR /app
COPY dashboard/package.json dashboard/package-lock.json ./
RUN npm ci
COPY dashboard/ ./
RUN npm run build

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --locked --no-dev --extra agent --no-install-project
COPY src ./src
COPY configs ./configs
COPY passports ./passports
RUN uv sync --locked --no-dev --extra agent
COPY --from=dashboard /app/dist ./dashboard/dist
RUN useradd --system twin
USER twin
ENV PATH="/app/.venv/bin:$PATH" MPLCONFIGDIR=/tmp
ENTRYPOINT ["factory-twin"]
