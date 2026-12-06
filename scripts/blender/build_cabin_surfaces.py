"""Bake tileable PBR textures for the Spacer's cockpit materials.

The RGB surface data packs occlusion, roughness and metallic response into one
image. The relief image uses OpenGL tangent-space normals. All maps stay in the
Blend and GLB files, and no texture needs a separate runtime request.
"""

from pathlib import Path
import struct
import tempfile
import zlib

import bpy
import numpy as np


def pack_texture(name, pixels, *, non_color=False):
    height, width, _ = pixels.shape
    filtered = pixels.copy()
    filtered[:, 1:] -= pixels[:, :-1]

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))

    png = b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', zlib.compress(b''.join(b'\x01' + row.tobytes() for row in filtered), level=8))
    png += chunk(b'IEND', b'')
    with tempfile.TemporaryDirectory() as temporary:
        path = Path(temporary) / f'{name}.png'
        path.write_bytes(png)
        texture = bpy.data.images.load(str(path))
        if non_color:
            texture.colorspace_settings.name = 'Non-Color'
        texture.pack()
        texture.filepath = f'//{name}.png'
    return texture


def smooth_noise(random, size, nx, ny):
    """Interpolate a periodic lattice with smooth derivatives across tile edges."""
    grid = random.uniform(-1.0, 1.0, (ny, nx))
    coordinates = np.arange(size, dtype='float32') / size
    u, v = coordinates * nx, coordinates * ny
    ix, iy = u.astype('int32'), v.astype('int32')
    dx, dy = u - ix, v - iy
    sx, sy = dx * dx * (3 - 2 * dx), dy * dy * (3 - 2 * dy)
    x2, y2 = (ix + 1) % nx, (iy + 1) % ny
    bottom = grid[iy[:, None], ix] * (1 - sx) + grid[iy[:, None], x2] * sx
    top = grid[y2[:, None], ix] * (1 - sx) + grid[y2[:, None], x2] * sx
    return bottom * (1 - sy[:, None]) + top * sy[:, None]


def scratch_lattice(random, size, u, v):
    """Hairline wear follows the machining direction, with occasional crosscuts."""
    field = np.zeros((size, size), dtype='float32')
    for i in range(72):
        x, y = random.uniform(0, 1, 2)
        run = random.uniform(0.012, 0.102)
        width = random.uniform(0.65, 1.45) / size
        slope = random.uniform(-0.15, 0.15) if i % 8 else random.uniform(-0.62, 0.62)
        offset_x = (u - x + 0.5) % 1 - 0.5
        offset_y = (v - y - slope * offset_x + 0.5) % 1 - 0.5
        length = np.maximum(0, 1 - (offset_x / run) ** 2)
        scratch = np.exp(-(offset_y / width) ** 2) * length ** 2
        field = np.maximum(field, scratch * random.uniform(0.22, 0.82))
    return field


def normal_from_height(height, amplitude):
    # The source raster grows down; a glTF tangent's V axis grows up.
    scale = height.shape[0] * amplitude * 0.5
    du = (np.roll(height, -1, 1) - np.roll(height, 1, 1)) * scale
    dv = (np.roll(height, 1, 0) - np.roll(height, -1, 0)) * scale
    normal = np.stack([-du, -dv, np.ones_like(height)], axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    return normal * 0.5 + 0.5


def image_bytes(values):
    return np.rint(np.clip(values, 0, 1) * 255).astype('uint8')


def bake_surface(name, color, roughness, metallic, seed, *, finish, size=512):
    random = np.random.default_rng(seed)
    v, u = np.mgrid[:size, :size].astype('float32') / size
    large = smooth_noise(random, size, 4, 5)
    medium = smooth_noise(random, size, 17, 21)
    fine = smooth_noise(random, size, 88, 106)
    salt = random.normal(0, 0.29, (size, size))
    surface_noise = 0.41 * large + 0.28 * medium + 0.22 * fine + 0.09 * salt
    grime = np.clip((-large * 0.73 + medium * 0.32 - 0.22) * 1.24, 0, 0.90)
    scuff = np.zeros_like(large)
    sheen = np.zeros_like(large)
    cavity = np.zeros_like(large)
    relief_scale = 0.008

    if finish == 'steel' or finish == 'coating':
        brush = smooth_noise(random, size, 5, size // 2)
        tool = smooth_noise(random, size, 17, size // 3)
        bands = np.sin(2 * np.pi * (v * 8 + u + 0.074 * large))
        sheen = 0.53 * brush + 0.29 * tool + 0.18 * bands
        scuff = scratch_lattice(random, size, u, v) * (0.50 + 0.40 * medium)
        cavity = scuff * 0.27
        micro = 0.28 * brush + 0.09 * tool + 0.12 * fine - scuff * 0.42
        if finish == 'steel':
            relief_scale = 0.007
    elif finish == 'ceramic':
        chips = np.clip((0.66 * salt + 0.58 * fine - 0.40) * 0.65, 0, 0.62)
        studs = np.cos(2 * np.pi * (u * 47 + v * 31)) * np.cos(2 * np.pi * (v * 46 - u * 32))
        micro = 0.42 * studs + 0.25 * fine + chips * 0.42
        cavity = chips * 0.29 + np.maximum(-studs, 0) * 0.055
        sheen = 0.19 * studs + 0.23 * fine
        relief_scale = 0.009
    elif finish == 'textile':
        warp = np.sin(2 * np.pi * u * 49)
        weft = np.sin(2 * np.pi * v * 53)
        crossover = np.cos(2 * np.pi * (u * 49 + v * 53) * 0.5)
        twill = np.where(crossover > 0, warp, weft)
        sheen = 0.22 * twill
        micro = 0.58 * twill + 0.19 * fine
        cavity = (1 - twill) * 0.092
        relief_scale = 0.007
    elif finish == 'seal':
        grain = smooth_noise(random, size, 100, 103)
        pinholes = np.clip((0.74 * grain + 0.51 * fine - 0.28) * 1.14, 0, 0.90)
        micro = 0.30 * salt + 0.14 * fine - 0.56 * pinholes
        cavity = pinholes * 0.25
        sheen = 0.16 * grain
        relief_scale = 0.006
    else:
        raise ValueError(f'Unsupported cockpit finish: {finish}')

    base = np.array([int(color[i:i + 2], 16) / 255 for i in (0, 2, 4)])
    wear_tint = np.array([0.13, 0.16, 0.17])
    dirt_tint = np.array([0.012, 0.015, 0.017])
    albedo = base * (1 + (0.20 * surface_noise + 0.089 * sheen - 0.15 * grime)[..., None])
    albedo += scuff[..., None] * wear_tint - grime[..., None] * dirt_tint
    occlusion = 1 - cavity * 0.43 - grime * 0.042
    r = np.clip(roughness + 0.075 * surface_noise + 0.083 * grime + 0.052 * sheen + 0.18 * cavity - 0.09 * scuff, 0.20, 0.94)
    m = np.clip(metallic * (1 + 0.18 * surface_noise - 0.25 * grime) + scuff * 0.14, 0, 1)
    orm = np.stack([occlusion, r, m], axis=-1)
    return (
        pack_texture(name + ' · albedo', image_bytes(albedo)),
        pack_texture(name + ' · occlusion roughness metalness', image_bytes(orm), non_color=True),
        pack_texture(name + ' · tangent relief', image_bytes(normal_from_height(micro, relief_scale)), non_color=True),
    )
