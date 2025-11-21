FROM python:3.12.8-slim

ARG DEBIAN_FRONTEND=noninteractive

ENV PYTHONUNBUFFERED=1

ENV DBT_DIR=/app/liveable_neighbourhoods
ENV DBT_TARGET_DIR=$DBT_DIR/target
ENV DBT_PROFILES_DIR=$DBT_DIR
ENV DBT_VERSION=1.9.1
ENV GCP_PROJECT=liveable-neighbourhoods

# Install system deps
RUN apt-get update && apt-get install -y git build-essential
RUN pip install poetry

WORKDIR /app
COPY liveable_neighbourhoods liveable_neighbourhoods

# For dev
# COPY service_account.json /app/.gcp_keys/service_account.json
# End dev

COPY pyproject.toml poetry.lock ./


RUN poetry install --only main
RUN cd liveable_neighbourhoods && poetry run dbt deps
