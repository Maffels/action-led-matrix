# action-led-matrix

Control the **Action "ACT1026" RGB LED matrix panel** (32×32) from a PC over Bluetooth LE, without the phone app.

The panel advertises as `LED_BLE_XXXXXXXX` and speaks the **iPixel Color** protocol (the same as many AliExpress "LED pixel board" products).
The USB cable only powers the panel. It does not show up as a data device.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\pip install -e .
$env:LEDMATRIX_ADDR = "AA:BB:CC:DD:EE:FF"   # optional; otherwise the nearest panel is used
```

Close the phone app first. The panel accepts only one BLE connection at a time.

## CLI

```powershell
python -m ledmatrix scan                      # find panels
python -m ledmatrix info                      # type + resolution
python -m ledmatrix text "Hello" --color ff0000
python -m ledmatrix image picture.png         # png/jpg/gif (animated GIFs play)
python -m ledmatrix fill 0000ff
python -m ledmatrix brightness 40
python -m ledmatrix power off
python -m ledmatrix image anim.gif --slot 1   # store in slot 1: survives power loss
python -m ledmatrix playlist 1 2              # stored slots to play in turn
```

## Python

```python
import asyncio
from PIL import Image, ImageDraw
from ledmatrix import Panel

async def main():
    async with Panel("AA:BB:CC:DD:EE:FF") as p:
        img = Image.new("RGB", (p.width, p.height))
        ImageDraw.Draw(img).ellipse([4, 4, 27, 27], fill=(255, 0, 80))
        await p.show_image(img)                 # any PIL image, auto-resized
        await p.show_text("scrolling text!")    # rendered on the PC, sent as GIF
asyncio.run(main())
```

Examples:
- [examples/clock.py](examples/clock.py): a live clock.
- [examples/space.py](examples/space.py) and [examples/blackhole.py](examples/blackhole.py): looping scenes. Add `--slot N` to store one.
- [examples/story.py](examples/story.py): "First Contact", one continuous 64-second story cut into ten 6.4 s chapters in slots 1�10. A rocket leaves Earth, meets an alien and flies home, and the last frame leads back into the first.
- [examples/voyage.py](examples/voyage.py): a 10-scene space voyage stored in slots 1�10 and played in turn (Earth-rise, launch, warp, nebula, ringed planet, asteroids, black hole, galaxy, aurora, supernova). It is about 340 KB and takes about 1.5 minutes to upload; a dropped connection is reconnected and resumed.

## Protocol (as implemented in [src/ledmatrix/protocol.py](src/ledmatrix/protocol.py))

| | UUID |
|---|---|
| Service | `000000fa-0000-1000-8000-00805f9b34fb` |
| Write (with response) | `0000fa02-…` |
| Notify | `0000fa03-…` |

Commands are framed `[len_lo, len_hi, cmd, type, payload…]`, where `len` is the total frame length:

| Command | Bytes |
|---|---|
| Device info (reply byte 4 = type, `0x81` = 32×32) | `08 00 01 80 HH MM SS 00` |
| Brightness 0–100 | `05 00 04 80 LL` |
| Power on/off | `05 00 07 01 00/01` |
| Second setup step (after device info) | `04 00 05 80` |
| Playlist: stored slots to play | `LL 00 08 80 <count LE16> <slot�>` |
| Erase all slots | `04 00 03 80` |

**Images.** Send a whole PNG file, or a GIF for animation, in 12 KiB windows:

```
[len LE16] [02=png | 03=gif] 00 [00 first window | 02 later windows]
[file size LE32] [crc32 LE32] [00 png | 02 gif] [slot]  <file bytes…>
```

Each window goes out in ≤244-byte writes. The panel then sends a notification `05 00 .. .. SS`, where SS = 0/1 means "window OK" and 3 means "transfer done". Slot 0 shows the image without storing it. Slots 1–10 store it as well.

The panel accepts any normal PNG/GIF and decodes it itself, so the PC does not need to send raw pixels.

## Credits

Protocol knowledge comes from the MIT-licensed [pypixelcolor](https://github.com/lucagoc/pypixelcolor) project. It also supports the panel's built-in text rendering, clock, timer and rhythm modes: `pip install -e .[pypixelcolor]`.

## Notes

- **GIF palettes:** animations must use **one global palette**. By default, Pillow gives each frame its own local colour table, and the panel decodes those so slowly that it skips most frames. `ledmatrix.panel.encode_gif` builds a shared palette for all frames. Every animation sent through `Panel` goes through it.
