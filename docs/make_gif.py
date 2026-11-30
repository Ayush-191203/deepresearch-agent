"""Assemble PNG frames into an optimised GIF.  uv run --with pillow python docs/make_gif.py frames out.gif"""

import sys
from pathlib import Path

from PIL import Image

src, out = Path(sys.argv[1]), sys.argv[2]
width = int(sys.argv[3]) if len(sys.argv) > 3 else 960
files = sorted(src.glob("*.png"))
frames = []
for f in files[::2]:  # ~2x speed-up and half the size
    im = Image.open(f).convert("RGB")
    im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
    frames.append(im.quantize(colors=128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
durations = [110] * len(frames)
durations[-1] = 2500
frames[0].save(out, save_all=True, append_images=frames[1:], duration=durations, loop=0, optimize=True)
print(out, len(frames), "frames", round(Path(out).stat().st_size / 1e6, 2), "MB")
