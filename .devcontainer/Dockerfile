FROM mcr.microsoft.com/devcontainers/python:3.12

# Instalar uv copiándolo de su imagen oficial (Clean Master Style)
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv

# Configurar entorno para uv
ENV UV_LINK_MODE=copy     UV_COMPILE_BYTECODE=1     UV_PYTHON_DOWNLOADS=never     PATH="/root/.local/bin:$PATH"
