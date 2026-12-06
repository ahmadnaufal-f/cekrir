"""Print ESP32 logs and save the JPEG payload sent by network camera firmware."""

import argparse
import os
from pathlib import Path

import serial
from receive_local_camera import receive_image

OUTPUT = Path(__file__).resolve().parents[1] / "captures" / "payload.jpg"


def save_payload(port, header, destination):
    try:
        size = int(header.split()[1])
        image = receive_image(port, size)
    except (ValueError, IndexError) as exc:
        raise RuntimeError(f"Invalid or incomplete JPEG payload: {exc}") from exc
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(".tmp")
    try:
        temporary.write_bytes(image)
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    return len(image)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="COM10")
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args()
    try:
        with serial.Serial(args.port, 115200, timeout=1, write_timeout=5) as port:
            print(f"Listening on {args.port}; press Ctrl+C to stop.", flush=True)
            while True:
                line = port.readline()
                if not line:
                    continue
                if line.strip() == b"CEKRIR_PAYLOAD_READY":
                    print("Receiving latest JPEG payload over USB...", flush=True)
                    port.write(b"p")
                    port.flush()
                elif line.startswith(b"CEKRIR_PAYLOAD_JPEG "):
                    size = save_payload(port, line, args.output)
                    print(f"Saved {size} bytes to {args.output}", flush=True)
                elif line.strip() != b"CEKRIR_PAYLOAD_END":
                    print(line.decode("utf-8", errors="replace").strip(), flush=True)
    except KeyboardInterrupt:
        print("\nListener stopped.")
    except (serial.SerialException, OSError, RuntimeError) as exc:
        parser.exit(1, f"Listener failed: {exc}\n")


if __name__ == "__main__":
    main()
