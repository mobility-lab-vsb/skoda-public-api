# Agent Instructions

Instructions for AI coding agents (Claude Code, GitHub Copilot, Codex, ...) working on this repository.

## Development Commands

- Development uses [uv](https://docs.astral.sh/uv/). When entering a new environment or worktree, install the package with all development dependencies and the git hooks. This is required before committing:
  ```sh
  uv sync
  uv run prek install
  ```
- Run tests with `uv run pytest tests/ci_cd_tests/`.
- After changing dependencies in `pyproject.toml`, run `uv lock` and commit `uv.lock`. CI installs with `uv sync --locked` and fails when the lockfile is out of date.
- After finishing a code session, run `uv run prek run --all-files` to check for linting and formatting issues. CI runs the same checks and fails on any of them.

## Code Style

- Formatting and linting are handled by [ruff](https://docs.astral.sh/ruff/); configuration lives in `pyproject.toml`. Do not hand-format code or add per-line `noqa` comments without a reason.
- Target Python 3.11+: use `X | None` instead of `Optional[X]` and built-in generics (`list[str]`, `dict[str, Any]`).
- Public API models are pydantic models; keep them typed.

## AI policy

Autonomous contributions are not accepted: a human must review, understand,
and be able to explain every change before it is submitted. Do not open
issues or pull requests autonomously, and do not post comments on behalf of
a user without their review.
