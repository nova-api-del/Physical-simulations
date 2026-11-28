"""Low-poly backgrounds: a new mesh, palette and composition for every seed."""
import math
import numpy as np
from PIL import Image, ImageDraw
from scipy.spatial import Delaunay

MESHES = ("mosaic", "crystal", "shards", "burst")
SCHEMES = ("duotone", "neighbours", "triad", "sunset")
LAYOUTS = ("diagonal", "blobs", "bands", "halo")


def _oklab(L, C, hue):
    return np.array([L, C * math.cos(hue), C * math.sin(hue)])


def _to_linear_rgb(lab):
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    l = (L + 0.3963377774 * a + 0.2158037573 * b) ** 3
    m = (L - 0.1055613458 * a - 0.0638541728 * b) ** 3
    s = (L - 0.0894841775 * a - 1.2914855480 * b) ** 3
    return np.stack([4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
                     -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
                     -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s], axis=-1)


def to_rgb(lab):
    """OKLab to 0-255 sRGB; colours the screen cannot show lose chroma, not hue."""
    lab = np.array(lab, np.float64)
    for _ in range(30):
        rgb = _to_linear_rgb(lab)
        outside = np.any((rgb < -0.001) | (rgb > 1.001), axis=-1)
        if not np.any(outside):
            break
        lab[..., 1:] = np.where(outside[..., None], lab[..., 1:] * 0.92, lab[..., 1:])
    rgb = np.clip(_to_linear_rgb(lab), 0, 1)
    rgb = np.where(rgb <= 0.0031308, 12.92 * rgb, 1.055 * rgb ** (1 / 2.4) - 0.055)
    return rgb * 255


def _palette(rng, scheme, dark):
    """Four colours: main field, strong accent, contrast corner, pale (or deep) rest."""
    h = rng.uniform(0, math.tau)
    side = rng.choice([-1, 1])
    rad = math.radians
    if scheme == "duotone":        # two opposite families
        accent, other, rest = h + side * rad(20), h + side * rad(rng.uniform(155, 200)), None
    elif scheme == "neighbours":   # calm, close hues
        accent, other, rest = h + side * rad(45), h - side * rad(rng.uniform(55, 85)), None
    elif scheme == "triad":
        accent, other, rest = h + side * rad(120), h - side * rad(120), h
    else:                          # sunset: a walk around the wheel
        accent, other, rest = h + side * rad(50), h + side * rad(110), h - side * rad(40)
    rest = other if rest is None else rest
    if dark:  # close to black, with one dim colour glowing through
        spec = [(rng.uniform(0.15, 0.20), rng.uniform(0.035, 0.065), h),
                (rng.uniform(0.24, 0.31), rng.uniform(0.070, 0.115), accent),
                (rng.uniform(0.11, 0.15), rng.uniform(0.025, 0.050), other),
                (rng.uniform(0.06, 0.10), rng.uniform(0.005, 0.022), rest)]
    else:
        spec = [(rng.uniform(0.80, 0.86), rng.uniform(0.09, 0.14), h),
                (rng.uniform(0.71, 0.77), rng.uniform(0.14, 0.19), accent),
                (rng.uniform(0.64, 0.72), rng.uniform(0.08, 0.13), other),
                (rng.uniform(0.93, 0.96), rng.uniform(0.015, 0.045), rest)]
    return [_oklab(*_clean(*c, dark)) for c in spec], h


def _clean(L, C, hue, dark):
    """Shaded yellows and oranges look brown or olive, so keep them out of the shadows."""
    muddy = max(0.0, 1 - abs(math.degrees(hue) % 360 - 85) / 55)
    if muddy == 0:
        return L, C, hue
    if dark:
        return L, C, hue + math.pi
    return L + min(1.0, muddy * 1.6) * max(0.0, 0.87 - L), C, hue


def _anchors(rng, layout, W, H):
    """Where each palette colour sits: a list of (x, y, colour index, reach)."""
    def at(x, y, c, reach):
        jx, jy = rng.uniform(-0.10, 0.10), rng.uniform(-0.06, 0.06)
        return ((x + jx) * W, (y + jy) * H, c, reach * W)

    flip = rng.random() < 0.5
    fx = (lambda x: 1 - x) if flip else (lambda x: x)
    if layout == "diagonal":
        pts = [at(fx(0.25), 0.30, 0, 0.34), at(fx(0.45), 0.18, 1, 0.20),
               at(fx(0.98), 0.04, 2, 0.30), at(fx(0.80), 0.72, 3, 0.36),
               at(fx(0.08), 0.74, 0, 0.30), at(fx(0.55), 0.97, 3, 0.30)]
    elif layout == "blobs":
        order = [0, 1, 2, 3, 0, 3, 1]
        rng.shuffle(order)
        spots = [(0.15, 0.08), (0.85, 0.20), (0.30, 0.38), (0.80, 0.52),
                 (0.15, 0.65), (0.70, 0.82), (0.30, 0.95)]
        pts = [at(x, y, c, 0.24) for (x, y), c in zip(spots, order)]
    elif layout == "bands":
        order = rng.choice([(2, 0, 1, 3), (3, 1, 0, 2), (2, 1, 0, 3), (3, 0, 1, 2)])
        tilt = rng.uniform(-0.12, 0.12)
        pts = [at(x, y + tilt * (x - 0.5), c, 0.28)
               for y, c in zip((0.08, 0.36, 0.64, 0.92), order) for x in (0.1, 0.5, 0.9)]
    else:  # halo: one glowing colour behind the rings, others in the corners
        centre, ring = rng.choice([(3, (0, 2, 1, 0)), (1, (0, 2, 0, 3)), (0, (2, 3, 1, 3))])
        pts = [at(0.5, 0.5, centre, 0.30)]
        pts += [at(x, y, c, 0.36) for (x, y), c in
                zip(((0.0, 0.05), (1.0, 0.12), (1.0, 0.90), (0.0, 0.95)), ring)]
    return pts


def _points(rng, nrng, style, W, H):
    cell = W * {"mosaic": rng.uniform(0.075, 0.10), "crystal": rng.uniform(0.13, 0.19),
                "shards": rng.uniform(0.09, 0.12), "burst": rng.uniform(0.09, 0.12)}[style]
    pad = cell * 2
    if style == "burst":
        fx, fy = rng.uniform(0.15, 0.85) * W, rng.uniform(0.2, 0.8) * H
        far = math.hypot(W, H) + pad
        pts = [(fx, fy)]
        r = cell * 0.5
        while r < far:
            n = max(6, int(math.tau * r / (cell * 1.25)))
            a = np.linspace(0, math.tau, n, endpoint=False) + rng.uniform(0, math.tau)
            a += nrng.uniform(-0.35, 0.35, n) * math.tau / n
            rr = r + nrng.uniform(-0.3, 0.3, n) * cell
            pts += list(zip(fx + rr * np.cos(a), fy + rr * np.sin(a)))
            r += cell * 0.85
        pts = np.array(pts)
        keep = ((pts[:, 0] > -pad) & (pts[:, 0] < W + pad)
                & (pts[:, 1] > -pad) & (pts[:, 1] < H + pad))
        pts = pts[keep]
        frame = np.array([(x, y) for x in (-pad, W / 2, W + pad)
                          for y in (-pad, H / 2, H + pad) if x != W / 2 or y != H / 2])
        return np.vstack([pts, frame])
    # shards live in a stretched space, so their triangles lean one way
    angle = rng.uniform(0, math.pi)
    stretch = rng.uniform(2.0, 2.8) if style == "shards" else 1.0
    half = math.hypot(W, H) / 2 + pad * 2
    xs = np.arange(-half * 1.05, half * 1.05, cell * math.sqrt(stretch))
    ys = np.arange(-half * 1.05, half * 1.05, cell / math.sqrt(stretch))
    gx, gy = np.meshgrid(xs, ys)
    gx[1::2] += (xs[1] - xs[0]) / 2
    jitter = 0.42 if style != "crystal" else 0.38
    gx = gx + nrng.uniform(-jitter, jitter, gx.shape) * (xs[1] - xs[0])
    gy = gy + nrng.uniform(-jitter, jitter, gy.shape) * (ys[1] - ys[0])
    c, s = math.cos(angle), math.sin(angle)
    return np.column_stack([(gx * c - gy * s).ravel() + W / 2,
                            (gx * s + gy * c).ravel() + H / 2])


def make_background(W, H, rng, nrng):
    """Return (H x W x 3 float32 picture, info). `info` describes what was drawn."""
    dark = rng.random() < 0.9  # mostly near-black, now and then a pale scene
    style = rng.choice(MESHES)
    scheme = rng.choice(SCHEMES)
    layout = rng.choice(LAYOUTS)
    colours, hue = _palette(rng, scheme, dark)

    pts = _points(rng, nrng, style, W, H)
    tri = Delaunay(pts).simplices
    corners = pts[tri]
    mid = corners.mean(axis=1)
    on_screen = ((corners[..., 0].max(1) >= 0) & (corners[..., 0].min(1) <= W)
                 & (corners[..., 1].max(1) >= 0) & (corners[..., 1].min(1) <= H))
    tri, corners, mid = tri[on_screen], corners[on_screen], mid[on_screen]

    # colour field: blend the anchors, with wavy borders so the areas look organic
    warp = mid.copy()
    for axis in (0, 1):
        for _ in range(2):
            f = rng.uniform(2.0, 4.5) / W
            a = rng.uniform(0, math.tau)
            wave = np.sin((mid[:, 0] * math.cos(a) + mid[:, 1] * math.sin(a)) * f
                          + rng.uniform(0, math.tau))
            warp[:, axis] += wave * W * 0.07
    anchors = _anchors(rng, layout, W, H)
    logw = np.stack([-((warp[:, 0] - x) ** 2 + (warp[:, 1] - y) ** 2) / (2 * r * r)
                     for x, y, _, r in anchors], axis=1) * 1.8
    weight = np.exp(logw - logw.max(axis=1, keepdims=True))
    weight /= weight.sum(axis=1, keepdims=True)
    lab = weight @ np.array([colours[c] for _, _, c, _ in anchors])

    # relief: give every vertex a height and light the facets from one side
    relief = {"mosaic": 0.045, "crystal": 0.075, "shards": 0.055, "burst": 0.05}[style]
    e1, e2 = corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]
    size = np.sqrt(np.median(np.abs(e1[:, 0] * e2[:, 1] - e1[:, 1] * e2[:, 0])))
    z = nrng.uniform(0, size * 0.45, len(pts))
    p3 = np.concatenate([corners, z[tri][..., None]], axis=2)
    normal = np.cross(p3[:, 1] - p3[:, 0], p3[:, 2] - p3[:, 0])
    normal *= np.where(normal[:, 2:] < 0, -1, 1)
    normal /= np.linalg.norm(normal, axis=1, keepdims=True) + 1e-9
    a = rng.uniform(0, math.tau)
    light = normal[:, 0] * math.cos(a) + normal[:, 1] * math.sin(a)
    light = np.clip(light / (light.std() + 1e-9), -2, 2) / 2
    lab[:, 0] += (light * relief + nrng.normal(0, 0.008, len(lab))) * (0.7 if dark else 1.0)
    # keep the rings readable on every facet
    lab[:, 0] = np.clip(lab[:, 0], *((0.07, 0.34) if dark else (0.60, 0.975)))
    rgb = np.rint(to_rgb(lab)).astype(int)

    scale = 2  # draw large, then shrink: clean edges
    img = Image.new("RGB", (W * scale, H * scale), tuple(rgb[0]))
    draw = ImageDraw.Draw(img)
    for shape, colour in zip(corners * scale, rgb):
        draw.polygon([tuple(p) for p in shape], fill=tuple(colour))
    img = img.resize((W, H), Image.LANCZOS)
    info = {"mesh": style, "scheme": scheme, "layout": layout, "dark": dark, "hue": hue}
    return np.asarray(img, np.float32).copy(), info
