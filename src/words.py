"""Read the words on a phone screen with the text reader built into Windows."""
import asyncio

import numpy as np
from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.storage.streams import DataWriter


def read_words(image):
    """RGB image -> [(line of text, (x0, y0, x1, y1))], top to bottom."""
    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise RuntimeError("Windows has no text reader installed (Settings > Language)")
    grey = np.asarray(image.convert("L"))
    pixels = np.dstack([grey, grey, grey, np.full_like(grey, 255)])
    writer = DataWriter()
    writer.write_bytes(pixels.tobytes())
    bitmap = SoftwareBitmap.create_copy_from_buffer(
        writer.detach_buffer(), BitmapPixelFormat.BGRA8, image.width, image.height)

    async def run():
        return await engine.recognize_async(bitmap)
    lines = []
    for line in asyncio.run(run()).lines:
        boxes = [w.bounding_rect for w in line.words]
        lines.append((line.text, (min(b.x for b in boxes), min(b.y for b in boxes),
                                  max(b.x + b.width for b in boxes),
                                  max(b.y + b.height for b in boxes))))
    return sorted(lines, key=lambda l: l[1][1])
