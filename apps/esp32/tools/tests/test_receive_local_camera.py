import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "receive_local_camera", Path(__file__).resolve().parents[1] / "receive_local_camera.py"
)
receiver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(receiver)


class ChunkedPort:
    def __init__(self, chunks):
        self.chunks = iter(chunks)

    def read(self, size):
        return next(self.chunks, b"")


class ReceiveImageTests(unittest.TestCase):
    def test_reads_binary_frame_in_chunks(self):
        data = b"\xff\xd8\x00\nCEKRIR_JPEG 42\xff\xd9"
        self.assertEqual(data, receiver.receive_image(ChunkedPort([data[:4], data[4:]]), len(data)))

    def test_rejects_invalid_size_and_invalid_jpeg(self):
        with self.assertRaises(ValueError):
            receiver.receive_image(ChunkedPort([]), receiver.MAX_JPEG_BYTES + 1)
        with self.assertRaises(ValueError):
            receiver.receive_image(ChunkedPort([b"abcd"]), 4)

    def test_rejects_incomplete_transfer(self):
        with patch.object(receiver.time, "monotonic", side_effect=[0, 1, 100]):
            with self.assertRaises(ValueError):
                receiver.receive_image(ChunkedPort([b"\xff\xd8"]), 4)


if __name__ == "__main__":
    unittest.main()
