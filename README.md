# action-led-matrix

Control the **Action "Led-pixelbord" (ACT1026)**, a 32×32 RGB LED matrix, from a Windows PC over
Bluetooth, without the phone app. You can show pictures, animations and text, and store
animations on the panel so they keep playing after a power cut.

The panel uses the Bluetooth protocol of the **iPixel Color** phone app, which many cheap
"LED pixel display" panels share. Other iPixel Color panels should work too, and the size is
detected automatically. Only the 32×32 ACT1026 has been tested.

- **[docs/PROTOCOL.md](docs/PROTOCOL.md):** the Bluetooth protocol, byte by byte.
- **[docs/FINDINGS.md](docs/FINDINGS.md):** how we worked it out: the tests, the dead ends and the open questions.

## The panel

| | |
|---|---|
| Sold as | Action "Led-pixelbord", art. 3217439 (B.K. Light / MAL ACT1026), about €10 |
| Display | 32×32 RGB LEDs, 13×13 cm |
| Power | USB-A, 5 V. The manual asks for at least 2 A. The USB cable carries power only, no data. |
| Control | Bluetooth LE. Advertises as `LED_BLE_xxxxxxxx`. |
| Phone app | iPixel Color |

Only **one device can be connected at a time.** Close the phone app, or stop other scripts,
before connecting from the PC.

## Setup

Requires Windows with Bluetooth and Python 3.10 or newer.

```powershell
git clone https://github.com/Maffels/action-led-matrix
cd action-led-matrix
python -m venv .venv
.\.venv\Scripts\pip install -e .
```

Optionally, store your panel's address (from `ledmatrix scan`) so the commands don't have to scan for it first:

```powershell
$env:LEDMATRIX_ADDR = "AA:BB:CC:DD:EE:FF"
```

Without it, the CLI and the example scripts connect to the nearest panel they find.

## Command line

Run `.\.venv\Scripts\python -m ledmatrix <command>`. After `pip install -e .`, `ledmatrix <command>`
also works inside the venv. `--addr` goes **before** the command, for example
`ledmatrix --addr AA:BB:CC:DD:EE:FF info`.

| Command | What it does |
|---|---|
| `scan` | List panels nearby (address, name, signal strength) |
| `info` | Connect and show the device type and resolution |
| `text "Hello" [--color ff0000] [--scroll] [--speed 60]` | Show text. Text that doesn't fit scrolls automatically. `--speed` is milliseconds per pixel. |
| `image file.png` | Show a picture or animated GIF now (not stored) |
| `image file.gif --slot N` | **Store** it in slot N (1–100) and play it. Survives power loss. |
| `playlist 1 2 3` | Choose which stored slots play, in turn |
| `fill 0000ff` | Fill the screen with one colour |
| `brightness 40` | Brightness 0–100 |
| `power off` / `power on` | Screen off/on (untested) |

## Python

```python
import asyncio
from PIL import Image, ImageDraw
from ledmatrix import Panel

async def main():
    async with Panel("AA:BB:CC:DD:EE:FF") as p:          # connects; p.width / p.height = 32
        img = Image.new("RGB", (p.width, p.height))
        ImageDraw.Draw(img).ellipse([4, 4, 27, 27], fill=(255, 0, 80))
        await p.show_image(img)                           # show now

        frames = [...]                                    # a list of PIL images
        await p.store_animation(frames, 100, slot=1)      # keep it: survives power loss

asyncio.run(main())
```

### `Panel(address)`

Use it as `async with Panel(addr) as p:`. Connecting reads the panel size into `p.width`,
`p.height` and `p.device_type`.

| Method | What it does |
|---|---|
| `show_image(img_or_path)` | Show a picture or animated GIF now (resized to fit) |
| `show_animation(frames, durations=100)` | Play frames now. `durations` is ms per frame, or a list. |
| `show_text(text, color, bg, scroll=None, speed_ms=60, font=None)` | Text rendered on the PC. Scrolls when it doesn't fit. |
| `fill(rgb)` | One colour |
| `store_animation(frames, durations, slot=1, playlist=None)` | Store in slot 1–100 and play it. `playlist` sets what plays afterwards (default: only this slot). |
| `store_image(img_or_path, slot=1)` | Store a picture or GIF file |
| `store_sequence([(frames, durations), ...], first_slot=1, colors=256, progress=None)` | Store several animations in consecutive slots and play them in turn. Reconnects if Bluetooth drops. |
| `set_playlist([1, 2, 3])` | Choose which stored slots play |
| `brightness(level)` / `power(on)` | Brightness 0–100, screen on/off |
| `upload(data, gif, slot)` / `send(raw_bytes)` | Low level: send a file or a raw command |

Also available:
- `find_panels(timeout=8)` returns `[(address, name, rssi), ...]`.
- `ledmatrix.panel.encode_gif(frames, durations, colors=256)` returns GIF bytes in the format the panel plays smoothly.
- `ledmatrix.protocol` builds the raw command bytes (see [PROTOCOL.md](docs/PROTOCOL.md)).

## Storing content on the panel

Content you **show** is lost when the panel loses power. Content you **store** stays, and the
panel plays it on start-up and whenever nothing is connected.

- Only **GIFs** can be stored, in **slots 1–100**. The library converts still pictures for you.
- The panel only keeps a GIF if it first receives a **playlist naming that slot**. The `store_*`
  methods handle this. If you build commands by hand, send the playlist first.
- In a playlist, each slot **repeats until about 5 seconds have passed**. Animations longer than
  5 s play exactly once, so you can cut one long animation into chapters that join up without a
  jump. `examples/story.py` does this.
- Showing something live (text, `fill`, `image` without `--slot`) takes over the screen.
  Sending the same playlist again does not bring the stored animations back; store them again
  (rerun the script) instead.
- The phone app also saves to slots from 1 upwards, so using it can overwrite your slots.

## Examples

Run from the repo folder with `.\.venv\Scripts\python examples\<name>.py`. Every animation script
has `--preview file.gif --no-send` to write an enlarged preview without touching the panel
(`voyage.py` uses `--preview-dir folder`).

| Script | What it is | Store with |
|---|---|---|
| [clock.py](examples/clock.py) | Live HH:MM clock, updated every minute. Keeps running until stopped. | (live only) |
| [space.py](examples/space.py) | Ringed planet, orbiting moon, nebula, parallax stars, meteor (4.5 s loop) | `--slot N` |
| [blackhole.py](examples/blackhole.py) | Black hole with a swirling disk, bent light and orbiting stars (3.8 s loop) | `--slot N` |
| [voyage.py](examples/voyage.py) | 10 separate space scenes in slots 1–10 (about 340 KB, about 1.5 min upload) | stores by default |
| [story.py](examples/story.py) | **"First Contact"**: one continuous 64-second story across slots 1–10 (258 KB, about 70 s upload) | stores by default |

"First Contact" chapters, 6.4 s each: 1 Home, 2 Liftoff, 3 Leaving Earth, 4 Warp,
5 Asteroids, 6 Arrival, 7 Landing, 8 Contact, 9 Farewell, 10 Homecoming. The last frame leads
back into the first.

**On the panel now:** "First Contact" in slots 1–10, with playlist 1–10. Slot 20 holds an old
test GIF that is not in the playlist.

## Troubleshooting

| Problem | Cause and fix |
|---|---|
| `scan` finds nothing, or connecting fails | The phone app or another script is still connected. Close it. Move closer. Check that Bluetooth is on. |
| Animations stutter or skip frames | The GIF has a colour table per frame. Send animations through `Panel` / `encode_gif`, not as raw Pillow GIFs. |
| Stored animation gone after a power cut | It was uploaded without a playlist first. Use `store_*` / `image --slot`. |
| Stored animations stopped playing | A live picture took over. Rerun the store script, for example `python examples\story.py`. |
| `BleakError: disconnected` during upload | Bluetooth dropped. `store_sequence` retries by itself. For a single upload, run it again. |
| Colours turn yellow or pink, flicker, or the panel resets | Not enough power. Use a 5 V / 2 A charger instead of a PC port, or lower the brightness. |
| The example uses the wrong panel | Set `$env:LEDMATRIX_ADDR` to your panel's address (from `scan`). |

## Project layout

```
src/ledmatrix/protocol.py   raw command bytes, upload framing, constants
src/ledmatrix/panel.py      Panel class (bleak + Pillow), encode_gif, find_panels
src/ledmatrix/__main__.py   command line
examples/                   clock, space, blackhole, voyage, story
docs/PROTOCOL.md            protocol reference
docs/FINDINGS.md            test log and open questions
```

## Related projects and credits

- [pypixelcolor](https://github.com/lucagoc/pypixelcolor) (MIT): the main source for the command
  set. Install the extra with `pip install -e .[pypixelcolor]` to use its built-in text, clock,
  timer and rhythm modes.
- [ha-bk-light-panel](https://github.com/gatekeeper8/ha-bk-light-panel): a Home Assistant
  integration for this exact panel. Its source showed the playlist-first rule for storing.
- [ha-ble-led-pixel-display](https://github.com/sphings79/ha-ble-led-pixel-display): a Home
  Assistant integration for iPixel panels in general.
- [ESPHome-component-iPixel-ble](https://github.com/DonKracho/ESPHome-component-iPixel-ble): an
  ESP32 bridge, with detailed command notes.

This project is not affiliated with Action, B.K. Light or the iPixel Color app.

## License

[MIT](LICENSE): free to use, change and share, including in other projects. Keep the copyright notice.
