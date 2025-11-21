FROM python:3.12.8-slim

ARG DEBIAN_FRONTEND=noninteractive

ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY aq_geoprocess aq_geoprocess
COPY AQ_geoprocessing.py ./

COPY pyproject.toml poetry.lock ./

RUN pip3 install --upgrade --no-cache-dir pip
RUN pip3 install poetry
RUN poetry install --only main
