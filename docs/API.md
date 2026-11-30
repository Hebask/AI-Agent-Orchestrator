# API reference

The local base URL is `http://127.0.0.1:8000`. Try requests from [Swagger UI](http://127.0.0.1:8000/docs) or use the examples below.

| Method and path | Purpose |
|---|---|
| `GET /health` | Check that the API process is serving requests and see its storage and model configuration. |
| `POST /ask` | Run an orchestration workflow and return a validated response. |
| `POST /files/upload` | Ingest one PDF from the multipart field `file`. |
| `POST /files/upload-multiple` | Ingest PDFs from repeated multipart fields named `files`. |
| `GET /runs/` | List recent runs with optional `user_id` and `limit` query parameters. |
| `GET /runs/{run_id}` | Retrieve a run and its steps by ID. |

`/health` serves liveness data and a configuration snapshot. Make a representative request to verify that storage and the model also work.

## Ask a question

Send a JSON object with a `message` of 1–8,000 characters and an optional `user_id`. The default user ID is `default`.

```bash
curl -fsS http://127.0.0.1:8000/ask \
  -H 'Content-Type: application/json' \
  --data '{"user_id":"demo","message":"Use the calculator tool to compute 17 * 23."}'
```

The example below shows the response shape. A live run generates the ID, and model output can vary.

```json
{
  "reply": "17 × 23 = 391.",
  "agent_path": ["intent", "tool", "final", "safety"],
  "confidence": 0.9,
  "run_id": "00000000-0000-4000-8000-000000000001"
}
```

| Status | Meaning |
|---|---|
| `422` | The request failed schema validation. |
| `502` | Ollama is unavailable or returned invalid model output. |
| `503` | The configured hop budget was exhausted before the workflow could complete. |
| `504` | The model request timed out. |

## Upload PDFs

Pass the same `user_id` as a query parameter when uploading and in the JSON body when asking a question. Each PDF has a default 25 MiB size limit. The batch limit defaults to 10 files. Configure these with `MAX_UPLOAD_BYTES` and `MAX_BATCH_FILES`.

```bash
curl -fsS 'http://127.0.0.1:8000/files/upload?user_id=demo' \
  -F 'file=@demo.pdf'
curl -fsS 'http://127.0.0.1:8000/files/upload-multiple?user_id=demo' \
  -F 'files=@demo.pdf' -F 'files=@demo-notes.pdf'
```

A successful single upload returns `ok`, `file_id`, `filename`, and `chunks`. Batch responses include `ok`, `items`, and `errors`. A batch can contain successful uploads and per-file errors together. Whole-request limit violations return HTTP 413. For individual uploads, unsupported or unreadable PDFs return 400, size limit violations return 413, and generic storage or indexing failures return 503.

## Inspect a run

```bash
curl -fsS 'http://127.0.0.1:8000/runs/?user_id=demo&limit=5'
curl -fsS "http://127.0.0.1:8000/runs/${RUN_ID}"
```

Set `RUN_ID` to the value returned by `/ask`. List responses wrap runs in `items`. Run details expose the workflow `status` and `steps`. Failed runs use an `error_code` when available. An unknown run ID returns 404.

The service is for localhost use with synthetic data. The supplied user ID scopes lookups and does not authenticate callers. [OpenAPI schema](../openapi.json)
