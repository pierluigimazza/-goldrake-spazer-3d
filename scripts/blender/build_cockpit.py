"""Author the Spacer cockpit, then save an editable .blend and a game-ready GLB.

Run from the repository with Blender 4.3+:
    blender --background --python scripts/blender/build_cockpit.py
Add ``-- --preview /absolute/path.png`` for an optional studio render.
Blender forward is +Y. The preview camera matches the in-game cabin framing.
"""

import argparse
from collections import defaultdict
from math import cos, pi, sin
from pathlib import Path
import struct
import sys
import tempfile
import zlib

import bpy
from mathutils import Vector
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_instrument_textures import instrument_texture

ROOT = Path(__file__).resolve().parents[2]
material_slots = {}
parts = defaultdict(dict)


def linear(rgb):
    rgb = np.asarray(rgb, dtype=np.float64)
    return np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)


def rgb(hex_color):
    return tuple(int(hex_color[index:index + 2], 16) / 255 for index in (0, 2, 4))


def metal_texture(name, color, variation, seed, *, non_color=False):
    """Pack brushed grain and sparse machining marks into the source file."""
    size = 256
    rng = np.random.default_rng(seed)
    y_grid, x_grid = np.mgrid[:size, :size]
    grain = rng.normal(0, 0.29, (size, size))
    grain += rng.normal(0, 0.21, (size, 1))
    grain += np.repeat(rng.normal(0, 0.18, (size, size // 16)), 16, axis=1)
    grain += np.sin(y_grid * 0.073 + x_grid * 0.018) * 0.18
    for _ in range(90):
        x, y = rng.integers(0, size, size=2)
        length = rng.integers(4, 43)
        grain[y, x:min(x + length, size)] += rng.uniform(0.35, 1.1)
    pixels = (np.clip(np.asarray(rgb(color)) + grain[..., None] * variation, 0, 1) * 255).astype('uint8')

    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))

    png = b'\x89PNG\r\n\x1a\n'
    png += chunk(b'IHDR', struct.pack('>IIBBBBB', size, size, 8, 2, 0, 0, 0))
    png += chunk(b'IDAT', zlib.compress(b''.join(b'\x00' + row.tobytes() for row in pixels)))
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


def pbr(name, color, metal, rough, coat=0, emission=None, strength=0, texture=None, alpha=1, roughness_map=None):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    material.use_backface_culling = alpha >= 1
    base = (*linear(rgb(color)), alpha)
    material.diffuse_color = base
    nodes = material.node_tree.nodes
    shader = nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = base
    shader.inputs['Metallic'].default_value = metal
    shader.inputs['Roughness'].default_value = rough
    shader.inputs['Coat Weight'].default_value = coat
    shader.inputs['Coat Roughness'].default_value = 0.27
    if emission:
        shader.inputs['Emission Color'].default_value = (*linear(rgb(emission)), 1)
        shader.inputs['Emission Strength'].default_value = strength
    if texture is not None:
        node = nodes.new('ShaderNodeTexImage')
        node.image = texture
        node.label = texture.name
        material.node_tree.links.new(node.outputs['Color'], shader.inputs['Base Color'])
    if roughness_map is not None:
        node = nodes.new('ShaderNodeTexImage')
        node.image = roughness_map
        node.label = roughness_map.name
        material.node_tree.links.new(node.outputs['Color'], shader.inputs['Roughness'])
    if alpha < 1:
        material.surface_render_method = 'BLENDED'
        shader.inputs['Alpha'].default_value = alpha
    material_slots[name] = material
    return material


def screen_material(kind):
    key = f'Display · {kind}'
    material = pbr(key, '071B23', 0.08, 0.39, coat=0.22)
    nodes = material.node_tree.nodes
    shader = nodes.get('Principled BSDF')
    node = nodes.new('ShaderNodeTexImage')
    node.image = instrument_texture(kind)
    material.node_tree.links.new(node.outputs['Color'], shader.inputs['Emission Color'])
    shader.inputs['Emission Strength'].default_value = 1.45
    return key


def palette():
    pbr('Azure forged alloy', '4386BB', 0.43, 0.39, 0.30,
        texture=metal_texture('Azure through wear', '4A93C3', 0.135, 141))
    pbr('Blue anodized edge', '76A9D0', 0.46, 0.39, 0.20)
    pbr('Deep indigo alloy', '303B67', 0.48, 0.40, 0.32,
        texture=metal_texture('Indigo anodic grain', '363C6F', 0.098, 147))
    pbr('Lilac titanium', '847DAB', 0.50, 0.37, 0.32,
        texture=metal_texture('Lilac machining grain', '847BA8', 0.12, 151))
    pbr('Violet liner', '383454', 0.29, 0.49)
    pbr('Gunmetal', '364450', 0.64, 0.42, texture=metal_texture('Gunmetal grain', '394753', 0.10, 142))
    pbr('Carbon ceramic', '202930', 0.29, 0.61, texture=metal_texture('Carbon ceramic grain', '29343B', 0.068, 143))
    pbr('Graphite upholstery', '262B3A', 0.06, 0.86,
        texture=metal_texture('Graphite weave', '2A3243', 0.065, 157))
    pbr('Brushed alloy', '8197AD', 0.75, 0.33, texture=metal_texture('Brushed alloy grain', '82939E', 0.13, 144),
        roughness_map=metal_texture('Alloy machining roughness', '545454', 0.14, 145, non_color=True))
    pbr('Rubber gasket', '10161C', 0.03, 0.77)
    pbr('Recess', '080D12', 0.2, 0.56)
    pbr('Dark glass', '10202C', 0.27, 0.20, 0.46)
    pbr('Obsidian lens', '111621', 0.22, 0.12, 0.69)
    pbr('Ivory markings', 'ACC9D1', 0.14, 0.44, emission='6C9398', strength=0.25)
    pbr('Copper fastener', 'AA754D', 0.71, 0.38)
    pbr('Gold ceramic alloy', 'CE963D', 0.56, 0.37, 0.23,
        texture=metal_texture('Gold directional cut', 'D5A250', 0.13, 152))
    pbr('Polished gold edge', 'EDC26D', 0.70, 0.30, 0.32)
    pbr('Ochre underside', '70502C', 0.43, 0.46)
    pbr('Cyan indicator', '117E88', 0.18, 0.32, emission='4CF5EB', strength=2.2)
    pbr('Cyan aperture', '084955', 0.26, 0.42, emission='11C9DB', strength=0.8)
    pbr('Blue status ribbon', '214E6B', 0.18, 0.50, emission='36A6BE', strength=0.55)
    pbr('Amber indicator', 'AC5720', 0.2, 0.31, emission='FFAA52', strength=2.5)
    pbr('Honey phosphor', '90631B', 0.2, 0.27, 0.32, emission='FFBA43', strength=1.5)
    pbr('Amber paint', 'C88937', 0.33, 0.45, emission='B46729', strength=0.22)
    pbr('Red key housing', '65112A', 0.19, 0.49, 0.23)
    pbr('Crimson key', '9B1C32', 0.14, 0.33, 0.32, emission='FF2340', strength=0.82)
    pbr('Warning diode', '811F2B', 0.19, 0.32, emission='FF4648', strength=1.65)
    pbr('Canopy glass', '83B3D2', 0.13, 0.23, coat=0.3, alpha=0.032)
    pbr('Canopy reflections', '9BBBD5', 0.16, 0.27, coat=0.25, alpha=0.092)


class MeshBuffer:
    def __init__(self):
        self.vertices = []
        self.faces = []
        self.uvs = []
        self.smooth = []

    def add(self, vertices, faces, uvs, smooth=False):
        offset = len(self.vertices)
        self.vertices.extend(vertices)
        self.faces.extend(tuple(offset + index for index in face) for face in faces)
        self.uvs.extend(uvs)
        self.smooth.extend([smooth] * len(faces))

    def merge(self, geometry):
        offset = len(self.vertices)
        self.vertices.extend(geometry.vertices)
        self.faces.extend(tuple(offset + index for index in face) for face in geometry.faces)
        self.uvs.extend(geometry.uvs)
        self.smooth.extend(geometry.smooth)

    def make_object(self, name, collection, material):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.update()
        uv_layer = mesh.uv_layers.new(name='Surface')
        for polygon, face_uvs, smooth in zip(mesh.polygons, self.uvs, self.smooth):
            polygon.use_smooth = smooth
            for loop, uv in zip(polygon.loop_indices, face_uvs):
                uv_layer.data[loop].uv = uv
        obj = bpy.data.objects.new(name, mesh)
        obj.data.materials.append(material)
        collection.objects.link(obj)
        return obj


def buffer(zone, material):
    if material not in parts[zone]:
        parts[zone][material] = MeshBuffer()
    return parts[zone][material]


def octagon(width, height, clip_x, clip_y=None):
    w = width / 2
    h = height / 2
    cut = clip_x if clip_y is None else clip_y
    return [(-w + clip_x, -h), (w - clip_x, -h), (w, -h + cut), (w, h - cut),
            (w - clip_x, h), (-w + clip_x, h), (-w, h - cut), (-w, -h + cut)]


def round_profile(radius, count=20, angle=0):
    return [(radius * cos(angle + 2 * pi * index / count), radius * sin(angle + 2 * pi * index / count)) for index in range(count)]


def inset_polygon(shape, distance):
    moved = []
    for i, current in enumerate(shape):
        current = Vector(current)
        before = (current - Vector(shape[i - 1])).normalized()
        after = (Vector(shape[(i + 1) % len(shape)]) - current).normalized()
        normal_a = Vector((-before.y, before.x))
        normal_b = Vector((-after.y, after.x))
        moved.append(tuple(current + (normal_a + normal_b) * distance / (1 + normal_a.dot(normal_b))))
    return moved


class Face:
    """Machined instrument surfaces share a local horizontal and vertical axis."""

    def __init__(self, zone, center, horizontal=(1, 0, 0), vertical=(0, 0.62, 0.7846)):
        self.zone = zone
        self.center = Vector(center)
        self.horizontal = Vector(horizontal).normalized()
        self.vertical = Vector(vertical).normalized()
        self.normal = self.horizontal.cross(self.vertical).normalized()

    def point(self, x, y, depth):
        return self.center + self.horizontal * x + self.vertical * y + self.normal * depth

    def prism(self, x, y, depth, shape, thickness, bevel, material):
        bevel = min(bevel, thickness * 0.49)
        if bevel:
            angles = (0, pi / 4, pi / 2) if bevel < 0.015 else (0, pi / 6, pi / 3, pi / 2)
            lower_layers = [
                (bevel * (1 - sin(angle)), -thickness / 2 + bevel * (1 - cos(angle)))
                for angle in angles
            ]
            layers = lower_layers + [(inset, -z) for inset, z in reversed(lower_layers)]
        else:
            layers = [(0, -thickness / 2), (0, thickness / 2)]
        vertices, uv = [], []
        for inset, z in layers:
            for sx, sy in inset_polygon(shape, inset) if inset else shape:
                vertices.append(self.point(x + sx, y + sy, depth + z))
                uv.append((sx * 3.2 + 0.5 + x, sy * 5 + 0.5 + y + z * 5))
        n = len(shape)
        faces = [tuple(reversed(range(n)))]
        for row in range(len(layers) - 1):
            for i in range(n):
                j = (i + 1) % n
                a, b = row * n, (row + 1) * n
                faces.append((a + i, a + j, b + j, b + i))
        faces.append(tuple(range(len(vertices) - n, len(vertices))))
        buffer(self.zone, material).add(vertices, faces, [tuple(uv[i] for i in face) for face in faces])

    def panel(self, x, y, depth, width, height, thick, cut, bevel, material, cut_y=None):
        self.prism(x, y, depth, octagon(width, height, cut, cut_y), thick, bevel, material)

    def decal(self, width, height, z, material):
        vertices = [self.point(x * width, y * height, z) for x, y in [(-0.5, -0.5), (0.5, -0.5), (0.5, 0.5), (-0.5, 0.5)]]
        buffer(self.zone, material).add(vertices, [(0, 1, 2, 3)], [[(0, 0), (1, 0), (1, 1), (0, 1)]])

    def poly_decal(self, shape, z, material):
        pts = [self.point(x, y, z) for x, y in shape]
        buffer(self.zone, material).add(pts, [tuple(range(len(pts)))], [[(x, y) for x, y in shape]])


def rail(zone, path, profile, materials):
    """Sweep a shaped, faceted extrusion around a windshield or console edge."""
    vertices = []
    forward = Vector((0, 1, 0))
    for index, point in enumerate(path):
        current = Vector(point)
        tangent = Vector(path[min(index + 1, len(path) - 1)]) - Vector(path[max(index - 1, 0)])
        outside = tangent.cross(forward).normalized()
        vertices.append([current + outside * across + forward * fore for across, fore in profile])
    n = len(profile)
    length = 0
    for row in range(len(vertices) - 1):
        segment = (Vector(path[row + 1]) - Vector(path[row])).length
        for i in range(n):
            j = (i + 1) % n
            side = [vertices[row][j], vertices[row][i], vertices[row + 1][i], vertices[row + 1][j]]
            offset = i / n
            uv = [(length * 2, offset + 0.12), (length * 2, offset), ((length + segment) * 2, offset), ((length + segment) * 2, offset + 0.12)]
            buffer(zone, materials[i % len(materials)]).add(side, [(0, 1, 2, 3)], [uv])
        length += segment
    cap_uv = [[(x * 4, y * 4) for x, y in profile]]
    buffer(zone, materials[0]).add(vertices[0], [tuple(range(n))], cap_uv)
    cap_uv = [list(reversed(cap_uv[0]))]
    buffer(zone, materials[0]).add(vertices[-1], [tuple(reversed(range(n)))], cap_uv)


def strip(zone, path, half_width, half_depth, material):
    profile = octagon(half_width * 2, half_depth * 2, min(half_width, half_depth) * 0.42)
    rail(zone, path, profile, [material])


def rounded_path(path, subdivisions=4):
    """Use a Catmull–Rom curve between structural mounting points."""
    points = [Vector(point) for point in path]
    result = []
    for i, current in enumerate(points[:-1]):
        before = points[max(0, i - 1)]
        after = points[i + 1]
        end = points[min(len(points) - 1, i + 2)]
        for step in range(subdivisions):
            t = step / subdivisions
            sample = 2 * current + (after - before) * t
            sample += (2 * before - 5 * current + 4 * after - end) * t ** 2
            sample += (-before + 3 * current - 3 * after + end) * t ** 3
            result.append(tuple(sample * 0.5))
    return result + [path[-1]]


def bolt(face, x, y, z, radius=0.024, hot=False):
    face.prism(x, y, z, round_profile(radius * 1.21, 16), radius * 0.38, radius * 0.11, 'Recess')
    face.prism(x, y, z + radius * 0.27, round_profile(radius, 12, pi / 12), radius * 0.42, radius * 0.13, 'Copper fastener' if hot else 'Brushed alloy')
    face.prism(x, y, z + radius * 0.50, round_profile(radius * 0.37, 6), radius * 0.06, 0, 'Recess')


def led_button(face, x, y, z, width, height, lamp):
    face.panel(x, y, z, width + 0.019, height + 0.017, 0.019, 0.007, 0.003, 'Recess')
    face.panel(x, y, z + 0.014, width, height, 0.023, 0.006, 0.006, 'Gunmetal')
    if lamp:
        face.panel(x, y, z + 0.027, width * 0.75, height * 0.57, 0.009, 0.004, 0.002, lamp)
    else:
        face.panel(x, y, z + 0.026, width * 0.62, 0.006, 0.005, 0.002, 0.001, 'Ivory markings')


def knob(face, x, y, z, radius, amber=False):
    face.prism(x, y, z, round_profile(radius * 1.38, 24), 0.034, 0.006, 'Recess')
    for tick in range(13):
        angle = pi * (0.2 + 1.6 * tick / 12)
        direction = Vector((cos(angle), sin(angle)))
        across = Vector((-direction.y, direction.x)) * 0.0023
        near = Vector((x, y)) + direction * radius * 1.42
        far = near + direction * 0.018
        face.poly_decal([tuple(near + across), tuple(near - across), tuple(far - across), tuple(far + across)], z + 0.019, 'Amber paint' if tick in (0, 1, 12) else 'Ivory markings')
    face.prism(x, y, z + 0.023, round_profile(radius * 1.04, 24), 0.027, 0.005, 'Brushed alloy')
    scallops = [(radius * (0.87 if i % 2 else 1.02) * cos(i * pi / 18), radius * (0.87 if i % 2 else 1.02) * sin(i * pi / 18)) for i in range(36)]
    face.prism(x, y, z + 0.051, scallops, 0.036, 0.002, 'Gunmetal')
    face.prism(x, y, z + 0.069, round_profile(radius * 0.73, 24), 0.014, 0.003, 'Carbon ceramic')
    face.panel(x + radius * 0.21, y + radius * 0.34, z + 0.078, radius * 0.12, radius * 0.52, 0.006, 0.002, 0.001, 'Amber indicator' if amber else 'Cyan indicator')


def louver(face, x, y, count, length, pitch, z):
    height = count * pitch + 0.029
    face.panel(x, y, z, length + 0.057, height, 0.028, 0.018, 0.007, 'Gunmetal')
    face.panel(x, y, z + 0.013, length + 0.029, height - 0.018, 0.008, 0.014, 0.002, 'Recess')
    for i in range(count):
        dy = (i - (count - 1) / 2) * pitch
        face.panel(x, y + dy, z + 0.022, length, pitch * 0.52, 0.012, 0.005, 0.003, 'Carbon ceramic')


GLYPHS = {
    '0': ('01110', '10001', '10011', '10101', '11001', '10001', '01110'),
    '1': ('00100', '01100', '00100', '00100', '00100', '00100', '01110'),
    '2': ('01110', '10001', '00001', '00010', '00100', '01000', '11111'),
    '3': ('11110', '00001', '00001', '01110', '00001', '00001', '11110'),
    '4': ('00010', '00110', '01010', '10010', '11111', '00010', '00010'),
    '5': ('11111', '10000', '10000', '11110', '00001', '00001', '11110'),
    '6': ('01110', '10000', '10000', '11110', '10001', '10001', '01110'),
    '7': ('11111', '00001', '00010', '00100', '01000', '01000', '01000'),
    '8': ('01110', '10001', '10001', '01110', '10001', '10001', '01110'),
    '9': ('01110', '10001', '10001', '01111', '00001', '00001', '01110'),
    'A': ('01110', '10001', '10001', '11111', '10001', '10001', '10001'),
    'B': ('11110', '10001', '10001', '11110', '10001', '10001', '11110'),
    'C': ('01111', '10000', '10000', '10000', '10000', '10000', '01111'),
    'D': ('11110', '10001', '10001', '10001', '10001', '10001', '11110'),
    'E': ('11111', '10000', '10000', '11110', '10000', '10000', '11111'),
    'F': ('11111', '10000', '10000', '11110', '10000', '10000', '10000'),
    'G': ('01111', '10000', '10000', '10111', '10001', '10001', '01111'),
    'H': ('10001', '10001', '10001', '11111', '10001', '10001', '10001'),
    'I': ('11111', '00100', '00100', '00100', '00100', '00100', '11111'),
    'L': ('10000', '10000', '10000', '10000', '10000', '10000', '11111'),
    'M': ('10001', '11011', '10101', '10101', '10001', '10001', '10001'),
    'N': ('10001', '11001', '10101', '10011', '10001', '10001', '10001'),
    'O': ('01110', '10001', '10001', '10001', '10001', '10001', '01110'),
    'P': ('11110', '10001', '10001', '11110', '10000', '10000', '10000'),
    'Q': ('01110', '10001', '10001', '10001', '10101', '10010', '01101'),
    'R': ('11110', '10001', '10001', '11110', '10100', '10010', '10001'),
    'S': ('01111', '10000', '10000', '01110', '00001', '00001', '11110'),
    'T': ('11111', '00100', '00100', '00100', '00100', '00100', '00100'),
    'U': ('10001', '10001', '10001', '10001', '10001', '10001', '01110'),
    'V': ('10001', '10001', '10001', '10001', '10001', '01010', '00100'),
    'X': ('10001', '10001', '01010', '00100', '01010', '10001', '10001'),
    'Y': ('10001', '10001', '01010', '00100', '00100', '00100', '00100'),
    'Z': ('11111', '00001', '00010', '00100', '01000', '10000', '11111'),
    '-': ('00000', '00000', '00000', '01110', '00000', '00000', '00000'),
}


def print_label(face, x, y, z, text, size, material='Ivory markings'):
    cell = size / 7
    x -= len(text) * 3 * cell - cell / 2
    for index, char in enumerate(text):
        for row, pattern in enumerate(GLYPHS.get(char, ())):
            start = None
            for col, value in enumerate(pattern + '0'):
                if value == '1' and start is None:
                    start = col
                if value == '0' and start is not None:
                    left = x + (index * 6 + start) * cell
                    right = x + (index * 6 + col) * cell
                    top = y + (3.5 - row) * cell
                    bottom = top - cell * 0.99
                    face.poly_decal([(left, bottom), (right, bottom), (right, top), (left, top)], z, material)
                    start = None


def trapezoid(top, bottom, height, cut):
    a, b, h = top / 2, bottom / 2, height / 2
    return [(-b + cut, -h), (b - cut, -h), (b, -h + cut), (a, h - cut),
            (a - cut, h), (-a + cut, h), (-a, h - cut), (-b, -h + cut)]


def mirrored_arch(half, center, subdivisions=3):
    return rounded_path(half + [center] + [(-x, y, z) for x, y, z in reversed(half)], subdivisions)


def mapped_panel(face, shape, height, width, level, material):
    vertices = [face.point(x, y, level) for x, y in shape]
    uv = [(0.5 + x / width, 0.5 + y / height) for x, y in shape]
    buffer(face.zone, material).add(vertices, [tuple(range(len(vertices)))], [uv])


def red_key(face, x, y, depth, width=0.105, height=0.046, active=True):
    face.panel(x, y, depth, width + 0.018, height + 0.017, 0.020, 0.008, 0.005, 'Recess')
    face.panel(x, y, depth + 0.015, width, height, 0.029, 0.008, 0.006, 'Red key housing')
    face.panel(x, y, depth + 0.030, width * 0.85, height * 0.72, 0.012, 0.006, 0.003,
               'Crimson key' if active else 'Red key housing')
    face.panel(x - width * 0.27, y, depth + 0.037, 0.005, height * 0.37, 0.003, 0.001, 0.0007,
               'Warning diode' if active else 'Ivory markings')


def badge(face, x, y, depth, name, width, label_size):
    face.panel(x, y, depth, width, 0.048, 0.012, 0.012, 0.003, 'Obsidian lens')
    print_label(face, x, y, depth + 0.007, name, label_size)


def canopy():
    zone = '01 Panoramic windshield'

    def window_x(x):
        return x * (0.804 if x < 0 else 0.87)

    left = [(-2.70, 3.21, -1.08), (-2.72, 3.22, -0.51), (-2.67, 3.26, 0.06),
            (-2.46, 3.32, 0.68), (-2.19, 3.39, 1.12), (-1.84, 3.45, 1.38),
            (-1.34, 3.54, 1.47), (-0.79, 3.57, 1.51), (-0.37, 3.59, 1.53)]
    arch = [(window_x(x), y, z) for x, y, z in mirrored_arch(left, (0, 3.60, 1.535))]
    shell_path = [(window_x(-2.70), 3.13, -1.72)] + arch + [(window_x(2.70), 3.13, -1.72)]
    rail('09 Cabin roof and outer wall plates', shell_path,
         [(0.171, -0.035), (0.236, -0.093), (0.370, -0.124), (0.512, -0.213),
          (0.795, -0.338), (1.665, -0.340), (1.740, -0.286), (1.730, 0.206),
          (0.910, 0.253), (0.324, 0.134), (0.169, 0.105)],
         ['Deep indigo alloy', 'Graphite upholstery', 'Lilac titanium', 'Deep indigo alloy',
          'Violet liner', 'Azure forged alloy', 'Deep indigo alloy', 'Deep indigo alloy',
          'Carbon ceramic', 'Violet liner', 'Deep indigo alloy'])
    rail(zone, arch,
         [(-0.109, -0.071), (-0.066, -0.148), (0.059, -0.196), (0.192, -0.191),
          (0.260, -0.120), (0.244, 0.075), (0.153, 0.160), (-0.019, 0.153), (-0.116, 0.070)],
         ['Rubber gasket', 'Lilac titanium', 'Deep indigo alloy', 'Azure forged alloy', 'Deep indigo alloy',
          'Deep indigo alloy', 'Graphite upholstery', 'Violet liner', 'Rubber gasket'])
    strip(zone, [(x * 0.985, y - 0.098, z * 0.98) for x, y, z in arch], 0.021, 0.029, 'Blue anodized edge')
    strip(zone, [(x * 0.947, y + 0.015, z * 0.955) for x, y, z in arch], 0.027, 0.042, 'Rubber gasket')
    strip(zone, [(x * 1.029, y - 0.075, z + 0.145) for x, y, z in arch], 0.045, 0.048, 'Violet liner')
    strip(zone, [(x * 0.979, y + 0.067, z * 0.968) for x, y, z in arch], 0.009, 0.023, 'Brushed alloy')

    for side in (-1, 1):
        arm = [(window_x(side * x), y, z) for x, y, z in [(2.67, 3.12, -0.94), (2.67, 3.12, -0.37),
               (2.53, 3.16, 0.24), (2.27, 3.23, 0.83), (1.89, 3.28, 1.2), (1.22, 3.37, 1.4)]]
        if side > 0:
            arm.reverse()
        light_strip = [(x * 0.974, y - 0.052, z * 0.961) for x, y, z in arm]
        strip(zone, rounded_path(arm), 0.048, 0.029, 'Deep indigo alloy')
        strip(zone, rounded_path(light_strip), 0.0105, 0.011, 'Cyan aperture')
        for x, y, z, angle in [(2.42, 3.11, 0.57, 1.10), (2.01, 3.21, 1.15, 0.53), (2.68, 3.07, -0.51, 1.55)]:
            gusset = Face(zone, (window_x(side * x), y, z), (cos(angle), 0, -side * sin(angle)), (side * sin(angle), 0, cos(angle)))
            gusset.panel(0, 0, 0.014, 0.26, 0.099, 0.075, 0.040, 0.014, 'Deep indigo alloy')
            gusset.panel(0, 0, 0.058, 0.224, 0.072, 0.025, 0.035, 0.005, 'Lilac titanium')
            gusset.panel(0, 0, 0.071, 0.123, 0.025, 0.007, 0.009, 0.002, 'Gunmetal')
            for screw_x in (-0.086, 0.086):
                bolt(gusset, screw_x, 0, 0.070, 0.013)

    glazing = [(x * 0.98, y + 0.115, z * 0.977) for x, y, z in arch]
    glazing += [(window_x(x), y, z) for x, y, z in [(2.25, 3.40, -1.10), (1.39, 3.72, -0.84), (0, 3.94, -0.66),
                (-1.39, 3.72, -0.84), (-2.25, 3.40, -1.1), (0, 3.95, 0.37)]]
    center = len(glazing) - 1
    faces = [(center, i, (i + 1) % center) for i in range(center)]
    uv = [[((glazing[i][0] + 2.7) / 5.4, (glazing[i][2] + 1.1) / 2.65) for i in face] for face in faces]
    buffer('08 Panoramic glazing', 'Canopy glass').add(glazing, faces, uv, smooth=True)
    for side in (-1, 1):
        reflections = [
            [(side * 2.46, 3.46, 0.58), (side * 1.99, 3.56, 1.04), (side * 1.52, 3.68, 1.29),
             (side * 1.13, 3.75, 1.379), (side * 1.56, 3.71, 1.235), (side * 1.98, 3.57, 0.97)],
            [(side * 2.43, 3.46, 0.47), (side * 2.07, 3.55, 0.82), (side * 1.68, 3.65, 1.10),
             (side * 1.99, 3.60, 0.845)],
        ]
        for shape in reflections:
            shape = [(window_x(x), y, z) for x, y, z in shape]
            buffer('08 Panoramic glazing', 'Canopy reflections').add(shape, [tuple(range(len(shape)))], [[(i, 0) for i in range(len(shape))]])


def cabin_cladding(arch):
    """Close the roof and side walls with a solid shell keyed into the seat arch."""
    zone = '09 Cabin roof and outer wall plates'
    rail(zone, arch,
         [(0.157, -0.084), (0.214, -0.148), (0.310, -0.170), (0.369, -0.203),
          (0.552, -0.218), (0.605, -0.261), (0.910, -0.305), (1.430, -0.316),
          (1.570, -0.269), (1.515, 0.097), (0.817, 0.155), (0.235, 0.140), (0.146, 0.083)],
         ['Rubber gasket', 'Deep indigo alloy', 'Lilac titanium', 'Graphite upholstery', 'Violet liner',
          'Deep indigo alloy', 'Azure forged alloy', 'Blue anodized edge', 'Deep indigo alloy',
          'Deep indigo alloy', 'Gunmetal', 'Carbon ceramic', 'Violet liner'])
    rail(zone, arch,
         [(0.346, -0.183), (0.361, -0.212), (0.378, -0.217), (0.396, -0.207), (0.405, -0.186)],
         ['Deep indigo alloy', 'Brushed alloy', 'Deep indigo alloy', 'Violet liner', 'Violet liner'])
    rail(zone, arch,
         [(0.570, -0.230), (0.587, -0.253), (0.610, -0.276), (0.625, -0.267),
          (0.632, -0.236), (0.604, -0.218)],
         ['Violet liner', 'Graphite upholstery', 'Gunmetal', 'Deep indigo alloy', 'Deep indigo alloy', 'Rubber gasket'])
    for side in (-1, 1):
        for x, y, z, tilt in [(1.37, 2.013, 0.754, 0.92), (1.528, 1.862, 0.226, 1.46),
                               (1.550, 1.763, -0.399, 1.60), (1.459, 1.57, -1.17, 1.84)]:
            tangent = Vector((cos(tilt), 0, -side * sin(tilt)))
            outward = Vector((side * sin(tilt), 0, cos(tilt)))
            joint = Face(zone, Vector((side * x, y, z)) + outward * 0.413, tangent, outward)
            joint.panel(0, 0, 0.181, 0.331, 0.253, 0.076, 0.054, 0.016, 'Deep indigo alloy')
            joint.panel(0, 0, 0.224, 0.291, 0.188, 0.035, 0.035, 0.011, 'Lilac titanium')
            joint.panel(0, 0, 0.247, 0.232, 0.112, 0.017, 0.029, 0.005, 'Graphite upholstery')
            for fastener in (-0.086, 0.086):
                bolt(joint, fastener, 0, 0.257, 0.013)
            joint.panel(0, 0, 0.257, 0.061, 0.012, 0.006, 0.004, 0.002, 'Blue status ribbon')


def seat_module():
    zone = '02 Pilot module and overhead'
    left = [(-1.32, 1.45, -1.51), (-1.50, 1.62, -1.06), (-1.55, 1.74, -0.54),
            (-1.55, 1.88, 0.13), (-1.43, 1.98, 0.64), (-1.20, 2.08, 0.97),
            (-0.91, 2.16, 1.125), (-0.60, 2.21, 1.15), (-0.34, 2.24, 1.17)]
    arch = mirrored_arch(left, (0, 2.25, 1.18), 4)
    cabin_cladding(arch)
    rail(zone, arch,
         [(-0.085, -0.095), (-0.044, -0.174), (0.051, -0.214), (0.170, -0.202),
          (0.230, -0.122), (0.224, 0.11), (0.12, 0.190), (-0.036, 0.14), (-0.098, 0.052)],
         ['Deep indigo alloy', 'Blue anodized edge', 'Azure forged alloy', 'Azure forged alloy', 'Deep indigo alloy',
          'Violet liner', 'Graphite upholstery', 'Deep indigo alloy', 'Rubber gasket'])
    strip(zone, [(x * 0.988, y - 0.153, z - 0.009) for x, y, z in arch], 0.017, 0.024, 'Brushed alloy')
    strip(zone, [(x * 0.945, y - 0.100, z * 0.95 - 0.014) for x, y, z in arch], 0.035, 0.027, 'Graphite upholstery')
    for side in (-1, 1):
        flank = [(side * 1.46, 1.59, -1.28), (side * 1.53, 1.72, -0.84),
                 (side * 1.55, 1.82, -0.36), (side * 1.51, 1.94, 0.37), (side * 1.38, 1.99, 0.71),
                 (side * 1.18, 2.06, 0.96)]
        if side > 0:
            flank.reverse()
        strip(zone, rounded_path([(x * 1.035, y - 0.224, z + 0.048) for x, y, z in flank]), 0.023, 0.026, 'Deep indigo alloy')
        lower_visible = [(side * 1.36, 1.67, -0.81), (side * 1.41, 1.73, -0.56),
                         (side * 1.44, 1.82, -0.12), (side * 1.40, 1.93, 0.28)]
        strip(zone, rounded_path(lower_visible), 0.009, 0.018, 'Blue status ribbon')
        for x, y, z, tilt in [(1.37, 1.99, 0.76, 0.93), (1.54, 1.81, 0.16, 1.52), (1.49, 1.66, -0.52, 1.57)]:
            attachment = Face(zone, (side * x, y, z), (cos(tilt), 0, -side * sin(tilt)), (side * sin(tilt), 0, cos(tilt)))
            attachment.panel(0, 0, 0.163, 0.254, 0.122, 0.067, 0.026, 0.015, 'Blue anodized edge')
            attachment.panel(0, 0, 0.205, 0.206, 0.083, 0.029, 0.021, 0.007, 'Gunmetal')
            for sx in (-0.071, 0.071):
                bolt(attachment, sx, 0, 0.221, 0.013)
            attachment.panel(0, 0, 0.223, 0.046, 0.011, 0.006, 0.004, 0.001, 'Amber paint')

    crown_mount = Face(zone, (0, 2.362, 1.090), (1, 0, 0), (0, -0.18, 0.984))
    crown_mount.prism(0, 0, -0.006, trapezoid(1.05, 0.903, 0.397, 0.078), 0.225, 0.028, 'Deep indigo alloy')
    crown = Face(zone, (0, 2.469, 0.884), (1, 0, 0), (0, -0.33, 0.944))
    crown.prism(0, 0.019, -0.023, trapezoid(1.37, 1.04, 0.47, 0.078), 0.236, 0.032, 'Azure forged alloy')
    crown.prism(0, 0.017, 0.102, trapezoid(1.20, 0.90, 0.378, 0.059), 0.065, 0.022, 'Blue anodized edge')
    crown.prism(0, 0.014, 0.151, trapezoid(1.09, 0.816, 0.322, 0.046), 0.047, 0.013, 'Graphite upholstery')
    crown.prism(-0.205, 0.016, 0.180, round_profile(0.117, 24), 0.048, 0.013, 'Deep indigo alloy')
    crown.prism(-0.205, 0.016, 0.205, round_profile(0.086, 24), 0.023, 0.008, 'Brushed alloy')
    crown.prism(-0.205, 0.016, 0.219, round_profile(0.071, 24), 0.022, 0.005, 'Obsidian lens')
    crown.prism(-0.205, 0.016, 0.229, round_profile(0.033, 20), 0.013, 0.005, 'Dark glass')
    aperture = Face(zone, crown.point(0.172, 0.012, 0.173), crown.horizontal, crown.vertical)
    aperture.panel(0, 0, 0.006, 0.404, 0.240, 0.035, 0.031, 0.008, 'Recess')
    for row in range(3):
        row_y = 0.065 - 0.061 * row
        for key in range(3):
            key_x = (key - 1) * 0.104
            aperture.panel(key_x, row_y, 0.021, 0.094, 0.048, 0.022, 0.008, 0.005, 'Ochre underside')
            aperture.panel(key_x, row_y, 0.034, 0.085, 0.039, 0.015, 0.006, 0.005,
                           'Honey phosphor' if (row, key) != (2, 2) else 'Copper fastener')
    print_label(crown, -0.213, -0.113, 0.177, 'OTTICA', 0.016)
    for sign in (-1, 1):
        bolt(crown, sign * 0.469, 0.098, 0.175, 0.015)
        bolt(crown, sign * 0.374, -0.081, 0.177, 0.014)
        crown.panel(sign * 0.416, -0.018, 0.176, 0.041, 0.011, 0.007, 0.004, 0.002, 'Cyan aperture')

    back = Face(zone, (0, 1.257, -1.251), (1, 0, 0), (0, 0.103, 0.995))
    back.prism(0, 0.014, -0.014, trapezoid(0.79, 1.08, 0.813, 0.102), 0.185, 0.039, 'Azure forged alloy')
    back.prism(0, 0.003, 0.088, trapezoid(0.658, 0.917, 0.70, 0.075), 0.091, 0.037, 'Graphite upholstery')
    for i in range(3):
        back.panel(0, -0.136 + i * 0.122, 0.137, 0.632 - i * 0.032, 0.104, 0.049, 0.040, 0.017, 'Graphite upholstery')
    seat = Face(zone, (0, 1.80, -1.50), (1, 0, 0), (0, 1, 0))
    seat.panel(0, 0, -0.034, 1.08, 0.90, 0.156, 0.128, 0.043, 'Deep indigo alloy')
    seat.panel(0, 0, 0.066, 0.94, 0.77, 0.12, 0.117, 0.038, 'Graphite upholstery')
    for side in (-1, 1):
        flank = [(side * 0.55, 1.28, -1.22), (side * 0.62, 1.55, -1.43),
                 (side * 0.66, 1.91, -1.44), (side * 0.68, 2.28, -1.43)]
        strip(zone, rounded_path(flank), 0.073, 0.089, 'Azure forged alloy')


def floor_and_mounts():
    zone = '03 Floor and lever supports'
    floor = Face(zone, (0, 2.45, -1.73), (1, 0, 0), (0, 1, 0))
    floor.panel(0, 0, -0.041, 4.65, 3.17, 0.149, 0.448, 0.027, 'Deep indigo alloy')
    floor.panel(0, 0.23, 0.030, 3.56, 2.42, 0.109, 0.274, 0.021, 'Gunmetal')
    for side in (-1, 1):
        floor.panel(side * 0.43, 0.13, 0.09, 0.629, 1.89, 0.075, 0.089, 0.023, 'Carbon ceramic')
        for runner in (0.18, 0.63):
            floor.panel(side * runner, 0.15, 0.13, 0.053, 1.54, 0.026, 0.018, 0.007, 'Brushed alloy')
        tread = Face(zone, (side * 0.38, 2.97, -1.54), (1, 0, 0), (0, 0.908, 0.419))
        louver(tread, 0, 0, 7, 0.228, 0.034, 0.022)

        pedestal = Face(zone, (side * 0.72, 2.14, -1.18), (1, 0, 0), (0, 1, 0))
        pedestal.panel(side * 0.077, 0.010, -0.099, 0.473, 0.471, 0.211, 0.102, 0.038, 'Deep indigo alloy')
        pedestal.panel(side * 0.066, 0.002, 0.010, 0.414, 0.404, 0.130, 0.083, 0.026, 'Lilac titanium')
        pedestal.prism(0, 0, 0.084, round_profile(0.112, 16, pi / 16), 0.064, 0.012, 'Azure forged alloy')
        pedestal.prism(0, 0, 0.1105, round_profile(0.073, 20), 0.025, 0.008, 'Gunmetal')
        pedestal.prism(0, 0, 0.126, round_profile(0.047, 20), 0.008, 0.002, 'Recess')
        for sx, sy in [(0.101, 0.111), (-0.102, -0.114), (0.118, -0.108), (-0.098, 0.101)]:
            bolt(pedestal, sx, sy, 0.079, 0.013)
        for i in range(2):
            led_button(pedestal, side * 0.186, (i - 0.5) * 0.052, 0.076, 0.049, 0.028,
                       'Amber indicator' if i == 0 else 'Cyan aperture')
        link = [(side * 0.83, 2.14, -1.258), (side * 1.12, 2.16, -1.255), (side * 1.42, 2.19, -1.268)]
        strip(zone, link, 0.083, 0.100, 'Deep indigo alloy')


def consoles():
    zone = '04 Forward dashboard'
    left = [(-2.70, 3.17, -1.03), (-2.35, 3.40, -0.94), (-1.90, 3.55, -0.88),
            (-1.45, 3.73, -0.80), (-0.91, 3.84, -0.71), (-0.54, 3.88, -0.658)]
    dash = mirrored_arch(left, (0, 3.92, -0.66), 2)
    rail(zone, dash,
         [(-0.88, -0.74), (-0.73, -0.835), (-0.49, -0.777), (-0.381, -0.55),
          (-0.20, -0.302), (-0.07, -0.12), (0.036, -0.038), (0.027, 0.097),
          (-0.055, 0.138), (-0.66, 0.078)],
         ['Deep indigo alloy', 'Deep indigo alloy', 'Graphite upholstery', 'Violet liner', 'Gunmetal',
          'Lilac titanium', 'Blue anodized edge', 'Deep indigo alloy', 'Deep indigo alloy', 'Carbon ceramic'])
    strip(zone, [(x, y + 0.018, z + 0.037) for x, y, z in dash], 0.018, 0.033, 'Blue anodized edge')
    strip(zone, [(x, y - 0.05, z + 0.022) for x, y, z in dash], 0.017, 0.017, 'Rubber gasket')

    radar_angle = 0.075
    radar = Face(zone, (-0.952, 3.425, -0.732), (cos(radar_angle), sin(radar_angle), 0),
                 (-sin(radar_angle) * 0.59, cos(radar_angle) * 0.59, 0.8074))
    radar.prism(0, 0.001, -0.085, trapezoid(1.05, 1.22, 0.706, 0.100), 0.232, 0.029, 'Deep indigo alloy')
    radar.prism(0, 0.001, 0.055, trapezoid(0.984, 1.15, 0.626, 0.089), 0.080, 0.023, 'Lilac titanium')
    radar.prism(0, 0, 0.110, trapezoid(0.928, 1.09, 0.572, 0.076), 0.049, 0.013, 'Graphite upholstery')
    radar.prism(0, 0.028, 0.135, trapezoid(0.774, 0.922, 0.508, 0.054), 0.038, 0.009, 'Recess')
    radar.prism(0, 0.028, 0.158, trapezoid(0.742, 0.879, 0.481, 0.045), 0.022, 0.008, 'Dark glass')
    scope = Face(zone, radar.point(0, 0.028, 0.172), radar.horizontal, radar.vertical)
    mapped_panel(scope, trapezoid(0.716, 0.849, 0.452, 0.038), 0.452, 0.849, 0, screen_material('scope'))
    for i in range(5):
        led_button(radar, (i - 2) * 0.141, -0.248, 0.141, 0.075, 0.031,
                   'Cyan indicator' if i in (0, 4) else ('Amber indicator' if i == 2 else None))
    for side in (-1, 1):
        bolt(radar, side * 0.474, -0.167, 0.139, 0.014)
        bolt(radar, side * 0.403, 0.241, 0.143, 0.013)

    angle = -0.115
    gauge = Face(zone, (1.01, 3.38, -0.775), (cos(angle), sin(angle), 0),
                 (-sin(angle) * 0.60, cos(angle) * 0.60, 0.80))
    gauge.prism(0, 0, -0.071, trapezoid(0.921, 1.11, 0.630, 0.082), 0.21, 0.028, 'Deep indigo alloy')
    gauge.prism(0, 0, 0.060, trapezoid(0.853, 1.042, 0.584, 0.067), 0.063, 0.019, 'Lilac titanium')
    gauge.prism(0, 0, 0.099, trapezoid(0.792, 0.971, 0.530, 0.059), 0.032, 0.010, 'Violet liner')
    gauge.panel(0, 0.084, 0.116, 0.738, 0.329, 0.031, 0.027, 0.009, 'Recess')
    gauge.panel(0, 0.084, 0.134, 0.686, 0.307, 0.015, 0.018, 0.005, 'Dark glass')
    meter = Face(zone, gauge.point(0, 0.084, 0.144), gauge.horizontal, gauge.vertical)
    meter.decal(0.641, 0.278, 0, screen_material('energy'))
    for i in range(5):
        red_key(gauge, (i - 2) * 0.141, -0.143, 0.122, 0.111, 0.065, active=i != 4)
    for sign in (-1, 1):
        bolt(gauge, sign * 0.384, 0.179, 0.122, 0.014)
        bolt(gauge, sign * 0.421, -0.189, 0.119, 0.015)
        gauge.panel(sign * 0.373, -0.072, 0.120, 0.029, 0.023, 0.006, 0.005, 0.001, 'Amber indicator')

    wedge()
    for side in (-1, 1):
        bank(side)


def wedge():
    zone = '05 Gold vented console'
    face = Face(zone, (0, 3.00, -1.081), (1, 0, 0), (0, 0.803, 0.596))
    body = [(-0.41, -0.544), (0.41, -0.544), (0.694, -0.279), (0.81, 0.158), (0.663, 0.415),
            (0.395, 0.534), (-0.395, 0.534), (-0.663, 0.415), (-0.81, 0.158), (-0.694, -0.279)]
    face.prism(0, 0, -0.112, body, 0.350, 0.044, 'Ochre underside')
    face.prism(0, 0.006, 0.093, inset_polygon(body, 0.020), 0.190, 0.034, 'Gold ceramic alloy')
    face.prism(0, 0.013, 0.177, inset_polygon(body, 0.039), 0.060, 0.020, 'Polished gold edge')
    face.prism(0, 0.019, 0.210, inset_polygon(body, 0.071), 0.021, 0.009, 'Gold ceramic alloy')
    window = trapezoid(0.568, 0.357, 0.583, 0.060)
    face.prism(0, 0.075, 0.226, window, 0.022, 0.006, 'Ochre underside')
    face.prism(0, 0.072, 0.240, inset_polygon(window, 0.027), 0.013, 0.005, 'Recess')
    for i in range(7):
        face.panel(0, -0.143 + i * 0.066, 0.237, 0.322 + i * 0.024, 0.034, 0.035, 0.019, 0.008, 'Gunmetal')
    for side in (-1, 1):
        vents = Face(zone, face.point(side * 0.468, 0.074, 0.214), face.horizontal, face.vertical)
        vents.prism(0, 0.023, 0.007, trapezoid(0.312, 0.183, 0.434, 0.046), 0.018, 0.005, 'Ochre underside')
        vents.prism(0, 0.024, 0.018, trapezoid(0.264, 0.137, 0.373, 0.037), 0.012, 0.005, 'Recess')
        for i in range(6):
            vents.panel(0.006 * side, -0.096 + i * 0.052, 0.034, 0.124 + i * 0.018, 0.024,
                        0.024, 0.009, 0.005, 'Gold ceramic alloy')
        bolt(face, side * 0.527, 0.376, 0.232, 0.021, hot=True)
        bolt(face, side * 0.334, -0.371, 0.231, 0.018, hot=True)
        face.panel(side * 0.296, 0.422, 0.232, 0.109, 0.022, 0.010, 0.010, 0.003, 'Ochre underside')
        face.panel(side * 0.296, 0.421, 0.238, 0.082, 0.010, 0.007, 0.004, 0.002, 'Cyan aperture')
    print_label(face, 0, 0.396, 0.222, 'SPZ-01', 0.027, 'Ochre underside')


def bank(side):
    zone = '06 Port control bank' if side < 0 else '07 Starboard control bank'
    angle = -side * 0.29
    face = Face(zone, (side * 1.57, 2.746, -0.976), (cos(angle), sin(angle), 0),
                (-sin(angle) * 0.70, cos(angle) * 0.70, 0.7141))
    shape = [(-0.34, -0.619), (0.449, -0.619), (0.605, -0.452), (0.625, 0.296), (0.419, 0.573),
             (-0.383, 0.573), (-0.496, 0.385), (-0.49, -0.357)]
    if side < 0:
        shape = [(-x, y) for x, y in reversed(shape)]
    face.prism(0, 0, -0.081, shape, 0.258, 0.039, 'Deep indigo alloy')
    face.prism(0, 0.006, 0.086, inset_polygon(shape, 0.031), 0.130, 0.032, 'Azure forged alloy')
    face.prism(0, 0.009, 0.155, inset_polygon(shape, 0.093), 0.063, 0.016, 'Lilac titanium')
    face.prism(0, 0.012, 0.191, inset_polygon(shape, 0.127), 0.030, 0.010, 'Violet liner')
    top = Face(zone, face.point(side * 0.030, 0.237, 0.211), face.horizontal, face.vertical)
    top.panel(0, 0, 0.003, 0.728, 0.421, 0.040, 0.059, 0.008, 'Deep indigo alloy')
    top.panel(0, 0, 0.026, 0.649, 0.366, 0.018, 0.041, 0.005, 'Recess')
    for row in range(3):
        for column in range(5):
            x = (column - 2) * 0.110
            y = 0.101 - row * 0.094
            red_key(top, x, y, 0.037, 0.086, 0.061, active=(row, column) not in ((0, 4), (2, 1)))
    for x in (-0.308, 0.308):
        for y in (-0.159, 0.162):
            bolt(top, x, y, 0.037, 0.012)

    badge(face, side * 0.101, -0.017, 0.214, 'MOTORE' if side < 0 else 'ATTACCO', 0.329, 0.022)
    controls = Face(zone, face.point(side * 0.025, -0.215, 0.207), face.horizontal, face.vertical)
    controls.panel(0, 0, 0.011, 0.689, 0.275, 0.036, 0.040, 0.009, 'Deep indigo alloy')
    controls.panel(0, 0, 0.030, 0.645, 0.227, 0.022, 0.030, 0.006, 'Graphite upholstery')
    knob(controls, side * 0.210, 0, 0.047, 0.056, amber=side > 0)
    for row in range(2):
        for col in range(4):
            x = -side * (0.235 - col * 0.080)
            y = 0.051 - row * 0.103
            led_button(controls, x, y, 0.045, 0.061, 0.055,
                       ['Amber indicator', 'Cyan indicator', 'Cyan aperture', None][(row + col + (side > 0)) % 4])
    for x in (-0.264, 0.264):
        bolt(controls, x, -0.096, 0.040, 0.012)
    louver(face, side * 0.010, -0.450, 3, 0.401, 0.042, 0.221)
    for x, y in [(-0.341, 0.38), (0.344, 0.38), (-0.315, -0.414), (0.306, -0.416)]:
        bolt(face, x, y, 0.214, 0.016, hot=True)

    near = Face(zone, (side * 1.23, 1.944, -1.009), (cos(angle), sin(angle), 0),
                (-sin(angle) * 0.879, cos(angle) * 0.879, 0.4768))
    near.prism(0, 0, -0.036, trapezoid(0.654, 0.483, 0.556, 0.073), 0.143, 0.029, 'Azure forged alloy')
    near.prism(0, 0.007, 0.052, trapezoid(0.539, 0.402, 0.479, 0.059), 0.066, 0.016, 'Lilac titanium')
    near.prism(0, 0.011, 0.093, trapezoid(0.488, 0.346, 0.398, 0.054), 0.028, 0.011, 'Graphite upholstery')
    louver(near, 0, -0.015, 4, 0.263, 0.032, 0.113)
    for i in range(3):
        led_button(near, (i - 1) * 0.106, 0.141, 0.121, 0.066, 0.039,
                   'Amber indicator' if i == 1 else 'Cyan aperture')
    for x in (-0.181, 0.181):
        bolt(near, x, 0.084, 0.112, 0.012)

def studio_scene():
    """Keep a reference camera and editing lights inside the .blend file alone."""
    scene = bpy.context.scene
    studio = bpy.data.collections.new('Studio preview · excluded from GLB')
    scene.collection.children.link(studio)
    lens = bpy.data.cameras.new('Over-shoulder view')
    lens.lens_unit = 'FOV'
    lens.sensor_fit = 'VERTICAL'
    lens.angle = 56 * pi / 180
    camera = bpy.data.objects.new(lens.name, lens)
    camera.location = (0.32, 0.32, -0.23)
    camera.rotation_euler = (pi / 2, 0, 0)
    studio.objects.link(camera)
    scene.camera = camera
    world = bpy.data.worlds.new('Studio ambiance')
    world.use_nodes = True
    color = world.node_tree.nodes.get('Background')
    color.inputs[0].default_value = (0.023, 0.045, 0.082, 1)
    color.inputs[1].default_value = 0.38
    scene.world = world

    def area(name, position, aim, color, watts, size):
        data = bpy.data.lights.new(name, 'AREA')
        data.energy = watts
        data.color = color
        data.shape = 'DISK'
        data.size = size
        light = bpy.data.objects.new(name, data)
        light.location = position
        light.rotation_euler = (Vector(aim) - light.location).to_track_quat('-Z', 'Y').to_euler()
        studio.objects.link(light)

    area('Cool canopy wash', (-0.8, 0.35, 1.05), (0, 2.5, 0.2), (0.64, 0.82, 1), 195, 3.9)
    area('Sun rim', (0.9, 3.8, 0.95), (0, 2.45, -0.49), (1, 0.63, 0.34), 420, 2.2)
    area('Instrument spill', (1.7, 0.6, -0.49), (0, 2.4, -0.84), (0.32, 0.73, 1), 67, 2.8)
    area('Warm fill', (-1.5, 0.1, 0.27), (-1.6, 2.37, -0.32), (1, 0.46, 0.35), 65, 2.2)
    scene.render.engine = 'BLENDER_EEVEE_NEXT'
    scene.render.resolution_x = 1440
    scene.render.resolution_y = 810
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = 'AgX'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--preview', type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    palette()
    canopy()
    seat_module()
    floor_and_mounts()
    consoles()
    authored = bpy.data.collections.new('Spacer · pilot compartment')
    bpy.context.scene.collection.children.link(authored)
    for zone, entries in parts.items():
        collection = bpy.data.collections.new(zone)
        authored.children.link(collection)
        for material, geometry in entries.items():
            name = f'{zone[:2]} · {material}'
            geometry.make_object(name, collection, material_slots[material])
    studio_scene()
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                area.spaces.active.region_3d.view_perspective = 'CAMERA'
                area.spaces.active.region_3d.view_camera_zoom = 16
    bpy.context.preferences.filepaths.save_version = 0
    source = ROOT / 'assets/blender/cockpit.blend'
    source.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(source), compress=True)

    # Keep the instrument assemblies separate in the editable file and batch the game export.
    batches = defaultdict(MeshBuffer)
    for entries in parts.values():
        for material, geometry in entries.items():
            batches[material].merge(geometry)
    export_collection = bpy.data.collections.new('Spacer · game mesh batches')
    bpy.context.scene.collection.children.link(export_collection)
    bpy.ops.object.select_all(action='DESELECT')
    for material, geometry in batches.items():
        geometry.make_object(material, export_collection, material_slots[material]).select_set(True)
    output = ROOT / 'public/models/cockpit.glb'
    output.parent.mkdir(parents=True, exist_ok=True)
    bpy.ops.export_scene.gltf(filepath=str(output), export_format='GLB', use_selection=True,
                             export_animations=False, export_cameras=False, export_lights=False)
    print(f'Cockpit exported: {output} ({output.stat().st_size:,} bytes)')
    if args.preview:
        export_collection.hide_render = True
        args.preview.parent.mkdir(parents=True, exist_ok=True)
        bpy.context.scene.render.filepath = str(args.preview.resolve())
        bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    main()
