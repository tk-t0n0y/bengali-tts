import base64
import io
import os
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from google.genai import _interactions_errors

import bengali_tts
from key_pool import ApiKeyPool


def _make_wav_bytes(num_frames: int = 100, sample_rate: int = 24000) -> bytes:
    """Create a minimal valid mono 16-bit PCM WAV byte payload."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(b"\x01\x00" * num_frames)
    return buf.getvalue()


class TestBengaliTts(unittest.TestCase):
    def test_chunk_text_empty(self) -> None:
        self.assertEqual(bengali_tts._chunk_text("   \n\n  "), [])

    def test_chunk_text_splits_along_paragraphs(self) -> None:
        p1 = "ক" * 20
        p2 = "খ" * 20
        p3 = "গ" * 20
        text = f"{p1}\n\n{p2}\n\n{p3}"
        chunks = bengali_tts._chunk_text(text, max_chars=45)
        self.assertEqual(chunks, [f"{p1}\n\n{p2}", p3])

    def test_chunk_text_splits_oversized_paragraph_on_bengali_dari(self) -> None:
        s1 = "প্রথম বাক্য।"
        s2 = "দ্বিতীয় বাক্য।"
        s3 = "তৃতীয় বাক্য।"
        long_para = f"{s1} {s2} {s3}"
        chunks = bengali_tts._chunk_text(long_para, max_chars=27)
        self.assertEqual(chunks, [f"{s1} {s2}", s3])

    @patch("bengali_tts.load_dotenv")
    @patch("bengali_tts.genai.Client")
    def test_synthesize_single_chunk(self, mock_client_cls: MagicMock, _mock_dotenv: MagicMock) -> None:
        wav_payload = _make_wav_bytes(120)
        b64 = base64.b64encode(wav_payload).decode("ascii")
        mock_client = mock_client_cls.return_value
        mock_client.interactions.create.return_value = SimpleNamespace(
            output_audio=SimpleNamespace(data=b64)
        )

        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "nested" / "single.wav"
            result = bengali_tts.synthesize_bengali(
                "বাংলা টেস্ট",
                output_path=str(out_file),
                api_keys=["key-alpha"],
            )
            self.assertEqual(result, out_file)
            self.assertEqual(out_file.read_bytes(), wav_payload)
            mock_client_cls.assert_called_once_with(
                api_key="key-alpha",
                http_options={"api_version": "v1beta"},
            )

    @patch("bengali_tts.load_dotenv")
    @patch("bengali_tts.genai.Client")
    def test_synthesize_multi_chunk_rotates_keys_without_sleeping(
        self,
        mock_client_cls: MagicMock,
        _mock_dotenv: MagicMock,
    ) -> None:
        wav1 = _make_wav_bytes(100)
        wav2 = _make_wav_bytes(150)

        client1 = MagicMock()
        client1.interactions.create.return_value = SimpleNamespace(
            output_audio=SimpleNamespace(data=base64.b64encode(wav1).decode("ascii"))
        )
        client2 = MagicMock()
        client2.interactions.create.return_value = SimpleNamespace(
            output_audio=SimpleNamespace(data=base64.b64encode(wav2).decode("ascii"))
        )
        mock_client_cls.side_effect = [client1, client2]

        sleeps: list[float] = []
        pool = ApiKeyPool(
            ["key-one", "key-two"],
            cooldown_seconds=65.0,
            chunk_delay_seconds=62.0,
            time_fn=lambda: 100.0,
            sleep_fn=sleeps.append,
            log_fn=lambda _m: None,
        )

        long_text = ("ক" * 2000) + "\n\n" + ("খ" * 2000)
        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "stitched.wav"
            bengali_tts.synthesize_bengali(long_text, output_path=str(out_file), pool=pool)
            with wave.open(str(out_file), "rb") as w:
                self.assertEqual(w.getnframes(), 250)
                self.assertEqual(w.getframerate(), 24000)

        self.assertEqual(sleeps, [])
        self.assertEqual(pool.states[0].requests_made, 1)
        self.assertEqual(pool.states[1].requests_made, 1)

    @patch("bengali_tts.load_dotenv")
    @patch("bengali_tts.genai.Client")
    def test_rate_limit_rotates_immediately_to_backup_key(
        self,
        mock_client_cls: MagicMock,
        _mock_dotenv: MagicMock,
    ) -> None:
        wav_ok = _make_wav_bytes(80)
        rate_err = _interactions_errors.RateLimitError("429 quota", response=MagicMock(), body=None)

        client1 = MagicMock()
        client1.interactions.create.side_effect = rate_err
        client2 = MagicMock()
        client2.interactions.create.return_value = SimpleNamespace(
            output_audio=SimpleNamespace(data=base64.b64encode(wav_ok).decode("ascii"))
        )
        mock_client_cls.side_effect = [client1, client2]

        sleeps: list[float] = []
        pool = ApiKeyPool(
            ["key-1", "key-2"],
            cooldown_seconds=65.0,
            chunk_delay_seconds=62.0,
            time_fn=lambda: 50.0,
            sleep_fn=sleeps.append,
            log_fn=lambda _m: None,
        )

        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "failover.wav"
            bengali_tts.synthesize_bengali("হ্যালো", output_path=str(out_file), pool=pool)
            self.assertEqual(out_file.read_bytes(), wav_ok)

        self.assertEqual(sleeps, [])
        self.assertEqual(pool.states[0].rate_limits_hit, 1)
        self.assertEqual(pool.states[1].requests_made, 1)

    @patch("bengali_tts.synthesize_bengali")
    def test_cli_file_and_keys_options(self, mock_synth: MagicMock) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            in_file = Path(tmp) / "input.txt"
            in_file.write_text("নমস্কার", encoding="utf-8")
            out_file = Path(tmp) / "out.wav"
            mock_synth.return_value = out_file

            with patch.object(
                sys,
                "argv",
                [
                    "bengali_tts.py",
                    "--file",
                    str(in_file),
                    "--out",
                    str(out_file),
                    "--voice",
                    "Aoede",
                    "--keys",
                    "k1,k2",
                ],
            ):
                bengali_tts.main()

            mock_synth.assert_called_once_with(
                text="নমস্কার",
                output_path=str(out_file),
                voice="Aoede",
                style="clear, natural, and expressive Bengali pronunciation",
                model="gemini-3.8-flash-tts",
                api_keys="k1,k2",
                cooldown_seconds=65.0,
                chunk_delay_seconds=62.0,
                max_retries=4,
                max_chars=3500,
            )

    @patch("bengali_tts.synthesize_bengali")
    def test_cli_dry_run_skips_api(self, mock_synth: MagicMock) -> None:
        with patch.dict(os.environ, {"GEMINI_API_KEYS": "a,b"}, clear=False):
            with patch.object(sys, "argv", ["bengali_tts.py", "--text", "বাংলা", "--dry-run"]):
                bengali_tts.main()
        mock_synth.assert_not_called()

    def test_cli_empty_text_exits(self) -> None:
        with patch.object(sys, "argv", ["bengali_tts.py", "--text", "   "]):
            with self.assertRaises(SystemExit):
                bengali_tts.main()


if __name__ == "__main__":
    unittest.main()
