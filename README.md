# Bengali TTS

A lightweight Python CLI and library for converting Bengali text into natural-sounding WAV audio using the Google Gemini Interactions API (`v1beta`).

## Features

- **Natural Bengali Pronunciation**: Uses Gemini TTS (`gemini-3.8-flash-tts` by default) with configurable voice and style instructions.
- **Automatic Paragraph Chunking**: Splits long Bengali documents along paragraph boundaries (`\n\n`) under a `3500`-character limit (`_chunk_text`).
- **Seamless Multi-Chunk WAV Stitching**: Merges multiple synthesized chunks into a single continuous `.wav` file using Python's built-in `wave` module.
- **Rate-Limit Resilience**: Automatically retries `RateLimitError` responses (up to `4` attempts with `65s` backoff) and spaces multi-chunk requests by `62s` to stay within Free Tier TPM limits.
- **CLI & Python API**: Run directly from the terminal (`--text`, `--file`, or interactive prompt) or import `synthesize_bengali()` in Python scripts.

## Prerequisites

- Python 3.10+
- A Google Gemini API key (`GEMINI_API_KEY`)

## Installation

1. Clone the repository:

   ```bash
   git clone https://github.com/tk-t0n0y/bengali-tts.git
   cd bengali-tts
   ```

2. Create and activate a virtual environment:

   - **Windows (Command Prompt / PowerShell)**:
     ```bat
     python -m venv .venv
     .venv\Scripts\activate
     ```
   - **Linux / macOS**:
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     ```

3. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

4. Configure your API key:

   - **Windows**:
     ```bat
     copy .env.example .env
     ```
   - **Linux / macOS**:
     ```bash
     cp .env.example .env
     ```
   Then edit `.env` and set `GEMINI_API_KEY`.

## Usage

### Command Line

Synthesize inline Bengali text:

```bash
python bengali_tts.py --text "বাংলাদেশে আপনাকে স্বাগতম।" --out welcome.wav
```

Synthesize from a UTF-8 `.txt` file:

```bash
python bengali_tts.py --file efficiency_idea.txt --out efficiency_idea.wav
```

Customize voice, style, and model:

```bash
python bengali_tts.py ^
  --file ex_ante_ex_post.txt ^
  --out ex_ante_ex_post.wav ^
  --voice Kore ^
  --style "calm, clear, academic Bengali narration" ^
  --model gemini-3.8-flash-tts
```

Interactive mode (prompts for Bengali text when neither `--text` nor `--file` is passed):

```bash
python bengali_tts.py --out output.wav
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

### Python API

```python
from bengali_tts import synthesize_bengali

output_path = synthesize_bengali(
    text="দক্ষতার ধারণা নিয়ে আজ আমরা আলোচনা করব।",
    output_path="narration.wav",
    voice="Kore",
    style="clear, natural, and expressive Bengali pronunciation",
    model="gemini-3.8-flash-tts",
)
print(f"Saved audio to: {output_path.resolve()}")
```

## Sample Texts

The repository includes sample Bengali narration scripts ready to test with `--file`:

- `efficiency_idea.txt` & `efficiency_part2.txt` — *দক্ষতার ধারণা (The Idea of Efficiency)*
- `ex_ante_ex_post.txt` & `ex_ante_ex_post_part2.txt` — *এক্স অ্যান্টে এবং এক্স পোস্ট (Ex Ante and Ex Post)*

## Testing

Run the unit test suite (uses mocks, no live API calls required):

```bash
python -m unittest discover -s tests -v
```

## Project Structure

```text
bengali-tts/
├── bengali_tts.py              # CLI entrypoint and synthesize_bengali() implementation
├── requirements.txt            # Python dependencies (google-genai, python-dotenv)
├── .env.example                # Environment variable template (GEMINI_API_KEY)
├── .gitignore                  # Ignores .venv/, .env, __pycache__/, and *.wav outputs
├── LICENSE                     # MIT License
├── README.md                   # Project documentation
├── tests/
│   └── test_bengali_tts.py     # Unit tests for chunking, WAV stitching, and CLI
├── efficiency_idea.txt         # Sample Bengali text (Part 1)
├── efficiency_part2.txt        # Sample Bengali text (Part 2)
├── ex_ante_ex_post.txt         # Sample Bengali text (Part 1)
└── ex_ante_ex_post_part2.txt   # Sample Bengali text (Part 2)
```

## License

This project is licensed under the [MIT License](LICENSE).
