import base64
import io
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import bengali_tts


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
            out_file = Path(tmp) / "single.wav"
            result = bengali_tts.synthesize_bengali("বাংলা টেস্ট", output_path=str(out_file))
            self.assertEqual(result, out_file)
            self.assertEqual(out_file.read_bytes(), wav_payload)
            mock_client.interactions.create.assert_called_once()

    @patch("bengali_tts.time.sleep")
    @patch("bengali_tts.load_dotenv")
    @patch("bengali_tts.genai.Client")
    def test_synthesize_multi_chunk_stitches_wav_frames(
        self,
        mock_client_cls: MagicMock,
        _mock_dotenv: MagicMock,
        mock_sleep: MagicMock,
    ) -> None:
        wav1 = _make_wav_bytes(100)
        wav2 = _make_wav_bytes(150)
        mock_client = mock_client_cls.return_value
        mock_client.interactions.create.side_effect = [
            SimpleNamespace(output_audio=SimpleNamespace(data=base64.b64encode(wav1).decode("ascii"))),
            SimpleNamespace(output_audio=SimpleNamespace(data=base64.b64encode(wav2).decode("ascii"))),
        ]

        long_text = ("ক" * 2000) + "\n\n" + ("খ" * 2000)
        with tempfile.TemporaryDirectory() as tmp:
            out_file = Path(tmp) / "stitched.wav"
            bengali_tts.synthesize_bengali(long_text, output_path=str(out_file))
            with wave.open(str(out_file), "rb") as w:
                self.assertEqual(w.getnframes(), 250)
                self.assertEqual(w.getframerate(), 24000)
            mock_sleep.assert_called_once_with(62)

    @patch("bengali_tts.synthesize_bengali")
    def test_cli_file_option(self, mock_synth: MagicMock) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            in_file = Path(tmp) / "input.txt"
            in_file.write_text("নমস্কার", encoding="utf-8")
            out_file = Path(tmp) / "out.wav"
            mock_synth.return_value = out_file

            with patch.object(
                sys,
                "argv",
                ["bengali_tts.py", "--file", str(in_file), "--out", str(out_file), "--voice", "Aoede"],
            ):
                bengali_tts.main()

            mock_synth.assert_called_once_with(
                text="নমস্কার",
                output_path=str(out_file),
                voice="Aoede",
                style="clear, natural, and expressive Bengali pronunciation",
                model="gemini-3.8-flash-tts",
            )

    def test_cli_empty_text_exits(self) -> None:
        with patch.object(sys, "argv", ["bengali_tts.py", "--text", "   "]):
            with self.assertRaises(SystemExit):
                bengali_tts.main()


if __name__ == "__main__":
    unittest.main()
