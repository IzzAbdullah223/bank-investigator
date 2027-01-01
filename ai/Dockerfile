# The Python API with the agents.
FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /bin/uv
WORKDIR /app
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PATH="/app/.venv/bin:$PATH"

# The packages come first: Docker reuses this step until they change.
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev

# The search model (67 MB) goes into the image, so a new container does not have to download it.
RUN python -c "from fastembed import TextEmbedding; TextEmbedding('BAAI/bge-small-en-v1.5', cache_dir='.models')"

# Only what the API needs. The test answers in evals/ never get into the image.
COPY api.py ./
COPY investigator ./investigator

RUN useradd --system app && chown -R app .models
USER app
EXPOSE 8000
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
