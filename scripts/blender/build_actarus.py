"""Build the seated Actarus pilot and paired flight controls with Blender 4.3+.

Run: blender -b --python scripts/blender/build_actarus.py
The construction coordinates are glTF/Three coordinates: +Y up, -Z forward.
The named joint empties have identity rest rotations and usable local pivots.
"""

from math import copysign, cos, exp, pi, sin, tau
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt


ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "public/models"
SOURCES = ROOT / "assets/blender"
HEAD = Vector((0, -0.43, -1.62))

sys.path.insert(0, str(Path(__file__).resolve().parent))
from actarus_surfaces import actarus_surface_maps


def blender_point(coords):
    x, y, z = coords
    return (x, -z, y)


def linear(rgb_hex):
    components = (int(rgb_hex[i : i + 2], 16) / 255 for i in (0, 2, 4))
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in components)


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
    shader.inputs["Coat Roughness"].default_value = 0.24 if coat else 0
    if texture:
        mat["Uses surface UV"] = True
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
    surfaces = actarus_surface_maps()
    return {
        "suit": finish("Actarus · crimson tailored flight twill", "9e1b25", 0.70, texture=surfaces["torso"], normal_strength=0.37),
        "suit_mid": finish("Actarus · fitted scarlet sleeve twill", "a41e29", 0.70, texture=surfaces["sleeve"], normal_strength=0.37),
        "stitch": finish("Actarus · waxed scarlet topstitch", "9f3640", 0.65),
        "tailoring": finish("Actarus · fine tonal tailoring seam", "81252b", 0.70),
        "glove": finish("Actarus · crimson glove leather", "991a24", 0.55, coat=0.04, texture=surfaces["leather"], normal_strength=0.27),
        "knuckle": finish("Actarus · fine-grain red knuckle leather", "b52932", 0.46, coat=0.12),
        "crease": finish("Actarus · cabernet binding and leather creases", "551019", 0.67),
        "crimson": finish("Actarus · scarlet ornament enamel", "cf1e32", 0.40, metal=0.13),
        "armor": finish("Actarus · matte carbon-black resin", "16171c", 0.52, metal=0.11, coat=0.07,
                        texture=surfaces["graphite"], normal_strength=0.17),
        "armor_top": finish("Actarus · black satin edge resin", "26272c", 0.49, metal=0.16, coat=0.08,
                            texture=surfaces["graphite"], normal_strength=0.16),
        "grip_rib": finish("Spacer · molded control grip ribs", "16171c", 0.53, metal=0.10, coat=0.12),
        "indigo": finish("Actarus · deep indigo chest inlay", "24283e", 0.41, metal=0.23),
        "rubber": finish("Actarus · graphite elastomer", "171a25", 0.56),
        "gasket": finish("Actarus · cool-gray shell gasket", "79848e", 0.53, metal=0.24),
        "dark_alloy": finish("Actarus · dark lever alloy", "2a2e3b", 0.36, metal=0.58),
        "silver": finish("Actarus · cool satin silver pressure shell", "acb4bc", 0.50, metal=0.53,
                         texture=surfaces["silver"], normal_strength=0.12),
        "silver_rim": finish("Actarus · polished silver rim and ear housing", "b9bec3", 0.33, metal=0.58),
        "neck_guard": finish("Actarus · black nape guard insert", "20242a", 0.51, metal=0.13),
        "cobalt": finish("Actarus · cobalt ceramic hub and temple inserts", "5a83b9", 0.32, metal=0.28),
        "visor": finish("Actarus · recessed smoked green visor", "081b19", 0.24, metal=0.19,
                        texture=surfaces["smoke"], normal_strength=0.06),
        "yellow": finish("Actarus · canary-painted face shield", "e3ca22", 0.35, metal=0.025,
                         texture=surfaces["yellow_mask"], normal_strength=0.12),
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
        coordinates = [blender_point(Vector(point) - self.origin) for point in points]
        data.from_pydata(coordinates, [], faces)
        for material in mats:
            data.materials.append(material)
        for i, face in enumerate(data.polygons):
            face.use_smooth = smooth
            if indices:
                face.material_index = indices[i]
        if uv is None and any(material.get("Uses surface UV") for material in mats):
            low = [min(point[i] for point in coordinates) for i in range(3)]
            high = [max(point[i] for point in coordinates) for i in range(3)]
            axes = sorted(range(3), key=lambda i: high[i] - low[i], reverse=True)
            u, v = axes[:2]
            span = max(high[u] - low[u], 0.001)
            uv = [((point[u] - low[u]) / span, (point[v] - low[v]) / span) for point in coordinates]
        if uv is not None:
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
    for level, angle, amplitude in ((-0.888, 0.64, 0.0054), (-0.924, 0.56, 0.0058), (-0.957, 0.49, 0.0039)):
        distance = y - level - (side - 0.07) * angle - asymmetry
        profile = exp(-(distance / 0.012)**2) - 0.61 * exp(-((distance + 0.012) / 0.012)**2)
        tension += amplitude * profile * exp(-((side - 0.143) / 0.079)**2)
    waist_folds = 0.0038 * sin((-y - 0.98) * 111 + side * 33) * gaussian(side, y, 0.122, -1.083, 0.071, 0.128)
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
            texcoords.append((i / side_count * 10.5, t * 4.7))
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
    y_values = [-1.198 + i * 0.511 / 38 for i in range(39)]
    cable(part, "Fine center-back tailored seam", [(0, y, shirt_surface(0, y) + 0.0007) for y in y_values],
          0.00145, m["tailoring"])
    for side in (-1, 1):
        for y in y_values[::2]:
            x = side * 0.0038
            cable(part, "Twin needle ran along center-back seam", [(x, y - 0.0031, shirt_surface(x, y - 0.0031) + 0.0012),
                                                                    (x, y + 0.0031, shirt_surface(x, y + 0.0031) + 0.0012)],
                  0.00066, m["stitch"], sides=6)
        tailoring = [(side * x, y, shirt_surface(side * x, y) + 0.0012) for x, y in
                     ((0.180, -0.824), (0.163, -0.863), (0.125, -0.901), (0.097, -0.931),
                      (0.085, -0.980), (0.091, -1.039), (0.112, -1.095), (0.131, -1.156))]
        cable(part, "Tonal scarfed side panel seam", tailoring, 0.00135, m["tailoring"])
        cable(part, "Raised thread along side panel seam", [(x + side * 0.006, y, shirt_surface(x + side * 0.006, y) + 0.0015)
                                                            for x, y, z in tailoring], 0.00088, m["stitch"], sides=6)


def torso(part, lower, m):
    fitted_back(part, m)
    back_stitches(part, m)
    for side in (-1, 1):
        cowl = [(side * x, y, z) for x, y, z in
                ((0.052, -0.661, -1.550), (0.094, -0.635, -1.553), (0.142, -0.645, -1.541),
                 (0.207, -0.650, -1.564), (0.264, -0.646, -1.585), (0.321, -0.646, -1.615),
                 (0.322, -0.688, -1.614), (0.291, -0.729, -1.573), (0.253, -0.766, -1.544),
                 (0.213, -0.810, -1.530), (0.173, -0.858, -1.531), (0.158, -0.847, -1.527),
                 (0.172, -0.789, -1.513), (0.154, -0.739, -1.513), (0.107, -0.699, -1.521),
                 (0.060, -0.680, -1.537))]
        molded_blade(part, "Collar-connected black scapular wing", cowl, 0.024, m["armor"])
    front_outline = [(-0.253, -0.724), (-0.138, -0.680), (-0.071, -0.674), (0.071, -0.674), (0.138, -0.680),
                     (0.253, -0.724), (0.250, -0.800), (0.207, -0.867), (0.101, -0.915), (0, -0.938),
                     (-0.101, -0.915), (-0.207, -0.867), (-0.250, -0.800)]
    resin_on_suit(part, "Black molded breastplate", front_outline, -1, 0.030, m["armor"])
    for side in (-1, 1):
        wing = [(side * x, y) for x, y in ((0.012, -0.785), (0.066, -0.753), (0.192, -0.708), (0.239, -0.731),
                                          (0.215, -0.777), (0.123, -0.796), (0.070, -0.863), (0.030, -0.849))]
        resin_on_suit(part, "Low-profile deep indigo chest wing", wing, -1, 0.035, m["indigo"])
    tube(part, "Scarlet fitted high stand collar", [
        ((0, -0.682, -1.640), 0.098, 0.087), ((0, -0.654, -1.642), 0.087, 0.079),
        ((0, -0.628, -1.643), 0.073, 0.064), ((0, -0.600, -1.641), 0.074, 0.063),
        ((0, -0.570, -1.638), 0.079, 0.069),
    ], m["suit"], sides=40, exponent=0.93)
    tube(part, "Narrow black collar binding", [
        ((0, -0.577, -1.639), 0.079, 0.069), ((0, -0.573, -1.639), 0.082, 0.071),
        ((0, -0.564, -1.638), 0.080, 0.070), ((0, -0.559, -1.638), 0.074, 0.065),
    ], m["armor"], sides=40, exponent=0.93)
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
        tube(lower, "Narrow gold knee edging", [
            ((side * 0.197, -1.275, -2.135), 0.080, 0.075), ((side * 0.196, -1.282, -2.139), 0.083, 0.078),
            ((side * 0.196, -1.290, -2.144), 0.082, 0.077), ((side * 0.195, -1.294, -2.144), 0.077, 0.073),
        ], m["gold"], sides=28, exponent=0.82)


HELMET_FORM = (
    (-0.165, 0.050, 0.074, 0.004), (-0.156, 0.074, 0.091, 0.004),
    (-0.142, 0.092, 0.104, 0.002), (-0.126, 0.101, 0.110, -0.003),
    (-0.108, 0.109, 0.116, -0.007), (-0.079, 0.122, 0.128, -0.009),
    (-0.051, 0.131, 0.138, -0.008), (-0.020, 0.137, 0.144, -0.008),
    (0.017, 0.137, 0.144, -0.007), (0.051, 0.133, 0.138, -0.006),
    (0.077, 0.125, 0.126, -0.004), (0.100, 0.116, 0.111, -0.002),
    (0.122, 0.098, 0.094, -0.002), (0.140, 0.073, 0.071, 0.000),
    (0.152, 0.046, 0.046, 0.000), (0.159, 0.017, 0.019, 0.000),
    (0.160, 0.006, 0.008, 0.000),
)

NAPE_PROFILE = ((-0.165, 0), (-0.155, 0.30), (-0.144, 0.83), (-0.129, 1),
                (-0.115, 0.81), (-0.100, 0.55), (-0.080, 0.22), (-0.058, 0.055), (-0.037, 0))


def section_values(profile, axis):
    index = next((i for i, row in enumerate(profile[1:]) if axis <= row[0]), len(profile) - 2)
    a, b = profile[index : index + 2]
    t = min(1, max(0, (axis - a[0]) / (b[0] - a[0])))
    return [p * (1 - t) + q * t for p, q in zip(a[1:], b[1:])]


def shell_point(y, angle, lift=0):
    width, depth, center = section_values(HELMET_FORM, y)
    c, s = cos(angle), sin(angle)
    rear = max(0, c)
    azimuth = abs((angle + pi) % tau - pi)
    flare = section_values(NAPE_PROFILE, y)[0] * exp(-((azimuth - 0.74) / 0.55)**2)
    center_ridge = 0.0047 * gaussian(azimuth, y, 0, 0.025, 0.58, 0.115)
    rise = 0.008 * abs(s)**0.86 * rear * exp(-((y + 0.095) / 0.049)**2)
    nape_tip = -0.006 * rear**3 * exp(-((y + 0.136) / 0.042)**2)
    return HEAD + Vector(((width + lift) * powered(s, 0.92) + copysign(0.020 * flare, s),
                          y + rise + nape_tip - 0.013 * flare,
                          center + (depth + lift) * powered(c, 0.84) + 0.016 * flare + center_ridge))


def pressure_shell(part, m):
    angular_steps = 104
    angles = [-pi + tau * i / angular_steps for i in range(angular_steps)]
    rings, texcoords = [], []
    heights = sorted({row[0] for row in HELMET_FORM} |
                     {row[0] for row in NAPE_PROFILE} |
                     {-0.069, -0.035, -0.004, 0.032, 0.064, 0.090, 0.113, 0.134})
    for y in heights:
        rings.append([shell_point(y, angle) for angle in angles])
        texcoords.extend((0.5 + angle * 0.44, 0.5 + y * 8.5) for angle in angles)
    points, faces = loop_loft(rings)
    part.mesh("Rounded satin silver dome with swept nape", points, faces, [m["silver"]], uv=texcoords)


def molded_blade(part, name, outline, depth, material):
    """Form the rounded lip around a thin pointed composite or enamel shell."""
    perimeter = curved_outline(outline)
    center = sum(perimeter, Vector((0, 0, 0))) / len(perimeter)
    sections = ((0.98, -0.58), (1.0, -0.28), (1.0, -0.05), (0.98, 0.16),
                (0.89, 0.31), (0.63, 0.40), (0.22, 0.40), (0.04, 0.40))
    rings = [[center + (point - center) * scale + Vector((0, 0, thickness * depth)) for point in perimeter]
             for scale, thickness in sections]
    vertices, faces = loop_loft(rings)
    return part.mesh(name, vertices, faces, [material])


def fin_joint(part, points, m):
    curve = [Vector((angle * 0.14, y)) for angle, y in points]
    path = [curve[0]]
    for a, b in zip(curve, curve[1:]):
        path.extend(a.lerp(b, i / 5) for i in range(1, 6))
    vertices, faces = [], []
    for i, point in enumerate(path):
        tangent = path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)]
        tangent.normalize()
        across = Vector((-tangent.y, tangent.x))
        taper = 0.38 + 0.62 * sin(pi * i / (len(path) - 1))
        for offset in (-0.00065, 0.00065):
            x, y = point + across * (taper * offset)
            vertices.append(shell_point(y, x / 0.14, lift=0.00082))
        if i:
            a = (i - 1) * 2
            faces.append((a, a + 1, a + 3, a + 2))
    part.mesh("Fine fitted cheek-shell seam", vertices, faces, [m["gasket"]])


def laminate(front, back, faces):
    """Close a conformal two-surface mesh, including each aperture wall."""
    edge_counts = {}
    for face in faces:
        for a, b in zip(face, (*face[1:], face[0])):
            edge = tuple(sorted((a, b)))
            edge_counts[edge] = edge_counts.get(edge, 0) + 1
    count = len(front)
    reverse = [tuple(i + count for i in reversed(face)) for face in faces]
    walls = [(a, b, b + count, a + count) for (a, b), uses in edge_counts.items() if uses == 1]
    return front + back, faces + reverse + walls, len(walls)


def neck_guard(part, m):
    """Fit the black rear insert into a thin continuous silver frame."""
    arcs = sorted({i / 40 for i in range(-40, 41)} | {-0.986, -0.972, 0.972, 0.986})
    heights = ((0, 0.0020), (0.035, 0.0058), (0.077, 0.0073), (0.113, 0.0069),
               (0.150, 0.0040), (0.250, 0.0044), (0.375, 0.0047), (0.50, 0.0049),
               (0.625, 0.0049), (0.750, 0.0045), (0.860, 0.0043), (0.899, 0.0068),
               (0.946, 0.0070), (0.979, 0.0057), (1.0, 0.0021))
    front, back, faces, indices = [], [], [], []
    for row, (t, lift) in enumerate(heights):
        for i, arc in enumerate(arcs):
            side = abs(arc)
            angle = 1.59 * arc
            top = -0.096 + 0.052 * side**1.65
            bottom = -0.157 + 0.091 * side**2.12
            y = bottom + (top - bottom) * t
            rear_extension = 0.011 * max(0, 1 - side**1.4) * max(0, 1 - t * 1.5)
            guard = shell_point(y, angle, lift=lift) + Vector((0, -0.002 * (1 - t), rear_extension))
            front.append(guard)
            back.append(shell_point(y, angle, lift=-0.006))
            if row and i:
                current = row * len(arcs) + i
                faces.append((current - len(arcs) - 1, current - len(arcs), current, current - 1))
                previous = heights[row - 1][0]
                rim = t <= 0.113 or previous >= 0.899 or abs((arc + arcs[i - 1]) / 2) > 0.968
                indices.append(1 if rim else 0)
    points, solid, walls = laminate(front, back, faces)
    part.mesh("Black curved rear neck guard with continuous silver frame", points, solid,
              [m["neck_guard"], m["silver_rim"]], indices + [0] * len(faces) + [1] * walls)


def face_point(angle, y, offset):
    point = shell_point(y, pi - angle)
    outward = Vector((sin(angle), 0.0, -cos(angle)))
    a = abs(angle)
    brow_facets = 0.015 * max(0, 1 - a / 0.69) * exp(-((y - 0.088) / 0.062)**2)
    cheek = 0.0065 * gaussian(a, y, 0.73, -0.061, 0.27, 0.047)
    chin = 0.0098 * gaussian(a, y, 0.05, -0.104, 0.63, 0.052)
    return point + outward * (offset + brow_facets + cheek + chin)


def mirrored_outline(half):
    return [*half, *((-angle, y) for angle, y in reversed(half[1:-1]))]


def plate_perimeter(outline, corner_round):
    """Round corners in face coordinates without softening the entire outline."""
    perimeter = []
    for i, item in enumerate(outline):
        corner = Vector((item[0] * 0.13, item[1]))
        before = Vector((outline[i - 1][0] * 0.13, outline[i - 1][1]))
        after = Vector((outline[(i + 1) % len(outline)][0] * 0.13, outline[(i + 1) % len(outline)][1]))
        start = corner.lerp(before, corner_round)
        end = corner.lerp(after, corner_round)
        perimeter.extend(start * (1 - t)**2 + corner * (2 * t * (1 - t)) + end * t**2
                         for t in (0, 0.25, 0.50, 0.75, 1))
    return perimeter


def inside(point, perimeter):
    inside_polygon = False
    for a, b in zip(perimeter, (*perimeter[1:], perimeter[0])):
        if (a.y > point.y) != (b.y > point.y) and point.x < (b.x - a.x) * (point.y - a.y) / (b.y - a.y) + a.x:
            inside_polygon = not inside_polygon
    return inside_polygon


def shield_volume(part, outer, apertures, material):
    perimeters = [outer, *apertures]
    coords, constraints = [], []
    for contour in perimeters:
        base = len(coords)
        coords.extend(contour)
        constraints.extend((base + i, base + (i + 1) % len(contour)) for i in range(len(contour)))
    for i in range(-22, 23):
        for j in range(-16, 17):
            sample = Vector((i * 0.0093, j * 0.0093))
            if inside(sample, outer) and not any(inside(sample, hole) for hole in apertures):
                coords.append(sample)
    vertices, _, triangles, *_ = delaunay_2d_cdt(coords, constraints, [], 0, 1e-6, False)
    triangles_inside = []
    for triangle in triangles:
        center = sum((vertices[i] for i in triangle), Vector((0, 0))) / len(triangle)
        if inside(center, outer) and not any(inside(center, hole) for hole in apertures):
            triangles_inside.append(tuple(triangle))
    front = [face_point(x / 0.13, y, 0.0149) for x, y in vertices]
    back = [face_point(x / 0.13, y, -0.0055) for x, y in vertices]
    points, faces, _ = laminate(front, back, triangles_inside)
    uv = [(0.5 + x / 0.443, 0.5 + y / 0.307) for x, y in vertices]
    return part.mesh("Canary shield with an open visor slot", points, faces, [material], uv=uv + uv)


def face_inset(part, name, perimeter, center, sections, material, uv_scale):
    center = Vector(center)
    rings, uv = [], []
    for scale, depth in sections:
        ring = []
        for point in perimeter:
            x, y = center + (point - center) * scale
            ring.append(face_point(x / 0.13, y, depth))
            uv.append((0.5 + x / uv_scale[0], 0.5 + y / uv_scale[1]))
        rings.append(ring)
    points, faces = loop_loft(rings)
    return part.mesh(name, points, faces, [material], uv=uv)


def faceplate(part, m):
    outline = mirrored_outline(((0, 0.147), (0.23, 0.137), (0.50, 0.115), (0.76, 0.103),
                                (1.02, 0.092), (1.24, 0.077), (1.46, 0.049), (1.61, 0.020),
                                (1.62, -0.015), (1.51, -0.045), (1.33, -0.070), (1.10, -0.089),
                                (0.85, -0.110), (0.58, -0.127), (0.29, -0.138), (0, -0.142)))
    eye_slot = mirrored_outline(((0, 0.020), (0.24, 0.024), (0.48, 0.031), (0.72, 0.036),
                                  (0.93, 0.034), (1.10, 0.027), (1.19, 0.015), (1.22, 0.001),
                                  (1.19, -0.012), (1.10, -0.023), (0.94, -0.028), (0.70, -0.031),
                                  (0.46, -0.031), (0.22, -0.032), (0, -0.0325)))
    slot = plate_perimeter(eye_slot, 0.25)
    triangles = [plate_perimeter([(side * a, y) for a, y in ((1.24, 0.098), (1.53, 0.039), (1.18, 0.078))], 0.105)
                 for side in (-1, 1)]
    shield_volume(part, plate_perimeter(outline, 0.145), [slot], m["yellow"])
    gasket = ((1.035, -0.005), (1.032, 0.003), (0.992, 0.0099), (0.944, 0.0105),
              (0.66, 0.0080), (0.06, 0.0069))
    face_inset(part, "One recessed visor gasket", slot, (0, -0.0015), gasket, m["neck_guard"], (0.32, 0.083))
    visor = ((0.962, 0.0070), (0.954, 0.0085), (0.938, 0.0107), (0.903, 0.0118),
             (0.805, 0.0121), (0.65, 0.0118), (0.45, 0.0112), (0.21, 0.0104), (0.035, 0.0102))
    face_inset(part, "Inset continuous smoked green visor", slot, (0, -0.0015), visor, m["visor"], (0.32, 0.083))
    for triangle in triangles:
        center = sum(triangle, Vector((0, 0))) / len(triangle)
        recess = ((1.047, -0.006), (1.015, 0.0065), (0.974, 0.0103), (0.83, 0.0104), (0.05, 0.0084))
        face_inset(part, "Pointed black temple pocket seated above mask edge", triangle, center,
                   recess, m["neck_guard"], (0.33, 0.31))
        jewel = ((0.66, 0.0092), (0.64, 0.0108), (0.57, 0.0117), (0.31, 0.0117), (0.05, 0.0115))
        face_inset(part, "Small cobalt inlaid temple triangle", triangle, center, jewel, m["cobalt"], (0.33, 0.31))


def crown_crest(part, m):
    """A thin swept sail with a concave forward edge and its heel seated in the dome."""
    sections = ((0.059, 0.100, 0.147, 0.0060), (0.071, 0.100, 0.155, 0.0076),
                (0.088, 0.097, 0.165, 0.0084), (0.105, 0.094, 0.164, 0.0083),
                (0.122, 0.086, 0.160, 0.0078), (0.139, 0.074, 0.151, 0.0073),
                (0.154, 0.075, 0.141, 0.0064), (0.168, 0.082, 0.128, 0.0057),
                (0.181, 0.080, 0.115, 0.0049), (0.194, 0.074, 0.100, 0.0039),
                (0.204, 0.065, 0.081, 0.0029), (0.211, 0.055, 0.065, 0.0019),
                (0.216, 0.048, 0.052, 0.0009), (0.217, 0.047, 0.049, 0.0005))
    rings = []
    for y, leading, trailing, radius in sections:
        ring = []
        for i in range(32):
            phi = i * tau / 32
            chord = (1 - cos(phi)) * 0.5
            thickness = radius * sin(phi) * (0.78 + 0.42 * chord)
            ring.append(HEAD + Vector((thickness, y, leading + (trailing - leading) * chord)))
        rings.append(ring)
    vertices, faces = loop_loft(rings)
    part.mesh("Swept tall scarlet crown sail", vertices, faces, [m["crimson"]])


def ear_unit(part, side, m):
    axis = Vector((side, 0.005, 0.24)).normalized()
    center = HEAD + Vector((side * 0.127, -0.024, 0.027))
    profile(part, "Thin black gasket behind ear hub", center, axis,
            ((-0.011, 0.040), (-0.007, 0.047), (-0.001, 0.051), (0.005, 0.050), (0.009, 0.045)), m["neck_guard"], 48)
    profile(part, "Reflective silver ear hub housing", center, axis,
            ((0.001, 0.043), (0.006, 0.049), (0.012, 0.052), (0.022, 0.051),
             (0.029, 0.047), (0.032, 0.041), (0.033, 0.037)), m["silver_rim"], 48)
    profile(part, "Thin dark gasket framing cobalt disc", center, axis,
            ((0.029, 0.040), (0.032, 0.041), (0.0338, 0.039), (0.0344, 0.035)), m["neck_guard"], 44)
    profile(part, "Flat cobalt-periwinkle ear disk", center, axis,
            ((0.031, 0.034), (0.033, 0.0372), (0.035, 0.0368), (0.036, 0.034)), m["cobalt"], 48)
    fin = [HEAD + Vector((side * x, y, z)) for x, y, z in
           ((0.143, -0.041, 0.048), (0.154, -0.010, 0.055), (0.163, 0.002, 0.090),
            (0.166, 0.007, 0.134), (0.166, 0.012, 0.190), (0.163, 0.008, 0.198),
            (0.159, -0.004, 0.181), (0.153, -0.016, 0.149), (0.145, -0.034, 0.104))]
    plate(part, "Nearly horizontal scarlet ear fin", fin, (-side * 0.011, 0, 0), m["crimson"], bevel=0.0032, rounded=True)


def helmet(part, m):
    pressure_shell(part, m)
    neck_guard(part, m)
    faceplate(part, m)
    crown_crest(part, m)
    for side in (-1, 1):
        ear_unit(part, side, m)
        fin_joint(part, [(side * angle, y) for angle, y in
                         ((0.33, 0.127), (0.49, 0.117), (0.68, 0.103), (0.91, 0.090), (1.12, 0.079))], m)


def pauldron(part, sign, m):
    outline = [(sign * x, y, z) for x, y, z in
               ((0.244, -0.687, -1.568), (0.275, -0.651, -1.580), (0.321, -0.639, -1.587),
                (0.381, -0.621, -1.605), (0.456, -0.591, -1.622), (0.530, -0.566, -1.637),
                (0.554, -0.557, -1.640), (0.546, -0.579, -1.637), (0.504, -0.623, -1.620),
                (0.461, -0.664, -1.593), (0.401, -0.705, -1.554), (0.340, -0.722, -1.533),
                (0.287, -0.719, -1.529), (0.249, -0.705, -1.541))]
    molded_blade(part, "Rising triangular shoulder wing from collar to tip", outline, 0.031, m["armor"])


def wrist_binding(part, center, axis, m):
    tangent = Vector(axis).normalized()
    cross = Vector((1, 0, 0))
    cross = (cross - tangent * cross.dot(tangent)).normalized()
    around = tangent.cross(cross)
    rings = []
    for offset, radius in ((-0.012, 0.041), (-0.008, 0.046), (0.007, 0.047), (0.011, 0.043)):
        ring = []
        for i in range(40):
            phi = i * tau / 40
            aft = max(0, (cross * cos(phi) + around * sin(phi)).z)
            chevron = 0.016 * max(0, 1 - abs(cos(phi)) * 2.8) * aft
            position = center + tangent * (offset + chevron)
            ring.append(position + cross * cos(phi) * radius + around * sin(phi) * radius)
        rings.append(ring)
    points, faces = loop_loft(rings)
    part.mesh("Shaped golden wrist chevron binding", points, faces, [m["gold"]])


def arm(upper, fore, sign, elbow, grip, m):
    start = upper.origin
    vector = elbow - start
    muscle = ((-0.09, 0.076, 0.073), (0.04, 0.085, 0.083), (0.15, 0.088, 0.087),
              (0.26, 0.085, 0.085), (0.39, 0.080, 0.081), (0.52, 0.074, 0.075),
              (0.63, 0.068, 0.071), (0.73, 0.064, 0.067), (0.776, 0.065, 0.071),
              (0.808, 0.061, 0.065), (0.843, 0.064, 0.069), (0.874, 0.061, 0.064),
              (0.906, 0.063, 0.068), (0.953, 0.061, 0.064), (1.055, 0.056, 0.059))
    tube(upper, "Anatomical red sleeve with compressed elbow folds", [(start + vector * t, w, d) for t, w, d in muscle],
         m["suit_mid"], sides=40, preferred=(0, 1, 0))
    tangent = vector.normalized()
    axis_up = Vector((0, 1, 0)) - tangent * tangent.y
    axis_up.normalize()
    axis_rear = tangent.cross(axis_up) * sign
    for lateral, thread in ((0.010, "tailoring"), (0.014, "stitch")):
        cable(upper, "Contoured sleeve topstitch", [start + vector * t + axis_rear * (d + 0.001) + axis_up * lateral
                                                   for t, w, d in muscle if t > 0.39],
              0.00090 if thread == "tailoring" else 0.0007, m[thread], sides=7)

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
    wrist_binding(fore, center, axis, m)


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
                ((offset - 0.0027, 0.027), (offset, 0.0288), (offset + 0.0027, 0.027)), m["grip_rib"], 24)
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
