# Findings: how we worked out this panel

A log of the tests behind this library, in order, with what each one showed. The protocol
details are summarised in [PROTOCOL.md](PROTOCOL.md). This file explains *how* we know them.

Panel: Action "Led-pixelbord" (art. 3217439), packaging "ACT1026", 32×32 RGB, 13×13 cm.
PC: Windows 11, built-in Intel Bluetooth, Python 3.14, bleak.

## 1. Identifying the panel

- **USB:** plugging the panel in created no new USB device. The cable only supplies power.
- **Bluetooth scan:** the strongest signal (−50 dBm) was `LED_BLE_XXXXXXXX` at
  `AA:BB:CC:DD:EE:FF`, which matches the naming of iPixel Color devices.
- **Services:** the panel exposes service `0x00FA` with characteristics `FA02` (write) and
  `FA03` (notify), the iPixel Color layout. It also has an unused `0xAE00` service.
- **Device info:** the reply carried type byte `0x81`, which means 32×32.
- **First tests:** brightness, a PNG test pattern and a GIF were all acknowledged and shown.

## 2. Animations skipped frames, so scrolling text looked frozen

**What happened:** scrolling text showed the "H" entering from the right and then stopping one
pixel from the edge. A 60-frame counter test (00–59 at 0.3 s per frame) looped, but jumped
irregularly ("0 → 1 → 11 …"), skipping between 1 and more than 10 numbers at a time.

**Cause:** the whole file arrived (every upload block was acknowledged, CRC OK), so the transfer
was fine. The difference was the GIF's structure. Pillow gives **every frame its own colour
table**, and the panel decodes those too slowly to keep up.

**Fix:** encode all frames with **one shared palette** and no per-frame tables. With Pillow, the
only way that worked was to pass `palette=` to `save()`. The same counter then played every
frame smoothly, and the file was half the size. This is now `encode_gif()`.

## 3. Saving to a slot: five attempts

**Goal:** keep an animation on the panel after a power cut.

| # | What we sent | Result |
|---|---|---|
| 1 | 63 KB GIF to slot 1, then "show slot 1". Power cycle. | After power-up the panel showed its default "LED" picture |
| 2 | "Show slot 1" after the reboot | Still the default picture |
| 3 | PNG with slot 2, then a blue live PNG, then "show slot 2" | Blue: nothing was stored |
| 4 | 1 KB **GIF** to slot 2, blue live PNG, then playlist [2] | Blue: still not stored |
| 5 | **Playlist [20] first**, then the GIF to slot 20, blue to slot 101, then playlist [20] | The GIF played. Blue then stayed. |
| 6 | Power cycle after test 5 | **The slot-20 GIF came back** |

Reading the source of ha-bk-light-panel (written for the ACT1026) after test 4 gave the key
detail. It sends the **playlist command first and the GIF after it**, "as the phone app does".
pypixelcolor's "show slot" command is really that playlist command (`08 80`).

Conclusions:

- Only GIFs are stored, and only when a playlist naming the slot comes first.
- Stored content and the playlist survive power loss, and the panel plays the playlist on start-up.
- After a live picture, sending the same playlist again does not switch back (tests 4 and 5).
- A 63 KB GIF (6 upload blocks) stored in slot 1 the correct way also survived a power cycle, so
  multi-block uploads store fine.

## 4. Playlist timing: the "5-second rule"

**Question:** in a playlist, how long does each slot stay on screen?

**Test:** three counters with different loop lengths in slots 1–3:

| Slot | Loop | Times you saw it count |
|---|---|---|
| red | 2.4 s | 3 |
| green | 6.0 s | 1 |
| blue | 1.0 s | 5 |

**Conclusion:** the panel repeats a slot until at least about 5 s have passed. 4.8 s was not
enough, 5.0 s was. So slots longer than 5 s play exactly once.

**Use:** `examples/story.py` renders one 64-second story and cuts it into ten 6.4 s chapters. You
confirmed it **flows smoothly** from slot to slot on the panel. The joins were also checked in
the rendered frames: each change between chapters is no bigger than a normal frame-to-frame step.

## 5. Bluetooth drops during long uploads

The first attempt to store ten scenes (about 340 KB) failed with `BleakError: disconnected`
partway through the first slot. Retrying the same slot on its own worked, as did the full
upload afterwards. `store_sequence()` now reconnects, resends the playlist and retries the slot
(3 attempts) when the connection drops.

## 6. Power

Not measured. The manual asks for 5 V, at least 2 A. The panel runs from a PC USB port with
dark content at 60% brightness. See [PROTOCOL.md § Power](PROTOCOL.md#5-power) for what
undervoltage usually looks like.

## Open questions

- **Getting stored content back after a live picture.** Does a *different* playlist (for example
  `[21]` then `[20]`) switch back without re-uploading?
- **Storage capacity.** 341 KB across 10 slots worked. Where is the limit, and what happens there?
- **Gamma.** Do stored GIFs look brighter than the same picture sent live, as ha-bk-light-panel
  reports?
- **Commands not tested here:** power, erase, delete, schedule, and the panel's built-in
  text/clock/rhythm modes.
- **Faster uploads.** Write-without-response and larger chunks (as ha-bk-light-panel does) should
  speed things up.
- **Slot 20** still holds the test "2" GIF from test 5. It is not in the playlist, so it never
  plays. It was left alone because a source warns that the delete command can crash the firmware.
