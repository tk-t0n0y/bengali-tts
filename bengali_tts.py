import argparse
import base64
import io
import time
import wave
from pathlib import Path
from dotenv import load_dotenv
from google import genai
from google.genai import _interactions_errors


def _chunk_text(text: str, max_chars: int = 3500) -> list[str]:
    """Split text into paragraph-aligned chunks under max_chars."""
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks: list[str] = []
    current: list[str] = []
    current_len = 0

    for para in paragraphs:
        if current and current_len + len(para) + 2 > max_chars:
            chunks.append("\n\n".join(current))
            current = [para]
            current_len = len(para)
        else:
            current.append(para)
            current_len += len(para) + (2 if current_len else 0)

    if current:
        chunks.append("\n\n".join(current))
    return chunks


def _synthesize_chunk(
    client: genai.Client,
    text: str,
    voice: str,
    style: str,
    model: str,
    max_retries: int = 4,
) -> bytes:
    """Synthesize a single chunk with automatic retry on 429 rate-limit."""
    for attempt in range(max_retries):
        try:
            interaction = client.interactions.create(
                model=model,
                input=[
                    {
                        "type": "user_input",
                        "content": [
                            {
                                "type": "text",
                                "text": text,
                                "annotations": [
                                    {
                                        "type": "speech_metadata",
                                        "style": style,
                                    }
                                ],
                            }
                        ],
                    }
                ],
                response_format={"type": "audio"},
                generation_config={
                    "speech_config": [
                        {"voice": voice},
                    ]
                },
            )
            if not interaction.output_audio or not interaction.output_audio.data:
                raise RuntimeError("No audio data returned by the Gemini API.")
            return base64.b64decode(interaction.output_audio.data)
        except _interactions_errors.RateLimitError:
            if attempt == max_retries - 1:
                raise
            wait_s = 65
            print(f"Rate limit hit, waiting {wait_s}s before retry ({attempt + 1}/{max_retries})...")
            time.sleep(wait_s)
    raise RuntimeError("Unreachable")


def synthesize_bengali(
    text: str,
    output_path: str = "output.wav",
    voice: str = "Kore",
    style: str = "clear, natural, and expressive Bengali pronunciation",
    model: str = "gemini-3.8-flash-tts",
) -> Path:
    """Convert Bengali text to a WAV audio file using the Gemini Interactions API."""
    load_dotenv()
    client = genai.Client(http_options={"api_version": "v1beta"})

    chunks = _chunk_text(text)
    out = Path(output_path)

    if len(chunks) == 1:
        out.write_bytes(_synthesize_chunk(client, chunks[0], voice, style, model))
        return out

    print(f"Splitting into {len(chunks)} chunks to stay within Free Tier TPM limits...")
    wav_params = None
    frames: list[bytes] = []

    for idx, chunk in enumerate(chunks, 1):
        print(f"Synthesizing chunk {idx}/{len(chunks)} ({len(chunk)} chars)...")
        wav_bytes = _synthesize_chunk(client, chunk, voice, style, model)
        with wave.open(io.BytesIO(wav_bytes), "rb") as w:
            if wav_params is None:
                wav_params = w.getparams()
            frames.append(w.readframes(w.getnframes()))
        if idx < len(chunks):
            time.sleep(62)

    with wave.open(str(out), "wb") as out_w:
        out_w.setparams(wav_params)
        for f in frames:
            out_w.writeframes(f)

    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Bengali Text-to-Speech using Gemini API")
    parser.add_argument("--text", "-t", help="Bengali text to convert to speech")
    parser.add_argument("--file", "-f", help="Path to a UTF-8 text file containing Bengali text")
    parser.add_argument("--out", "-o", default="output.wav", help="Output WAV file path (default: output.wav)")
    parser.add_argument("--voice", "-v", default="Kore", help="Gemini TTS voice name (default: Kore)")
    parser.add_argument(
        "--style",
        "-s",
        default="clear, natural, and expressive Bengali pronunciation",
        help="Speech style instruction",
    )
    parser.add_argument("--model", "-m", default="gemini-3.8-flash-tts", help="TTS model name")
    args = parser.parse_args()

    if args.file:
        text = Path(args.file).read_text(encoding="utf-8").strip()
    elif args.text:
        text = args.text.strip()
    else:
        text = input("Enter Bengali text: ").strip()

    if not text:
        raise SystemExit("Error: No input text provided.")

    saved = synthesize_bengali(
        text=text,
        output_path=args.out,
        voice=args.voice,
        style=args.style,
        model=args.model,
    )
    print(f"Saved audio to: {saved.resolve()}")


if __name__ == "__main__":
    main()
