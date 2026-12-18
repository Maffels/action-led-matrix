# Protocol reference: iPixel Color BLE panels (Action ACT1026)

This describes how a PC talks to the panel over Bluetooth Low Energy. It is the protocol of the
**iPixel Color** phone app, which many cheap "LED pixel board" panels share.

Each entry is marked with its source:

- **Verified**: tested on our ACT1026 (32×32) and confirmed by what the panel did.
- **Observed**: seen in the panel's replies, but the meaning is not certain.
- **From [source]**: taken from another project and not tested here. See [Sources](#sources).

All multi-byte numbers are **little-endian**.

## 1. Discovery and GATT

| Item | Value | Status |
|---|---|---|
| Advertised name | `LED_BLE_` + 8 hex characters (ours: `LED_BLE_XXXXXXXX`) | Verified |
| Manufacturer data | company ID `0x5254`, payload `00 72 00 07 02 00 81` | Observed |
| Write characteristic | `0000fa02-0000-1000-8000-00805f9b34fb` (write and write-without-response) | Verified |
| Notify characteristic | `0000fa03-0000-1000-8000-00805f9b34fb` | Verified |
| Service | `000000fa-0000-1000-8000-00805f9b34fb` | Verified |
| Second vendor service | `0000ae00-…`, with `ae01` (write-without-response) and `ae02` (notify) | Observed, unused |

Other details:

- **One connection at a time** (Verified). If the phone app is connected, a PC cannot connect.
- **Name clash:** cheap LED strips and lamps also use the `LED_BLE_` name with a *different*
  protocol. Check that the device has service `0x00FA` (from ha-bk-light-panel).
- **USB is power only.** The panel creates no USB data device (Verified).

## 2. Framing

Every command is one frame:

```
[len_lo] [len_hi] [cmd] [type] [payload ...]        len = total frame length, header included
```

Writes larger than one BLE packet are split into chunks. This library uses 244-byte chunks
written *with* response. ha-bk-light-panel uses 509-byte chunks written *without* response,
which is faster.

### Replies (notifications on FA03)

| Reply | Meaning | Status |
|---|---|---|
| `05 00 <cmd> 80 01` | Command accepted. For example `05 00 08 80 01` for a playlist, `05 00 04 80 01` for brightness. | Verified |
| `05 00 02 00 03` | PNG upload complete | Verified |
| `05 00 03 00 01` | GIF upload: block received, send the next one | Verified |
| `05 00 03 00 03` | GIF upload complete | Verified |
| `05 00 0x 00 00` | Upload CRC check failed | From DonKracho |
| `0C 00 01 80 81 …` | Device-info reply. Byte 4 is the device type (`0x81` = 32×32). | Verified (type byte) |
| `08 00 05 80 0B 03 07 02` | Reply to the second setup step. Possibly firmware info. | Observed |

## 3. Commands

| Command | Bytes | Status |
|---|---|---|
| Device info (also sets the clock) | `08 00 01 80 HH MM SS 00` (last byte = language) | Verified |
| Second setup step | `04 00 05 80` | Verified (the panel replies) |
| Brightness 0–100 | `05 00 04 80 LL` | Verified |
| Playlist (stored slots to play in turn) | `LL 00 08 80 <count LE16> <slot> <slot> …` | Verified |
| Power on/off | `05 00 07 01 01` / `05 00 07 01 00` | From pypixelcolor, untested |
| Erase all stored slots | `04 00 03 80` | From pypixelcolor / DonKracho, untested |
| Delete some slots | `LL 00 02 01 <count LE16> <slot> …` | From DonKracho, untested, **may crash the firmware** |
| Schedule on/off | `09 00 11 80 <on> <idx> <days> HH MM` | From pypixelcolor, untested |
| "Validation" | `05 00 00 01 00` | From ha-bk-light-panel. On the ACT1026 it briefly plays the app's stored animations. |

pypixelcolor also implements the panel's own **text rendering, clock, timer, scoreboard, rhythm
(music) and "fun"** modes. None of those were tested here. They can be used through the optional
`pypixelcolor` dependency.

### Device types

Device-info byte 4 gives the panel size:

| Byte | Size | Byte | Size |
|---|---|---|---|
| `0x80` | 64×64 | `0x8A` | 64×32 |
| **`0x81`** | **32×32 (ACT1026)** | `0x8B` | 96×32 |
| `0x82` | 32×16 | `0x8C` | 128×32 |
| `0x83` | 64×16 (ACT1025) | `0x8D` | 96×32 |
| `0x84` | 96×16 | `0x8E` | 160×32 |
| `0x85` | 64×20 | `0x8F` | 192×32 |
| `0x86` | 128×32 | `0x90` | 256×32 |
| `0x87` | 144×16 | `0x91` | 320×32 |
| `0x88` | 192×16 | `0x92` | 384×32 |
| `0x89` | 48×24 | `0x93` | 448×32 |

The full list is from pypixelcolor. Only `0x81` was verified here.

## 4. Uploading pictures and animations

The panel takes **whole PNG or GIF files** and decodes them itself. The PC never sends raw pixels.

The file is sent in **blocks of up to 12 KiB** of file data. Each block is one frame:

```
[len LE16]        total length of this frame (15 + data in this block)
[kind]            02 = PNG, 03 = GIF
00
[option]          00 = first block, 02 = later blocks
[file size LE32]  size of the WHOLE file
[crc32 LE32]      CRC-32 of the WHOLE file
[mode]            00 = PNG, 02 = GIF
[slot]            see below
<up to 12 KiB of file data>
```

After each block, wait for the panel's reply: `… 01` means send the next block, and `… 03` means
the file is complete. Files of up to 63 KB (6 blocks) were verified. All of this is Verified.

### Slots

| Slot | Effect | Status |
|---|---|---|
| `0` or `101` | Shown at once and **not stored**. Lost on power loss. | Verified |
| `1`–`100` | **Stored** in the panel's memory, if the rules below are followed | Verified (slots 1–10, 20) |

The rules for storing (all Verified):

1. **Only GIFs are stored.** A PNG with a slot number is just shown. A still picture can be
   stored as a GIF of two identical frames.
2. **Send a playlist command naming the slot *before* uploading the GIF.** If the GIF comes
   first, the panel acknowledges it but does not keep it.
3. **Stored GIFs and the playlist survive power loss.** After power-up the panel plays the
   playlist.
4. When nothing is connected, the panel plays the playlist (from ha-bk-light-panel; it matches
   what we saw).
5. **A live upload (slot 0/101) replaces the playlist on screen.** Sending the *same* playlist
   again afterwards does **not** bring the stored slots back; uploading again does. Whether a
   *different* playlist works after a live picture was not tested.
6. The phone app saves its own animations from slot 1 upwards and overwrites what is there
   (from ha-bk-light-panel).

### Playlist timing (Verified, measured)

The panel repeats each slot **until at least about 5 seconds have passed**, then moves to the
next slot in the playlist:

| Loop length | Times played | On screen |
|---|---|---|
| 2.4 s | 3 | 7.2 s |
| 6.0 s | 1 | 6.0 s |
| 1.0 s | 5 | 5.0 s |

The threshold lies between 4.8 s and 5.0 s. **Slots longer than 5 s play exactly once**, so a
longer animation can be cut into chapters that join without a jump (see `examples/story.py`).

### GIF requirements

- **Use one global palette, with no per-frame (local) colour tables** (Verified). Pillow writes a
  local table for every frame by default. The panel decodes those so slowly that it skips most
  frames, and a scroll looks frozen. `ledmatrix.panel.encode_gif` builds one shared palette.
  Pass `palette=` to Pillow's `save()`, or it will still write local tables.
- Frame disposal 2 and per-frame durations work (Verified).
- **Colour:** the panel reportedly shows stored GIFs *without* the gamma correction it applies
  to live pictures, so dark colours can look brighter. ha-bk-light-panel applies gamma 2.2 to
  stored GIFs. This was not compared here.
- **Size:** 10 stored GIFs totalling 341 KB worked. The storage limit is unknown.

### Upload speed

Sending with write-with-response and 244-byte chunks takes about **0.2 s per KB**. A 63 KB GIF
takes about 14 s, and the 10-chapter story (258 KB) about 70 s. Bluetooth connections sometimes
drop during long uploads. `Panel.store_sequence` reconnects and resends the failed slot.

## 5. Power

The manual asks for **5 V, at least 2 A**. A PC USB port only promises 0.5 A (USB 2) or 0.9 A
(USB 3). That works for dark content at moderate brightness. Bright, full-screen content can make
colours shift (blue and white fade first), cause flicker, or reset the panel. Live content is lost
on a reset; stored slots are kept.

## Sources

- [pypixelcolor](https://github.com/lucagoc/pypixelcolor) (MIT): command set, device types, upload format.
- [ha-bk-light-panel](https://github.com/gatekeeper8/ha-bk-light-panel): ACT1026/ACT1025 Home
  Assistant integration. Source of the playlist-first order, live slot 101 and the second setup
  step. Based on [Bk-Light-AppBypass](https://github.com/Pupariaa/Bk-Light-AppBypass).
- [ESPHome-component-iPixel-ble](https://github.com/DonKracho/ESPHome-component-iPixel-ble), and
  its `docs/IPIXEL_COMMANDS_DEMYSTIFIED.md`: slot ranges, delete and clear, ack status codes.
- [iPIXEL protocol documentation](https://github.com/cagcoach/ha-ipixel-color/blob/main/iPIXEL-Protocol-Documentation.md)
  from ha-ipixel-color.
