FROM python:3.12-slim

# OS dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libgeos-dev \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# Work at /app (NOT /app/app)
WORKDIR /app

# Copy Poetry configuration
COPY pyproject.toml poetry.lock* ./

# Install Poetry
RUN pip install --no-cache-dir poetry && \
    poetry config virtualenvs.create false

# Install dependencies only (do NOT install the project itself)
RUN poetry install --without dev --no-root --no-interaction --no-ansi

# Copy the full application
COPY . .

# Cloud Run port
EXPOSE 8080

# Run Streamlit
CMD ["streamlit", "run", "app/main.py", "--server.port=8080", "--server.address=0.0.0.0"]
