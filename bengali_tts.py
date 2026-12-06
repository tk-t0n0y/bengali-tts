from __future__ import annotations

import argparse
import base64
import io
import re
import time
import wave
from pathlib import Path
from typing import Iterable

from dotenv import load_dotenv
from google import genai
from google.genai import _interactions_errors

from key_pool import ApiKeyPool, load_api_keys


def _split_long_paragraph(para: str, max_chars: int) -> list[str]:
    """Split an oversized paragraph along sentence boundaries (।, ?, !, ., newline)."""
    if len(para) <= max_chars:
        return [para]

    parts = re.split(r"(?<=[।?!.\n])\s+", para)
    pieces: list[str] = []
    current: list[str] = []
    current_len = 0

    for part in parts:
        part = part.strip()
        if not part:
            continue
        if len(part) > max_chars:
            if current:
                pieces.append(" ".join(current))
                current = []
                current_len = 0
            for start in range(0, len(part), max_chars):
                pieces.append(part[start : start + max_chars])
            continue

        added_len = len(part) + (1 if current else 0)
        if current and current_len + added_len > max_chars:
            pieces.append(" ".join(current))
            current = [part]
            current_len = len(part)
        else:
            current.append(part)
            current_len += added_len

    if current:
        pieces.append(" ".join(current))
    return pieces


def _chunk_text(text: str, max_chars: int = 3500) -> list[str]:
    """Split text into paragraph- and sentence-aligned chunks under ``max_chars``."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    paragraphs = [p.strip() for p in normalized.split("\n\n") if p.strip()]
    units: list[str] = []
    for para in paragraphs:
        units.extend(_split_long_paragraph(para, max_chars))

    chunks: list[str] = []
    current: list[str] = []
    current_len = 0

    for unit in units:
        added_len = len(unit) + (2 if current else 0)
        if current and current_len + added_len > max_chars:
            chunks.append("\n\n".join(current))
            current = [unit]
            current_len = len(unit)
        else:
            current.append(unit)
            current_len += added_len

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
    """Synthesize a single chunk using one client with retry on 429 rate-limit."""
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


def _synthesize_chunk_with_pool(
    pool: ApiKeyPool,
    clients: dict[str, genai.Client],
    text: str,
    voice: str,
    style: str,
    model: str,
    max_retries: int = 4,
) -> bytes:
    """Synthesize one chunk by rotating across available keys in ``pool`` on 429 errors."""
    total_attempts = max(1, max_retries * pool.size)
    for attempt in range(1, total_attempts + 1):
        state = pool.acquire()
        client = clients.get(state.api_key)
        if client is None:
            client = genai.Client(api_key=state.api_key, http_options={"api_version": "v1beta"})
            clients[state.api_key] = client
        try:
            wav_bytes = _synthesize_chunk(
                client=client,
                text=text,
                voice=voice,
                style=style,
                model=model,
                max_retries=1,
            )
            pool.mark_success(state)
            return wav_bytes
        except _interactions_errors.RateLimitError:
            pool.mark_rate_limited(state)
            if attempt == total_attempts:
                raise
            print(
                f"Rate limit hit on {state.label}; rotating key "
                f"(attempt {attempt}/{total_attempts})..."
            )
    raise RuntimeError("Unreachable")


def synthesize_bengali(
    text: str,
    output_path: str = "output.wav",
    voice: str = "Kore",
    style: str = "clear, natural, and expressive Bengali pronunciation",
    model: str = "gemini-3.8-flash-tts",
    *,
    api_keys: Iterable[str] | str | None = None,
    cooldown_seconds: float = 65.0,
    chunk_delay_seconds: float = 62.0,
    max_retries: int = 4,
    max_chars: int = 3500,
    pool: ApiKeyPool | None = None,
) -> Path:
    """Convert Bengali text to a WAV audio file using one or more Gemini API keys."""
    load_dotenv()
    chunks = _chunk_text(text, max_chars=max_chars)
    if not chunks:
        raise ValueError("Input text produced no non-empty chunks.")

    active_pool = pool
    if active_pool is None:
        keys = load_api_keys(explicit_keys=api_keys)
        active_pool = ApiKeyPool(
            keys=keys,
            cooldown_seconds=cooldown_seconds,
            chunk_delay_seconds=chunk_delay_seconds,
        )

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    clients: dict[str, genai.Client] = {}

    if len(chunks) == 1:
        audio_bytes = _synthesize_chunk_with_pool(
            pool=active_pool,
            clients=clients,
            text=chunks[0],
            voice=voice,
            style=style,
            model=model,
            max_retries=max_retries,
        )
        out.write_bytes(audio_bytes)
        return out

    print(
        f"Splitting into {len(chunks)} chunks using {active_pool.size} Gemini API key(s)..."
    )
    wav_params = None
    frames: list[bytes] = []

    for idx, chunk in enumerate(chunks, 1):
        print(f"Synthesizing chunk {idx}/{len(chunks)} ({len(chunk)} chars)...")
        wav_bytes = _synthesize_chunk_with_pool(
            pool=active_pool,
            clients=clients,
            text=chunk,
            voice=voice,
            style=style,
            model=model,
            max_retries=max_retries,
        )
        with wave.open(io.BytesIO(wav_bytes), "rb") as w:
            if wav_params is None:
                wav_params = w.getparams()
            frames.append(w.readframes(w.getnframes()))

    with wave.open(str(out), "wb") as out_w:
        out_w.setparams(wav_params)
        for f in frames:
            out_w.writeframes(f)

    print(f"API key pool summary: {active_pool.summary()}")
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
    parser.add_argument(
        "--keys",
        "-k",
        help="Comma-separated Gemini API keys (overrides/prepends env keys)",
    )
    parser.add_argument(
        "--cooldown",
        type=float,
        default=65.0,
        help="Cooldown seconds after 429 RateLimitError per key (default: 65.0)",
    )
    parser.add_argument(
        "--chunk-delay",
        type=float,
        default=62.0,
        help="Minimum spacing seconds before reusing the same API key (default: 62.0)",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=4,
        help="Max retry rounds per key on rate-limit errors (default: 4)",
    )
    parser.add_argument(
        "--max-chars",
        type=int,
        default=3500,
        help="Maximum characters per synthesis chunk (default: 3500)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Analyze chunking and loaded API key pool without calling the Gemini API",
    )
    args = parser.parse_args()

    if args.file:
        text = Path(args.file).read_text(encoding="utf-8").strip()
    elif args.text:
        text = args.text.strip()
    else:
        text = input("Enter Bengali text: ").strip()

    if not text:
        raise SystemExit("Error: No input text provided.")

    if args.dry_run:
        load_dotenv()
        chunks = _chunk_text(text, max_chars=args.max_chars)
        keys = load_api_keys(explicit_keys=args.keys)
        total_chars = sum(len(c) for c in chunks)
        print(
            f"Dry run: {len(chunks)} chunk(s), {total_chars} chars total, "
            f"{len(keys)} API key(s) loaded."
        )
        for idx, c in enumerate(chunks, 1):
            print(f"  Chunk {idx}: {len(c)} chars")
        return

    saved = synthesize_bengali(
        text=text,
        output_path=args.out,
        voice=args.voice,
        style=args.style,
        model=args.model,
        api_keys=args.keys,
        cooldown_seconds=args.cooldown,
        chunk_delay_seconds=args.chunk_delay,
        max_retries=args.max_retries,
        max_chars=args.max_chars,
    )
    print(f"Saved audio to: {saved.resolve()}")


if __name__ == "__main__":
    main()
