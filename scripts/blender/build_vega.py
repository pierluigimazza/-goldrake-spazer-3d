"""Build the reference-based Vega minidisc with Blender 4.3 or later.

Run: blender -b --python scripts/blender/build_vega.py
Blender -Y is the bow. glTF exports the bow toward +Z with +Y up.
"""

from math import atan, cos, pi, radians, sin, sqrt, tau
from pathlib import Path
import sys

import bmesh
import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vega_armor import Finish, SurfaceAtlas


ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "public/models"
SOURCES = ROOT / "assets/blender"
RADIUS = 1.48
COLOR_SPLIT_SLOPE = 0.26
CIRCULAR_JOINTS = (0.32, 0.83)
JOINT_ANGLES = tuple(radians(angle) for angle in (-149, -44, 44, 149))


def make_finishes():
    return SurfaceAtlas("Vega A", {
        "green": Finish("358779", 0.39, 0.39, "shell"),
        "violet": Finish("613579", 0.39, 0.41, "shell"),
        "green_lower": Finish("205348", 0.44, 0.52, "shell"),
        "violet_lower": Finish("392758", 0.44, 0.52, "shell"),
        "green_joint": Finish("164c41", 0.52, 0.46),
        "violet_joint": Finish("3a214d", 0.52, 0.46),
        "yellow": Finish("dccc46", 0.35, 0.27, "foil"),
        "vent_bevel": Finish("205047", 0.36, 0.64),
        "vent": Finish("101f24", 0.58, 0.36),
        "pin": Finish("86a3a0", 0.34, 0.75),
        "nav": Finish("72ccc0", 0.22, 0.30, emission="64b9b1"),
        "drive": Finish("5f409f", 0.36, 0.43, emission="6550ae"),
    })


def make_mesh(name, coordinates, faces, materials, indices=None, projection="XY"):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([tuple(component * RADIUS for component in point) for point in coordinates], [], faces)
    for mat in materials:
        mesh.materials.append(mat)
    if indices:
        for face, mat in zip(mesh.polygons, indices):
            face.material_index = mat
    topology = bmesh.new()
    topology.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(topology, faces=list(topology.faces))
    topology.to_mesh(mesh)
    topology.free()
    uv = mesh.uv_layers.new(name="UVMap")
    second_axis = 1 if projection == "XY" else 2
    for loop in mesh.loops:
        point = mesh.vertices[loop.vertex_index].co / RADIUS
        first = point.x if projection == "XY" else point.y
        uv.data[loop.index].uv = (first * 0.30 + 0.5, point[second_axis] * 0.30 + 0.5)
    for face in mesh.polygons:
        face.use_smooth = True
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    return obj


def polar(radius, angle):
    return radius * sin(angle), -radius * cos(angle)


def sharp_distance(angle, center):
    return abs((angle - center + pi) % tau - pi)


def lens_top(radius):
    return 0.006 + 0.154 * sqrt(max(0, 1 - radius * radius))


def ramp(distance, width):
    return max(0, 1 - distance / width)


def top_surface(radius, angle):
    round_joints = sum(0.0026 * ramp(abs(radius - joint), 0.0040) for joint in CIRCULAR_JOINTS)
    radial_joint = max(ramp(sharp_distance(angle, joint), 0.0042) for joint in JOINT_ANGLES)
    radial_depth = 0.00225 * radial_joint if 0.32 < radius < 0.83 else 0
    return lens_top(radius) - round_joints - radial_depth


def make_hull(materials):
    """Model the single rounded lens with true shallow incisions in the upper shell."""
    boundary = pi / 2 + atan(COLOR_SPLIT_SLOPE)
    angle_samples = {tau * i / 88 for i in range(88)}
    angle_samples.update((boundary, tau - boundary))
    for center in JOINT_ANGLES:
        for offset in (-0.0042, -0.0022, 0, 0.0022, 0.0042):
            angle_samples.add((center + offset) % tau)
    angles = sorted(angle_samples)
    radial_samples = {sin(i * pi / 56) for i in range(1, 28)}
    under = [(r, "bottom", -0.018 - 0.116 * sqrt(1 - r * r)) for r in sorted(radial_samples)]
    for center in CIRCULAR_JOINTS:
        radial_samples.update(center + offset for offset in (-0.004, -0.0019, 0, 0.0019, 0.004))
    lip = [(0.99986, "bottom", -0.020), (1.0, "lip", -0.0105), (0.99994, "top", 0.003)]
    top = [(radius, "top", None) for radius in sorted(radial_samples, reverse=True)]
    rings = under + lip + top
    vertices = [(0, 0, -0.134)]
    for radius, level, height in rings:
        for angle in angles:
            x, y = polar(radius, angle)
            z = top_surface(radius, angle) if height is None else height
            vertices.append((x, y, z))
    cap_index = len(vertices)
    vertices.append((0, 0, 0.160))

    names = ("green", "violet", "green_lower", "violet_lower", "green_joint", "violet_joint")
    faces, indices = [], []
    count = len(angles)

    def mat_index(mid_angle, level, radius):
        x, y = polar(1, mid_angle)
        rear = int(y > COLOR_SPLIT_SLOPE * abs(x))
        if level != "top":
            return 2 + rear
        ring = any(abs(radius - joint) < 0.00195 for joint in CIRCULAR_JOINTS)
        radial = 0.32 < radius < 0.83 and any(sharp_distance(mid_angle, joint) < 0.0022 for joint in JOINT_ANGLES)
        return 4 + rear if ring or radial else rear

    for j in range(count):
        next_j = (j + 1) % count
        next_angle = angles[next_j] if next_j else tau
        center = (angles[j] + next_angle) / 2
        faces.append((0, 1 + next_j, 1 + j))
        indices.append(mat_index(center, "bottom", 0))
        for row, (ring_a, ring_b) in enumerate(zip(rings, rings[1:])):
            base = 1 + row * count
            radius = (ring_a[0] + ring_b[0]) / 2
            faces.append((base + j, base + next_j, base + count + next_j, base + count + j))
            level = ring_b[1] if ring_b[1] == "top" and ring_b[0] < 0.9999 else ring_a[1]
            indices.append(mat_index(center, level, radius))
        base = 1 + (len(rings) - 1) * count
        faces.append((base + j, base + next_j, cap_index))
        indices.append(mat_index(center, "top", 0))

    return make_mesh("Continuous green and violet lens hull", vertices, faces, [materials[name] for name in names], indices)


def close_loft(rings, end_point=None):
    """Generate sealed cross-sections for the flight control surfaces and vents."""
    count = len(rings[0])
    verts = [point for ring in rings for point in ring]
    faces = [tuple(reversed(range(count)))]
    for row in range(len(rings) - 1):
        offset = row * count
        for i in range(count):
            j = (i + 1) % count
            faces.append((offset + i, offset + j, offset + count + j, offset + count + i))
    base = (len(rings) - 1) * count
    if end_point:
        end = len(verts)
        verts.append(end_point)
        faces.extend((base + i, base + (i + 1) % count, end) for i in range(count))
    else:
        faces.append(tuple(base + i for i in range(count)))
    return verts, faces


def sink_vent(hull, name, angle, materials):
    """Cut a shaped black vent pocket into the physical lens, above its underside."""
    x, y = polar(0.922, angle)
    axis = angle + (0.31 if angle > 0 else -0.31)
    dx, dy = polar(1, axis)
    side_x, side_y = -dy, dx
    layers = ((0.60, -0.035), (0.77, -0.033), (0.86, -0.027), (0.91, -0.013), (1.0, 0.003), (1.0, 0.07))
    steps = 20
    rings = []
    for scale, depth in layers:
        cross_section = []
        for i in range(steps):
            phi = i * tau / steps
            along = 0.052 * scale * cos(phi)
            across = 0.0220 * scale * sin(phi) * (0.90 + 0.18 * cos(phi))
            px = x + along * dx + across * side_x
            py = y + along * dy + across * side_y
            height = lens_top(sqrt(px * px + py * py))
            cross_section.append((px, py, height + depth))
        rings.append(cross_section)
    vertices, faces = close_loft(rings)
    indices = [0] + [int(layer >= 3) for layer in range(len(layers) - 1) for _ in range(steps)] + [1]
    cutter = make_mesh(name, vertices, faces, [materials["vent"], materials["vent_bevel"]], indices)
    modifier = hull.modifiers.new(name, "BOOLEAN")
    modifier.operation = "DIFFERENCE"
    modifier.solver = "EXACT"
    modifier.material_mode = "TRANSFER"
    modifier.object = cutter
    cutter.display_type = "WIRE"
    cutter.hide_set(True)
    cutter.hide_render = True
    return cutter


def wing(name, stations, end_point, direction, material):
    """Loft a tapered airfoil with a rounded nose and a thin trailing edge."""
    profile = ((0, 0), (0.055, 0.42), (0.17, 0.84), (0.34, 1.0), (0.59, 0.80), (0.80, 0.43), (0.96, 0.11),
               (1, 0), (0.90, -0.10), (0.68, -0.31), (0.44, -0.44), (0.20, -0.49), (0.07, -0.32))
    rings = []
    for x, leading, trailing, height, thickness in stations:
        rings.append([(direction * x, leading + (trailing - leading) * chord, height + thickness * offset)
                      for chord, offset in profile])
    x, y, z = end_point
    vertices, faces = close_loft(rings, (direction * x, y, z))
    return make_mesh(name, vertices, faces, [material])


def center_foil(name, stations, material, end_point=None):
    section = ((0, -0.54), (0.065, -0.90), (0.34, -1.0), (0.70, -0.80), (0.946, -0.47), (1.0, 0),
               (0.946, 0.47), (0.70, 0.80), (0.34, 1.0), (0.065, 0.90), (0, 0.54))
    rings = [[(offset * width, y, bottom + (top - bottom) * height) for height, offset in section]
             for y, bottom, top, width in stations]
    vertices, faces = close_loft(rings, end_point)
    return make_mesh(name, vertices, faces, [material], projection="YZ")


def engravings(materials):
    """Seat a few flush, dark fasteners beside the two machined circular joints."""
    for radius, angles in ((0.305, (-66, -22, 22, 66)), (0.818, (-84, -50, 50, 84))):
        for angle in angles:
            direction = radians(angle)
            x, y = polar(radius, direction)
            rings = []
            for size, depth in ((0.0066, -0.007), (0.0066, 0.0007), (0.0045, 0.0014)):
                ring = []
                for i in range(10):
                    px = x + size * cos(i * tau / 10)
                    py = y + size * sin(i * tau / 10)
                    ring.append((px, py, lens_top(sqrt(px * px + py * py)) + depth))
                rings.append(ring)
            vertices, faces = close_loft(rings)
            make_mesh("Flush retaining pin", vertices, faces, [materials["pin"]])


def flight_lights(materials):
    """Seat flush position lights and a recessed array along the stern lip."""
    for angle in (-107, -98, 98, 107):
        x, y = polar(0.934, radians(angle))
        rings = [[(x + cos(i * tau / 12) * radius, y + sin(i * tau / 12) * radius,
                   lens_top(0.934) + lift) for i in range(12)]
                 for radius, lift in ((0.016, -0.005), (0.012, 0.003), (0.009, 0.005))]
        vertices, faces = close_loft(rings)
        make_mesh("Teal inboard position lamp", vertices, faces, [materials["nav"]])

    for angle in (150, 165, 180, 195, 210):
        x, y = polar(0.966, radians(angle))
        across_x, across_y = -y / 0.966, x / 0.966
        rings = []
        for size, depth in ((1.0, -0.006), (0.83, 0.001), (0.63, 0.006)):
            ring = []
            for i in range(14):
                phi = i * tau / 14
                span = 0.043 * size * cos(phi)
                ring.append((x + across_x * span, y + across_y * span,
                             -0.040 + depth + 0.015 * size * sin(phi)))
            rings.append(ring)
        vertices, faces = close_loft(rings)
        indices = [0] * 15 + [1] * 15
        make_mesh("Ventral plasma slot with machined edge", vertices, faces,
                  [materials["vent_bevel"], materials["drive"]], indices)


def make_minidisc(materials):
    hull = make_hull(materials)
    cutters = [sink_vent(hull, f"Intake well {index:02}", radians(angle), materials)
               for index, angle in enumerate((-93, -69, -44, -20, 20, 44, 69, 93), 1)]

    main_wing = ((0.850, -0.270, 0.273, -0.024, 0.031),
                 (0.972, -0.231, 0.304, -0.023, 0.028),
                 (1.087, -0.132, 0.325, -0.012, 0.022),
                 (1.264, 0.086, 0.379, 0.004, 0.013),
                 (1.466, 0.333, 0.420, 0.011, 0.004),
                 (1.510, 0.399, 0.430, 0.011, 0.002))
    tailplanes = ((0.013, 0.772, 1.055, 0.263, 0.023),
                  (0.119, 0.824, 1.077, 0.266, 0.020),
                  (0.264, 0.939, 1.118, 0.271, 0.013),
                  (0.419, 1.068, 1.163, 0.277, 0.007),
                  (0.502, 1.156, 1.181, 0.281, 0.002))
    for side, sign in (("port", -1), ("starboard", 1)):
        wing(f"Yellow swept main wing · {side}", main_wing, (1.53, 0.434, 0.011), sign, materials["yellow"])
        wing(f"Yellow tailplane · {side}", tailplanes, (0.527, 1.185, 0.282), sign, materials["yellow"])

    y_positions = (-0.997, -0.984, -0.947, -0.865, -0.748, -0.597, -0.405, -0.23, -0.055, 0.19, 0.35)
    keel = []
    for index, y in enumerate(y_positions):
        dome = lens_top(abs(y))
        width = 0.008 + min(index, 6) * 0.0021
        height = 0.009 + min(index, 6) * 0.0029
        keel.append((y, dome - 0.010, dome + height, width))
    center_foil("Longitudinal green keel", keel, materials["green"])
    dorsal = ((-0.177, 0.143, 0.174, 0.019), (0.02, 0.147, 0.192, 0.022),
              (0.197, 0.142, 0.237, 0.024), (0.385, 0.132, 0.340, 0.028),
              (0.598, 0.106, 0.463, 0.031), (0.817, 0.064, 0.558, 0.031),
              (0.970, 0.018, 0.600, 0.029), (1.014, -0.008, 0.605, 0.026),
              (1.031, -0.022, 0.593, 0.023), (1.052, -0.034, 0.528, 0.021),
              (1.079, -0.034, 0.333, 0.019), (1.102, -0.031, 0.133, 0.012),
              (1.124, -0.018, 0.018, 0.006))
    center_foil("Swept green dorsal tail", dorsal, materials["green"], (1.130, -0.002, 0))
    engravings(materials)
    flight_lights(materials)
    return hull, cutters


def export_model(hull, cutters, atlas):
    bpy.context.view_layer.objects.active = hull
    hull.select_set(True)
    for modifier in list(hull.modifiers):
        bpy.ops.object.modifier_apply(modifier=modifier.name)
    for cutter in cutters:
        bpy.data.objects.remove(cutter, do_unlink=True)
    bpy.ops.object.select_all(action="SELECT")
    bpy.context.view_layer.objects.active = hull
    bpy.ops.object.join()
    hull.name = "VegaMinidisc"
    hull.data.name = "Vega minidisc — airframe"
    atlas.consolidate(hull)
    bpy.ops.export_scene.gltf(filepath=str(MODELS / "vega.glb"), export_format="GLB")


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    MODELS.mkdir(parents=True, exist_ok=True)
    SOURCES.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    atlas = make_finishes()
    hull, cutters = make_minidisc(atlas.slots)
    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.wm.save_as_mainfile(filepath=str(SOURCES / "vega.blend"), compress=True)
    export_model(hull, cutters, atlas)


if __name__ == "__main__":
    main()
