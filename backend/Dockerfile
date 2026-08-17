FROM python:3.12-slim

WORKDIR /app

# Install uv for fast dependency resolution
RUN pip install --no-cache-dir uv

# Copy dependency manifest first — this layer is cached until pyproject.toml changes
COPY pyproject.toml ./

# Create minimal package stubs so uv can install the editable package
RUN mkdir -p app worker && touch app/__init__.py worker/__init__.py

# Install all dependencies (including dev for tests in CI)
RUN uv pip install --system -e ".[dev]"

# Copy full source
COPY . .

EXPOSE 8000

# Default command — override in docker-compose for worker process
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
