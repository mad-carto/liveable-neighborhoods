# CONTRIBUTING.md

# Contributing Guidelines

Welcome!\
This document explains the basics of how we collaborate on the
**liveable-neighbourhoods** project.

Our repository follows a simple, modular structure. Please keep changes
inside the correct module:

    orchestration/
    data_ingestion/
    geoprocessing/
    data_modelling/
    visualization/
    docs/

We also keep the hierarchy to a **maximum of 3 folder levels**.

------------------------------------------------------------------------

## Branch Naming (short & simple)

When creating a branch, use:

    module/name/short-description

-   **module** → the part of the repo you're working on\
    (`ingestion`, `geo`, `modelling`, `viz`, `orchestration`, `docs`)\
-   **name** → your first name\
-   **short-description** → brief summary (use hyphens)

### Examples

    ingestion/mads/overturemaps-docker-scripts

Keep it clear and lowercase.

------------------------------------------------------------------------

## How to Contribute

### 1. Create your branch

``` bash
git checkout main
git pull
git checkout -b module/name/short-description
```

### 2. Make changes in the correct module

Stay within the 3-level hierarchy.

### 3. Commit and push

``` bash
git add .
git commit -m "Short message describing the update"
git push -u origin <branch-name>
```

### 4. Open a Pull Request

-   Explain what you changed\
-   Keep PRs focused\
-   Request a review from a teammate

------------------------------------------------------------------------

## General Rules

-   Don't commit credentials or `.env` files\
-   Avoid large files (\>50MB)\
-   Keep code readable and documented\
-   If unsure where something goes, ask in the group chat
