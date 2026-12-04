"""Bake original equirectangular nebula, gas giant and moon textures.

Run from the checkout with Python, NumPy, SciPy and Pillow. No network or input
images are needed. Both maps wrap continuously along the longitude seam.
"""

from pathlib import Path

import numpy as np
from PIL import Image
from scipy.ndimage import map_coordinates

ROOT = Path(__file__).resolve().parents[2]
TEXTURES = ROOT / "public" / "textures"
TAU = np.float32(2 * np.pi)


def noise(rng, u, v, columns, rows):
    """Periodic bicubic lattice sampled in normalized texture coordinates."""
    lattice = rng.uniform(-1, 1, (rows, columns)).astype(np.float32)
    coords = np.stack(np.broadcast_arrays(v * rows, u * columns))
    return map_coordinates(lattice, coords, order=3, mode="grid-wrap")


def fractal(rng, u, v, columns, rows, octaves=6, persistence=0.55):
    result = np.zeros(np.broadcast_shapes(u.shape, v.shape), dtype=np.float32)
    weight = 1.0
    for octave in range(octaves):
        factor = 2 ** octave
        result += weight * noise(rng, u, v, columns * factor, rows * factor)
        weight *= persistence
    return result


def coordinates(width, height):
    u = (np.arange(width, dtype=np.float32)[None, :] + 0.5) / width
    v = (np.arange(height, dtype=np.float32)[:, None] + 0.5) / height
    return u, v


def palette(values, stops, colors):
    return np.stack([
        np.interp(values, stops, channel).astype(np.float32)
        for channel in zip(*colors)
    ], axis=-1)


def bake_nebula():
    rng = np.random.default_rng(86436)
    u, v = coordinates(4096, 2048)
    lon = (u - 0.5) * TAU
    lat = (0.5 - v) * (TAU * 0.5)

    bend = fractal(rng, u, v, 14, 8, 4)
    billow = fractal(rng, u, v, 22, 12, 4)
    qu = u + 0.032 * bend + 0.008 * billow
    qv = v + 0.059 * billow + 0.012 * bend
    cloud = fractal(rng, qu, qv, 22, 13, 7, 0.53)
    current = fractal(rng, qu + 0.034 * cloud, qv, 22, 29, 6, 0.57)
    filament = fractal(rng, qu, qv + 0.015 * current, 35, 29, 6, 0.59)
    knots = fractal(rng, qu + 0.006 * current, qv + 0.009 * filament, 105, 78, 4, 0.58)
    stitched = np.abs(current + 0.38 * filament)
    grain = noise(rng, u, v, 880, 524)

    center = 0.015 + 0.47 * np.sin(lon + 0.25) + 0.16 * np.sin(2 * lon - 0.55)
    cross = lat - center + 0.14 * bend + 0.06 * current
    long_focus = 0.25 + 0.75 * np.exp(-((lon + 0.39) / 0.95)**2)
    fill = np.exp(-(cross / 0.49)**2) * long_focus
    core = np.exp(-((cross - 0.046) / 0.22)**2) * long_focus
    diffuse = np.exp(-((cross + 0.10) / 0.72)**2) * (0.61 + 0.37 * long_focus)
    dust = np.exp(-((cross + 0.058 + 0.15 * current) / 0.049)**2)
    dust *= np.clip(0.61 + 0.6 * filament, 0.0, 0.95) * long_focus

    cloud_density = np.clip(0.29 + 0.42 * cloud + 0.20 * current + 0.095 * knots, 0, 1)
    blue = (0.12 + cloud_density) * diffuse * (0.7 - 0.27 * dust)
    warm = np.clip(0.26 + 0.49 * current + 0.42 * filament, 0, 1)**1.39
    bright_folds = np.clip(1 - 4.4 * stitched, 0, 1)**2 * (0.32 + cloud_density)
    hot = (1.13 * warm + 0.32 * bright_folds) * core * (1 - 0.86 * dust)
    violet = (cloud_density**1.29 + 0.13 * bright_folds) * fill * (1 - 0.68 * dust)
    hue = np.clip(0.57 + 0.42 * billow - 0.29 * np.sin(lon + 0.8), 0, 1)
    wisps = np.clip(0.17 + 0.38 * knots + 0.32 * current, 0, 1)**2 * fill

    canvas = np.empty((v.shape[0], u.shape[1], 3), dtype=np.float32)
    canvas[:, :, 0] = 4 + 31 * blue + 70 * violet + hot * (119 + 36 * hue) + 32 * wisps + 1.2 * grain
    canvas[:, :, 1] = 7 + 47 * blue + 24 * violet + hot * (42 + 31 * hue) + 38 * wisps + 1.2 * grain
    canvas[:, :, 2] = 15 + 92 * blue + 87 * violet + hot * (104 - 30 * hue) + 69 * wisps + 1.4 * grain

    # Keep stars as point sprites in the game to preserve pin-sharp detail.
    Image.fromarray(canvas.clip(0, 255).astype(np.uint8)).save(
        TEXTURES / "nebula.webp", "WEBP", quality=88, method=6
    )


def apply_vortex(u, v, center_u, center_v, radius, aspect, strength):
    x = ((u - center_u + 0.5) % 1 - 0.5) * aspect
    y = v - center_v
    distance = np.sqrt(x*x + y*y)
    angle = strength * np.exp(-(distance / radius)**2)
    cos_angle = np.cos(angle)
    sin_angle = np.sin(angle)
    return (u + ((cos_angle - 1) * x - sin_angle * y) / aspect,
            v + sin_angle*x + (cos_angle - 1)*y)


def bake_gas_giant():
    rng = np.random.default_rng(10154)
    u, v = coordinates(2560, 1280)
    qu, qv = u, v
    vortices = [
        (0.58, 0.54, 0.034, 0.51, 2.4),
        (0.34, 0.38, 0.022, 0.79, -1.8),
        (0.18, 0.55, 0.016, 0.60, -2.3),
        (0.92, 0.43, 0.021, 0.56, 1.95),
        (0.47, 0.63, 0.016, 0.78, 3.1),
        (0.78, 0.36, 0.014, 0.62, 2.9),
    ]
    for params in vortices:
        qu, qv = apply_vortex(qu, qv, *params)

    ripple = fractal(rng, qu, qv, 25, 30, 5, 0.49)
    wind = fractal(rng, qu, qv, 11, 55, 5, 0.58)
    turbulence = fractal(rng, qu + 0.017 * ripple, qv + 0.011 * wind, 31, 52, 5)
    stream = fractal(rng, qu + 0.012 * wind, qv + 0.014 * turbulence, 16, 158, 4, 0.48)
    lat = qv + 0.010 * ripple + 0.006 * wind + 0.003 * turbulence

    stripes = (0.17 * np.cos(TAU * (lat * 6.4 + 0.21))
               + 0.095 * np.sin(TAU * (lat * 16.7 - 0.125))
               + 0.060 * np.sin(TAU * (lat * 31 + 0.22 * turbulence))
               + 0.032 * np.sin(TAU * (lat * 70 + 0.34 * stream)))
    eq = np.exp(-((lat - 0.478) / 0.033)**2)
    stormline = np.exp(-((lat - 0.595 - 0.003 * ripple) / 0.014)**2)
    density = np.clip(0.56 + stripes + 0.16 * wind + 0.11 * stream
                      + 0.07 * turbulence + 0.14 * eq - 0.09 * stormline, 0, 1)
    canvas = palette(density, [0, 0.21, 0.47, 0.63, 0.80, 1], [
        (38, 43, 74), (83, 87, 125), (132, 144, 164),
        (181, 176, 183), (216, 199, 186), (248, 229, 205),
    ])
    icy_poles = np.clip((np.abs(v - 0.5) - 0.25) / 0.27, 0, 0.78)
    canvas = canvas * (1 - 0.47 * icy_poles[:, :, None]) + np.array(
        [73, 118, 170], dtype=np.float32
    ) * (0.47 * icy_poles[:, :, None])
    Image.fromarray(canvas.clip(0, 255).astype(np.uint8)).save(
        TEXTURES / "gas-giant.webp", "WEBP", quality=92, method=6
    )


def bake_moon():
    rng = np.random.default_rng(9863)
    u, v = coordinates(1024, 512)
    pressure = fractal(rng, u, v, 14, 9, 6, 0.64)
    qu, qv = u + 0.009 * pressure, v + 0.008 * pressure
    stone = fractal(rng, qu, qv, 28, 17, 5, 0.64)
    terrain = 0.105 * pressure + 0.07 * stone
    ejecta = np.zeros(terrain.shape, dtype=np.float32)
    cos_lat = np.maximum(0.24, np.sin(v * (TAU * 0.5)))
    for diameter in sorted(rng.uniform(0.11, 0.38, 94)**2, reverse=True):
        x = ((u - rng.random() + 0.5) % 1 - 0.5) * 2 * cos_lat
        y = v - rng.uniform(0.035, 0.965)
        distance = np.sqrt(x*x+y*y) / diameter + 0.10 * stone
        hollow = np.maximum(0, 1 - distance**2)**1.35
        crest = np.exp(-((distance - 0.88) / 0.14)**2)
        apron = np.exp(-((distance - 1.02) / 0.34)**2)
        terrain += diameter**0.37 * (0.32 * crest - 0.58 * hollow)
        ejecta += diameter**0.44 * (0.41 * apron - 0.10 * hollow)
    surface = 0.53 + 0.15 * stone + 0.10 * pressure + 0.38 * ejecta
    slope = np.roll(terrain, -2, axis=1) - np.roll(terrain, 2, axis=1)
    slope += 0.54 * (np.roll(terrain, 1, axis=0) - np.roll(terrain, -1, axis=0))
    surface = np.clip(surface + 1.75 * slope, 0, 1)
    canvas = palette(surface, [0.0, 0.33, 0.56, 1.0], [
        (36, 39, 49), (83, 91, 107), (147, 161, 179), (223, 229, 244),
    ])
    Image.fromarray(canvas.clip(0, 255).astype(np.uint8)).save(
        TEXTURES / "icy-moon.webp", "WEBP", quality=90, method=6
    )


if __name__ == "__main__":
    TEXTURES.mkdir(parents=True, exist_ok=True)
    bake_moon()
    bake_nebula()
    bake_gas_giant()
