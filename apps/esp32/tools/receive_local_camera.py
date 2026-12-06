"""Receive sensor-triggered JPEGs from the local USB camera firmware."""

import argparse
import time
from datetime import datetime
from pathlib import Path

import serial

MAX_JPEG_BYTES = 2_000_000
OUTPUT_DIR = Path(__file__).resolve().parents[1] / "captures"


def receive_image(port, size):
    if size <= 0 or size > MAX_JPEG_BYTES:
        raise ValueError("Invalid JPEG size")
    deadline = time.monotonic() + max(30, size * 20 / 115200 + 10)
    data = bytearray()
    while len(data) < size and time.monotonic() < deadline:
        data.extend(port.read(size - len(data)))
    if len(data) != size or not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"):
        raise ValueError("Incomplete or invalid JPEG")
    return bytes(data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="COM10")
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    try:
        with serial.Serial(args.port, 115200, timeout=1, write_timeout=5) as port:
            print(f"Listening on {args.port}. Leave this window open; press Ctrl+C to stop.", flush=True)
            while True:
                line = port.readline()
                if not line:
                    continue
                if line.strip() == b"CEKRIR_FRAME_READY":
                    print("Picture ready; requesting transfer over USB...", flush=True)
                    port.write(b"r")
                    port.flush()
                elif line.startswith(b"CEKRIR_JPEG "):
                    try:
                        size = int(line.split()[1])
                        image = receive_image(port, size)
                    except (ValueError, IndexError) as exc:
                        raise RuntimeError(f"Image transfer failed: {exc}") from exc
                    name = datetime.now().strftime("capture-%Y%m%d-%H%M%S-%f.jpg")
                    path = args.output_dir / name
                    with path.open("xb") as output:
                        output.write(image)
                    print(f"Saved {len(image)} bytes to {path}", flush=True)
                else:
                    print(line.decode("utf-8", errors="replace").strip(), flush=True)
    except KeyboardInterrupt:
        print("\nReceiver stopped.")
    except (serial.SerialException, OSError, RuntimeError) as exc:
        parser.exit(1, f"Receiver failed: {exc}\n")


if __name__ == "__main__":
    main()
