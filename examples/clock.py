"""Show a live HH:MM clock on the panel, updated every minute."""
import asyncio, os, time
from PIL import Image, ImageDraw
from ledmatrix import Panel

async def main():
    async with Panel(os.environ.get("LEDMATRIX_ADDR", "AA:BB:CC:DD:EE:FF")) as p:
        while True:
            img = Image.new("RGB", (p.width, p.height))
            d = ImageDraw.Draw(img)
            d.text((5, 4), time.strftime("%H"), fill=(255, 140, 0))
            d.text((5, 17), time.strftime("%M"), fill=(0, 200, 255))
            await p.show_image(img)
            await asyncio.sleep(60 - time.time() % 60)

asyncio.run(main())
