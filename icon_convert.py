from PIL import Image, ImageDraw
import sys

SRC = sys.argv[1] if len(sys.argv) > 1 else "icon_source.png"
img = Image.open(SRC).convert("RGB")
w, h = img.size

# Find the tile edges: first row/col that differs from the dark surround
bg = img.getpixel((5, 5))
def differs(p):
    return sum(abs(a - b) for a, b in zip(p, bg)) > 60

mid = h // 2
left = next(x for x in range(w) if differs(img.getpixel((x, mid))))
right = next(x for x in range(w - 1, -1, -1) if differs(img.getpixel((x, mid))))
top = next(y for y in range(h) if differs(img.getpixel((mid, y))))
bottom = next(y for y in range(h - 1, -1, -1) if differs(img.getpixel((mid, y))))

side = min(right - left, bottom - top)
cx, cy = (left + right) // 2, (top + bottom) // 2
box = (cx - side // 2, cy - side // 2, cx + side // 2, cy + side // 2)
tile = img.crop(box)

# Rounded-corner mask (supersampled for smooth edges)
S = 4
n = tile.size[0]
mask = Image.new("L", (n * S, n * S), 0)
ImageDraw.Draw(mask).rounded_rectangle(
    (0, 0, n * S - 1, n * S - 1), radius=int(n * 0.225) * S, fill=255)
mask = mask.resize((n, n), Image.LANCZOS)
tile = tile.convert("RGBA")
tile.putalpha(mask)

tile.resize((512, 512), Image.LANCZOS).save("app.png")
tile.save("app.ico", sizes=[(s, s) for s in (16, 24, 32, 48, 64, 128, 256)])
print("done: app.ico, app.png")