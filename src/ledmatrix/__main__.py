"""CLI:  python -m ledmatrix <command> [args]   (set LEDMATRIX_ADDR or use --addr)"""
import argparse
import asyncio
import os

from PIL import Image

from . import Panel, find_panels


def main():
    ap = argparse.ArgumentParser(prog="ledmatrix")
    ap.add_argument("--addr", default=os.environ.get("LEDMATRIX_ADDR"))
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("scan")
    sub.add_parser("info")
    s = sub.add_parser("image"); s.add_argument("path"); s.add_argument("--slot", type=int, default=0)
    s = sub.add_parser("text"); s.add_argument("text"); s.add_argument("--color", default="ffffff")
    s.add_argument("--scroll", action="store_true"); s.add_argument("--speed", type=int, default=60)
    s = sub.add_parser("fill"); s.add_argument("color")
    s = sub.add_parser("brightness"); s.add_argument("level", type=int)
    s = sub.add_parser("power"); s.add_argument("state", choices=["on", "off"])
    s = sub.add_parser("slot"); s.add_argument("n", type=int)
    a = ap.parse_args()

    async def run():
        if a.cmd == "scan":
            for addr, name, rssi in await find_panels():
                print(f"{addr}  {name}  rssi={rssi}")
            return
        addr = a.addr
        if not addr:
            found = await find_panels()
            if not found:
                raise SystemExit("no panel found; pass --addr")
            addr = found[0][0]
        async with Panel(addr) as pnl:
            hexrgb = lambda h: tuple(int(h.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
            if a.cmd == "info":
                print(f"{addr}: type={pnl.device_type} size={pnl.width}x{pnl.height}")
            elif a.cmd == "image":
                await pnl.show_image(Image.open(a.path), slot=a.slot)
            elif a.cmd == "text":
                await pnl.show_text(a.text, color=hexrgb(a.color), scroll=a.scroll or None, speed_ms=a.speed)
            elif a.cmd == "fill":
                await pnl.fill(hexrgb(a.color))
            elif a.cmd == "brightness":
                await pnl.brightness(a.level)
            elif a.cmd == "power":
                await pnl.power(a.state == "on")
            elif a.cmd == "slot":
                await pnl.show_slot(a.n)

    asyncio.run(run())


if __name__ == "__main__":
    main()
