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


def pack_weave():
    """Interlaced warp and weft, sampled by the tailored textile surfaces."""
    size = 96
    randomizer = random.Random(117)
    rough_pixels, normal_pixels = array("f"), array("f")
    for y in range(size):
        for x in range(size):
            wave_x = x * tau / 6
            wave_y = y * tau / 6
            warp = cos(wave_x) * (0.54 + 0.46 * cos(wave_y * 0.5))
            weft = cos(wave_y) * (0.54 - 0.46 * cos(wave_x * 0.5))
            diagonal = sin((x + y) * tau / 24)
            roughness = 0.71 + 0.023 * diagonal + 0.041 * (warp + weft) + randomizer.uniform(-0.018, 0.018)
            rough_pixels.extend((roughness, roughness, roughness, 1))
            normal_pixels.extend((0.5 + 0.072 * warp, 0.5 + 0.074 * weft, 0.99, 1))
    maps = []
    for name, pixels in (("Actarus flight textile roughness", rough_pixels), ("Actarus flight textile normal", normal_pixels)):
        image = bpy.data.images.new(name, size, size, alpha=False)
        image.colorspace_settings.name = "Non-Color"
        image.pixels.foreach_set(pixels)
        image.pack()
        maps.append(image)
    return maps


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
    if glow:
        shader.inputs["Emission Color"].default_value = mat.diffuse_color
        shader.inputs["Emission Strength"].default_value = glow
    return mat


def materials():
    weave = pack_weave()
    brush = pack_brush()
    return {
        "suit": finish("Actarus · deep red woven flight suit", "861722", 0.69, texture=weave, normal_strength=0.38),
        "suit_mid": finish("Actarus · fitted scarlet twill sleeves", "951a25", 0.69, texture=weave, normal_strength=0.37),
        "stitch": finish("Actarus · waxed scarlet topstitch", "ab3640", 0.65),
        "glove": finish("Actarus · crimson glove leather", "a71e2b", 0.49, coat=0.13),
        "knuckle": finish("Actarus · fine-grain red knuckle leather", "b52932", 0.46, coat=0.12),
        "crease": finish("Actarus · cabernet binding and leather creases", "551019", 0.67),
        "crimson": finish("Actarus · crimson hard enamel", "b32432", 0.34, metal=0.23, coat=0.36),
        "armor": finish("Actarus · matte carbon-black resin", "16171c", 0.53, metal=0.10, coat=0.12),
        "armor_top": finish("Actarus · black satin edge resin", "26272c", 0.46, metal=0.15, coat=0.18),
        "indigo": finish("Actarus · deep indigo chest inlay", "24283e", 0.41, metal=0.23),
        "rubber": finish("Actarus · graphite elastomer", "171a25", 0.56),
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
    (-1.255, 0.168, 0.113, -1.649), (-1.208, 0.198, 0.124, -1.649),
    (-1.110, 0.201, 0.124, -1.630), (-0.996, 0.221, 0.139, -1.637),
    (-0.882, 0.264, 0.146, -1.654), (-0.774, 0.290, 0.145, -1.660),
    (-0.710, 0.279, 0.131, -1.647), (-0.674, 0.228, 0.110, -1.643),
    (-0.645, 0.134, 0.090, -1.637),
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
    trapezius = 0.030 * gaussian(side, y, 0.080 + 0.65 * (-y - 0.693), -0.738, 0.080, 0.091)
    scapula = 0.021 * gaussian(side, y, 0.155 - 0.20 * (-y - 0.78), -0.810, 0.073, 0.125)
    latissimus = 0.023 * gaussian(side, y, 0.164, -0.944, 0.056, 0.125)
    erectors = 0.018 * gaussian(side, y, 0.044, -0.989, 0.034, 0.172)
    spine = 0.013 * gaussian(side, y, 0, -0.899, 0.019, 0.274)
    folds = 0.005 * sin((-y - 0.98) * 112 + side * 33) * gaussian(side, y, 0.126, -1.080, 0.075, 0.125)
    return center + volume * (thickness + trapezius + scapula + latissimus + erectors - spine + folds)


def fitted_back(part, m):
    side_count, levels = 84, 48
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
            texcoords.append((i / side_count * 14, t * 7.5))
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


def torso(part, m):
    fitted_back(part, m)
    back_stitches(part, m)
    for side in (-1, 1):
        rear_outline = [(side * x, y) for x, y in
                        ((0.191, -0.689), (0.224, -0.686), (0.272, -0.724), (0.283, -0.777),
                         (0.267, -0.828), (0.231, -0.881), (0.201, -0.915), (0.190, -0.894),
                         (0.199, -0.846), (0.207, -0.807), (0.203, -0.758), (0.174, -0.712))]
        resin_on_suit(part, "Fitted lateral scapular armor", rear_outline, 1, 0.016, m["armor"])
        outer = [(side * x, y) for x, y in ((0.207, -0.701), (0.227, -0.698), (0.270, -0.733), (0.274, -0.779),
                                            (0.247, -0.833), (0.217, -0.875), (0.220, -0.827), (0.232, -0.768))]
        resin_on_suit(part, "Curved shoulder blade reinforcement", outer, 1, 0.019, m["armor_top"])
    front_outline = [(-0.253, -0.724), (-0.138, -0.680), (-0.071, -0.674), (0.071, -0.674), (0.138, -0.680),
                     (0.253, -0.724), (0.250, -0.800), (0.207, -0.867), (0.101, -0.915), (0, -0.938),
                     (-0.101, -0.915), (-0.207, -0.867), (-0.250, -0.800)]
    resin_on_suit(part, "Black molded breastplate", front_outline, -1, 0.030, m["armor"])
    for side in (-1, 1):
        wing = [(side * x, y) for x, y in ((0.012, -0.785), (0.066, -0.753), (0.192, -0.708), (0.239, -0.731),
                                          (0.215, -0.777), (0.123, -0.796), (0.070, -0.863), (0.030, -0.849))]
        resin_on_suit(part, "Low-profile deep indigo chest wing", wing, -1, 0.035, m["indigo"])
    tube(part, "Neck seal and compression collar", [
        ((0, -0.687, -1.624), 0.103, 0.087), ((0, -0.654, -1.623), 0.113, 0.102),
        ((0, -0.619, -1.624), 0.098, 0.089), ((0, -0.584, -1.624), 0.085, 0.075),
        ((0, -0.554, -1.625), 0.084, 0.075),
    ], m["rubber"], sides=30)
    for y, rad in ((-0.647, 0.102), (-0.633, 0.099), (-0.619, 0.094), (-0.602, 0.087)):
        profile(part, "Neck collar rib", (0, y, -1.624), (0, 1, 0),
                ((-0.004, rad * 0.97), (0, rad), (0.004, rad * 0.97)), m["armor_top"], 30)
    for side in (-1, 1):
        tube(part, "Seated thigh and bent knee", [
            ((side * 0.113, -1.179, -1.605), 0.105, 0.092), ((side * 0.142, -1.188, -1.689), 0.125, 0.099),
            ((side * 0.176, -1.196, -1.855), 0.125, 0.104), ((side * 0.186, -1.207, -2.000), 0.107, 0.099),
            ((side * 0.198, -1.230, -2.120), 0.083, 0.083), ((side * 0.196, -1.293, -2.171), 0.068, 0.070),
        ], m["suit"], exponent=0.84)
        tube(part, "Seated pilot boot", [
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


def pressure_shell(part, m):
    form = ((-0.155, 0.084, 0.106, -0.003, 0.67), (-0.144, 0.104, 0.114, -0.004, 0.77),
            (-0.114, 0.133, 0.134, 0.001, 0.90), (-0.077, 0.149, 0.151, 0.004, 1.02),
            (-0.072, 0.151, 0.154, 0.004, 1.02),
            (-0.026, 0.160, 0.169, 0.005, 1.09), (0.025, 0.164, 0.173, 0.007, 1.04),
            (0.071, 0.153, 0.160, 0.006, 0.88), (0.104, 0.131, 0.141, 0.001, 0.65),
            (0.134, 0.104, 0.113, -0.002, 0.48), (0.155, 0.067, 0.075, -0.001, 0.48),
            (0.165, 0.029, 0.032, 0.000, 0.48), (0.167, 0.009, 0.011, 0.000, 0.48))
    aft_steps, shell_steps = 24, 50
    rings, texcoords = [], []
    for row, (y, width, depth, center, limit) in enumerate(form):
        angles = [-limit + 2 * limit * i / aft_steps for i in range(aft_steps)]
        angles += [limit + (tau - 2 * limit) * i / shell_steps for i in range(shell_steps)]
        ring = []
        for angle in angles:
            raised = 0.009 * cos(pi * angle / (2 * limit)) ** 2 if row == 7 and abs(angle) < limit else 0
            ring.append(HEAD + Vector((width * powered(sin(angle), 0.88), y + raised,
                                       center + depth * powered(cos(angle), 0.88))))
            texcoords.append((angle / tau * 3.5, (y + raised) * 7.4))
        rings.append(ring)
    points, faces = loop_loft(rings)
    indices = [2]
    for row in range(len(rings) - 1):
        for segment in range(aft_steps + shell_steps):
            aft = segment < aft_steps
            if row < 2 or (aft and row == 2):
                indices.append(2)
            elif aft and row == 3:
                indices.append(3)
            else:
                indices.append(int(aft and row < 7))
    indices.append(0)
    part.mesh("Silver pressure shell with continuous slate aft panels", points, faces,
              [m["silver"], m["metal"], m["rubber"], m["light_silver"]], indices, uv=texcoords)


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
    crest_profile = [(0.064, -0.143), (0.109, -0.123), (0.148, -0.083), (0.175, -0.038),
                     (0.188, 0.014), (0.190, 0.068), (0.155, 0.113), (0.120, 0.142),
                     (0.071, 0.156), (0.040, 0.151), (0.092, 0.099), (0.120, 0.059),
                     (0.141, 0.015), (0.135, -0.039), (0.113, -0.079), (0.075, -0.112)]
    crest = [HEAD + Vector((0.009, y, z)) for y, z in crest_profile]
    plate(part, "Low-profile lacquered central helmet crest", crest, (-0.018, 0, 0), m["crimson"], bevel=0.004, rounded=True)
    tube(part, "Red rear crest spine", [
        (HEAD + Vector((0, -0.061, 0.160)), 0.0035, 0.0035), (HEAD + Vector((0, -0.013, 0.175)), 0.0048, 0.005),
        (HEAD + Vector((0, 0.037, 0.175)), 0.0058, 0.006), (HEAD + Vector((0, 0.080, 0.162)), 0.007, 0.007),
        (HEAD + Vector((0, 0.125, 0.132)), 0.0085, 0.007),
    ], m["crimson"], sides=18)
    for side in (-1, 1):
        edge_center = HEAD + Vector((side * 0.145, -0.032, 0.024))
        axis = (side, 0, 0)
        profile(part, "Sculpted ear hinge gasket", edge_center, axis,
                ((-0.011, 0.064), (0, 0.070), (0.019, 0.066), (0.025, 0.053)), m["rubber"], 30)
        profile(part, "Machined silver helmet ear cup", edge_center, axis,
                ((0.008, 0.055), (0.018, 0.062), (0.026, 0.061), (0.038, 0.051), (0.043, 0.038)), m["light_silver"], 32)
        profile(part, "Circular ear cup insert", edge_center, axis,
                ((0.038, 0.037), (0.043, 0.040), (0.049, 0.036)), m["metal"], 26)
        profile(part, "Scarlet ear button", edge_center, axis,
                ((0.047, 0.017), (0.052, 0.022), (0.056, 0.019)), m["crimson"], 24)
        plate(part, "Compact swept helmet side fin", [HEAD + Vector((side * x, y, z)) for x, y, z in
              ((0.164, -0.047, 0.055), (0.172, -0.019, 0.053), (0.174, 0.022, 0.098),
               (0.171, 0.050, 0.170), (0.161, 0.031, 0.172), (0.156, -0.020, 0.115))],
              (-side * 0.016, 0, 0), m["crimson"], bevel=0.005, rounded=True)
        for i in range(3):
            y = -0.045 - 0.007 * i
            cable(part, "Recessed rear helmet exhaust slit", [HEAD + Vector((side * 0.035, y, 0.161 - i * 0.005)),
                                                                HEAD + Vector((side * 0.064, y + 0.002, 0.151 - i * 0.005)),
                                                                HEAD + Vector((side * 0.091, y + 0.008, 0.139 - i * 0.004))],
                  0.0031, m["rubber"], sides=8)
    plate(part, "Lower rear silver shell bridge", [HEAD + Vector((x, y, z)) for x, y, z in
          ((-0.075, -0.111, 0.134), (-0.035, -0.121, 0.143), (0.035, -0.121, 0.143), (0.075, -0.111, 0.134),
           (0.061, -0.143, 0.110), (-0.061, -0.143, 0.110))],
          (0, 0, -0.015), m["light_silver"], bevel=0.004)


def arm(upper, fore, sign, elbow, grip, m):
    start = upper.origin
    vector = elbow - start
    muscle = ((-0.09, 0.077, 0.079), (0.04, 0.095, 0.097), (0.15, 0.104, 0.106),
              (0.27, 0.102, 0.108), (0.41, 0.090, 0.104), (0.56, 0.083, 0.094),
              (0.68, 0.072, 0.082), (0.74, 0.066, 0.075), (0.776, 0.069, 0.080),
              (0.808, 0.064, 0.074), (0.843, 0.071, 0.078), (0.874, 0.063, 0.071),
              (0.906, 0.069, 0.075), (0.953, 0.063, 0.069), (1.055, 0.057, 0.061))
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

    shoulder_sections = ((0.244, -0.665, -1.623, 0.027, 0.047), (0.268, -0.658, -1.609, 0.044, 0.064),
                         (0.306, -0.650, -1.614, 0.057, 0.081), (0.350, -0.645, -1.624, 0.064, 0.089),
                         (0.397, -0.650, -1.646, 0.057, 0.086), (0.440, -0.657, -1.659, 0.047, 0.073),
                         (0.478, -0.657, -1.672, 0.035, 0.056), (0.513, -0.660, -1.675, 0.022, 0.042),
                         (0.550, -0.664, -1.672, 0.010, 0.024), (0.568, -0.664, -1.659, 0.004, 0.009))
    tube(upper, "Swept black resin pauldron with outboard tip",
         [((sign * x, y, z), w, d) for x, y, z, w, d in shoulder_sections],
         m["armor"], sides=40, exponent=0.66, preferred=(0, 1, 0))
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
    body = Part("Suit", parent=root)
    torso(body, m)
    head = Part("Helmet", HEAD, root)
    helmet(head, m)
    parts = [body, head]
    for letter, sign in (("L", -1), ("R", 1)):
        shoulder_position = (sign * 0.36, -0.72, -1.63)
        elbow_position = Vector((sign * 0.62, -0.83, -1.78))
        grip = Vector((sign * 0.72, -0.63, -2.14))
        shoulder = Part(f"Shoulder_{letter}", shoulder_position, root)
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
