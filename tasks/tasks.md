# Task Breakdown — Bengali TTS (v2.0 Upgrade)

## Task 1: Multi-API Key Pool & Time-Window Rotation (`key_pool.py`)
- **Acceptance Criteria**:
  - Load keys from explicit `api_keys` arg, `GEMINI_API_KEYS` (comma/newline separated), `GEMINI_API_KEY_1..N`, and `GEMINI_API_KEY`, preserving order while deduplicating.
  - Mask keys cleanly in all logs/reprs (`***last4`).
  - Track per-key cooldown (`mark_rate_limited`) and per-key request spacing (`mark_success`).
  - Rotate immediately to any ready key; sleep only `max(0, earliest_ready - now)` when all keys are cooling down.
  - Provide pool stats summary (requests, rate-limit hits per key).

## Task 2: Sentence-Aware Bengali Chunking & Multi-Key Synthesis (`bengali_tts.py`)
- **Acceptance Criteria**:
  - Split paragraphs > `max_chars` along Bengali (`।`) and standard punctuation (`?`, `!`, `.`, `\n`) before hard-splitting.
  - Integrate `ApiKeyPool` into `_synthesize_chunk` and `synthesize_bengali` with cached `genai.Client` per key.
  - Add CLI flags `--keys`, `--cooldown`, `--chunk-delay`, `--max-retries`, `--dry-run`.
  - Keep existing `synthesize_bengali(text, output_path, voice, style, model)` signature 100% backward-compatible.

## Task 3: Test-Driven Verification (`tests/test_key_pool.py`, `tests/test_bengali_tts.py`)
- **Acceptance Criteria**:
  - Unit tests cover key loading, deduplication, masking, immediate 429 rotation, minimal wait calculation when all keys are exhausted, sentence-boundary chunking, WAV stitching, and CLI flags (`--dry-run`, `--keys`).
  - All tests pass with `python -m unittest discover -s tests -v`.

## Task 4: Packaging, CI & Documentation
- **Acceptance Criteria**:
  - `pyproject.toml`, `.github/workflows/ci.yml`, `.env.example`, `README.md`, `status.md` updated and accurate.
  - All Bengali text scripts including `marginal_analysis.txt` committed and pushed cleanly to `main`.
