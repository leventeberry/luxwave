#!/usr/bin/env bash
# Record one USB capture from WSL using the Windows Wireshark/USBPcap install,
# then write a privacy-filtered copy and a readable text summary.
#
# Usage: tools/wsl_capture.sh <name> [seconds] [--keep-lcd-stream]
#        REFILTER=1 tools/wsl_capture.sh <name>   (redo the filtered copy from captures/raw/)
#
# Captures only root hub USBPcap1, which carries the MSI and Lian Li devices
# (keyboard and mouse are on USBPcap2). Never sends anything to a device.
# Device addresses come from the descriptors in the capture; re-check them after a reboot.
set -euo pipefail

name=${1:?usage: wsl_capture.sh <name> [seconds] [--keep-lcd-stream]}
secs=${2:-20}
keep_lcd=${3:-}

TSHARK="/mnt/c/Program Files/Wireshark/tshark.exe"
REPO=$(cd "$(dirname "$0")/.." && pwd)
WINREPO=$(wslpath -w "$REPO")
IFACE='\\.\USBPcap1'
# MSI 0db0:0076, SL-Infinity 0cf2:a102, GA II LCD 0416:7395, RX 0416:8041, TX 0416:8040
DEVICES="1, 4, 5, 6, 7"
LCD_ADDR=5

mkdir -p "$REPO/captures/raw" "$REPO/captures/filtered"
raw="$WINREPO\\captures\\raw\\$name.pcapng"
filt="$WINREPO\\captures\\filtered\\$name.pcapng"

filter="usb.bus_id == 1 && usb.device_address in {$DEVICES}"
if [ "$keep_lcd" != "--keep-lcd-stream" ]; then
    # Drop the LCD's continuous screen stream: bulk packets starting 02 0d (H.264 frames).
    # LCD commands (01 xx) share that endpoint and are kept. Payload starts at
    # frame offset 27 (USBPcap header); usb.capdata is not usable in display filters.
    filter="$filter && !(usb.device_address == $LCD_ADDR && frame[27:2] == 02:0d)"
fi

# tshark.exe can't run from a WSL working directory (UNC path), so run it from C:.
cd /mnt/c
if [ -n "${REFILTER:-}" ]; then
    echo "Re-filtering existing $name..."
else
    echo "Recording $name for ${secs}s..."
    "$TSHARK" -q -i "$IFACE" -a "duration:$secs" -w "$raw" 2>&1 | tr -d '\r'
fi
"$TSHARK" -r "$raw" -Y "$filter" -w "$filt" 2>&1 | tr -d '\r'

# Text summary; payloads cut to 256 hex chars so LCD frames don't flood it.
"$TSHARK" -r "$filt" -T fields -E separator=$'\t' \
    -e frame.number -e frame.time_relative -e usb.device_address -e usb.endpoint_address \
    -e usb.transfer_type -e usb.irp_info.direction -e usb.setup.bRequest -e usb.setup.wValue \
    -e usb.data_fragment -e usbhid.data -e usb.capdata 2>&1 \
    | tr -d '\r' \
    | awk -F'\t' -v OFS='\t' '{ for (i = 9; i <= NF; i++) if (length($i) > 256) $i = substr($i, 1, 256) "..."; print }' \
    > "$REPO/captures/filtered/$name.txt"

echo "raw:      captures/raw/$name.pcapng"
echo "filtered: captures/filtered/$name.pcapng ($(wc -l < "$REPO/captures/filtered/$name.txt") packets)"
