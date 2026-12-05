"""Bake Actarus's repeatable textile and shell finishes into packed Blender images.

The returned tuples are (roughness, tangent normal, sRGB base color). Each
surface's roughness follows the same structure as its color and relief.
"""

import bpy
import numpy as np


def coordinates(size):
    sample = (np.arange(size, dtype=np.float32) + 0.5) / size
    return np.meshgrid(sample, sample)


def periodic_noise(rng, u, v, columns, rows):
    lattice = rng.uniform(-1, 1, (rows, columns)).astype(np.float32)
    x, y = u * columns, v * rows
    ix, iy = np.floor(x).astype(np.int32), np.floor(y).astype(np.int32)
    sx, sy = x - ix, y - iy
    sx, sy = sx * sx * (3 - 2 * sx), sy * sy * (3 - 2 * sy)
    a = lattice[iy % rows, ix % columns] * (1 - sx) + lattice[iy % rows, (ix + 1) % columns] * sx
    b = lattice[(iy + 1) % rows, ix % columns] * (1 - sx) + lattice[(iy + 1) % rows, (ix + 1) % columns] * sx
    return a * (1 - sy) + b * sy


def image_from_map(name, values, *, srgb=False):
    height, width = values.shape[:2]
    pixels = np.ones((height, width, 4), dtype=np.float32)
    pixels[..., :3] = values[..., None] if values.ndim == 2 else values
    np.clip(pixels, 0, 1, out=pixels)
    image = bpy.data.images.new(name, width, height, alpha=False, float_buffer=False)
    image.colorspace_settings.name = "sRGB" if srgb else "Non-Color"
    image.file_format = "PNG"
    image.pixels.foreach_set(pixels.ravel())
    image.pack()
    return image


def normal_from_height(height, relief, *, along_u=1.0, along_v=1.0):
    du = 0.5 * (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1))
    dv = 0.5 * (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0))
    normal = np.stack((-du * relief * along_u, -dv * relief * along_v, np.ones_like(height)), axis=-1)
    return normal / np.linalg.norm(normal, axis=-1, keepdims=True) * 0.5 + 0.5


def tinted_map(rgb, shade, *, red_bias=0.0):
    response = np.array([1.0 + 0.6 * red_bias, 0.60 - 0.5 * red_bias, 0.69 - 0.4 * red_bias])
    return np.asarray(rgb, dtype=np.float32) + shade[..., None] * response


def pack_finish(name, roughness, normal, color):
    return (
        image_from_map(f"{name} · roughness", roughness),
        image_from_map(f"{name} · tangent normal", normal),
        image_from_map(f"{name} · albedo", color, srgb=True),
    )


def woven_textile():
    rng = np.random.default_rng(4110)
    u, v = coordinates(176)
    tension = periodic_noise(rng, u, v, 16, 13)
    twist = periodic_noise(rng, u, v, 12, 16)
    warp_x = u * 10 + tension * 0.071
    weft_y = v * 8 + twist * 0.065
    warp_center = warp_x - np.floor(warp_x + 0.5)
    weft_center = weft_y - np.floor(weft_y + 0.5)

    warp_over = 0.5 + 0.5 * np.cos(np.pi * np.floor(warp_x + 0.5)) * np.cos(np.pi * weft_y)
    weft_over = 0.5 - 0.5 * np.cos(np.pi * np.floor(weft_y + 0.5)) * np.cos(np.pi * warp_x)
    warp = np.exp(-(warp_center / 0.328)**2) * (0.57 + 0.43 * warp_over)
    weft = np.exp(-(weft_center / 0.317)**2) * (0.63 + 0.35 * weft_over)

    # Spun plies follow each yarn. Small shifts in tension keep their paths coherent.
    warp_plies = np.cos(2 * np.pi * (warp_center * 4.1 + v * 10 + 0.26 * tension)) * warp
    weft_plies = np.cos(2 * np.pi * (weft_center * 3.8 - u * 12 + 0.26 * twist)) * weft
    fibers = 0.50 * (warp_plies + weft_plies)
    yarn = np.maximum(warp, weft)
    weave = yarn + 0.074 * fibers
    roughness = 0.765 + 0.071 * (0.67 - yarn) - 0.029 * fibers + 0.016 * tension
    normal = normal_from_height(weave, 1.10, along_u=0.85)

    yarn_dye = periodic_noise(rng, u, v, 19, 16)
    loose_fibers = periodic_noise(rng, u, v, 73, 71)
    dye = 0.049 * (yarn - 0.66) + 0.026 * yarn_dye + 0.021 * fibers + 0.009 * loose_fibers
    rough_map = image_from_map("Actarus woven polyamide · roughness", roughness)
    normal_map = image_from_map("Actarus woven polyamide · tangent normal", normal)
    torso = tinted_map((0.623, 0.108, 0.148), dye, red_bias=0.38)
    sleeves = tinted_map((0.648, 0.119, 0.161), dye, red_bias=0.38)
    return (
        (rough_map, normal_map, image_from_map("Actarus jacket · scarlet yarn", torso, srgb=True)),
        (rough_map, normal_map, image_from_map("Actarus sleeves · scarlet yarn", sleeves, srgb=True)),
    )


def leather_pebbles(rng, u, v, columns, rows):
    sites = rng.uniform(0.17, 0.83, (rows, columns, 2))
    x, y = u * columns, v * rows
    ix, iy = x.astype(np.int32), y.astype(np.int32)
    closest = np.full(x.shape, np.inf)
    runner_up = closest.copy()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            sx, sy = np.moveaxis(sites[(iy + dy) % rows, (ix + dx) % columns], -1, 0)
            distance = (x - (ix + dx + sx))**2 + (y - (iy + dy + sy))**2
            runner_up = np.minimum(runner_up, np.maximum(distance, closest))
            closest = np.minimum(closest, distance)
    return 1 - np.exp(-3.1 * (np.sqrt(runner_up) - np.sqrt(closest)))


def dyed_leather():
    rng = np.random.default_rng(6137)
    u, v = coordinates(144)
    body = periodic_noise(rng, u, v, 9, 8)
    pebble = leather_pebbles(rng, u, v, 12, 17)
    pores = periodic_noise(rng, u, v, 51, 56)
    relief = 0.84 * pebble + 0.13 * body + 0.052 * pores
    tone = 0.031 * (pebble - 0.58) + 0.018 * body + 0.009 * pores
    return pack_finish(
        "Actarus drum-dyed glove leather",
        0.485 + 0.074 * (0.58 - pebble) + 0.022 * pores,
        normal_from_height(relief, 0.83),
        tinted_map((0.601, 0.103, 0.144), tone, red_bias=0.44),
    )


def shell_resin():
    rng = np.random.default_rng(103)
    u, v = coordinates(112)
    grain = periodic_noise(rng, u, v, 41, 46)
    stipple = periodic_noise(rng, u, v, 29, 27)
    mold = periodic_noise(rng, u, v, 12, 13)
    return pack_finish(
        "Actarus molded graphite composite",
        0.51 + 0.022 * grain + 0.019 * stipple + 0.013 * mold,
        normal_from_height(0.24 * grain + 0.39 * stipple + 0.12 * mold, 0.43),
        tinted_map((0.146, 0.157, 0.181), 0.010 * stipple + 0.008 * mold + 0.003 * grain),
    )


def brushed_alloy(name, rgb, roughness, seed):
    rng = np.random.default_rng(seed)
    u, v = coordinates(140)
    # Directional strokes remain high-frequency and low-contrast at game scale.
    passes = periodic_noise(rng, u, v, 5, 58)
    grain = periodic_noise(rng, u, v, 15, 73)
    coat = periodic_noise(rng, u, v, 17, 21)
    brushing = 0.52 * passes + 0.34 * grain + 0.14 * coat
    return pack_finish(
        name,
        roughness + 0.018 * coat + 0.024 * brushing,
        normal_from_height(brushing, 0.27, along_u=0.56),
        tinted_map(rgb, 0.008 * coat + 0.008 * brushing),
    )


def yellow_enamel():
    rng = np.random.default_rng(298)
    u, v = coordinates(144)
    flow = periodic_noise(rng, u, v, 11, 10)
    peel = periodic_noise(rng, u, v, 43, 41)
    return pack_finish(
        "Actarus canary enamel faceplate",
        0.348 + 0.016 * flow + 0.011 * peel,
        normal_from_height(0.20 * flow + 0.42 * peel, 0.26),
        tinted_map((0.906, 0.814, 0.072), 0.006 * flow + 0.002 * peel),
    )


def smoked_visor():
    rng = np.random.default_rng(947)
    u, v = coordinates(80)
    film = 0.5 + 0.5 * np.cos(2 * np.pi * (v - 0.42))
    mist = periodic_noise(rng, u, v, 6, 6)
    color = np.stack((0.034 + 0.014 * film, 0.075 + 0.056 * film, 0.065 + 0.037 * film), axis=-1)
    return pack_finish(
        "Actarus smoked green visor optics",
        0.225 + 0.009 * mist,
        normal_from_height(mist, 0.06),
        color + 0.0025 * mist[..., None],
    )


def actarus_surface_maps():
    """Return the packed map sets used by the Actarus material builder."""
    torso, sleeve = woven_textile()
    return {
        "torso": torso,
        "sleeve": sleeve,
        "leather": dyed_leather(),
        "graphite": shell_resin(),
        "silver": brushed_alloy("Actarus satin titanium", (0.674, 0.705, 0.739), 0.50, 284),
        "yellow_mask": yellow_enamel(),
        "smoke": smoked_visor(),
    }
