# Architecture

The service exposes HTTP routes for chat, upload, and run inspection. The route layer validates inputs and uses the service layer for orchestration and ingestion. The service layer accesses a common persistence interface.

## Request routing

1. The intent agent asks Ollama to classify the request and identify whether to use a tool or retrieve context.
2. The optional retrieval step searches text from documents and earlier chat for the supplied user ID. The optional tool step chooses from the registered calculator and clock.
3. The response builder gives Ollama the request and any available tool result or evidence. It validates the response and sends the draft to a final safety step before the HTTP response is released.
4. The orchestrator enforces a hop limit and records the path and outcome. Malformed model output, upstream timeouts, and exhausted budgets have explicit errors.

The model chooses when to use a tool. The Python registry limits the operations it can select. The safety step is a small rule set for the demo and needs more work before exposure to untrusted users.

## PDF ingestion

The upload route enforces file and request bounds. It saves a PDF to disk, extracts the document's text with pypdf, and stores bounded chunks through the configured repository. Raw files for successful uploads persist under `STORAGE_DIR/files/`.

Ingestion can optionally store an embedding for each chunk. The current search path ranks matches by terms in the request. To introduce semantic ranking, add query embeddings and a measured comparison against the lexical baseline.

## Persistence

| Store | Contents |
|---|---|
| Local JSON | Files and chunks, chat messages, and runs beneath `STORAGE_DIR`. Suitable for a local demonstration. |
| MongoDB | The same logical file, chunk, chat, and run records in collections. Raw PDF bytes still live on disk. |

A run records an ID, a processing status, and step outputs. Treat it as application data. It can include user input and retrieved context. Operational logs should contain request-level metadata only.

## Source layout

- `src/app/api/` provides the HTTP routes and response models.
- `src/app/services/` owns the orchestration, ingestion, chat, and search flows.
- `src/app/agents/` handles workflow steps and model response validation.
- `src/app/repositories/` implements persistence for MongoDB and JSON.
- `src/app/core/` owns configuration and clients for Ollama and storage.
- `src/app/tools/` defines the callable tools.
