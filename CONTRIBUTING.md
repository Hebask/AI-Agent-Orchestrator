# Contributing

Open an issue for a reproducible bug or a scoped change. Include the failing behavior and the smallest synthetic example that reproduces it.

1. Create a branch from the current default branch.
2. Install the locked dependencies with `uv sync --locked`.
3. Keep the change focused and add a regression test when behavior changes.
4. Run the [local checks](docs/testing.md). Update the API schema and docs if the request or response contract changes.
5. Commit using Conventional Commits, for example `fix: reject unreadable PDFs`. Open a PR with the reason for the change and the checks you ran.

Use generated data in issues, PRs, tests, and screenshots. Uploaded documents, run traces, credentials, and local environment files belong outside Git. Report a credential or security issue privately to the repository owner.

## Releases

The maintainer reviews the changelog and the latest passing checks on the default branch. Tag the reviewed revision with a semantic version such as `v0.1.0` and use the matching changelog entry for GitHub release notes. Document breaking API and configuration changes with migration steps.
