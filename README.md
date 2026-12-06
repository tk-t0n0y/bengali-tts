# Bengali TTS

[![CI](https://github.com/tk-t0n0y/bengali-tts/actions/workflows/ci.yml/badge.svg)](https://github.com/tk-t0n0y/bengali-tts/actions/workflows/ci.yml)

A modular Python CLI and library for converting Bengali text into natural-sounding WAV audio using the Google Gemini Interactions API (`v1beta`), featuring **multi-API-key rotation** and **cooldown-aware rate-limit utilization**.

## Features

- **Multi-API Key Pool & Zero-Wait Rotation**: Configure multiple Gemini API keys (`GEMINI_API_KEYS`, `GEMINI_API_KEY_1..N`, `GEMINI_API_KEY`, or `--keys`). When one key hits a rate limit (`429`) or per-key spacing window, requests immediately rotate to the next ready key instead of blocking for `62s–65s`.
- **Minimal-Wait Cooldown Scheduling**: If all keys are temporarily cooling down, `ApiKeyPool` sleeps only the exact remaining seconds until the earliest key becomes ready.
- **Bengali-Aware Chunking**: Splits long texts along paragraph boundaries (`\n\n`) and oversized paragraphs along Bengali (`।`) and sentence punctuation (`?`, `!`, `.`) under `3500` characters.
- **Seamless WAV Stitching**: Merges multi-chunk PCM audio frames into a single `.wav` file with automatic parent directory creation.
- **Dry-Run & Safe Logging**: Preview chunk counts and loaded key counts via `--dry-run`; all logs mask API keys (`***last4`).

## Architecture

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
    H -- "200 Audio" --> I["Mark key used (chunk_delay)"]
    H -- "429 RateLimitError" --> J["Mark key cooldown & rotate"]
    J --> C
    I --> K{"More chunks?"}
    K -- Yes --> C
    K -- No --> L["Stitch PCM WAV frames -> output.wav"]
```

For full module boundaries, task specs, and development rules, see [docs/architecture.md](docs/architecture.md), [tasks/tasks.md](tasks/tasks.md), [status.md](status.md), and [.cursorrules](.cursorrules).

## Prerequisites

- Python 3.10+
- One or more Google Gemini API keys

## Installation

1. Clone the repository:

   ```bash
   git clone https://github.com/tk-t0n0y/bengali-tts.git
   cd bengali-tts
   ```

2. Create and activate a virtual environment:

   - **Windows**:
     ```bat
     python -m venv .venv
     .venv\Scripts\activate
     ```
   - **Linux / macOS**:
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     ```

3. Install dependencies (or install as an editable CLI package):

   ```bash
   pip install -r requirements.txt
   ```

4. Configure one or more API keys in `.env`:

   ```bat
   copy .env.example .env
   ```
   ```env
   GEMINI_API_KEYS=key1,key2,key3
   ```

## Usage

### Command Line

Synthesize inline Bengali text:

```bash
python bengali_tts.py --text "বাংলাদেশে আপনাকে স্বাগতম।" --out welcome.wav
```

Synthesize a long Bengali script using multiple API keys from `.env` or `--keys`:

```bash
python bengali_tts.py ^
  --file marginal_analysis.txt ^
  --out marginal_analysis.wav ^
  --keys "AIzaKey1,AIzaKey2,AIzaKey3"
```

Preview chunking and loaded keys without calling the API:

```bash
python bengali_tts.py --file marginal_analysis.txt --dry-run
```

### CLI Options

| Flag | Short | Default | Description |
| :--- | :--- | :--- | :--- |
| `--text` | `-t` | — | Bengali text to convert to speech |
| `--file` | `-f` | — | Path to a UTF-8 text file containing Bengali text |
| `--out` | `-o` | `output.wav` | Output WAV file path |
| `--voice` | `-v` | `Kore` | Gemini TTS voice name |
| `--style` | `-s` | `clear, natural, and expressive Bengali pronunciation` | Speech style instruction |
| `--model` | `-m` | `gemini-3.8-flash-tts` | Gemini TTS model name |
| `--keys` | `-k` | env keys | Comma-separated Gemini API keys |
| `--cooldown` | — | `65.0` | Cooldown seconds after `429 RateLimitError` per key |
| `--chunk-delay` | — | `62.0` | Minimum spacing seconds before reusing the same key |
| `--max-retries` | — | `4` | Max retry rounds per key on rate-limit errors |
| `--max-chars` | — | `3500` | Maximum characters per synthesis chunk |
| `--dry-run` | — | `false` | Inspect chunking and key pool count without calling API |

### Python API

```python
from bengali_tts import synthesize_bengali

output_path = synthesize_bengali(
    text="দক্ষতার ধারণা নিয়ে আজ আমরা আলোচনা করব।",
    output_path="narration.wav",
    voice="Kore",
    api_keys=["key1", "key2"],
)
print(f"Saved audio to: {output_path.resolve()}")
```

## Sample Texts

- `efficiency_idea.txt` & `efficiency_part2.txt` — *দক্ষতার ধারণা (The Idea of Efficiency)*
- `ex_ante_ex_post.txt` & `ex_ante_ex_post_part2.txt` — *এক্স অ্যান্টে এবং এক্স পোস্ট (Ex Ante and Ex Post)*
- `marginal_analysis.txt` — *প্রান্তিক বিশ্লেষণ (Marginal Analysis)* (long-form multi-chunk benchmark text)

## Testing

```bash
python -m unittest discover -s tests -v
```

## Project Structure

```text
bengali-tts/
├── .cursorrules                # AI-assisted engineering & TDD rules
├── .env.example                # Multi-key environment template
├── .github/workflows/ci.yml    # Multi-version Python CI workflow
├── .gitignore                  # Ignores .venv/, .env, __pycache__/, *.wav
├── LICENSE                     # MIT License
├── README.md                   # Documentation & architecture diagram
├── pyproject.toml              # Package metadata & bengali-tts console script
├── requirements.txt            # Runtime dependencies
├── status.md                   # Project tracking & design decisions
├── bengali_tts.py              # Chunking, synthesis orchestration, WAV stitching, CLI
├── key_pool.py                 # Multi-API key discovery & cooldown rotation pool
├── docs/architecture.md        # System architecture & Mermaid flow
├── tasks/tasks.md              # Task breakdown & acceptance criteria
├── tests/
│   ├── test_bengali_tts.py     # Chunking, multi-key failover, WAV stitching, CLI tests
│   └── test_key_pool.py        # Key discovery, masking, and cooldown scheduling tests
└── *.txt                       # Sample Bengali narration scripts
```

## License

This project is licensed under the [MIT License](LICENSE).
