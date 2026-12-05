"""Build the seated Actarus pilot and paired flight controls with Blender 4.3+.

Run: blender -b --python scripts/blender/build_actarus.py
The construction coordinates are glTF/Three coordinates: +Y up, -Z forward.
The named joint empties have identity rest rotations and usable local pivots.
"""

from array import array
from math import copysign, cos, pi, sin, tau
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
    """Shallow woven variation to keep the red suit from reading as hard plastic."""
    size = 96
    randomizer = random.Random(117)
    rough_pixels, normal_pixels = array("f"), array("f")
    for y in range(size):
        for x in range(size):
            wave_x = x * tau / 8
            wave_y = y * tau / 8
            diagonal = sin((x + y) * tau / 16)
            roughness = 0.58 + 0.033 * diagonal + 0.032 * (sin(wave_x) * cos(wave_y)) + randomizer.uniform(-0.02, 0.02)
            rough_pixels.extend((roughness, roughness, roughness, 1))
            normal_pixels.extend((0.5 + 0.055 * cos(wave_x), 0.5 + 0.055 * cos(wave_y), 0.99, 1))
    maps = []
    for name, pixels in (("Actarus flight textile roughness", rough_pixels), ("Actarus flight textile normal", normal_pixels)):
        image = bpy.data.images.new(name, size, size, alpha=False)
        image.colorspace_settings.name = "Non-Color"
        image.pixels.foreach_set(pixels)
        image.pack()
        maps.append(image)
    return maps


def finish(name, rgb, roughness, *, metal=0, coat=0, weave=None, glow=0):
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
    if weave:
        rough_tex = nodes.new("ShaderNodeTexImage")
        rough_tex.image = weave[0]
        normal_tex = nodes.new("ShaderNodeTexImage")
        normal_tex.image = weave[1]
        normal = nodes.new("ShaderNodeNormalMap")
        normal.inputs["Strength"].default_value = 0.24
        mat.node_tree.links.new(rough_tex.outputs["Color"], shader.inputs["Roughness"])
        mat.node_tree.links.new(normal_tex.outputs["Color"], normal.inputs["Color"])
        mat.node_tree.links.new(normal.outputs["Normal"], shader.inputs["Normal"])
    if glow:
        shader.inputs["Emission Color"].default_value = mat.diffuse_color
        shader.inputs["Emission Strength"].default_value = glow
    return mat


def materials():
    weave = pack_weave()
    return {
        "suit": finish("Actarus · garnet woven flight suit", "ad1e2d", 0.60, weave=weave),
        "suit_mid": finish("Actarus · bright red suit inserts", "c92736", 0.62, weave=weave),
        "stitch": finish("Actarus · red raised seams", "d93b49", 0.63),
        "glove": finish("Actarus · red molded glove leather", "c92b39", 0.46, coat=0.11),
        "crease": finish("Actarus · glove seam", "8c1726", 0.58),
        "crimson": finish("Actarus · crimson hard enamel", "d32740", 0.35, metal=0.24, coat=0.38),
        "armor": finish("Actarus · black-indigo composite", "22253d", 0.44, metal=0.20, coat=0.10),
        "armor_top": finish("Actarus · satin shoulder composite", "30364c", 0.40, metal=0.24, coat=0.15),
        "indigo": finish("Actarus · indigo armor edge", "454576", 0.37, metal=0.34),
        "rubber": finish("Actarus · graphite elastomer", "171a25", 0.56),
        "dark_alloy": finish("Actarus · dark lever alloy", "2a2e3b", 0.36, metal=0.58),
        "metal": finish("Actarus · slate helmet alloy", "6e7c91", 0.34, metal=0.57, coat=0.24),
        "silver": finish("Actarus · silver helmet shell", "a5acb5", 0.33, metal=0.49, coat=0.24),
        "light_silver": finish("Actarus · satin silver bevel", "c8cbd0", 0.34, metal=0.57),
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
            texcoords.append((j / sides * 2.0, span * 9.5))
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


def torso(part, m):
    tube(part, "Tailored torso and seated waist", [
        ((0, -1.255, -1.649), 0.168, 0.113), ((0, -1.208, -1.649), 0.198, 0.125),
        ((0, -1.110, -1.630), 0.201, 0.124), ((0, -0.996, -1.637), 0.223, 0.138),
        ((0, -0.882, -1.654), 0.260, 0.144), ((0, -0.774, -1.660), 0.287, 0.145),
        ((0, -0.710, -1.647), 0.274, 0.130), ((0, -0.674, -1.641), 0.226, 0.108),
        ((0, -0.645, -1.637), 0.132, 0.090),
    ], m["suit"], sides=36, exponent=0.79)
    plate(part, "Dark shoulder-to-waist dorsal armor", [
        (-0.260, -0.710, -1.540), (-0.167, -0.664, -1.541), (-0.090, -0.659, -1.536),
        (0.090, -0.659, -1.536), (0.167, -0.664, -1.541), (0.260, -0.710, -1.540),
        (0.288, -0.801, -1.554), (0.235, -0.882, -1.533), (0.188, -0.966, -1.526),
        (0.128, -1.044, -1.532), (-0.128, -1.044, -1.532), (-0.188, -0.966, -1.526),
        (-0.235, -0.882, -1.533), (-0.288, -0.801, -1.554),
    ], (0, 0, -0.065), m["armor"], bevel=0.009)
    plate(part, "Dorsal center backplate", [
        (-0.142, -0.713, -1.513), (-0.091, -0.677, -1.516), (0.091, -0.677, -1.516),
        (0.142, -0.713, -1.513), (0.123, -0.827, -1.506), (0.069, -0.933, -1.494),
        (-0.069, -0.933, -1.494), (-0.123, -0.827, -1.506),
    ], (0, 0, -0.032), m["armor_top"], bevel=0.007)
    plate(part, "Front breastplate and abdominal armor", [
        (-0.240, -0.720, -1.763), (-0.125, -0.680, -1.778), (0.125, -0.680, -1.778), (0.240, -0.720, -1.763),
        (0.244, -0.813, -1.787), (0.163, -0.905, -1.807), (0.076, -0.935, -1.791), (-0.076, -0.935, -1.791),
        (-0.163, -0.905, -1.807), (-0.244, -0.813, -1.787),
    ], (0, 0, 0.048), m["armor"], bevel=0.009)
    for side in (-1, 1):
        outline = [(side * x, y, z) for x, y, z in ((0.093, -0.673, -1.516), (0.144, -0.714, -1.510),
                                                      (0.124, -0.828, -1.503), (0.070, -0.936, -1.492))]
        cable(part, "Indigo backplate inlay", outline, 0.0040, m["indigo"])
        cable(part, "Dorsal shoulder panel accent", [(side * x, y, z) for x, y, z in
              ((0.211, -0.725, -1.516), (0.233, -0.779, -1.523), (0.213, -0.812, -1.521), (0.164, -0.830, -1.519))],
              0.0038, m["indigo"])
        for i in range(3):
            cable(part, "Textile shoulder baffle", [(side * (0.165 + i * 0.01), -0.747 - i * 0.012, -1.512),
                                                     (side * (0.189 + i * 0.01), -0.761 - i * 0.012, -1.515)],
                  0.0024, m["rubber"], sides=7)
        for y in (-0.732, -0.806):
            dot(part, "Flush dorsal fastener", (side * 0.178, y, -1.519), (0, 0, 1), 0.0072, 0.0036, m["metal"])
    plate(part, "Lower articulating spine plate", [
        (-0.066, -0.933, -1.497), (0.066, -0.933, -1.497), (0.083, -0.958, -1.504),
        (0.058, -1.005, -1.511), (-0.058, -1.005, -1.511), (-0.083, -0.958, -1.504),
    ], (0, 0, -0.028), m["indigo"], bevel=0.005)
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
            (-0.114, 0.133, 0.134, 0.001, 0.90), (-0.073, 0.151, 0.153, 0.004, 1.02),
            (-0.026, 0.160, 0.169, 0.005, 1.09), (0.025, 0.164, 0.173, 0.007, 1.04),
            (0.071, 0.153, 0.160, 0.006, 0.88), (0.104, 0.131, 0.141, 0.001, 0.65),
            (0.134, 0.104, 0.113, -0.002, 0.48), (0.155, 0.067, 0.075, -0.001, 0.48),
            (0.165, 0.029, 0.032, 0.000, 0.48), (0.167, 0.009, 0.011, 0.000, 0.48))
    aft_steps, shell_steps = 24, 50
    rings = []
    for row, (y, width, depth, center, limit) in enumerate(form):
        angles = [-limit + 2 * limit * i / aft_steps for i in range(aft_steps)]
        angles += [limit + (tau - 2 * limit) * i / shell_steps for i in range(shell_steps)]
        ring = []
        for angle in angles:
            raised = 0.009 * cos(pi * angle / (2 * limit)) ** 2 if row == 6 and abs(angle) < limit else 0
            ring.append(HEAD + Vector((width * powered(sin(angle), 0.88), y + raised,
                                       center + depth * powered(cos(angle), 0.88))))
        rings.append(ring)
    points, faces = loop_loft(rings)
    indices = [2]
    for row in range(len(rings) - 1):
        for segment in range(aft_steps + shell_steps):
            indices.append(2 if row < 2 else int(row < 6 and segment < aft_steps))
    indices.append(0)
    part.mesh("Silver pressure shell with continuous slate aft panels", points, faces,
              [m["silver"], m["metal"], m["rubber"]], indices)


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
    crest_profile = [(-0.027, -0.143), (0.082, -0.140), (0.129, -0.100), (0.172, -0.036),
                     (0.240, 0.092), (0.234, 0.113), (0.174, 0.178), (0.103, 0.188),
                     (0.050, 0.181), (-0.003, 0.170)]
    crest = [HEAD + Vector((0.020, y, z)) for y, z in crest_profile]
    plate(part, "Tapered red crown crest", crest, (-0.040, 0, 0), m["crimson"], bevel=0.011, rounded=True)
    tube(part, "Red rear crest spine", [
        (HEAD + Vector((0, -0.097, 0.146)), 0.008, 0.005), (HEAD + Vector((0, -0.061, 0.165)), 0.010, 0.009),
        (HEAD + Vector((0, -0.013, 0.179)), 0.013, 0.011), (HEAD + Vector((0, 0.052, 0.177)), 0.016, 0.012),
        (HEAD + Vector((0, 0.115, 0.166)), 0.017, 0.012),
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
        plate(part, "Red swept helmet fin", [HEAD + Vector((side * x, y, z)) for x, y, z in
              ((0.170, -0.061, 0.039), (0.182, -0.013, 0.034), (0.186, 0.044, 0.109),
               (0.181, 0.085, 0.220), (0.170, 0.053, 0.213), (0.164, -0.018, 0.147))],
              (-side * 0.027, 0, 0), m["crimson"], bevel=0.008, rounded=True)
        for i in range(3):
            y = -0.061 - 0.011 * i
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
    tube(upper, "Sculpted red upper arm", [
        (start - vector * 0.09, 0.080, 0.084), (start + vector * 0.10, 0.104, 0.108),
        (start + vector * 0.26, 0.103, 0.109), (start + vector * 0.45, 0.092, 0.106),
        (start + vector * 0.63, 0.079, 0.092), (start + vector * 0.83, 0.071, 0.077),
        (start + vector * 1.06, 0.059, 0.061),
    ], m["suit_mid"], sides=32, preferred=(0, 1, 0))
    armor_outline = [(sign * x, y, z) for x, y, z in
                     ((0.241, -0.698, -1.545), (0.266, -0.639, -1.534), (0.331, -0.609, -1.555),
                      (0.408, -0.618, -1.580), (0.473, -0.680, -1.638), (0.509, -0.733, -1.673),
                      (0.469, -0.755, -1.622), (0.418, -0.749, -1.568), (0.339, -0.750, -1.528),
                      (0.282, -0.729, -1.527))]
    plate(upper, "Angular composite shoulder pauldron", armor_outline, (0, -0.044, -0.076), m["armor"], 0.009)
    plate(upper, "Indigo pauldron crown plate", [(sign * x, y, z) for x, y, z in
          ((0.268, -0.655, -1.541), (0.324, -0.605, -1.555), (0.397, -0.614, -1.576),
           (0.454, -0.655, -1.625), (0.473, -0.692, -1.640), (0.411, -0.683, -1.586),
           (0.343, -0.687, -1.553), (0.294, -0.682, -1.537))],
          (0, -0.022, -0.025), m["armor_top"], 0.008)
    cable(upper, "Purple shoulder edge piping", [armor_outline[i] for i in (9, 0, 1, 2, 3, 4)], 0.0049, m["indigo"])
    cable(upper, "Scarlet upper-arm seam", [(sign * x, y, z) for x, y, z in
          ((0.448, -0.756, -1.584), (0.494, -0.766, -1.612), (0.535, -0.781, -1.648),
           (0.574, -0.803, -1.692), (0.595, -0.812, -1.713))], 0.0034, m["stitch"])
    for x, y, z in ((0.302, -0.685, -1.526), (0.387, -0.704, -1.544)):
        dot(upper, "Shoulder locking rivet", (sign * x, y, z), (0, 0.15, 1), 0.007, 0.004, m["metal"])

    axis = grip - elbow
    forearm = [(elbow + axis * t, w, d) for t, w, d in
               ((-0.11, 0.048, 0.053), (-0.04, 0.065, 0.071), (0.06, 0.076, 0.075),
                (0.19, 0.080, 0.072), (0.32, 0.076, 0.067), (0.48, 0.066, 0.062),
                (0.65, 0.054, 0.051), (0.79, 0.045, 0.044), (0.91, 0.042, 0.040))]
    tube(fore, "Tapered graphite forearm gauntlet", forearm, m["armor"], sides=30, exponent=0.73)
    rounded_elbow = [(elbow + axis * t + Vector((0, -0.015, 0.013)), w, d) for t, w, d in
                     ((-0.15, 0.026, 0.029), (-0.10, 0.050, 0.047), (-0.02, 0.077, 0.065),
                      (0.105, 0.084, 0.073), (0.22, 0.069, 0.059), (0.27, 0.048, 0.044))]
    tube(fore, "Rounded articulated elbow cup", rounded_elbow, m["armor_top"], sides=26, exponent=0.78)
    tube(fore, "Indigo forearm outer armor", [(elbow + axis * t + Vector((sign * x, y, z)), w, d)
         for t, x, y, z, w, d in ((0.19, 0.045, 0.034, 0.011, 0.034, 0.026),
                                   (0.31, 0.046, 0.029, 0.009, 0.045, 0.033),
                                   (0.50, 0.041, 0.024, 0.010, 0.040, 0.032),
                                   (0.69, 0.032, 0.018, 0.008, 0.028, 0.026),
                                   (0.80, 0.024, 0.013, 0.005, 0.019, 0.020))],
         m["armor_top"], sides=16, exponent=0.69)
    cable(fore, "Blue-violet gauntlet seam", [elbow + axis * t + Vector((sign * x, y, z)) for t, x, y, z in
          ((0.17, 0.075, 0.012, 0.019), (0.32, 0.084, 0.017, 0.020), (0.49, 0.071, 0.016, 0.016),
           (0.66, 0.057, 0.011, 0.014), (0.79, 0.043, 0.011, 0.011))], 0.0041, m["indigo"])
    center = elbow + axis * 0.88
    profile(fore, "Thin golden wrist cuff", center, axis,
            ((-0.014, 0.041), (-0.010, 0.048), (0.009, 0.047), (0.014, 0.041)), m["gold"], 30)
    profile(fore, "Wrist cuff bright rolled edge", center, axis,
            ((0.006, 0.044), (0.009, 0.049), (0.013, 0.046)), m["gold_edge"], 30)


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
    tube(part, "Opposing red thumb wrapped over the stick", [
        (local(-0.052, -0.007, 0.043), 0.017, 0.015), (local(-0.057, 0.013, 0.033), 0.018, 0.016),
        (local(-0.045, 0.037, 0.020), 0.016, 0.015), (local(-0.037, 0.046, 0.004), 0.014, 0.013),
        (local(-0.031, 0.040, -0.019), 0.011, 0.010), (local(-0.018, 0.027, -0.023), 0.006, 0.007),
    ], m["glove"], sides=16, preferred=(1, 0, 0))
    plate(part, "Raised red glove back pad", [local(x, y, z) for x, y, z in
          ((-0.041, -0.029, 0.057), (-0.051, -0.007, 0.061), (-0.044, 0.027, 0.057),
           (-0.012, 0.035, 0.060), (0.006, 0.020, 0.061), (0.004, -0.027, 0.061), (-0.017, -0.041, 0.058))],
          (0, 0, -0.012), m["glove"], 0.004)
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
