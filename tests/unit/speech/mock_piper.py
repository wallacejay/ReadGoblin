"""
Mock Piper binary simulator for CI testing without native piper.exe.

Simulates:
- Streaming JSON input (--json-input)
- Standard per-chunk CLI (-f, -m, --length_scale, etc.)
- Error modes: hang, crash, invalid output, and stale lines.
"""

from __future__ import annotations

import io
import json
import pathlib
import sys
import time
import wave


def make_dummy_wav(length_scale: float = 1.0) -> bytes:
    frames_count = max(10, int(100 * length_scale))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(22050)
        w.writeframes(b"\x00\x00" * frames_count)
    return buf.getvalue()


def main():
    args = sys.argv[1:]

    # Check simulated fault flags
    if "--simulate-unsupported" in args:
        sys.stderr.write("Error: unrecognized option '--json-input'\n")
        sys.exit(1)

    length_scale = 1.0
    if "--length_scale" in args:
        try:
            length_scale = float(args[args.index("--length_scale") + 1])
        except (ValueError, IndexError):
            length_scale = 1.0
    elif "--length-scale" in args:
        try:
            length_scale = float(args[args.index("--length-scale") + 1])
        except (ValueError, IndexError):
            length_scale = 1.0

    if "--json-input" in args:
        # Persistent streaming mode
        line_count = 0
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue
            line_count += 1
            data = json.loads(line)
            out_file = data["output_file"]

            if "--simulate-hang-line2" in args and line_count == 2:
                time.sleep(15)  # Simulate hang to trigger client timeout

            if "--simulate-crash-line2" in args and line_count == 2:
                sys.exit(42)  # Simulate sudden process crash

            if "--simulate-stale-ack" in args and line_count == 1:
                # Output a fake stale path first
                sys.stdout.write("C:/fake/stale_file.wav\n")
                sys.stdout.flush()

            if "--simulate-delay" in args:
                time.sleep(0.5)

            # Write valid dummy WAV with process startup length_scale
            pathlib.Path(out_file).write_bytes(make_dummy_wav(length_scale))
            sys.stdout.write(f"{out_file}\n")
            sys.stdout.flush()
        return

    # Standard per-chunk CLI mode
    if "-f" in args:
        out_file = args[args.index("-f") + 1]
        pathlib.Path(out_file).write_bytes(make_dummy_wav(length_scale))
        sys.exit(0)

    sys.exit(0)


if __name__ == "__main__":
    main()
