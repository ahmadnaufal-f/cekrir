import importlib.util
import sys
import tempfile
import unittest
from pathlib import Path

tools_dir = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(tools_dir))
spec = importlib.util.spec_from_file_location("listen_esp_log", tools_dir / "listen_esp_log.py")
listener = importlib.util.module_from_spec(spec)
spec.loader.exec_module(listener)


class Port:
    def __init__(self, *chunks):
        self.chunks = iter(chunks)

    def read(self, size):
        return next(self.chunks, b"")


class PayloadTests(unittest.TestCase):
    def test_saves_exact_binary_jpeg_and_replaces_previous_payload(self):
        jpeg = b"\xff\xd8\x00\nCEKRIR_PAYLOAD_END\xff\xd9"
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "captures" / "payload.jpg"
            output.parent.mkdir()
            output.write_bytes(b"old")
            written = listener.save_payload(Port(jpeg[:4], jpeg[4:]), f"CEKRIR_PAYLOAD_JPEG {len(jpeg)}".encode(), output)
            self.assertEqual(written, len(jpeg))
            self.assertEqual(output.read_bytes(), jpeg)
            self.assertFalse(output.with_suffix(".tmp").exists())

    def test_invalid_jpeg_does_not_replace_previous_payload(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "payload.jpg"
            output.write_bytes(b"previous")
            with self.assertRaises(RuntimeError):
                listener.save_payload(Port(b"nope"), b"CEKRIR_PAYLOAD_JPEG 4", output)
            self.assertEqual(output.read_bytes(), b"previous")


if __name__ == "__main__":
    unittest.main()
