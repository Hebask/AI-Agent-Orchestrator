# Changelog

## 0.1.0

- Move the FastAPI package into `src/` and lock development and runtime dependencies.
- Validate orchestration outputs and record failures with stable error information.
- Bound PDF ingestion and clean up rejected uploads.
- Keep local runtime data outside Git and add synthetic fixtures for regression tests.
- Add local and Compose setup, pull request checks, and a container smoke test.
