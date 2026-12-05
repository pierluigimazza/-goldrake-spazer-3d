"""Build the seated Actarus pilot and paired flight controls with Blender 4.3+.

Run: blender -b --python scripts/blender/build_actarus.py
The construction coordinates are glTF/Three coordinates: +Y up, -Z forward.
The named joint empties have identity rest rotations and usable local pivots.
"""

from array import array
from math import copysign, cos, exp, pi, sin, tau
from pathlib import Path
import random

import bmesh
import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "public/models"
SOURCES = ROOT / "assets/blender"
HEAD = Vector((0, -0.43, -1.62))


def blender_point(coords):
    x, y, z = coords
    return (x, -z, y)


def linear(rgb_hex):
    components = (int(rgb_hex[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in components)


def packed_map(name, size, pixels, *, color=False):
    image = bpy.data.images.new(name, size, size, alpha=False)
    image.colorspace_settings.name = "sRGB" if color else "Non-Color"
    image.pixels.foreach_set(pixels)
    image.pack()
    return image


def pack_weave():
    """Bake two red dye lots, technical twill, and both scales of thread relief."""
    size = 256
    randomizer = random.Random(117)
    colors = [array("f"), array("f")]
    rough_pixels, normal_pixels = array("f"), array("f")
    pigments = ((0.544, 0.079, 0.112), (0.586, 0.102, 0.131))
    for y in range(size):
        v = y * tau / size
        for x in range(size):
            u = x * tau / size
            warp = cos(32 * u) * (0.54 + 0.46 * cos(16 * v))
            weft = cos(32 * v) * (0.54 - 0.46 * cos(16 * u))
            diagonal = sin(8 * u + 8 * v) * (0.59 + 0.41 * cos(4 * u - 4 * v))
            dye = 0.071 * sin(2 * u + v) + 0.039 * cos(3 * v - u) + 0.022 * sin(3 * u + 4 * v)
            n = randomizer.uniform(-1, 1)
            shade = 1 + dye + diagonal * 0.057 + (warp + weft) * 0.029 + n * 0.015
            for image, color in zip(colors, pigments):
                image.extend((color[0] * shade, color[1] * (shade - 0.08 * dye), color[2] * (shade + 0.14 * dye), 1))
            roughness = 0.69 + 0.026 * diagonal + 0.051 * (warp + weft) + 0.025 * dye + n * 0.013
            rough_pixels.extend((roughness, roughness, roughness, 1))
            normal_pixels.extend((0.5 + 0.080 * warp + 0.044 * diagonal,
                                  0.5 + 0.082 * weft + 0.041 * diagonal, 0.987, 1))
    rough = packed_map("Actarus twill · directional roughness", size, rough_pixels)
    normal = packed_map("Actarus twill · layered tangent normal", size, normal_pixels)
    base_suit = packed_map("Actarus twill · crimson body dye", size, colors[0], color=True)
    base_sleeves = packed_map("Actarus twill · scarlet sleeve dye", size, colors[1], color=True)
    return (rough, normal, base_suit), (rough, normal, base_sleeves)


def pack_leather():
    size = 128
    generator = random.Random(139)
    rough, normal, color = array("f"), array("f"), array("f")
    for y in range(size):
        v = y * tau / size
        for x in range(size):
            u = x * tau / size
            pore = sin(29 * u + 2.4 * cos(13 * v)) * cos(27 * v + 1.6 * sin(8 * u))
            grain = 0.6 * sin(8 * u + 12 * v) + 0.4 * cos(11 * v - 13 * u)
            variance = generator.uniform(-0.02, 0.02)
            darkening = 1 + 0.061 * grain + 0.049 * pore + variance
            color.extend((0.62 * darkening, 0.106 * darkening, 0.148 * darkening, 1))
            roughness = 0.54 + 0.06 * pore + 0.039 * grain + variance
            rough.extend((roughness, roughness, roughness, 1))
            normal.extend((0.5 + 0.10 * pore + 0.033 * grain, 0.5 - 0.09 * pore + 0.032 * grain, 0.982, 1))
    return (packed_map("Actarus leather · grain roughness", size, rough),
            packed_map("Actarus leather · pebble normal", size, normal),
            packed_map("Actarus leather · red dye", size, color, color=True))


def pack_brush():
    size = 96
    generator = random.Random(331)
    rough_pixels, normal_pixels = array("f"), array("f")
    for y in range(size):
        stripe = generator.uniform(-0.036, 0.036)
        for x in range(size):
            low_frequency = 0.010 * sin(tau * (x + 2 * y) / size)
            rough_pixels.extend((0.38 + stripe + low_frequency + generator.uniform(-0.01, 0.01),) * 3 + (1,))
            normal_pixels.extend((0.5 + generator.uniform(-0.010, 0.010), 0.5 + stripe * 1.4, 0.995, 1))
    images = []
    for name, pixels in (("Brushed silver roughness", rough_pixels), ("Brushed silver normal", normal_pixels)):
        image = bpy.data.images.new(name, size, size, alpha=False)
        image.colorspace_settings.name = "Non-Color"
        image.pixels.foreach_set(pixels)
        image.pack()
        images.append(image)
    return images


def finish(name, rgb, roughness, *, metal=0, coat=0, texture=None, normal_strength=0.28, glow=0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*linear(rgb), 1)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    shader = nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = mat.diffuse_color
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Coat Weight"].default_value = coat
    shader.inputs["Coat Roughness"].default_value = 0.24
    if texture:
        rough_tex = nodes.new("ShaderNodeTexImage")
        rough_tex.image = texture[0]
        normal_tex = nodes.new("ShaderNodeTexImage")
        normal_tex.image = texture[1]
        normal = nodes.new("ShaderNodeNormalMap")
        normal.inputs["Strength"].default_value = normal_strength
        mat.node_tree.links.new(rough_tex.outputs["Color"], shader.inputs["Roughness"])
        mat.node_tree.links.new(normal_tex.outputs["Color"], normal.inputs["Color"])
        mat.node_tree.links.new(normal.outputs["Normal"], shader.inputs["Normal"])
        if len(texture) == 3:
            color_tex = nodes.new("ShaderNodeTexImage")
            color_tex.image = texture[2]
            mat.node_tree.links.new(color_tex.outputs["Color"], shader.inputs["Base Color"])
    if glow:
        shader.inputs["Emission Color"].default_value = mat.diffuse_color
        shader.inputs["Emission Strength"].default_value = glow
    return mat


def materials():
    body_weave, sleeve_weave = pack_weave()
    leather = pack_leather()
    brush = pack_brush()
    return {
        "suit": finish("Actarus · deep red woven flight suit", "8b1420", 0.69, texture=body_weave, normal_strength=0.45),
        "suit_mid": finish("Actarus · fitted scarlet twill sleeves", "951a25", 0.69, texture=sleeve_weave, normal_strength=0.41),
        "stitch": finish("Actarus · waxed scarlet topstitch", "ab3640", 0.65),
        "glove": finish("Actarus · crimson glove leather", "a71e2b", 0.49, coat=0.13, texture=leather, normal_strength=0.37),
        "knuckle": finish("Actarus · fine-grain red knuckle leather", "b52932", 0.46, coat=0.12),
        "crease": finish("Actarus · cabernet binding and leather creases", "551019", 0.67),
        "crimson": finish("Actarus · crimson hard enamel", "b32432", 0.34, metal=0.23, coat=0.36),
        "armor": finish("Actarus · matte carbon-black resin", "16171c", 0.53, metal=0.10, coat=0.12),
        "armor_top": finish("Actarus · black satin edge resin", "26272c", 0.46, metal=0.15, coat=0.18),
        "indigo": finish("Actarus · deep indigo chest inlay", "24283e", 0.41, metal=0.23),
        "rubber": finish("Actarus · graphite elastomer", "171a25", 0.56),
        "gasket": finish("Actarus · sealed graphite helmet joints", "24272e", 0.47, metal=0.24),
        "dark_alloy": finish("Actarus · dark lever alloy", "2a2e3b", 0.36, metal=0.58),
        "metal": finish("Actarus · dark smoked helmet alloy", "49535c", 0.38, metal=0.65, coat=0.19, texture=brush),
        "silver": finish("Actarus · brushed silver helmet crown", "646d75", 0.36, metal=0.69, coat=0.20, texture=brush),
        "light_silver": finish("Actarus · polished silver rim", "b3b6b8", 0.30, metal=0.65),
        "visor": finish("Actarus · smoked teal visor", "173f48", 0.21, metal=0.38, coat=0.82),
        "warm_silver": finish("Actarus · pale gold faceplate", "beb286", 0.35, metal=0.46, coat=0.25),
        "gold": finish("Spacer · anodized golden control rings", "e7af45", 0.32, metal=0.58, coat=0.27),
        "gold_edge": finish("Spacer · polished gold machining", "f4ca67", 0.28, metal=0.65, coat=0.20),
        "gold_shade": finish("Spacer · recessed brass", "88612e", 0.37, metal=0.57),
        "indicator": finish("Spacer · amber button status light", "f69a41", 0.38, glow=1.5),
    }


class Part:
    def __init__(self, name, origin=(0, 0, 0), parent=None):
        self.origin = Vector(origin)
        self.node = bpy.data.objects.new(name, None)
        self.node.empty_display_type = "PLAIN_AXES"
        self.node.empty_display_size = 0.055
        bpy.context.collection.objects.link(self.node)
        if parent:
            self.node.parent = parent.node
        self.node.location = blender_point(self.origin - parent.origin if parent else self.origin)

    def mesh(self, name, points, faces, mats, indices=None, smooth=True, uv=None):
        data = bpy.data.meshes.new(name)
        data.from_pydata([blender_point(Vector(point) - self.origin) for point in points], [], faces)
        for material in mats:
            data.materials.append(material)
        for i, face in enumerate(data.polygons):
            face.use_smooth = smooth
            if indices:
                face.material_index = indices[i]
        if uv:
            layer = data.uv_layers.new(name="UVMap")
            for loop in data.loops:
                layer.data[loop.index].uv = uv[loop.vertex_index]
        topology = bmesh.new()
        topology.from_mesh(data)
        bmesh.ops.recalc_face_normals(topology, faces=list(topology.faces))
        topology.to_mesh(data)
        topology.free()
        data.update()
        obj = bpy.data.objects.new(name, data)
        bpy.context.collection.objects.link(obj)
        obj.parent = self.node
        return obj


def loop_loft(rings):
    count = len(rings[0])
    vertices = [point for ring in rings for point in ring]
    faces = [tuple(reversed(range(count)))]
    for row in range(len(rings) - 1):
        start = row * count
        for i in range(count):
            j = (i + 1) % count
            faces.append((start + i, start + j, start + count + j, start + count + i))
    faces.append(tuple((len(rings) - 1) * count + i for i in range(count)))
    return vertices, faces


def powered(value, exponent):
    return copysign(abs(value) ** exponent, value)


def tube(part, name, stations, mat, *, sides=24, exponent=1.0, preferred=(1, 0, 0), roll=0):
    """Loft elliptical sections transverse to the centerline, in anatomical pose."""
    points = [Vector(position) for position, width, depth in stations]
    rings, texcoords = [], []
    span = 0.0
    for i, (_, width, depth) in enumerate(stations):
        tangent = points[min(i + 1, len(points) - 1)] - points[max(i - 1, 0)]
        tangent.normalize()
        across = Vector(preferred)
        across -= tangent * across.dot(tangent)
        across.normalize()
        around = tangent.cross(across)
        if i:
            span += (points[i] - points[i - 1]).length
        ring = []
        for j in range(sides):
            phi = j * tau / sides + roll
            ring.append(points[i] + across * (width * powered(cos(phi), exponent)) + around * (depth * powered(sin(phi), exponent)))
            texcoords.append((j / sides * 6.5, span * 15.0))
        rings.append(ring)
    vertices, faces = loop_loft(rings)
    return part.mesh(name, vertices, faces, [mat], uv=texcoords)


def cable(part, name, path, width, mat, sides=8):
    tangent = Vector(path[min(1, len(path) - 1)]) - Vector(path[0])
    preferred = (0, 0, 1) if abs(tangent.normalized().z) < 0.87 else (0, 1, 0)
    return tube(part, name, [(point, width, width) for point in path], mat, sides=sides, preferred=preferred)


def assembly_axis(reference):
    tangent = Vector(reference).normalized()
    seed = Vector((1, 0, 0)) if abs(tangent.x) < 0.9 else Vector((0, 1, 0))
    return tangent, tuple(seed)


def profile(part, name, center, axis, sections, mat, sides=24):
    origin = Vector(center)
    tangent, across = assembly_axis(axis)
    return tube(part, name, [(origin + tangent * height, radius, radius) for height, radius in sections],
                mat, sides=sides, preferred=across)


def dot(part, name, center, axis, radius, height, mat, sides=12):
    return profile(part, name, center, axis,
                   ((-height / 2, 0.84 * radius), (-height * 0.28, radius),
                    (height * 0.28, radius), (height / 2, 0.84 * radius)), mat, sides=sides)


def add_bevel(obj, width, segments=2):
    bevel = obj.modifiers.new("Soft material perimeter", "BEVEL")
    bevel.width = width
    bevel.segments = segments
    bevel.limit_method = "ANGLE"
    bevel.harden_normals = True
    normals = obj.modifiers.new("Weighted form normals", "WEIGHTED_NORMAL")
    normals.keep_sharp = True
    return obj


def plate(part, name, perimeter, extrusion, mat, bevel=0.006, *, rounded=False):
    """Thick, bevelled armor shell with a collapsible central, curved face."""
    points = [Vector(point) for point in perimeter]
    shift = Vector(extrusion)
    center = sum(points, Vector((0, 0, 0))) / len(points)
    inner = [center + (point - center) * 0.74 - shift * 0.36 for point in points]
    rings = [[point + shift for point in points], points, inner]
    vertices, faces = loop_loft(rings)
    obj = part.mesh(name, vertices, faces, [mat], smooth=rounded)
    return add_bevel(obj, bevel, segments=3 if rounded else 2) if bevel else obj


TORSO_ROWS = (
    (-1.255, 0.160, 0.111, -1.645), (-1.208, 0.177, 0.114, -1.646),
    (-1.110, 0.173, 0.110, -1.631), (-0.996, 0.188, 0.122, -1.633),
    (-0.902, 0.224, 0.134, -1.642), (-0.839, 0.250, 0.140, -1.652),
    (-0.774, 0.281, 0.145, -1.660), (-0.711, 0.270, 0.131, -1.650),
    (-0.674, 0.206, 0.109, -1.647), (-0.645, 0.101, 0.081, -1.642),
)


def torso_section(y):
    """Interpolate the tailored torso section without hard circumferential steps."""
    index = next((i for i, row in enumerate(TORSO_ROWS[1:]) if y <= row[0]), len(TORSO_ROWS) - 2)
    before = TORSO_ROWS[max(0, index - 1)]
    start, end = TORSO_ROWS[index : index + 2]
    after = TORSO_ROWS[min(len(TORSO_ROWS) - 1, index + 2)]
    duration = end[0] - start[0]
    t = min(1, max(0, (y - start[0]) / duration))
    return [
        (2 * t**3 - 3 * t**2 + 1) * start[k] + (-2 * t**3 + 3 * t**2) * end[k]
        + (t**3 - 2 * t**2 + t) * (end[k] - before[k]) / (end[0] - before[0]) * duration
        + (t**3 - t**2) * (after[k] - start[k]) / (after[0] - start[0]) * duration
        for k in (1, 2, 3)
    ]


def gaussian(x, y, center_x, center_y, width, height):
    return exp(-((x - center_x) / width)**2 - ((y - center_y) / height)**2)


def shirt_surface(x, y, facing=1):
    width, thickness, center = torso_section(y)
    volume = max(0, 1 - (x / width)**2) ** 0.42
    if facing < 0:
        return center - thickness * volume
    side = abs(x)
    trapezius = 0.034 * gaussian(side, y, 0.055 + 0.65 * (-y - 0.690), -0.735, 0.060, 0.098)
    scapula = 0.035 * gaussian(side, y, 0.137 - 0.33 * (-y - 0.78), -0.814, 0.060, 0.107)
    under_scapula = 0.018 * gaussian(side, y, 0.112, -0.899, 0.062, 0.043)
    latissimus = 0.029 * gaussian(side, y, 0.155 - 0.20 * (-y - 0.904), -0.904, 0.059, 0.119)
    erectors = 0.021 * gaussian(side, y, 0.049, -0.973, 0.031, 0.149)
    spine = 0.018 * gaussian(side, y, 0, -0.900, 0.018, 0.249)
    tension = 0
    asymmetry = 0.008 if x < 0 else 0
    for level, angle, amplitude in ((-0.887, 0.64, 0.0075), (-0.919, 0.53, 0.0083), (-0.954, 0.50, 0.0056)):
        distance = y - level - (side - 0.07) * angle - asymmetry
        profile = exp(-(distance / 0.012)**2) - 0.61 * exp(-((distance + 0.012) / 0.012)**2)
        tension += amplitude * profile * exp(-((side - 0.143) / 0.079)**2)
    waist_folds = 0.006 * sin((-y - 0.98) * 111 + side * 33) * gaussian(side, y, 0.122, -1.083, 0.071, 0.128)
    return center + volume * (thickness + trapezius + scapula - under_scapula + latissimus + erectors - spine + tension + waist_folds)


def fitted_back(part, m):
    side_count, levels = 92, 72
    rings, texcoords = [], []
    bottom, top = TORSO_ROWS[0][0], TORSO_ROWS[-1][0]
    for level in range(levels + 1):
        t = level / levels
        y = bottom + (top - bottom) * t
        width, _, _ = torso_section(y)
        ring = []
        for i in range(side_count):
            phi = i * tau / side_count - pi
            x = width * sin(phi)
            z = shirt_surface(x, y, 1 if cos(phi) >= 0 else -1)
            ring.append((x, y, z))
            texcoords.append((i / side_count * 8, t * 4.7))
        rings.append(ring)
    points, faces = loop_loft(rings)
    part.mesh("Anatomical woven torso with sculpted back and waist folds", points, faces, [m["suit"]], uv=texcoords)


def curved_outline(points):
    rounded = []
    for i, point in enumerate(points):
        mid = Vector(point)
        before = mid.lerp(Vector(points[i - 1]), 0.24)
        after = mid.lerp(Vector(points[(i + 1) % len(points)]), 0.24)
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):
            rounded.append(before * (1 - t)**2 + mid * (2 * t * (1 - t)) + after * t**2)
    return rounded


def resin_on_suit(part, name, outline, facing, thickness, material):
    """Taper a closed molded panel against the underlying garment surface."""
    perimeter = curved_outline(outline)
    center = sum(perimeter, Vector((0, 0))) / len(perimeter)
    rings = []
    for scale, offset in ((1.0, -0.009), (1.0, 0.002), (0.97, thickness * 0.58),
                          (0.92, thickness * 0.88), (0.79, thickness), (0.40, thickness * 1.06)):
        contour = [center + (point - center) * scale for point in perimeter]
        rings.append([(point.x, point.y, shirt_surface(point.x, point.y, facing) + facing * offset) for point in contour])
    points, faces = loop_loft(rings)
    return part.mesh(name, points, faces, [material])


def back_stitches(part, m):
    y_values = [-1.208 + i * 0.547 / 36 for i in range(37)]
    cable(part, "Reinforced center-spine garment seam", [(0, y, shirt_surface(0, y) + 0.0014) for y in y_values],
          0.0026, m["crease"])
    for side in (-1, 1):
        for y in y_values[::2]:
            x = side * 0.0052
            cable(part, "Double needle center-spine stitch", [(x, y - 0.0031, shirt_surface(x, y - 0.0031) + 0.002),
                                                              (x, y + 0.0031, shirt_surface(x, y + 0.0031) + 0.002)],
                  0.0009, m["stitch"], sides=6)
        tailoring = [(side * x, y, shirt_surface(side * x, y) + 0.0012) for x, y in
                     ((0.180, -0.824), (0.163, -0.863), (0.125, -0.901), (0.097, -0.931),
                      (0.085, -0.980), (0.091, -1.039), (0.112, -1.095), (0.131, -1.156))]
        cable(part, "Shaped scarlet side panel seam", tailoring, 0.0018, m["crease"])
        cable(part, "Raised thread along side panel seam", [(x + side * 0.006, y, shirt_surface(x + side * 0.006, y) + 0.0015)
                                                            for x, y, z in tailoring], 0.0011, m["stitch"], sides=6)


def torso(part, lower, m):
    fitted_back(part, m)
    back_stitches(part, m)
    for side in (-1, 1):
        rear_outline = [(side * x, y) for x, y in
                        ((0.198, -0.696), (0.218, -0.695), (0.264, -0.728), (0.275, -0.777),
                         (0.249, -0.825), (0.224, -0.867), (0.197, -0.900), (0.186, -0.895),
                         (0.196, -0.849), (0.209, -0.811), (0.214, -0.769), (0.183, -0.719))]
        resin_on_suit(part, "Thin lateral scapular armor", rear_outline, 1, 0.011, m["armor"])
        outer = [(side * x, y) for x, y in ((0.210, -0.708), (0.226, -0.705), (0.267, -0.740), (0.266, -0.778),
                                            (0.237, -0.834), (0.206, -0.877), (0.219, -0.826), (0.233, -0.766))]
        resin_on_suit(part, "Satin tapered scapular inlay", outer, 1, 0.012, m["armor_top"])
    front_outline = [(-0.253, -0.724), (-0.138, -0.680), (-0.071, -0.674), (0.071, -0.674), (0.138, -0.680),
                     (0.253, -0.724), (0.250, -0.800), (0.207, -0.867), (0.101, -0.915), (0, -0.938),
                     (-0.101, -0.915), (-0.207, -0.867), (-0.250, -0.800)]
    resin_on_suit(part, "Black molded breastplate", front_outline, -1, 0.030, m["armor"])
    for side in (-1, 1):
        wing = [(side * x, y) for x, y in ((0.012, -0.785), (0.066, -0.753), (0.192, -0.708), (0.239, -0.731),
                                          (0.215, -0.777), (0.123, -0.796), (0.070, -0.863), (0.030, -0.849))]
        resin_on_suit(part, "Low-profile deep indigo chest wing", wing, -1, 0.035, m["indigo"])
    tube(part, "Neck seal and compression collar", [
        ((0, -0.679, -1.639), 0.091, 0.085), ((0, -0.657, -1.640), 0.087, 0.084),
        ((0, -0.627, -1.640), 0.079, 0.074), ((0, -0.594, -1.639), 0.077, 0.071),
        ((0, -0.555, -1.637), 0.086, 0.074),
    ], m["rubber"], sides=30)
    for y, rad in ((-0.646, 0.082), (-0.622, 0.075)):
        profile(part, "Low-profile collar edge", (0, y, -1.640), (0, 1, 0),
                ((-0.003, rad * 0.97), (0, rad), (0.003, rad * 0.97)), m["armor_top"], 32)
    for side in (-1, 1):
        tube(lower, "Seated thigh and bent knee", [
            ((side * 0.113, -1.179, -1.605), 0.105, 0.092), ((side * 0.142, -1.188, -1.689), 0.125, 0.099),
            ((side * 0.176, -1.196, -1.855), 0.125, 0.104), ((side * 0.186, -1.207, -2.000), 0.107, 0.099),
            ((side * 0.198, -1.230, -2.120), 0.083, 0.083), ((side * 0.196, -1.293, -2.171), 0.068, 0.070),
        ], m["suit"], exponent=0.84)
        tube(lower, "Seated pilot boot", [
            ((side * 0.197, -1.274, -2.134), 0.079, 0.076), ((side * 0.192, -1.359, -2.153), 0.073, 0.071),
            ((side * 0.183, -1.480, -2.173), 0.059, 0.064), ((side * 0.183, -1.549, -2.230), 0.067, 0.068),
            ((side * 0.184, -1.568, -2.292), 0.063, 0.060),
        ], m["armor"], sides=20, exponent=0.79)


def shell_patch(part, name, center, rows, facing, mat, subdivisions=26):
    """Closed curved applique, following a short cylindrical arc across a helmet."""
    points = []
    for inner in (False, True):
        for y, half_width, depth, angle in rows:
            for i in range(subdivisions + 1):
                phi = angle * (2 * i / subdivisions - 1)
                points.append(Vector(center) + Vector((half_width * sin(phi), y, facing * (depth * cos(phi) - 0.012 * inner))))
    stride = subdivisions + 1
    count = len(rows) * stride
    faces = []
    for offset in (0, count):
        for row in range(len(rows) - 1):
            at = offset + row * stride
            for i in range(subdivisions):
                faces.append((at + i, at + i + 1, at + i + stride + 1, at + i + stride))
    for row in (0, len(rows) - 1):
        for i in range(subdivisions):
            at = row * stride + i
            faces.append((at, at + 1, at + count + 1, at + count))
    for i in (0, subdivisions):
        for row in range(len(rows) - 1):
            at = row * stride + i
            faces.append((at, at + stride, at + count + stride, at + count))
    return part.mesh(name, points, faces, [mat])


HELMET_FORM = (
    (-0.154, 0.080, 0.100, -0.003), (-0.144, 0.094, 0.108, -0.005),
    (-0.116, 0.110, 0.122, -0.002), (-0.096, 0.122, 0.134, 0.001),
    (-0.078, 0.131, 0.146, 0.003), (-0.050, 0.146, 0.160, 0.004),
    (-0.020, 0.154, 0.168, 0.005), (0.019, 0.154, 0.169, 0.004),
    (0.049, 0.150, 0.165, 0.003), (0.079, 0.143, 0.151, 0.001),
    (0.102, 0.130, 0.133, 0.000), (0.127, 0.110, 0.111, -0.002),
    (0.145, 0.079, 0.082, -0.002), (0.158, 0.053, 0.061, -0.001),
    (0.165, 0.022, 0.028, 0.000), (0.166, 0.008, 0.010, 0.000),
)


def section_values(profile, axis):
    index = next((i for i, row in enumerate(profile[1:]) if axis <= row[0]), len(profile) - 2)
    a, b = profile[index : index + 2]
    t = min(1, max(0, (axis - a[0]) / (b[0] - a[0])))
    return [p * (1 - t) + q * t for p, q in zip(a[1:], b[1:])]


def shell_point(y, angle, lift=0):
    width, depth, center = section_values(HELMET_FORM, y)
    c, s = cos(angle), sin(angle)
    aft = max(0, c)
    face = abs((angle + pi) % tau - pi)
    cheek = 0.0
    if aft:
        ribs = ((0, 1.0), (0.24, 0.992), (0.50, 0.948), (0.74, 0.833),
                (0.96, 0.671), (1.19, 0.445), (1.39, 0.225), (pi / 2, 0))
        taper = section_values(ribs, face)[0]
        cheek = (taper - powered(c, 0.88)) * depth
    lower_lip = (0.018 * abs(s)**0.8 - 0.010 * aft) * exp(-((y + 0.083) / 0.043)**2) * aft**0.42
    crown_lip = (0.026 * aft**3 - 0.013 * abs(s)) * exp(-((y - 0.057) / 0.037)**2) * aft**0.48
    grooves = aft**0.52 * (0.0020 * max(0, 1 - abs(y + 0.084) / 0.0030)
                           + 0.0017 * max(0, 1 - abs(y - 0.057) / 0.0030))
    point = Vector(((width + lift - grooves) * powered(s, 0.93), y + lower_lip + crown_lip,
                    center + (depth + lift - grooves) * powered(c, 0.88) + cheek))
    return HEAD + point


def pressure_shell(part, m):
    samples = sorted({row[0] for row in HELMET_FORM} |
                     {-0.090, -0.087, -0.085, -0.083, -0.081, 0.053, 0.055, 0.057, 0.059, 0.062})
    rear_steps, front_steps = 40, 54
    rear_limit = 1.25
    angles = [-rear_limit + 2 * rear_limit * i / rear_steps for i in range(rear_steps)]
    angles += [rear_limit + (tau - 2 * rear_limit) * i / front_steps for i in range(front_steps)]
    rings, texcoords = [], []
    for y in samples:
        rings.append([shell_point(y, angle) for angle in angles])
        texcoords.extend((angle * 0.48, y * 8.3) for angle in angles)
    points, faces = loop_loft(rings)
    indices = [2]
    for low, high in zip(samples, samples[1:]):
        y = (low + high) / 2
        for segment in range(rear_steps + front_steps):
            aft = segment < rear_steps
            if y < -0.126 or (aft and y < -0.087):
                indices.append(2)
            elif aft and (-0.087 < y < -0.083 or 0.055 < y < 0.059):
                indices.append(3)
            elif aft and -0.083 < y < -0.081:
                indices.append(4)
            else:
                indices.append(int(aft and y < 0.057))
    indices.append(0)
    part.mesh("Faceted smoked-silver shell with incised rear gasket seats", points, faces,
              [m["silver"], m["metal"], m["rubber"], m["gasket"], m["light_silver"]], indices, uv=texcoords)


def helmet_panel_line(part, points, m):
    coordinates = [Vector((angle * 0.145, y)) for angle, y in points]
    path = [coordinates[0]]
    for point, following in zip(coordinates, coordinates[1:]):
        path.extend(point.lerp(following, i / 5) for i in range(1, 6))
    vertices, faces, indices = [], [], []
    for i, point in enumerate(path):
        tangent = path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]
        tangent.normalize()
        across = Vector((-tangent.y, tangent.x))
        t = i / (len(path) - 1)
        taper = 0.45 + 0.55 * sin(pi * t)**0.5
        for offset in (-0.00125, 0.00145, 0.00225):
            x, y = point + across * (taper * offset)
            vertices.append(shell_point(y, x / 0.145, lift=0.0010))
        if i:
            a = (i - 1) * 3
            faces.extend(((a, a + 1, a + 4, a + 3), (a + 1, a + 2, a + 5, a + 4)))
            indices.extend((0, 1))
    part.mesh("Flush engraved helmet cheek joint", vertices, faces, [m["gasket"], m["light_silver"]], indices)


def helmet(part, m):
    pressure_shell(part, m)
    shell_patch(part, "Reinforced brow and golden cheek shell", HEAD,
                ((-0.134, 0.128, 0.135, 0.63), (-0.116, 0.142, 0.158, 0.78),
                 (-0.087, 0.156, 0.180, 0.81), (-0.042, 0.169, 0.186, 0.97),
                 (0.011, 0.176, 0.181, 1.09), (0.041, 0.174, 0.170, 1.08),
                 (0.060, 0.160, 0.151, 0.92)), -1, m["warm_silver"])
    shell_patch(part, "Dark visor seal", HEAD,
                ((-0.070, 0.160, 0.184, 0.63), (-0.060, 0.174, 0.194, 0.99),
                 (-0.021, 0.181, 0.197, 1.09), (0.021, 0.181, 0.189, 1.10),
                 (0.034, 0.173, 0.176, 1.01)), -1, m["rubber"])
    shell_patch(part, "Curved smoked teal visor", HEAD,
                ((-0.056, 0.166, 0.198, 0.80), (-0.046, 0.178, 0.204, 0.98),
                 (-0.019, 0.184, 0.204, 1.05), (0.015, 0.183, 0.195, 1.05),
                 (0.025, 0.177, 0.183, 0.97)), -1, m["visor"])
    crest_profile = [(0.071, -0.129), (0.110, -0.108), (0.145, -0.075), (0.168, -0.034),
                     (0.181, 0.015), (0.179, 0.066), (0.153, 0.106), (0.117, 0.135),
                     (0.070, 0.154), (0.044, 0.147), (0.087, 0.103), (0.119, 0.056),
                     (0.142, 0.015), (0.136, -0.035), (0.112, -0.074), (0.076, -0.111)]
    crest = [HEAD + Vector((0.0065, y, z)) for y, z in crest_profile]
    plate(part, "Low-profile lacquered central helmet crest", crest, (-0.013, 0, 0), m["crimson"], bevel=0.0038, rounded=True)
    tube(part, "Red rear crest spine", [
        (shell_point(y, 0, lift=lift), width, width * 0.71) for y, lift, width in
        ((-0.041, 0.0007, 0.0026), (-0.010, 0.0015, 0.0039), (0.033, 0.002, 0.0044),
         (0.065, 0.002, 0.0050), (0.095, 0.003, 0.0058), (0.125, 0.003, 0.0064))
    ], m["crimson"], sides=18)
    for side in (-1, 1):
        edge_center = HEAD + Vector((side * 0.140, -0.037, 0.026))
        axis = (side, 0, 0)
        profile(part, "Sculpted ear hinge gasket", edge_center, axis,
                ((-0.015, 0.057), (0, 0.062), (0.016, 0.058), (0.022, 0.049)), m["rubber"], 32)
        profile(part, "Machined silver helmet ear cup", edge_center, axis,
                ((0.007, 0.050), (0.017, 0.056), (0.021, 0.054), (0.033, 0.045), (0.037, 0.033)), m["light_silver"], 34)
        profile(part, "Circular ear cup insert", edge_center, axis,
                ((0.034, 0.032), (0.039, 0.035), (0.043, 0.031)), m["metal"], 30)
        profile(part, "Scarlet ear button", edge_center, axis,
                ((0.043, 0.011), (0.046, 0.015), (0.050, 0.012)), m["crimson"], 26)
        plate(part, "Compact swept helmet side fin", [HEAD + Vector((side * x, y, z)) for x, y, z in
              ((0.158, -0.045, 0.054), (0.165, -0.019, 0.049), (0.168, 0.018, 0.090),
               (0.166, 0.043, 0.151), (0.158, 0.023, 0.150), (0.150, -0.025, 0.109))],
              (-side * 0.012, 0, 0), m["crimson"], bevel=0.004, rounded=True)
        helmet_panel_line(part, [(side * angle, y) for angle, y in
                                ((0.23, -0.053), (0.47, -0.042), (0.68, -0.022),
                                 (0.79, 0.007), (1.01, 0.026), (1.14, 0.025))], m)
        for angle, y in ((0.40, -0.064), (0.96, -0.045), (0.94, 0.043)):
            center = shell_point(y, side * angle, lift=0.0012)
            normal = (side * sin(angle), 0.03, cos(angle))
            dot(part, "Recessed helmet fastener pocket", center, normal, 0.0052, 0.0015, m["gasket"], 16)
            dot(part, "Flush helmet fastener head", center + Vector(normal) * 0.0006, normal,
                0.0027, 0.0013, m["light_silver"], 10)


def pauldron(part, sign, m):
    outline = [(sign * x, y, z) for x, y, z in
               ((0.244, -0.680, -1.561), (0.287, -0.632, -1.570), (0.351, -0.615, -1.581),
                (0.423, -0.617, -1.610), (0.502, -0.630, -1.627), (0.578, -0.652, -1.662),
                (0.567, -0.667, -1.666), (0.511, -0.700, -1.639), (0.443, -0.726, -1.586),
                (0.373, -0.736, -1.542), (0.302, -0.716, -1.527), (0.267, -0.699, -1.538))]
    perimeter = curved_outline(outline)
    center = sum(perimeter, Vector((0, 0, 0))) / len(perimeter)
    bevel_sections = ((0.97, -0.026), (1.0, -0.012), (1.0, -0.004), (0.97, 0.003),
                      (0.86, 0.009), (0.58, 0.016), (0.27, 0.019), (0.04, 0.019))
    rings = []
    for scale, rise in bevel_sections:
        rings.append([center + (point - center) * scale + Vector((0, 0, rise)) for point in perimeter])
    vertices, faces = loop_loft(rings)
    count = len(perimeter)
    indices = [1] + [int(row == 0) for row in range(len(rings) - 1) for _ in range(count)] + [0]
    part.mesh("Thin swept triangular pauldron", vertices, faces, [m["armor"], m["armor_top"]], indices)


def arm(upper, fore, sign, elbow, grip, m):
    start = upper.origin
    vector = elbow - start
    muscle = ((-0.09, 0.075, 0.075), (0.04, 0.093, 0.089), (0.15, 0.098, 0.096),
              (0.26, 0.095, 0.096), (0.39, 0.087, 0.094), (0.52, 0.078, 0.085),
              (0.63, 0.073, 0.079), (0.73, 0.067, 0.072), (0.776, 0.069, 0.078),
              (0.808, 0.064, 0.070), (0.843, 0.068, 0.076), (0.874, 0.063, 0.068),
              (0.906, 0.066, 0.073), (0.953, 0.063, 0.067), (1.055, 0.057, 0.060))
    tube(upper, "Anatomical red sleeve with compressed elbow folds", [(start + vector * t, w, d) for t, w, d in muscle],
         m["suit_mid"], sides=40, preferred=(0, 1, 0))
    tangent = vector.normalized()
    axis_up = Vector((0, 1, 0)) - tangent * tangent.y
    axis_up.normalize()
    axis_rear = tangent.cross(axis_up) * sign
    for lateral, thread in ((0.010, "crease"), (0.015, "stitch")):
        cable(upper, "Contoured sleeve topstitch", [start + vector * t + axis_rear * (d + 0.001) + axis_up * lateral
                                                   for t, w, d in muscle if t > 0.39],
              0.0011 if thread == "crease" else 0.0009, m[thread], sides=7)

    pauldron(upper, sign, m)
    axis = grip - elbow
    forearm = [(elbow + axis * t, w, d) for t, w, d in
               ((-0.13, 0.037, 0.043), (-0.09, 0.054, 0.059), (-0.035, 0.068, 0.071),
                (0.037, 0.074, 0.074), (0.11, 0.079, 0.076), (0.18, 0.081, 0.074),
                (0.26, 0.078, 0.071), (0.34, 0.075, 0.068), (0.45, 0.068, 0.062),
                (0.58, 0.060, 0.055), (0.70, 0.051, 0.049), (0.82, 0.044, 0.043), (0.91, 0.041, 0.040))]
    tube(fore, "Anatomical tapered matte black gauntlet", forearm, m["armor"], sides=40, exponent=0.79)
    rounded_elbow = [(elbow + axis * t + Vector((0, -0.012, 0.010)), w, d) for t, w, d in
                     ((-0.15, 0.026, 0.029), (-0.10, 0.050, 0.047), (-0.02, 0.071, 0.063),
                      (0.075, 0.076, 0.072), (0.17, 0.068, 0.060), (0.23, 0.041, 0.041))]
    tube(fore, "Low-profile molded articulation at elbow", rounded_elbow, m["armor_top"], sides=32, exponent=0.82)

    tangent = axis.normalized()
    outward = Vector((sign * 0.69, 0.20, 0.58))
    outward -= outward.dot(tangent) * tangent
    outward.normalize()
    panel_path = [elbow + axis * t + outward * offset for t, offset in
                  ((0.17, 0.075), (0.28, 0.077), (0.40, 0.071), (0.52, 0.063),
                   (0.62, 0.054), (0.75, 0.047), (0.84, 0.043))]
    relief_axis = tangent.cross(outward).normalized()
    cable(fore, "Gauntlet shell lap joint", [point + relief_axis * 0.023 for point in panel_path], 0.0029, m["rubber"])
    cable(fore, "Gauntlet outer panel raised trim", [point + relief_axis * 0.028 for point in panel_path], 0.00155, m["armor_top"], sides=7)

    fore_rim = [(elbow + axis * t, w, d) for t, w, d in
                ((0.213, 0.081, 0.074), (0.224, 0.084, 0.077), (0.242, 0.083, 0.076), (0.253, 0.079, 0.073))]
    tube(fore, "Golden elbow-side gauntlet rim", fore_rim, m["gold"], sides=38, exponent=0.79)
    rim_detail = [(elbow + axis * t, w, d) for t, w, d in
                  ((0.237, 0.083, 0.076), (0.240, 0.084, 0.077), (0.245, 0.082, 0.075))]
    tube(fore, "Fine machined edges on upper golden gauntlet cuff", rim_detail, m["gold_edge"], sides=38, exponent=0.79)
    emblem = elbow + axis * 0.445 + outward * 0.067
    tube(fore, "Bevelled gold oval forearm medallion", [(emblem + outward * offset, w, d) for offset, w, d in
             ((-0.008, 0.033, 0.023), (-0.003, 0.039, 0.027), (0.002, 0.041, 0.029), (0.006, 0.037, 0.026))],
         m["gold"], sides=36, preferred=tangent)
    tube(fore, "Satin recess inside forearm medallion", [(emblem + outward * offset, w, d) for offset, w, d in
             ((0.005, 0.033, 0.022), (0.0065, 0.032, 0.021), (0.009, 0.028, 0.017))],
         m["gold_shade"], sides=36, preferred=tangent)
    tube(fore, "Raised oval center of forearm medallion", [(emblem + outward * offset, w, d) for offset, w, d in
             ((0.009, 0.020, 0.011), (0.0108, 0.021, 0.012), (0.013, 0.018, 0.010))],
         m["gold"], sides=32, preferred=tangent)
    center = elbow + axis * 0.88
    profile(fore, "Thin golden wrist cuff", center, axis,
            ((-0.014, 0.041), (-0.010, 0.048), (0.009, 0.047), (0.014, 0.041)), m["gold"], 34)
    profile(fore, "Wrist cuff bright rolled edge", center, axis,
            ((0.006, 0.044), (0.009, 0.049), (0.013, 0.046)), m["gold_edge"], 34)


def glove(part, grip, elbow, sign, m):
    def local(x, y, z):
        return grip + Vector((sign * x, y, z))

    arm_axis = grip - elbow
    tube(part, "Red cuff lining and wrist", [
        (elbow + arm_axis * 0.885, 0.033, 0.032), (elbow + arm_axis * 0.937, 0.033, 0.031),
        (local(-0.027, -0.024, 0.041), 0.033, 0.034), (local(-0.015, 0.001, 0.031), 0.030, 0.030),
    ], m["glove"], sides=22)
    tube(part, "Sculpted red gripping palm", [
        (local(-0.028, -0.057, 0.039), 0.021, 0.017), (local(-0.025, -0.043, 0.041), 0.033, 0.022),
        (local(-0.020, -0.024, 0.042), 0.043, 0.025), (local(-0.015, -0.004, 0.040), 0.046, 0.024),
        (local(-0.013, 0.018, 0.040), 0.039, 0.022), (local(-0.021, 0.037, 0.041), 0.032, 0.018),
        (local(-0.027, 0.047, 0.036), 0.016, 0.012),
    ], m["glove"], sides=30, exponent=0.76)
    for i, y in enumerate((0.035, 0.011, -0.013, -0.036)):
        scale = (0.95, 1, 0.96, 0.82)[i]
        bend = ((0.011, 0.051, 0.011), (0.033, 0.047, 0.0135), (0.046, 0.031, 0.014),
                (0.049, 0.013, 0.012), (0.046, -0.008, 0.0118), (0.032, -0.022, 0.0105),
                (0.019, -0.025, 0.008), (0.012, -0.020, 0.0045))
        tube(part, f"Actarus curled glove finger {i + 1}",
             [(local(x * scale, y - 0.005 * j / 7, z * scale), r * scale, r * scale * 0.86)
              for j, (x, z, r) in enumerate(bend)], m["glove"], sides=16, preferred=(0, 1, 0))
        cable(part, "Red articulated knuckle seam", [local(x * scale, y - 0.006, z * scale) for x, z in
              ((0.027, 0.060), (0.040, 0.052), (0.048, 0.043))], 0.0017, m["crease"], sides=6)
        cable(part, "Creased leather across the second finger joint", [local(x * scale, y + off_y, z * scale) for x, off_y, z in
              ((0.049, 0.007, 0.034), (0.055, 0.002, 0.035), (0.055, -0.003, 0.034), (0.051, -0.009, 0.031))],
              0.0011, m["crease"], sides=7)
        plate(part, "Individual raised red knuckle pad", [local(x * scale, y + off_y, z * scale) for x, off_y, z in
              ((0.013, -0.007, 0.059), (0.018, 0.009, 0.061), (0.033, 0.008, 0.057),
               (0.039, 0.001, 0.054), (0.034, -0.009, 0.057))], (0, 0, -0.007), m["knuckle"], 0.0028, rounded=True)
    tube(part, "Opposing red thumb wrapped over the stick", [
        (local(-0.052, -0.007, 0.043), 0.017, 0.015), (local(-0.057, 0.013, 0.033), 0.018, 0.016),
        (local(-0.045, 0.037, 0.020), 0.016, 0.015), (local(-0.037, 0.046, 0.004), 0.014, 0.013),
        (local(-0.031, 0.040, -0.019), 0.011, 0.010), (local(-0.018, 0.027, -0.023), 0.006, 0.007),
    ], m["glove"], sides=16, preferred=(1, 0, 0))
    plate(part, "Raised red glove back pad", [local(x, y, z) for x, y, z in
          ((-0.041, -0.029, 0.057), (-0.051, -0.007, 0.061), (-0.044, 0.027, 0.057),
           (-0.012, 0.035, 0.060), (0.006, 0.020, 0.061), (0.004, -0.027, 0.061), (-0.017, -0.041, 0.058))],
          (0, 0, -0.012), m["knuckle"], 0.004, rounded=True)
    cable(part, "Leather glove back stitching", [local(x, y, z) for x, y, z in
          ((-0.039, -0.024, 0.063), (-0.044, -0.006, 0.066), (-0.035, 0.022, 0.067), (-0.016, 0.029, 0.066))],
          0.0017, m["crease"], sides=7)


def control_ring(part, grip, m):
    width, height = 0.108, 0.116
    around, sides = 72, 12
    vertices, faces, mat_indices = [], [], []
    for j in range(around):
        phi = j * tau / around
        center = grip + Vector((width * sin(phi), height * cos(phi), 0.022 + 0.015 * cos(phi)))
        normal = Vector((sin(phi) / width, cos(phi) / height, 0)).normalized()
        for i in range(sides):
            theta = i * tau / sides
            vertices.append(center + normal * (0.013 * cos(theta)) + Vector((0, 0, 0.012 * sin(theta))))
    for j in range(around):
        next_j = (j + 1) % around
        for i in range(sides):
            next_i = (i + 1) % sides
            faces.append((j * sides + i, j * sides + next_i, next_j * sides + next_i, next_j * sides + i))
            mat_indices.append(1 if i == 2 or i == 3 else 0)
    part.mesh("Machined gold oval knuckle guard", vertices, faces, [m["gold"], m["gold_edge"]], mat_indices)

    pivot = part.origin
    profile(part, "Golden gimbal flange", pivot, (0, 1, 0),
            ((-0.018, 0.032), (-0.012, 0.049), (0.004, 0.049), (0.012, 0.039), (0.018, 0.034)), m["gold"], 30)
    profile(part, "Golden gimbal chamfer", pivot, (0, 1, 0),
            ((-0.013, 0.043), (-0.010, 0.050), (-0.006, 0.050), (-0.003, 0.046)), m["gold_edge"], 30)
    profile(part, "Compact tapered dark lever shaft", pivot, (0, 1, 0),
            ((0.005, 0.023), (0.023, 0.032), (0.038, 0.037), (0.059, 0.031), (0.110, 0.025),
             (0.190, 0.021), (0.237, 0.026), (0.266, 0.031), (0.283, 0.033)), m["dark_alloy"], 26)
    for offset in (0.044, 0.058, 0.072):
        profile(part, "Lever gimbal bellows ridge", pivot, (0, 1, 0),
                ((offset - 0.005, 0.030), (offset - 0.002, 0.036),
                 (offset + 0.002, 0.036), (offset + 0.005, 0.030)), m["rubber"], 26)
    profile(part, "Lower brass ring hub", grip, (0, 1, 0),
            ((-0.144, 0.027), (-0.137, 0.036), (-0.117, 0.040),
             (-0.101, 0.031), (-0.091, 0.025)), m["gold"], 30)
    profile(part, "Central shock-absorbing black grip", grip, (0, 1, 0),
            ((-0.110, 0.021), (-0.090, 0.027), (-0.069, 0.029), (-0.035, 0.026),
             (0.028, 0.024), (0.074, 0.027), (0.101, 0.024), (0.112, 0.022)), m["rubber"], 28)
    for offset in (-0.072, -0.058, 0.055, 0.070, 0.085):
        profile(part, "Center grip anti-slip rib", grip, (0, 1, 0),
                ((offset - 0.0027, 0.027), (offset, 0.0288), (offset + 0.0027, 0.027)), m["armor"], 24)
    cap = grip + Vector((0, 0.122, 0.011))
    profile(part, "Discoid gold firing cap", cap, (0, 1, 0),
            ((-0.022, 0.028), (-0.017, 0.041), (-0.010, 0.049), (0.001, 0.050),
             (0.010, 0.043), (0.014, 0.037)), m["gold"], 36)
    profile(part, "Polished top cap perimeter", cap, (0, 1, 0),
            ((0.000, 0.049), (0.004, 0.049), (0.007, 0.046)), m["gold_edge"], 36)
    profile(part, "Dark release button", cap, (0, 1, 0),
            ((0.013, 0.018), (0.017, 0.018), (0.023, 0.015), (0.024, 0.010)), m["rubber"], 26)
    dot(part, "Amber lever contact indicator", cap + Vector((0, 0.005, 0.045)), (0, 0.2, 1), 0.0046, 0.0026, m["indicator"])
    for sign in (-1, 1):
        dot(part, "Lever cap retaining pin", cap + Vector((0.030 * sign, -0.004, 0.032)),
            (0.5 * sign, 0, 1), 0.0045, 0.0028, m["gold_shade"])


def build_pilot():
    m = materials()
    root = Part("Actarus")
    root.node["Forward"] = "glTF -Z"
    root.node["Rest pose"] = "Seated, both hands wrapped around individual control sticks"
    spine = Part("Spine", (0, -1.05, -1.63), root)
    body = Part("Suit", spine.origin, spine)
    lower = Part("SeatLowerBody", parent=root)
    torso(body, lower, m)
    head = Part("Helmet", HEAD, spine)
    helmet(head, m)
    parts = [body, lower, head]
    for letter, sign in (("L", -1), ("R", 1)):
        shoulder_position = (sign * 0.36, -0.72, -1.63)
        elbow_position = Vector((sign * 0.62, -0.83, -1.78))
        grip = Vector((sign * 0.72, -0.63, -2.14))
        shoulder = Part(f"Shoulder_{letter}", shoulder_position, spine)
        elbow = Part(f"Elbow_{letter}", elbow_position, shoulder)
        hand = Part(f"Hand_{letter}", grip, elbow)
        lever = Part(f"Lever_{letter}", (sign * 0.72, -1.03, -2.14), root)
        arm(shoulder, elbow, sign, elbow_position, grip, m)
        glove(hand, grip, elbow_position, sign, m)
        control_ring(lever, grip, m)
        parts.extend((shoulder, elbow, hand, lever))
    return parts


def collapse_for_export(parts):
    """Keep the Blender objects editable and batch runtime draws per articulated part."""
    bpy.ops.object.select_all(action="DESELECT")
    for part in parts:
        meshes = [child for child in part.node.children if child.type == "MESH"]
        for obj in meshes:
            obj.select_set(True)
            bpy.context.view_layer.objects.active = obj
            for modifier in list(obj.modifiers):
                bpy.ops.object.modifier_apply(modifier=modifier.name)
            obj.select_set(False)
        for obj in meshes:
            obj.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]
        bpy.ops.object.join()
        meshes[0].name = f"{part.node.name}Visual"
        meshes[0].data.name = f"Actarus · {part.node.name}"
        meshes[0].select_set(False)


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    MODELS.mkdir(parents=True, exist_ok=True)
    SOURCES.mkdir(parents=True, exist_ok=True)
    parts = build_pilot()
    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.wm.save_as_mainfile(filepath=str(SOURCES / "actarus.blend"), compress=True)
    collapse_for_export(parts)
    bpy.ops.export_scene.gltf(filepath=str(MODELS / "actarus.glb"), export_format="GLB")


if __name__ == "__main__":
    main()
