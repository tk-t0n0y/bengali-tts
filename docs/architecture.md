# Architecture — Bengali TTS

## System Overview

`bengali-tts` converts short and long-form Bengali text into single continuous `.wav` audio files using the Google Gemini Interactions API (`v1beta`). To eliminate Free Tier single-key throughput bottlenecks (`62s–65s` waits per chunk), it uses a cooldown-aware **Multi-API Key Pool** (`ApiKeyPool`) that rotates across multiple Gemini API keys in real time.

## Module Boundaries

| Module | Responsibility |
| :--- | :--- |
| `key_pool.py` | Loads keys (`GEMINI_API_KEYS`, `GEMINI_API_KEY_1..N`, `GEMINI_API_KEY`), deduplicates & masks keys, tracks per-key cooldowns/spacing, selects the next ready key, and computes minimal wait time when all keys are cooling down. |
| `bengali_tts.py` | Normalizes and chunks Bengali text (`_chunk_text`, sentence-aware splitting for >3500 char paragraphs), orchestrates synthesis retries & key rotation (`_synthesize_chunk`), stitches PCM WAV frames (`synthesize_bengali`), and exposes the CLI (`main`). |
| `tests/` | Deterministic unit tests using injected clocks, sleepers, and mocked Gemini clients. |

## Data Flow & Multi-Key Rotation

```mermaid
flowchart TD
    A["Input Text / UTF-8 File"] --> B["_chunk_text (max_chars=3500)"]
    B --> C["ApiKeyPool.acquire()"]
    C --> D{"Ready key available?"}
    D -- Yes --> E["Select least-recently-used ready key"]
    D -- No --> F["Sleep exact remaining cooldown of earliest key"]
    F --> E
    E --> G["Gemini Interactions API (v1beta)"]
    G --> H{"Response OK?"}
    H -- "200 Audio" --> I["Mark key used (spacing window)"]
    H -- "429 RateLimitError" --> J["Mark key cooldown (65s) & rotate"]
    J --> C
    I --> K{"More chunks?"}
    K -- Yes --> C
    K -- No --> L["Stitch PCM WAV frames -> output.wav"]
```

## Rate-Limit Time Utilization

- **Single-key behavior**: waits `chunk_delay` (`62s`) between chunks or `cooldown` (`65s`) on `429`.
- **Multi-key behavior**: if `N` keys are configured, chunks `1..N` dispatch sequentially across keys `1..N` with **zero inter-chunk sleep**, and a `429` on any key immediately rotates to the next ready key instead of blocking the pipeline.
