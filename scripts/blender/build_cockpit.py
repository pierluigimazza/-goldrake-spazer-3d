"""Author the Spacer cockpit, then save an editable .blend and a game-ready GLB.

Run from the repository with Blender 4.3+:
    blender --background --python scripts/blender/build_cockpit.py
Add ``-- --preview /absolute/path.png`` for an optional studio render.
Blender forward is +Y and the pilot's eye is at the origin.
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
    pbr('Crimson enamel', 'A52B31', 0.34, 0.35, 0.41, texture=metal_texture('Crimson enamel grain', 'A32B31', 0.08, 141))
    pbr('Crimson shadow', '551A25', 0.37, 0.42, 0.3)
    pbr('Crimson edge', 'BD4643', 0.4, 0.35, 0.33)
    pbr('Gunmetal', '364450', 0.66, 0.38, texture=metal_texture('Gunmetal grain', '394753', 0.10, 142))
    pbr('Carbon ceramic', '202930', 0.29, 0.61, texture=metal_texture('Carbon ceramic grain', '29343B', 0.068, 143))
    pbr('Brushed alloy', '82939E', 0.79, 0.33, texture=metal_texture('Brushed alloy grain', '82939E', 0.13, 144),
        roughness_map=metal_texture('Alloy machining roughness', '545454', 0.14, 145, non_color=True))
    pbr('Rubber gasket', '10161C', 0.03, 0.77)
    pbr('Recess', '080D12', 0.2, 0.56)
    pbr('Dark glass', '10202C', 0.34, 0.19, 0.45)
    pbr('Ivory markings', 'A8C6CA', 0.21, 0.44, emission='6C9398', strength=0.2)
    pbr('Copper fastener', 'AA754D', 0.71, 0.38)
    pbr('Cyan indicator', '117E88', 0.18, 0.32, emission='4CF5EB', strength=2.2)
    pbr('Cyan aperture', '084955', 0.26, 0.42, emission='11C9DB', strength=0.8)
    pbr('Amber indicator', 'AC5720', 0.2, 0.31, emission='FFAA52', strength=2.5)
    pbr('Amber paint', 'C88937', 0.33, 0.45, emission='B46729', strength=0.22)
    pbr('Warning diode', '811F2B', 0.19, 0.32, emission='FF4648', strength=1.65)
    pbr('Canopy glass', '83B3D2', 0.13, 0.23, coat=0.3, alpha=0.035)
    pbr('Canopy reflections', '9BBBD5', 0.16, 0.27, coat=0.25, alpha=0.075)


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
            lower_layers = [
                (bevel * (1 - sin(angle)), -thickness / 2 + bevel * (1 - cos(angle)))
                for angle in (0, pi / 6, pi / 3, pi / 2)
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


def canopy():
    zone = '01 Canopy and frame'
    left = [(-2.20, 2.38, -0.57), (-2.25, 2.42, -0.14), (-2.23, 2.46, 0.30),
            (-2.12, 2.50, 0.65), (-1.91, 2.55, 0.91), (-1.63, 2.60, 1.08),
            (-1.28, 2.63, 1.17), (-0.84, 2.67, 1.23), (-0.42, 2.70, 1.255)]
    path = rounded_path(left + [(0, 2.71, 1.26)] + [(-x, y, z) for x, y, z in reversed(left)])
    profile = [(-0.096, -0.098), (-0.057, -0.165), (0.054, -0.201), (0.157, -0.179),
               (0.218, -0.086), (0.212, 0.079), (0.126, 0.17), (-0.046, 0.151), (-0.096, 0.082)]
    rail(zone, path, profile, ['Gunmetal', 'Crimson edge', 'Crimson enamel', 'Crimson enamel',
                              'Crimson shadow', 'Crimson shadow', 'Carbon ceramic', 'Gunmetal', 'Rubber gasket'])
    strip(zone, [(x * 0.982, y + 0.061, z * 0.962) for x, y, z in path], 0.034, 0.052, 'Rubber gasket')
    strip(zone, [(x * 0.992, y - 0.104, z * 0.991 + 0.028) for x, y, z in path], 0.017, 0.021, 'Brushed alloy')
    strip(zone, [(x * 1.039, y - 0.197, z + 0.085) for x, y, z in path], 0.018, 0.022, 'Crimson edge')

    upper_back = [(x * 1.07, y - 0.33, z + 0.097) for x, y, z in path]
    strip(zone, upper_back, 0.106, 0.087, 'Crimson shadow')
    strip(zone, [(x * 1.074, y - 0.44, z + 0.135) for x, y, z in path], 0.079, 0.021, 'Crimson enamel')

    for side in (-1, 1):
        start = [(side * 2.25, 2.21, -0.56), (side * 2.24, 2.21, -0.16),
                 (side * 2.22, 2.23, 0.31), (side * 2.10, 2.27, 0.70),
                 (side * 1.89, 2.32, 0.93), (side * 1.63, 2.36, 1.106)]
        if side > 0:
            start.reverse()
        strip(zone, rounded_path(start, 3), 0.041, 0.03, 'Gunmetal')
        slice_path = [(side * 1.91, 2.31, 0.925), (side * 1.60, 2.355, 1.114), (side * 1.31, 2.397, 1.182)]
        if side > 0:
            slice_path.reverse()
        strip(zone, rounded_path(slice_path, 3), 0.028, 0.037, 'Carbon ceramic')
        strip(zone, rounded_path([(x * 0.972, y - 0.024, z - 0.044) for x, y, z in slice_path], 3),
              0.0105, 0.010, 'Cyan aperture')

        for x, y, z, angle in [(1.76, 2.38, 1.03, 0.49), (2.12, 2.29, 0.55, 1.25), (2.19, 2.24, -0.24, 1.52)]:
            tangent = (cos(angle), 0, -side * sin(angle))
            up = (side * sin(angle), 0, cos(angle))
            gusset = Face(zone, (side * x, y, z), tangent, up)
            gusset.panel(0, 0, 0.012, 0.26, 0.098, 0.058, 0.035, 0.011, 'Gunmetal')
            gusset.panel(0, 0, 0.046, 0.221, 0.058, 0.012, 0.025, 0.004, 'Carbon ceramic')
            for screw_x in (-0.087, 0.087):
                bolt(gusset, screw_x, 0, 0.053, 0.013)
            gusset.panel(0, 0, 0.052, 0.048, 0.007, 0.005, 0.002, 0.001, 'Amber paint')

        overhead = Face(zone, (side * 0.77, 2.407, 1.215), (1, 0, 0), (0, -0.42, 0.908))
        overhead.panel(0, 0, -0.007, 0.445, 0.102, 0.035, 0.046, 0.008, 'Gunmetal')
        louver(overhead, 0, 0, 4, 0.32, 0.014, 0.017)
        bolt(overhead, -0.184, 0, 0.026, 0.012)
        bolt(overhead, 0.184, 0, 0.026, 0.012)

    fascia = Face(zone, (0, 2.525, 1.172), (1, 0, 0), (0, 0.25, 0.9682))
    fascia.panel(0, 0, 0.01, 0.70, 0.214, 0.083, 0.085, 0.018, 'Gunmetal')
    fascia.panel(0, 0, 0.056, 0.611, 0.152, 0.039, 0.062, 0.008, 'Carbon ceramic')
    fascia.panel(0, 0, 0.077, 0.347, 0.094, 0.012, 0.018, 0.003, 'Dark glass')
    print_label(fascia, 0, 0.002, 0.084, 'SPACER', 0.043, 'Ivory markings')
    for side in (-1, 1):
        fascia.panel(side * 0.235, -0.023, 0.077, 0.049, 0.012, 0.009, 0.004, 0.002, 'Cyan aperture')
        bolt(fascia, side * 0.251, 0.021, 0.075, 0.012)

    # The clear glazing is separate from the structural frame and has a slight panoramic bow.
    pane = [(x * 0.99, y + 0.083, z * 0.978) for x, y, z in path]
    pane.extend([(1.97, 2.63, -0.713), (1.42, 2.81, -0.68), (0.64, 2.96, -0.56),
                 (0.0, 3.04, -0.53), (-0.64, 2.96, -0.56), (-1.42, 2.81, -0.68), (-1.97, 2.63, -0.713)])
    pane.append((0, 3.14, 0.29))
    center = len(pane) - 1
    faces = [(center, i, (i + 1) % center) for i in range(center)]
    uv = [[((pane[i][0] + 2.3) / 4.6, (pane[i][2] + 0.71) / 2.0) for i in face] for face in faces]
    buffer('06 Glazing', 'Canopy glass').add(pane, faces, uv, smooth=True)
    for side in (-1, 1):
        reflections = [
            [(side * 2.04, 2.72, 0.64), (side * 1.8, 2.77, 0.83), (side * 1.35, 2.82, 1.06),
             (side * 1.08, 2.87, 1.104), (side * 1.45, 2.84, 1.008), (side * 1.82, 2.77, 0.79)],
            [(side * 1.77, 2.82, 0.78), (side * 1.53, 2.84, 0.88), (side * 1.32, 2.86, 0.94),
             (side * 1.52, 2.84, 0.86)],
        ]
        for shape in reflections:
            buffer('06 Glazing', 'Canopy reflections').add(shape, [tuple(range(len(shape)))], [[(i, 0) for i in range(len(shape))]])


def dashboard():
    zone = '02 Dashboard structure'
    left = [(-2.17, 2.34, -0.59), (-1.94, 2.50, -0.66), (-1.66, 2.67, -0.72),
            (-1.42, 2.78, -0.735), (-1.10, 2.83, -0.695), (-0.64, 2.90, -0.591), (-0.39, 2.94, -0.55)]
    path = left + [(0, 2.97, -0.544)] + [(-x, y, z) for x, y, z in reversed(left)]
    dashboard_profile = [(-0.88, -0.75), (-0.735, -0.895), (-0.59, -0.85),
                         (-0.48, -0.72), (-0.395, -0.55), (-0.23, -0.33), (-0.107, -0.125),
                         (0.013, -0.007), (-0.011, 0.092), (-0.074, 0.116), (-0.57, 0.015)]
    rail(zone, path, dashboard_profile, ['Crimson shadow', 'Crimson enamel', 'Gunmetal', 'Carbon ceramic',
                                         'Carbon ceramic', 'Gunmetal', 'Gunmetal', 'Gunmetal', 'Crimson edge',
                                         'Crimson enamel', 'Crimson shadow'])
    strip(zone, [(x, y + 0.022, z + 0.013) for x, y, z in path], 0.012, 0.034, 'Brushed alloy')
    strip(zone, [(x, y - 0.04, z - 0.014) for x, y, z in path], 0.021, 0.028, 'Rubber gasket')
    for side in (-1, 1):
        forward = [(side * 0.53, 2.71, -0.575), (side * 0.889, 2.66, -0.651),
                   (side * 1.25, 2.56, -0.722), (side * 1.49, 2.45, -0.698),
                   (side * 1.82, 2.21, -0.603), (side * 2.02, 1.97, -0.584),
                   (side * 2.1, 1.62, -0.629)]
        if side < 0:
            forward.reverse()
        strip(zone, forward, 0.025, 0.030, 'Brushed alloy')
        strip(zone, [(x * 1.015, y - 0.018, z - 0.048) for x, y, z in forward], 0.018, 0.023, 'Cyan aperture')
        outer = [(side * 1.47, 2.59, -0.748), (side * 1.70, 2.25, -0.781), (side * 1.83, 1.95, -0.832),
                 (side * 1.93, 1.66, -0.867), (side * 1.99, 1.37, -0.958), (side * 2.15, 1.08, -1.074)]
        if side < 0:
            outer.reverse()
        rail(zone, outer, [(-0.173, -0.041), (-0.129, -0.105), (0.089, -0.117), (0.174, -0.035),
                           (0.194, 0.045), (0.081, 0.171), (-0.063, 0.164), (-0.155, 0.083)],
             ['Crimson shadow', 'Crimson enamel', 'Crimson enamel', 'Crimson edge', 'Crimson enamel',
              'Gunmetal', 'Crimson shadow', 'Crimson shadow'])

        angle = -side * 0.33
        shell = Face(zone, (side * 1.48, 2.21, -0.875), (cos(angle), sin(angle), 0),
                     (-sin(angle) * 0.84, cos(angle) * 0.84, 0.5426))
        shell.panel(0, 0, -0.057, 0.688, 0.66, 0.166, 0.147, 0.021, 'Crimson shadow')
        shell.panel(0.018 * side, 0.009, 0.021, 0.600, 0.596, 0.081, 0.124, 0.024, 'Crimson enamel')
        shell.panel(0.019 * side, 0.01, 0.063, 0.520, 0.526, 0.047, 0.101, 0.016, 'Brushed alloy')
        shell.panel(0.019 * side, 0.01, 0.091, 0.477, 0.479, 0.038, 0.084, 0.013, 'Carbon ceramic')
        louver(shell, 0.017 * side, 0.107, 6, 0.263, 0.025, 0.115)
        for x, y in [(-0.192, 0.15), (-0.169, -0.166), (0.161, -0.17), (0.183, 0.135)]:
            bolt(shell, x, y, 0.11, 0.016, hot=True)
        for index in range(3):
            led_button(shell, 0.06 * (index - 1), -0.055, 0.118, 0.044, 0.033,
                       ['Cyan indicator', 'Amber indicator', 'Cyan aperture'][index])
        print_label(shell, 0, -0.118, 0.111, 'FLUSSO' if side < 0 else 'BUS 02', 0.019)
        print_label(shell, 0, -0.160, 0.111, '01' if side < 0 else '02', 0.042, 'Amber paint')

        gusset = Face(zone, (side * 1.66, 2.49, -0.634), (1, 0, 0), (0, 0.969, 0.246))
        gusset.panel(0, 0, 0.006, 0.276, 0.114, 0.036, 0.037, 0.008, 'Gunmetal')
        for x in (-0.077, 0.075):
            bolt(gusset, x, 0, 0.027, 0.016)


def instrument(kind, side):
    is_main = side == 0
    zone = '03 Tactical console' if is_main else ('04 Port systems console' if side < 0 else '05 Starboard attitude console')
    angle = -side * 0.19
    pitch = 0.63 if is_main else 0.665
    face = Face(zone, (side * 0.97, 2.405 if is_main else 2.36, -0.84 if is_main else -0.865),
                (cos(angle), sin(angle), 0), (-sin(angle) * pitch, cos(angle) * pitch, (1 - pitch * pitch) ** 0.5))
    display_w = 0.925 if is_main else 0.606
    display_h = display_w / (2 if is_main else 960 / 582)
    case_w = 1.171 if is_main else 0.767
    case_h = display_h + (0.257 if is_main else 0.235)

    face.panel(0, 0.003, -0.102, case_w + 0.095, case_h + 0.038, 0.26, 0.12, 0.035, 'Gunmetal')
    face.panel(0, 0, -0.001, case_w + 0.028, case_h, 0.16, 0.082, 0.026, 'Crimson enamel')
    face.panel(0, -0.004, 0.075, case_w - 0.025, case_h - 0.043, 0.046, 0.068, 0.012, 'Brushed alloy')
    face.panel(0, -0.003, 0.099, case_w - 0.058, case_h - 0.074, 0.034, 0.062, 0.011, 'Carbon ceramic')
    face.panel(0, 0.014, 0.115, display_w + 0.059, display_h + 0.056, 0.033, 0.025, 0.009, 'Recess')
    face.panel(0, 0.014, 0.128, display_w + 0.021, display_h + 0.026, 0.013, 0.012, 0.003, 'Dark glass')
    screen_face = Face(zone, face.point(0, 0.014, 0.136), face.horizontal, face.vertical)
    screen_face.decal(display_w, display_h, 0, screen_material(kind))
    label = {'radar': 'TATTICO', 'systems': 'SISTEMI', 'attitude': 'ASSETTO'}[kind]
    print_label(face, 0, display_h / 2 + 0.056, 0.119, label, 0.018 if is_main else 0.015)
    face.panel(-display_w / 2 + 0.084, display_h / 2 + 0.057, 0.119, 0.091, 0.007, 0.005, 0.002, 0.001, 'Cyan aperture')
    face.panel(display_w / 2 - 0.084, display_h / 2 + 0.057, 0.119, 0.091, 0.007, 0.005, 0.002, 0.001, 'Amber paint')
    for x in (-1, 1):
        for y in (-1, 1):
            bolt(face, x * (case_w / 2 - 0.084), y * (case_h / 2 - 0.061), 0.116, 0.012)

    button_y = -display_h / 2 - 0.047
    count = 8 if is_main else 5
    spacing = 0.083 if is_main else 0.076
    for i in range(count):
        x = (i - (count - 1) / 2) * spacing
        lamp = ['Cyan aperture', 'Cyan indicator', None, 'Amber indicator', None, 'Cyan indicator', None, 'Cyan aperture'][i]
        led_button(face, x, button_y, 0.116, 0.06 if is_main else 0.053, 0.031, lamp)
    if is_main:
        knob(face, -0.457, button_y - 0.012, 0.119, 0.033)
        knob(face, 0.457, button_y - 0.012, 0.119, 0.033, amber=True)
        for handed in (-1, 1):
            x = handed * 0.548
            for i in range(5):
                dy = 0.036 * i - 0.067
                face.panel(x, dy, 0.118, 0.016, 0.021, 0.006, 0.005, 0.002, 'Recess')
                face.panel(x, dy, 0.124, 0.008, 0.014, 0.004, 0.003, 0.001,
                           'Cyan aperture' if i < 4 else 'Amber indicator')
    else:
        for handed in (-1, 1):
            face.panel(handed * 0.358, 0, 0.116, 0.014, 0.126, 0.008, 0.005, 0.002, 'Gunmetal')
            face.panel(handed * 0.358, 0, 0.123, 0.007, 0.076, 0.006, 0.002, 0.001, 'Cyan aperture')

    extension = Face(zone, face.point(0, -case_h / 2 - 0.134, 0.011), face.horizontal,
                     (-sin(angle) * 0.89, cos(angle) * 0.89, 0.456))
    extension.panel(0, 0, -0.03, case_w + 0.015, 0.369, 0.121, 0.082, 0.021, 'Gunmetal')
    extension.panel(0, 0.011, 0.032, case_w - 0.057, 0.308, 0.061, 0.059, 0.014, 'Carbon ceramic')
    if is_main:
        extension.panel(0, 0.041, 0.064, 0.50, 0.117, 0.019, 0.028, 0.005, 'Recess')
        extension.panel(0, 0.043, 0.075, 0.412, 0.061, 0.015, 0.02, 0.003, 'Dark glass')
        print_label(extension, 0, 0.043, 0.084, 'SPZ-01', 0.039, 'Ivory markings')
        for handed in (-1, 1):
            for i in range(3):
                led_button(extension, handed * (0.31 + i * 0.065), 0.057, 0.066, 0.052, 0.058,
                           'Amber indicator' if i == 2 else 'Cyan aperture')
    else:
        knob(extension, side * 0.23, 0.039, 0.067, 0.051, amber=side > 0)
        for i in range(4):
            led_button(extension, -side * (0.23 - i * 0.093), 0.055, 0.066, 0.069, 0.049,
                       'Cyan aperture' if i % 2 else 'Amber indicator')
    for handed in (-1, 1):
        bolt(extension, handed * (case_w / 2 - 0.093), -0.068, 0.063, 0.014)


def display_assets():
    instrument('radar', 0)
    instrument('systems', -1)
    instrument('attitude', 1)


def studio_scene():
    """Keep a reference camera and editing lights inside the .blend file alone."""
    scene = bpy.context.scene
    studio = bpy.data.collections.new('Studio preview · excluded from GLB')
    scene.collection.children.link(studio)
    lens = bpy.data.cameras.new('Pilot eye')
    lens.lens_unit = 'FOV'
    lens.sensor_fit = 'VERTICAL'
    lens.angle = 57 * pi / 180
    camera = bpy.data.objects.new(lens.name, lens)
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
    dashboard()
    display_assets()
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
