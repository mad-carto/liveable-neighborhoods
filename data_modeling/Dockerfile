FROM python:3.12.8-slim

# Install system deps
RUN apt-get update && apt-get install -y git build-essential

# Install Poetry
RUN pip install poetry

# Copy project files
WORKDIR /app
COPY . .

# Install dependencies (dbt should be in pyproject.toml)
RUN poetry install --only main

# Default entrypoint (Airflow will override command)
ENTRYPOINT ["dbt"]
