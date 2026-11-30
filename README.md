# AI Agent Orchestrator

[![CI](https://github.com/Hebask/AI-Agent-Orchestrator/actions/workflows/ci.yml/badge.svg)](https://github.com/Hebask/AI-Agent-Orchestrator/actions/workflows/ci.yml) [![Verified coverage baseline 90%](https://img.shields.io/badge/coverage_baseline-90%25-forestgreen)](docs/testing.md)

A FastAPI service for routing a chat request through local Ollama models, PDF retrieval, or a small set of tools. Each response includes a run ID and the steps taken, so you can inspect how the service reached an answer.

## Features

- Classify intent and run optional retrieval or tool steps within a configurable hop limit.
- Upload text PDFs individually or in batches. The service chunks extracted text and searches it along with prior chat using lexical matching.
- Validate model responses before returning structured JSON. Inspect completed or failed runs through the API.
- Use local JSON storage to explore the workflow or MongoDB to run the container stack. Raw PDFs stay on disk in either mode.

## Architecture

```mermaid
flowchart LR
    Client[API client] --> API[FastAPI]
    API --> Routing[Orchestrator]
    Routing --> Intent[Intent]
    Intent -->|when needed| Retrieve[Lexical retrieval]
    Intent -->|when needed| Tool[Calculator or clock]
    Intent -->|direct question| Final[Draft response]
    Retrieve --> Final
    Tool --> Final
    Final --> Safety[Safety check]
    Safety --> Response[Structured response and run ID]
    Routing -.-> Store[(MongoDB or local JSON)]
    Retrieve -.-> Store
    API --> Upload[PDF extraction and chunking]
    Upload --> Store
    Upload --> Files[(Local PDF storage)]
    Intent -.-> Ollama[Ollama]
    Tool -.-> Ollama
    Final -.-> Ollama
```

**Stack** · Python 3.12, FastAPI, Pydantic Settings, Ollama, MongoDB or JSON storage, and pypdf. [Architecture notes](docs/architecture.md)

## Run locally

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Ollama](https://ollama.com/download). Start the Ollama server if it is not already running, then pull the default chat model.

```bash
ollama pull qwen2.5:7b
cp .env.example .env
uv sync --locked
uv run uvicorn app.main:app --host 127.0.0.1
```

The example configuration uses JSON storage in `storage/` and disables ingestion embeddings. For MongoDB mode, set `REQUIRE_MONGO=true` and provide `MONGO_URI` in your local environment. To store embeddings during ingestion, pull `nomic-embed-text` and set `ENABLE_EMBEDDINGS=true`. Search remains lexical.

### Run with Docker Compose

From the repository root, start the application, MongoDB, and Ollama. The first model download can take a few minutes and requires enough disk space and memory for the chosen model.

```bash
docker compose up -d --build
docker compose exec ollama ollama pull qwen2.5:7b
docker compose exec ollama ollama pull nomic-embed-text
curl -fsS http://127.0.0.1:8000/health
```

The Compose stack is a local demo. Run `docker compose down` to stop it. Use a dedicated test stack and synthetic data while exploring.

## Demo

The local `GET /health` endpoint reports that the API process is running and shows the active storage mode.

![Health response from a local run](docs/images/local-health.png)

Open the [interactive API docs](http://127.0.0.1:8000/docs), then run a calculator request.

```bash
curl -fsS http://127.0.0.1:8000/ask \
  -H 'Content-Type: application/json' \
  --data '{"user_id":"demo","message":"Use the calculator tool to compute 17 * 23."}'
```

A successful result contains `reply`, `agent_path`, `confidence`, and `run_id`. If the model chooses the calculator, `agent_path` includes `tool`. Open `GET /runs/{run_id}` in the interactive docs and paste the returned ID to inspect the steps.

To try retrieval, save a text PDF named `demo.pdf` with a fictional fact such as “The demo greenhouse opens at 09:00.” Upload it, then ask a question using the same `user_id`.

```bash
curl -fsS 'http://127.0.0.1:8000/files/upload?user_id=demo' \
  -F 'file=@demo.pdf'
curl -fsS http://127.0.0.1:8000/ask \
  -H 'Content-Type: application/json' \
  --data '{"user_id":"demo","message":"According to the demo PDF, when does the greenhouse open?"}'
```

Watch for `retrieval` in the run. The model decides whether to retrieve on a live request, so its wording and route can vary. [API reference](docs/API.md) · [OpenAPI schema](openapi.json)

## Limits and roadmap

- Uploaded PDFs, extracted text, chat messages, and run traces persist in local storage or MongoDB. The API currently trusts the supplied `user_id`. Keep the service bound to localhost and use synthetic inputs until authentication, authorization, and retention controls are in place.
- PDFs need an embedded text layer. OCR, layout-aware extraction, and semantic search are outside the current ingestion and retrieval flow.
- A run confidence value comes from the model. Benchmark calibration and retrieval quality before using it to drive a decision.
- JSON mode is intended for one local process. MongoDB is available for testing a separate persistence service. A per-process rate limit covers chat and upload requests. A deployed service would also need shared ingress rate limits.

## Development

Source lives in `src/app`. Tests cover request, response, and storage behavior using temporary data and scripted model responses. [Run the checks](docs/testing.md) · [Contribute](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [Apache 2.0 license](LICENSE)
