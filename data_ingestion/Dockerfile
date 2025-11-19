FROM python:3.12.8-slim

ARG DEBIAN_FRONTEND=noninteractive

ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY gcs_utils gcs_utils
COPY open_meteo.py ./
COPY Berlin_h3_res7_centroids.csv ./
COPY OpenAQBbox.py ./

COPY pyproject.toml poetry.lock ./

RUN pip3 install --upgrade --no-cache-dir pip && pip3 install poetry && poetry install --only main
