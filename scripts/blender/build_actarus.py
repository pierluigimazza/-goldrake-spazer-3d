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


ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "public/models"
SOURCES = ROOT / "assets/blender"
HEAD = Vector((0, -0.394, -1.62))

sys.path.insert(0, str(Path(__file__).resolve().parent))
from actarus_helmet import build_helmet, helmet_materials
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
        "armor": finish("Actarus · satin resin over carbon twill", "16171c", 0.47, metal=0.11, coat=0.09,
                        texture=surfaces["graphite"], normal_strength=0.28),
        "armor_top": finish("Actarus · black satin edge resin", "26272c", 0.46, metal=0.16, coat=0.10,
                            texture=surfaces["graphite"], normal_strength=0.26),
        "grip_rib": finish("Spacer · molded control grip ribs", "16171c", 0.53, metal=0.10, coat=0.12),
        "indigo": finish("Actarus · indigo enamel breastplate inlay", "414c8e", 0.44, metal=0.20),
        "belt_lens": finish("Actarus · dark teal waist lens", "245a59", 0.27, metal=0.38, coat=0.24),
        "rubber": finish("Actarus · graphite elastomer", "171a25", 0.56),
        "dark_alloy": finish("Actarus · dark lever alloy", "2a2e3b", 0.36, metal=0.58),
        "gold": finish("Spacer · anodized golden control rings", "e7af45", 0.32, metal=0.58, coat=0.27),
        "gold_edge": finish("Spacer · polished gold machining", "f4ca67", 0.28, metal=0.65, coat=0.20),
        "gold_shade": finish("Spacer · recessed brass", "88612e", 0.37, metal=0.57),
        "indicator": finish("Spacer · amber button status light", "f69a41", 0.38, glow=1.5),
        **helmet_materials(finish),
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
    (-1.219, 0.149, 0.088, -1.674), (-1.185, 0.171, 0.105, -1.661),
    (-1.150, 0.173, 0.109, -1.650), (-1.095, 0.167, 0.105, -1.650),
    (-1.010, 0.179, 0.108, -1.642), (-0.932, 0.203, 0.123, -1.643),
    (-0.850, 0.228, 0.136, -1.648), (-0.783, 0.247, 0.139, -1.653),
    (-0.728, 0.250, 0.132, -1.653), (-0.689, 0.232, 0.117, -1.648),
    (-0.650, 0.163, 0.100, -1.640), (-0.617, 0.085, 0.076, -1.634),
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
    volume = max(0, 1 - (x / width)**2) ** 0.46
    side = abs(x)
    if facing < 0:
        pectoral = 0.018 * gaussian(side, y, 0.114, -0.781, 0.103, 0.065)
        rib_edge = 0.010 * gaussian(side, y, 0.095, -0.904, 0.075, 0.090)
        return center - volume * (thickness + pectoral + rib_edge)
    trapezius = 0.028 * gaussian(side, y, 0.048 + 0.79 * (-y - 0.659), -0.704, 0.060, 0.100)
    scapula = 0.025 * gaussian(side, y, 0.112 - 0.27 * (-y - 0.78), -0.813, 0.054, 0.109)
    under_scapula = 0.010 * gaussian(side, y, 0.114, -0.900, 0.058, 0.060)
    latissimus = 0.027 * gaussian(side, y, 0.148 - 0.19 * (-y - 0.904), -0.908, 0.050, 0.139)
    erectors = 0.018 * gaussian(side, y, 0.049, -0.982, 0.032, 0.148)
    spine = 0.011 * gaussian(side, y, 0, -0.858, 0.017, 0.238)
    tension = 0
    asymmetry = 0.008 if x < 0 else 0
    for level, angle, amplitude in ((-0.852, 0.64, 0.0039), (-0.895, 0.56, 0.0040), (-0.948, 0.49, 0.0032)):
        distance = y - level - (side - 0.07) * angle - asymmetry
        profile = exp(-(distance / 0.012)**2) - 0.61 * exp(-((distance + 0.012) / 0.012)**2)
        tension += amplitude * profile * exp(-((side - 0.143) / 0.079)**2)
    waist_folds = 0.0032 * sin((-y - 0.98) * 96 + side * 31) * gaussian(side, y, 0.117, -1.084, 0.070, 0.130)
    return center + volume * (thickness + trapezius + scapula - under_scapula + latissimus + erectors - spine + tension + waist_folds)


def fitted_back(part, m):
    side_count, levels = 92, 72
    rings, texcoords = [], []
    bottom, top = TORSO_ROWS[0][0], TORSO_ROWS[-1][0]
    hem = -1.161
    heights = sorted({hem, *[bottom + (top - bottom) * level / levels for level in range(levels + 1)]})
    for level in heights:
        ring = []
        for i in range(side_count):
            phi = i * tau / side_count - pi
            front = max(0, -cos(phi)) ** 16
            y = level + 0.020 * front * exp(-((level - hem) / 0.045)**2)
            width, _, _ = torso_section(y)
            x = width * sin(phi)
            z = shirt_surface(x, y, 1 if cos(phi) >= 0 else -1)
            ring.append((x, y, z))
            texcoords.append((i / side_count * 10.5, (level - bottom) / (top - bottom) * 4.7))
        rings.append(ring)
    points, faces = loop_loft(rings)
    materials = [1] + [int(level < hem) for level in heights[:-1] for _ in range(side_count)] + [0]
    part.mesh("Anatomical woven torso with sculpted back and integrated waist hem", points, faces,
              [m["suit"], m["armor"]], materials, uv=texcoords)


def curved_outline(points):
    rounded = []
    for i, point in enumerate(points):
        mid = Vector(point)
        before = mid.lerp(Vector(points[i - 1]), 0.24)
        after = mid.lerp(Vector(points[(i + 1) % len(points)]), 0.24)
        for t in (0.0, 0.25, 0.5, 0.75, 1.0):
            rounded.append(before * (1 - t)**2 + mid * (2 * t * (1 - t)) + after * t**2)
    return rounded


def resin_on_suit(part, name, outline, facing, thickness, material, *, crown_bias=0):
    """Taper a closed molded panel against the underlying garment surface."""
    perimeter = curved_outline(outline)
    center = sum(perimeter, Vector((0, 0))) / len(perimeter)
    waist = min(point.y for point in perimeter)
    height = max(point.y for point in perimeter) - waist
    rings = []
    for scale, offset in ((1.0, -0.009), (1.0, 0.002), (0.97, thickness * 0.58),
                          (0.92, thickness * 0.88), (0.79, thickness), (0.40, thickness * 1.06)):
        contour = [center + (point - center) * scale for point in perimeter]
        rings.append([(point.x, point.y, shirt_surface(point.x, point.y, facing)
                       + facing * offset * (1 - crown_bias * (1 - (point.y - waist) / height)))
                      for point in contour])
    points, faces = loop_loft(rings)
    return part.mesh(name, points, faces, [material])


def back_stitches(part, m):
    y_values = [-1.139 + i * 0.507 / 42 for i in range(43)]
    cable(part, "Fine recessed seam following the red spine", [(0, y, shirt_surface(0, y) + 0.0007) for y in y_values],
          0.00130, m["tailoring"])
    for side in (-1, 1):
        for y in y_values[::2]:
            x = side * 0.0038
            cable(part, "Twin needle ran along center-back seam", [(x, y - 0.0031, shirt_surface(x, y - 0.0031) + 0.0012),
                                                                    (x, y + 0.0031, shirt_surface(x, y + 0.0031) + 0.0012)],
                  0.00066, m["stitch"], sides=6)
        tailoring = [(side * x, y, shirt_surface(side * x, y) + 0.0012) for x, y in
                     ((0.038, -0.648), (0.069, -0.682), (0.091, -0.733), (0.102, -0.790),
                      (0.106, -0.855), (0.095, -0.918), (0.087, -0.981),
                      (0.087, -1.037), (0.097, -1.094), (0.116, -1.138))]
        cable(part, "Tonal scarfed side panel seam", tailoring, 0.00135, m["tailoring"])
        cable(part, "Raised thread along side panel seam", [(x + side * 0.006, y, shirt_surface(x + side * 0.006, y) + 0.0015)
                                                            for x, y, z in tailoring], 0.00088, m["stitch"], sides=6)


def curved_waist_band(part, m):
    rings = []
    profiles = ((-1.169, 0.005), (-1.167, 0.010), (-1.163, 0.012),
                (-1.133, 0.012), (-1.128, 0.010), (-1.126, 0.004))
    for height, lift in profiles:
        ring = []
        for i in range(64):
            phi = i * tau / 64
            x_axis = sin(phi)
            front = max(0, -cos(phi)) ** 16
            y = height + 0.020 * front
            width, _, _ = torso_section(y)
            x = width * x_axis
            z = shirt_surface(x, y, 1 if cos(phi) >= 0 else -1)
            ring.append((x + lift * x_axis, y, z + lift * cos(phi)))
        rings.append(ring)
    points, faces = loop_loft(rings)
    part.mesh("Shaped gold waist band with bevelled edges", points, faces, [m["gold"]])
    buckle_y = -1.131
    buckle_z = shirt_surface(0, buckle_y, -1) - 0.013
    buckle = [(x, buckle_y + y, buckle_z) for x, y in
              ((-0.043, 0), (-0.034, 0.020), (0, 0.039), (0.034, 0.020),
               (0.043, 0), (0.030, -0.019), (0, -0.037), (-0.030, -0.019))]
    plate(part, "Chevron brass waist clasp", buckle, (0, 0, 0.011), m["gold_edge"], 0.0035, rounded=True)
    mount = (0, buckle_y + 0.002, buckle_z - 0.002)
    dot(part, "Inset dark buckle bezel", mount, (0, 0, -1), 0.022, 0.009, m["rubber"], 24)
    dot(part, "Polished teal buckle stone", (mount[0], mount[1], mount[2] - 0.007),
        (0, 0, -1), 0.014, 0.009, m["belt_lens"], 24)


def torso(part, lower, m):
    fitted_back(part, m)
    back_stitches(part, m)
    for side in (-1, 1):
        guard = [(side * x, y) for x, y in
                 ((0.108, -0.649), (0.147, -0.651), (0.192, -0.674), (0.234, -0.708),
                  (0.244, -0.754), (0.231, -0.802), (0.215, -0.845), (0.202, -0.895),
                  (0.181, -0.952), (0.153, -0.999), (0.135, -0.985), (0.125, -0.953),
                  (0.126, -0.911), (0.139, -0.866), (0.151, -0.814), (0.150, -0.764),
                  (0.135, -0.715), (0.106, -0.675))]
        resin_on_suit(part, "Tapered graphite back armor following shoulder blade", guard, 1,
                      0.028, m["armor"], crown_bias=0.38)
        wrap = (
            (0.092, -0.654, -1.640, 0.059, 0.062, 0.039, 0.007),
            (0.113, -0.641, -1.642, 0.071, 0.079, 0.052, 0.010),
            (0.143, -0.634, -1.642, 0.083, 0.094, 0.063, 0.014),
            (0.174, -0.628, -1.643, 0.088, 0.099, 0.068, 0.015),
            (0.203, -0.621, -1.643, 0.089, 0.106, 0.069, 0.014),
            (0.228, -0.616, -1.644, 0.087, 0.105, 0.070, 0.013),
            (0.249, -0.613, -1.645, 0.082, 0.101, 0.064, 0.009),
            (0.269, -0.612, -1.644, 0.065, 0.077, 0.052, 0.006),
        )
        shoulder_shell(part, "Graphite armor wrap from breastplate to shoulder blade", side, wrap, m["armor"])
    front_outline = [(-0.237, -0.708), (-0.154, -0.660), (-0.078, -0.670), (0, -0.714),
                     (0.078, -0.670), (0.154, -0.660), (0.237, -0.708),
                     (0.238, -0.783), (0.216, -0.852), (0.157, -0.898), (0, -0.934),
                     (-0.157, -0.898), (-0.216, -0.852), (-0.238, -0.783)]
    resin_on_suit(part, "Curved black breastplate over the ribcage", front_outline, -1, 0.027, m["armor"])
    for side in (-1, 1):
        wing = [(side * x, y) for x, y in
                ((0.022, -0.778), (0.075, -0.725), (0.162, -0.694), (0.203, -0.721),
                 (0.221, -0.769), (0.200, -0.818), (0.168, -0.853), (0.081, -0.882),
                 (0.045, -0.868), (0.084, -0.849), (0.152, -0.812), (0.057, -0.829),
                 (0.074, -0.810), (0.174, -0.768), (0.071, -0.793),
                 (0.078, -0.770), (0.164, -0.729), (0.104, -0.747), (0.045, -0.800))]
        resin_on_suit(part, "Sculpted indigo plumage inlay", wing, -1, 0.030, m["indigo"])
    tube(part, "Scarlet fitted high stand collar", [
        ((0, -0.648, -1.637), 0.109, 0.094), ((0, -0.619, -1.633), 0.088, 0.080),
        ((0, -0.590, -1.628), 0.073, 0.068), ((0, -0.564, -1.624), 0.072, 0.063),
        ((0, -0.540, -1.621), 0.076, 0.065),
    ], m["suit"], sides=40, exponent=0.93)
    tube(part, "Narrow black collar binding", [
        ((0, -0.547, -1.621), 0.076, 0.065), ((0, -0.543, -1.621), 0.078, 0.067),
        ((0, -0.535, -1.620), 0.076, 0.065), ((0, -0.530, -1.620), 0.073, 0.063),
    ], m["armor"], sides=40, exponent=0.93)
    curved_waist_band(part, m)
    tube(lower, "Fitted black seat harness over hips", [
        ((0, -1.288, -1.659), 0.169, 0.121), ((0, -1.264, -1.674), 0.206, 0.139),
        ((0, -1.227, -1.676), 0.217, 0.126), ((0, -1.183, -1.653), 0.190, 0.118),
        ((0, -1.151, -1.650), 0.173, 0.109),
    ], m["armor"], sides=40, exponent=0.86)
    for side in (-1, 1):
        tube(lower, "Seated thigh and bent knee", [
            ((side * 0.113, -1.179, -1.605), 0.105, 0.092), ((side * 0.142, -1.188, -1.689), 0.125, 0.099),
            ((side * 0.176, -1.196, -1.855), 0.125, 0.104), ((side * 0.186, -1.207, -2.000), 0.107, 0.099),
            ((side * 0.198, -1.230, -2.120), 0.083, 0.083), ((side * 0.196, -1.293, -2.171), 0.068, 0.070),
        ], m["suit"], exponent=0.84)
        tube(lower, "Tailored black upper-thigh overlap", [
            ((side * 0.112, -1.181, -1.607), 0.111, 0.096), ((side * 0.142, -1.191, -1.689), 0.129, 0.105),
            ((side * 0.161, -1.194, -1.755), 0.130, 0.107), ((side * 0.163, -1.196, -1.764), 0.127, 0.104),
        ], m["armor"], sides=36, exponent=0.84)
        tube(lower, "Seated pilot boot", [
            ((side * 0.197, -1.274, -2.134), 0.079, 0.076), ((side * 0.192, -1.359, -2.153), 0.073, 0.071),
            ((side * 0.183, -1.480, -2.173), 0.059, 0.064), ((side * 0.183, -1.549, -2.230), 0.067, 0.068),
            ((side * 0.184, -1.568, -2.292), 0.063, 0.060),
        ], m["armor"], sides=20, exponent=0.79)
        tube(lower, "Narrow gold knee edging", [
            ((side * 0.197, -1.275, -2.135), 0.080, 0.075), ((side * 0.196, -1.282, -2.139), 0.083, 0.078),
            ((side * 0.196, -1.290, -2.144), 0.082, 0.077), ((side * 0.195, -1.294, -2.144), 0.077, 0.073),
        ], m["gold"], sides=28, exponent=0.82)


def shoulder_shell(part, name, sign, stations, material):
    """Loft a lined saddle around the front and back of the shoulder."""
    rings = []
    for x, crown, center, front, rear, drop, edge in stations:
        contour = []
        for i in range(25):
            angle = -pi * 0.46 + i / 24 * pi * 0.92
            width = rear if angle >= 0 else front
            contour.append((sign * x, crown - drop * (1 - cos(angle)), center + width * sin(angle)))
        lining = [(xx, y - edge, center + (z - center) * 0.985) for xx, y, z in reversed(contour)]
        rings.append(contour + lining)
    points, faces = loop_loft(rings)
    part.mesh(name, points, faces, [material])


def pauldron(part, sign, m):
    stations = (
        (0.216, -0.634, -1.631, 0.028, 0.068, 0.018, 0.006),
        (0.243, -0.618, -1.640, 0.064, 0.094, 0.048, 0.012),
        (0.271, -0.605, -1.644, 0.085, 0.107, 0.067, 0.015),
        (0.305, -0.597, -1.648, 0.100, 0.105, 0.078, 0.016),
        (0.343, -0.601, -1.644, 0.098, 0.102, 0.076, 0.015),
        (0.377, -0.612, -1.637, 0.084, 0.087, 0.061, 0.013),
        (0.399, -0.619, -1.631, 0.063, 0.074, 0.046, 0.011),
        (0.422, -0.615, -1.624, 0.034, 0.042, 0.023, 0.008),
        (0.439, -0.605, -1.617, 0.007, 0.011, 0.005, 0.004),
        (0.443, -0.602, -1.616, 0.003, 0.005, 0.003, 0.002),
    )
    shoulder_shell(part, "Swept graphite shoulder cap molded over the deltoid", sign, stations, m["armor"])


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
    tangent = vector.normalized()
    axis_up = Vector((0, 1, 0)) - tangent * tangent.y
    axis_up.normalize()
    axis_rear = tangent.cross(axis_up) * sign
    muscle = ((-0.125, 0.071, 0.065, -0.003), (-0.045, 0.084, 0.079, 0.002),
              (0.080, 0.090, 0.090, 0.006), (0.19, 0.085, 0.088, 0.012),
              (0.31, 0.082, 0.081, 0.011), (0.43, 0.078, 0.076, 0.006),
              (0.55, 0.074, 0.069, 0.002), (0.65, 0.067, 0.066, -0.001),
              (0.75, 0.061, 0.062, -0.002), (0.81, 0.061, 0.064, 0.000),
              (0.864, 0.058, 0.059, 0.002), (0.903, 0.059, 0.061, 0.002),
              (0.947, 0.057, 0.059, 0.001), (1.035, 0.054, 0.052, 0.004))
    tube(upper, "Red sleeve shaped around deltoid, triceps and elbow", [
        (start + vector * t + axis_rear * profile, w, d) for t, w, d, profile in muscle
    ], m["suit_mid"], sides=40, preferred=(0, 1, 0))
    for lateral, thread in ((0.010, "tailoring"), (0.014, "stitch")):
        cable(upper, "Contoured sleeve topstitch", [
            start + vector * t + axis_rear * (d + profile + 0.001) + axis_up * lateral
            for t, w, d, profile in muscle if t > 0.31
        ],
              0.00090 if thread == "tailoring" else 0.0007, m[thread], sides=7)

    pauldron(upper, sign, m)
    axis = grip - elbow
    elastic_elbow = [(elbow + axis * t + Vector((0, -0.006, 0.008)), w, d) for t, w, d in
                     ((-0.17, 0.031, 0.030), (-0.105, 0.047, 0.047), (-0.038, 0.057, 0.053),
                      (0.035, 0.060, 0.055), (0.087, 0.064, 0.060), (0.138, 0.067, 0.062),
                      (0.182, 0.070, 0.061), (0.230, 0.070, 0.061))]
    tube(fore, "Scarlet stretch sleeve around the bent elbow", elastic_elbow,
         m["suit_mid"], sides=38, exponent=0.90)
    forearm = [(elbow + axis * t, w, d) for t, w, d in
               ((0.147, 0.071, 0.064), (0.178, 0.078, 0.070), (0.21, 0.080, 0.073),
                (0.26, 0.078, 0.071), (0.34, 0.075, 0.068), (0.45, 0.068, 0.062),
                (0.58, 0.060, 0.055), (0.70, 0.051, 0.049), (0.82, 0.044, 0.043), (0.91, 0.041, 0.040))]
    tube(fore, "Anatomical tapered matte black gauntlet", forearm, m["armor"], sides=40, exponent=0.79)

    tangent = axis.normalized()
    outward = Vector((sign * 0.69, 0.20, 0.58))
    outward -= outward.dot(tangent) * tangent
    outward.normalize()
    panel_path = [elbow + axis * t + outward * offset for t, offset in
                  ((0.25, 0.075), (0.28, 0.077), (0.40, 0.071), (0.52, 0.063),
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
    stem_height = grip.y - pivot.y - 0.117
    profile(part, "Compact tapered dark lever shaft", pivot, (0, 1, 0),
            ((0.005, 0.023), (0.023, 0.032), (0.038, 0.037), (0.059, 0.031),
             (stem_height * 0.43, 0.025), (stem_height * 0.67, 0.021),
             (stem_height * 0.84, 0.026), (stem_height * 0.94, 0.031),
             (stem_height, 0.033)), m["dark_alloy"], 26)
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
    build_helmet(head, m, loop_loft=loop_loft, profile=profile, plate=plate)
    parts = [body, lower, head]
    for letter, sign in (("L", -1), ("R", 1)):
        shoulder_position = (sign * 0.305, -0.680, -1.630)
        elbow_position = Vector((sign * 0.455, -0.967, -1.808))
        grip = Vector((sign * 0.600, -0.800, -2.085))
        shoulder = Part(f"Shoulder_{letter}", shoulder_position, spine)
        elbow = Part(f"Elbow_{letter}", elbow_position, shoulder)
        hand = Part(f"Hand_{letter}", grip, elbow)
        lever = Part(f"Lever_{letter}", (sign * 0.600, -1.135, -2.085), root)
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
