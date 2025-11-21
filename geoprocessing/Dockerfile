FROM python:3.12.8-slim

ARG DEBIAN_FRONTEND=noninteractive

ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY aq_geoprocess aq_geoprocess
COPY AQ_geoprocessing.py ./

COPY pyproject.toml poetry.lock ./

RUN apt-get update && apt-get install -y \
    build-essential \
    gcc \
    && rm -rf /var/lib/apt/lists/*

RUN pip3 install --upgrade --no-cache-dir pip && pip3 install poetry && poetry install --only main
