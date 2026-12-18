"""Wire format for iPixel-Color style BLE LED panels (e.g. Action ACT1026).

GATT:  service 0x00FA, write 0xFA02 (write-with-response), notify 0xFA03.

Every command is a little-endian length-prefixed frame:

    [len_lo, len_hi, cmd, type, payload...]      len = total frame length

Image/GIF uploads use the same prefix, followed by a header and the raw
PNG/GIF file bytes. Only GIFs can be stored in a slot (1..100), and only when a playlist
command naming the slot is sent first; the panel then keeps the GIF and the
playlist across power loss and plays them when nothing is connected.

Files are split into 12 KiB "windows"; each window is
written in <=244-byte BLE writes, and the panel acknowledges each window
with a notification ``05 00 xx xx <status>`` (status 0/1 = window ok,
3 = transfer complete).
"""
from __future__ import annotations

import binascii
from datetime import datetime

SERVICE_UUID = "000000fa-0000-1000-8000-00805f9b34fb"
WRITE_UUID = "0000fa02-0000-1000-8000-00805f9b34fb"
NOTIFY_UUID = "0000fa03-0000-1000-8000-00805f9b34fb"

CHUNK_SIZE = 244          # bytes per BLE write
WINDOW_SIZE = 12 * 1024   # bytes of file data per acknowledged window

# Device-type byte (response[4] of device info) -> (width, height)
SIZES = {
    128: (64, 64), 129: (32, 32), 130: (32, 16), 131: (64, 16), 132: (96, 16),
    133: (64, 20), 134: (128, 32), 135: (144, 16), 136: (192, 16), 137: (48, 24),
    138: (64, 32), 139: (96, 32), 140: (128, 32), 141: (96, 32), 142: (160, 32),
    143: (192, 32), 144: (256, 32), 145: (320, 32), 146: (384, 32), 147: (448, 32),
}


def frame(cmd: int, typ: int, payload: bytes = b"") -> bytes:
    n = 4 + len(payload)
    return n.to_bytes(2, "little") + bytes([cmd, typ]) + payload


def device_info(now: datetime | None = None) -> bytes:
    now = now or datetime.now()
    return frame(0x01, 0x80, bytes([now.hour, now.minute, now.second, 0]))


def brightness(level: int) -> bytes:
    if not 0 <= level <= 100:
        raise ValueError("brightness must be 0..100")
    return frame(0x04, 0x80, bytes([level]))


def power(on: bool) -> bytes:
    return frame(0x07, 0x01, bytes([1 if on else 0]))


LIVE_SLOT = 101   # uploads to slot 0 or >100 are shown at once and not stored


def handshake2() -> bytes:
    """Second setup step the phone app sends after device info."""
    return frame(0x05, 0x80)


def playlist(slots: list[int]) -> bytes:
    """Which stored slots (1..100) the panel plays in turn, also after power loss.

    Must be sent BEFORE uploading a GIF into a slot, or the upload is not kept.
    """
    return frame(0x08, 0x80, len(slots).to_bytes(2, "little") + bytes(slots))


def show_slot(slot: int) -> bytes:
    return playlist([slot])


def clear_memory() -> bytes:
    """Erase all stored slots (and settings) on the panel."""
    return frame(0x03, 0x80)


def set_time(now: datetime | None = None) -> bytes:
    now = now or datetime.now()
    return frame(0x01, 0x80, bytes([now.hour, now.minute, now.second, 0]))


def file_windows(data: bytes, gif: bool, slot: int = 0) -> list[bytes]:
    """Split a PNG (gif=False) or GIF (gif=True) file into upload windows.

    slot 0 / LIVE_SLOT = show now without storing. Storing only works for GIFs
    (gif=True) in slots 1..100, after a playlist() command naming that slot.
    """
    size = len(data).to_bytes(4, "little")
    crc = (binascii.crc32(data) & 0xFFFFFFFF).to_bytes(4, "little")
    kind, tail = (0x03, 0x02) if gif else (0x02, 0x00)
    out = []
    for i, pos in enumerate(range(0, len(data), WINDOW_SIZE)):
        option = 0x00 if i == 0 else 0x02
        body = bytes([kind, 0x00, option]) + size + crc + bytes([tail, slot])
        body += data[pos:pos + WINDOW_SIZE]
        out.append((len(body) + 2).to_bytes(2, "little") + body)
    return out


def chunks(buf: bytes, size: int = CHUNK_SIZE):
    for i in range(0, len(buf), size):
        yield buf[i:i + size]


def parse_ack(data: bytes) -> int | None:
    """Return the ack status (0,1,3) of a notification, or None."""
    if len(data) >= 5 and data[0] == 0x05:
        return data[4]
    return None
