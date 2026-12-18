"""High-level async panel driver on top of bleak + Pillow."""
from __future__ import annotations

import asyncio
import io
import os
from typing import Iterable, Sequence

from bleak import BleakClient, BleakScanner
from bleak.exc import BleakError
from PIL import Image, ImageDraw, ImageFont

from . import protocol as p


async def find_panels(timeout: float = 8.0) -> list[tuple[str, str, int]]:
    """Scan for panels; returns (address, name, rssi). Names start with LED_BLE_."""
    found = await BleakScanner.discover(timeout=timeout, return_adv=True)
    res = []
    for addr, (dev, adv) in found.items():
        uuids = [u.lower() for u in adv.service_uuids]
        if (dev.name or "").startswith("LED_BLE_") or p.SERVICE_UUID in uuids:
            res.append((addr, dev.name or "", adv.rssi))
    return sorted(res, key=lambda r: -r[2])


def encode_gif(frames: Sequence[Image.Image], durations: int | Iterable[int] = 100,
               colors: int = 256) -> bytes:
    """Encode RGB frames as a GIF with ONE global palette and no per-frame tables.

    The panel's decoder is slow with per-frame (local) colour tables, which
    Pillow writes by default; it then drops frames heavily. A single shared
    palette keeps playback smooth and the file much smaller.
    """
    frames = [f.convert("RGB") for f in frames]
    if isinstance(durations, int):
        durations = [durations] * len(frames)
    w, h = frames[0].size
    strip = Image.new("RGB", (w, h * len(frames)))
    for i, f in enumerate(frames):
        strip.paste(f, (0, h * i))
    pal_img = strip.quantize(colors=colors, dither=Image.Dither.NONE)
    pal = bytes(pal_img.getpalette()[:768]).ljust(768, b"\0")
    pal_img.putpalette(pal)
    indexed = [f.quantize(palette=pal_img, dither=Image.Dither.NONE) for f in frames]
    buf = io.BytesIO()
    indexed[0].save(buf, "GIF", save_all=True, append_images=indexed[1:], palette=pal,
                    duration=list(durations), loop=0, disposal=2, optimize=False)
    return buf.getvalue()


async def resolve_address(address: str | None = None, timeout: float = 8.0) -> str:
    """The panel to use: `address`, else $LEDMATRIX_ADDR, else the nearest panel found."""
    address = address or os.environ.get("LEDMATRIX_ADDR")
    if address:
        return address
    found = await find_panels(timeout)
    if not found:
        raise RuntimeError("no panel found nearby; set LEDMATRIX_ADDR to its Bluetooth address")
    return found[0][0]


class Panel:
    def __init__(self, address: str):
        self.address = address
        self.client = BleakClient(address, timeout=20)
        self.width, self.height = 32, 32
        self.device_type: int | None = None
        self._notify: asyncio.Queue[bytes] = asyncio.Queue()

    async def __aenter__(self):
        await self.connect()
        return self

    async def __aexit__(self, *exc):
        await self.client.disconnect()

    async def connect(self):
        await self.client.connect()
        await self.client.start_notify(p.NOTIFY_UUID, lambda _, d: self._notify.put_nowait(bytes(d)))
        resp = await self._request(p.device_info())
        if resp and len(resp) > 4:
            self.device_type = resp[4]
            self.width, self.height = p.SIZES.get(resp[4], (32, 32))
        await self._request(p.handshake2(), timeout=2.0)

    # -- transport -------------------------------------------------------
    def _drain(self):
        while not self._notify.empty():
            self._notify.get_nowait()

    async def _write(self, data: bytes):
        for c in p.chunks(data):
            await self.client.write_gatt_char(p.WRITE_UUID, c, response=True)

    async def _request(self, data: bytes, timeout: float = 5.0) -> bytes | None:
        self._drain()
        await self._write(data)
        try:
            return await asyncio.wait_for(self._notify.get(), timeout)
        except asyncio.TimeoutError:
            return None

    async def _wait_ack(self, timeout: float = 8.0) -> int:
        loop = asyncio.get_running_loop()
        end = loop.time() + timeout
        while True:
            left = end - loop.time()
            if left <= 0:
                raise TimeoutError("panel did not acknowledge")
            st = p.parse_ack(await asyncio.wait_for(self._notify.get(), left))
            if st in (0, 1, 3):
                return st

    async def send(self, data: bytes, ack: bool = True):
        self._drain()
        await self._write(data)
        if ack:
            await self._wait_ack()

    # -- commands --------------------------------------------------------
    async def brightness(self, level: int):
        await self.send(p.brightness(level))

    async def power(self, on: bool = True):
        await self.send(p.power(on))

    async def set_playlist(self, slots: list[int]):
        """Play these stored slots in turn (kept across power loss).

        Note: after a live picture this does not switch back while the panel
        is already on the same playlist; store_* re-uploads to be sure.
        """
        await self.send(p.playlist(slots))

    show_slot = lambda self, slot: self.set_playlist([slot])

    async def upload(self, data: bytes, gif: bool, slot: int = 0):
        self._drain()
        for win in p.file_windows(data, gif, slot):
            await self._write(win)
            await self._wait_ack()

    def fit(self, img: Image.Image) -> Image.Image:
        img = img.convert("RGB")
        if img.size != (self.width, self.height):
            img = img.resize((self.width, self.height), Image.Resampling.LANCZOS)
        return img

    async def show_image(self, img: Image.Image | str):
        """Show a picture or animated GIF now, without storing it."""
        if isinstance(img, str):
            img = Image.open(img)
        if getattr(img, "is_animated", False):
            frames, durations = [], []
            for i in range(img.n_frames):
                img.seek(i)
                frames.append(self.fit(img.copy()))
                durations.append(img.info.get("duration", 100))
            return await self.show_animation(frames, durations)
        buf = io.BytesIO()
        self.fit(img).save(buf, "PNG")
        await self.upload(buf.getvalue(), gif=False, slot=p.LIVE_SLOT)

    async def show_animation(self, frames: Sequence[Image.Image], durations: int | Iterable[int] = 100):
        """Play an animation now, without storing it."""
        await self.upload(encode_gif([self.fit(f) for f in frames], durations), gif=True, slot=0)

    async def store_animation(self, frames: Sequence[Image.Image], durations: int | Iterable[int] = 100,
                              slot: int = 1, playlist: list[int] | None = None):
        """Store an animation in slot 1..100 and play it; it survives power loss.

        playlist: slots to play afterwards (default: just this slot).
        """
        if not 1 <= slot <= 100:
            raise ValueError("slot must be 1..100")
        frames = [self.fit(f) for f in frames]
        if len(frames) == 1:
            frames = frames * 2
        await self.set_playlist(playlist or [slot])   # must come before the upload
        await self.upload(encode_gif(frames, durations), gif=True, slot=slot)

    async def store_sequence(self, animations: Sequence[tuple[Sequence[Image.Image], int | Iterable[int]]],
                             first_slot: int = 1, colors: int = 256, progress=None, retries: int = 3):
        """Store several animations in consecutive slots and play them in turn.

        animations: [(frames, durations), ...]. The playlist naming all slots is
        sent once, before any upload, as the panel requires. A dropped BLE link
        is reconnected and the failed slot is uploaded again.
        """
        slots = list(range(first_slot, first_slot + len(animations)))
        if slots[-1] > 100:
            raise ValueError("slots must stay within 1..100")
        await self.set_playlist(slots)
        for slot, (frames, durations) in zip(slots, animations):
            frames = [self.fit(f) for f in frames]
            if len(frames) == 1:
                frames = frames * 2
            data = encode_gif(frames, durations, colors=colors)
            for attempt in range(retries + 1):
                try:
                    await self.upload(data, gif=True, slot=slot)
                    break
                except (BleakError, TimeoutError, asyncio.TimeoutError):
                    if attempt == retries:
                        raise
                    await self._reconnect()
                    await self.set_playlist(slots)
            if progress:
                progress(slot, len(data))

    async def _reconnect(self):
        try:
            await self.client.disconnect()
        except Exception:
            pass
        await asyncio.sleep(2)
        self.client = BleakClient(self.address, timeout=20)
        self._notify = asyncio.Queue()
        await self.connect()

    async def store_image(self, img: Image.Image | str, slot: int = 1):
        """Store a picture or animated GIF file in a slot (see store_animation)."""
        if isinstance(img, str):
            img = Image.open(img)
        frames, durations = [], []
        for i in range(getattr(img, "n_frames", 1)):
            img.seek(i)
            frames.append(img.copy())
            durations.append(img.info.get("duration", 1000))
        await self.store_animation(frames, durations, slot)

    async def fill(self, rgb=(0, 0, 0)):
        await self.show_image(Image.new("RGB", (self.width, self.height), rgb))

    async def show_text(self, text: str, color=(255, 255, 255), bg=(0, 0, 0),
                        scroll: bool | None = None, speed_ms: int = 60, font: str | None = None):
        """Render text with Pillow. Scrolls (as a GIF) when it doesn't fit."""
        fnt = ImageFont.truetype(font, self.height // 2) if font else ImageFont.load_default()
        l, t, r, b = ImageDraw.Draw(Image.new("RGB", (1, 1))).textbbox((0, 0), text, font=fnt)
        tw, th = r - l, b - t
        y = (self.height - th) // 2 - t
        if scroll is None:
            scroll = tw > self.width
        if not scroll:
            img = Image.new("RGB", (self.width, self.height), bg)
            ImageDraw.Draw(img).text(((self.width - tw) // 2 - l, y), text, font=fnt, fill=color)
            return await self.show_image(img)
        frames = []
        for x in range(self.width, -tw - 1, -1):
            img = Image.new("RGB", (self.width, self.height), bg)
            ImageDraw.Draw(img).text((x - l, y), text, font=fnt, fill=color)
            frames.append(img)
        await self.show_animation(frames, speed_ms)
