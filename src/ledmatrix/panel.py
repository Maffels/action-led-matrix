"""High-level async panel driver on top of bleak + Pillow."""
from __future__ import annotations

import asyncio
import io
from typing import Iterable, Sequence

from bleak import BleakClient, BleakScanner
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

    async def show_slot(self, slot: int):
        await self.send(p.show_slot(slot))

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

    async def show_image(self, img: Image.Image | str, slot: int = 0):
        if isinstance(img, str):
            img = Image.open(img)
        if getattr(img, "is_animated", False):
            frames, durations = [], []
            for i in range(img.n_frames):
                img.seek(i)
                frames.append(self.fit(img.copy()))
                durations.append(img.info.get("duration", 100))
            return await self.show_animation(frames, durations, slot)
        buf = io.BytesIO()
        self.fit(img).save(buf, "PNG")
        await self.upload(buf.getvalue(), gif=False, slot=slot)

    async def show_animation(self, frames: Sequence[Image.Image], durations: int | Iterable[int] = 100, slot: int = 0):
        frames = [self.fit(f).convert("P", palette=Image.Palette.ADAPTIVE) for f in frames]
        if isinstance(durations, int):
            durations = [durations] * len(frames)
        buf = io.BytesIO()
        frames[0].save(buf, "GIF", save_all=True, append_images=frames[1:],
                       duration=list(durations), loop=0, disposal=2, optimize=False)
        await self.upload(buf.getvalue(), gif=True, slot=slot)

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
