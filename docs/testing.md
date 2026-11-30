# Testing

Install the locked development dependencies and run the same quality checks as the pull request workflow.

```bash
uv sync --locked
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --cov --cov-report=term-missing --cov-report=xml --cov-report=html
uv build
```

The tests send requests through FastAPI's `TestClient`. They use temporary JSON storage, synthetic PDF inputs, and scripted model responses. The default suite exercises routing, schema validation, upload failure handling, and run inspection without a live model. CI also connects to a disposable MongoDB instance and uploads HTML and XML coverage reports. This release measured 90% coverage with the MongoDB test enabled. Review the per-run artifact for current coverage. [CI runs](https://github.com/Hebask/AI-Agent-Orchestrator/actions/workflows/ci.yml)

To include the storage integration locally, start a disposable MongoDB instance in one terminal and run the following checks in another.

```bash
docker run --rm --tmpfs /data/db:rw,size=1024m -p 127.0.0.1:27018:27017 mongo:8.0
```

```bash
TEST_MONGO_URI=mongodb://127.0.0.1:27018 uv run pytest --cov --cov-report=term-missing
```

The tests check how the service responds to controlled inputs. A representative local demo with Ollama checks the real model connection and gives you a run to inspect. Model quality and retrieval quality require a labeled evaluation.

## Container verification

Run the same build and smoke test locally if Docker is available.

```bash
docker compose config --quiet
docker build -t ai-agent-orchestrator:ci .
bash scripts/check-container.sh ai-agent-orchestrator:ci
```

The smoke test checks that the image starts and serves the liveness endpoint. Use the [Compose demo](../README.md#run-with-docker-compose) to exercise the model and storage services together.

## API schema

After changing a route or model, regenerate the schema files and review their diff.

```bash
uv run python scripts/export_openapi.py
git diff -- openapi.json docs/openapi.yaml
```

The pull request workflow also checks the source tree for accidentally tracked environment files, runtime data, and secrets. [GitHub Actions workflow](../.github/workflows/ci.yml)
