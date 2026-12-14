#!/usr/bin/env python3
"""Rebuild the Galahad II LCD screen stream (H.264) from a USB capture.

Usage: tools/ga2_extract_video.py <capture.pcapng> <out.h264> [--png DIR]

Needs tshark (set TSHARK to the Windows tshark.exe when running from WSL). Uses a raw capture,
since the filtered copies in captures/filtered/ drop the video packets. With --png, also saves the
first and last decoded frame (needs PyAV: pip install av pillow).

Each 02 0d packet: <02 0d> <frame length u32 BE> <chunk index u24 BE> <chunk length u16 BE> <data>.
"""
import os
import struct
import subprocess
import sys
import tempfile

TSHARK = os.environ.get("TSHARK", "tshark")
LCD_FILTER = "usb.idVendor == 0x0416 && usb.idProduct == 0x7395"


def lcd_address(capture):
    out = subprocess.run([TSHARK, "-r", capture, "-Y", LCD_FILTER, "-T", "fields", "-e", "usb.device_address"],
                         capture_output=True, text=True).stdout.split()
    if not out:
        sys.exit("No GA II LCD descriptor in the capture.")
    return out[0]


def video_payloads(capture):
    """Yield the USB payload of every 02 0d packet (payload starts after the USBPcap header)."""
    addr = lcd_address(capture)
    with tempfile.TemporaryDirectory() as tmp:
        pcap = os.path.join(tmp, "video.pcap")
        subprocess.run([TSHARK, "-r", capture, "-Y", f"usb.device_address == {addr} && frame[27:2] == 02:0d",
                        "-F", "pcap", "-w", pcap], check=True)
        data = open(pcap, "rb").read()
    endian = "<" if data[:4] == b"\xd4\xc3\xb2\xa1" else ">"
    pos = 24
    while pos + 16 <= len(data):
        incl = struct.unpack(endian + "I", data[pos + 8:pos + 12])[0]
        pkt = data[pos + 16:pos + 16 + incl]
        pos += 16 + incl
        yield pkt[int.from_bytes(pkt[0:2], "little"):]


def frames(payloads):
    chunks, total = {}, None
    for p in payloads:
        size = int.from_bytes(p[2:6], "big")
        index = int.from_bytes(p[6:9], "big")
        length = int.from_bytes(p[9:11], "big")
        if index == 0:
            chunks, total = {}, size
        chunks[index] = p[11:11 + length]
        if total is not None and sum(map(len, chunks.values())) == total:
            yield b"".join(chunks[i] for i in sorted(chunks))
            chunks, total = {}, None


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    capture, out = sys.argv[1], sys.argv[2]
    got = list(frames(video_payloads(capture)))
    if not got:
        sys.exit("No complete video frames found.")
    with open(out, "wb") as f:
        f.write(b"".join(got))
    print(f"{len(got)} frames, {sum(map(len, got))} bytes -> {out}")

    if "--png" in sys.argv:
        import av
        outdir = sys.argv[sys.argv.index("--png") + 1]
        container = av.open(out, format="h264")
        decoded = list(container.decode(container.streams.video[0]))
        stem = os.path.splitext(os.path.basename(out))[0]
        for name, frame in (("first", decoded[0]), ("last", decoded[-1])):
            path = os.path.join(outdir, f"{stem}-{name}.png")
            frame.to_image().save(path)
            print(f"{name} frame ({frame.width}x{frame.height}) -> {path}")


if __name__ == "__main__":
    main()
