# Project Status — Bengali TTS

**Current Version**: `2.0.0`
**Branch**: `main` (`https://github.com/tk-t0n0y/bengali-tts`)

## Completed Milestones
- **v1.0.0**: Initial `bengali_tts.py` CLI/library with paragraph chunking (`3500` chars), Gemini Interactions API (`v1beta`), WAV frame stitching, and MIT license + README.
- **v2.0.0**:
  - Added `.cursorrules`, `docs/architecture.md`, `tasks/tasks.md`, and `status.md` following structured AI-assisted development workflow.
  - Implemented `key_pool.py` (`ApiKeyPool`, `load_api_keys`, `mask_api_key`) for multi-key discovery, immediate `429` failover, and minimal-wait cooldown scheduling.
  - Upgraded `bengali_tts.py` with Bengali sentence-aware chunk splitting (`।`), `ApiKeyPool` integration, client caching, `--keys`, `--cooldown`, `--chunk-delay`, `--max-retries`, `--max-chars`, and `--dry-run`.
  - Added `pyproject.toml`, `.github/workflows/ci.yml` (Python `3.10`–`3.12`), and full unit test coverage in `tests/test_key_pool.py` & `tests/test_bengali_tts.py`.
