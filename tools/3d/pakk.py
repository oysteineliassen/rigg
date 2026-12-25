"""Beskjærer rendrede rammer (gjennomsiktig bakgrunn) likt, legger dem på figurbakgrunnen og lagrer som WebP.

Bruk: python3 pakk.py <mappe med anim_NN.png> <ut-mappe>
"""
import glob, os, sys
from PIL import Image, ImageChops, ImageDraw

SRC, DST = sys.argv[1], sys.argv[2]
SIZE = 560  # 49 rammer i full størrelse må få plass i minnet (SOURCE_PX i Figure3d.kt)
BG = (38, 37, 35, 255)  # surfaceVariant i mørkt tema (0xFF262523), så figuren glir inn i flisene
# Holdøvelser: figuren rører seg nesten ikke, så støy og komprimering ses som flimmer. Nabobildene jevnes ut, og
# bildene komprimeres mindre.
HOLD = {"plank", "side_plank", "dead_hang", "wall_sit", "hollow_hold"}


def steady(ims, reach=5):
    """Veid snitt av hvert bilde og naboene. Rekka speiles i endene, slik appen spiller den fram og tilbake."""
    import numpy as np
    a, last = [np.asarray(im, np.float32) for im in ims], len(ims) - 1
    w = np.hanning(2 * reach + 3)[1:-1]
    w /= w.sum()
    at = lambda k: abs(k) if k <= last else 2 * last - k
    return [Image.fromarray(sum(w[j + reach] * a[at(k + j)] for j in range(-reach, reach + 1)).round().clip(0, 255).astype("uint8"))
            for k in range(len(a))]


def clean(im):
    """Fjerner den svakeste skyggen ytterst på gulvet, så bakgrunnen er helt jevn og går i ett med flisa i appen."""
    r, g, b, a = im.split()
    return Image.merge("RGBA", (r, g, b, a.point(lambda v: 0 if v < 14 else int((v - 14) * 50 / 36) if v < 50 else v)))


frames = [clean(Image.open(p).convert("RGBA")) for p in sorted(glob.glob(os.path.join(SRC, "anim_*.png")))]
# Felles utsnitt for alle rammene (så figuren ikke hopper), kvadratisk og med litt luft rundt. Bare figuren og
# utstyret teller, ikke skyggen på gulvet (svart), ellers blir figuren liten og skjev i flisa.
box = None
for im in frames:
    r, g, b, a = im.split()
    lit = ImageChops.multiply(ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v > 24 else 0),
                              a.point(lambda v: 255 if v > 200 else 0))
    b = lit.getbbox()
    box = b if box is None else (min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3]))
W = frames[0].width
side = min(W, int(max(box[2] - box[0], box[3] - box[1]) * 1.09))
# Holdes innenfor det som er rendret, så skyggen ikke får en rett kant.
x0, y0 = (max(0, min(W - side, (lo + hi - side) // 2)) for lo, hi in ((box[0], box[2]), (box[1], box[3])))
crop = (x0, y0, x0 + side, y0 + side)
os.makedirs(DST, exist_ok=True)
# Skyggen tones ut mot kanten av bildet, ellers ses en strek der den kuttes når flisa har samme farge.
f = side // 20
fade = Image.new("L", (side, side), 0)
d = ImageDraw.Draw(fade)
for i in range(f + 1):
    d.rectangle((i, i, side - 1 - i, side - 1 - i), fill=round(255 * (i / f) ** 2 * (3 - 2 * i / f)))
for old in glob.glob(os.path.join(DST, "*.webp")):
    os.remove(old)
done = []
for im in frames:
    bg = Image.new("RGBA", (side, side), BG)
    im = im.crop(crop)
    a = im.getchannel("A")
    # Bare skyggen (halvgjennomsiktig), ikke figuren.
    im.putalpha(Image.composite(a, ImageChops.multiply(a, fade), a.point(lambda v: 255 if v > 250 else 0)))
    bg.alpha_composite(im)
    done.append(bg.convert("RGB").resize((SIZE, SIZE), Image.LANCZOS))
hold = os.path.basename(os.path.normpath(DST)) in HOLD
for i, im in enumerate(steady(done) if hold else done):
    im.save(os.path.join(DST, f"{i:02d}.webp"), quality=95 if hold else 86, method=6)
print(len(frames), "rammer ->", DST)
