FROM python:3.12.8-slim

# Install system deps
RUN apt-get update && apt-get install -y git build-essential
RUN pip install poetry

WORKDIR /app
COPY . .

RUN poetry install --only main

ENTRYPOINT ["dbt"]
