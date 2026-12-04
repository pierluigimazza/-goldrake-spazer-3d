"""Build the Vega minidisc. Run with blender -b --python scripts/blender/build_vega.py."""

from array import array
from math import cos, pi, sin, tau
from pathlib import Path
import random

import bpy
from mathutils import Vector


ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "public/models"
SOURCES = ROOT / "assets/blender"
STEPS = 96


def linear(rgb_hex):
    rgb = [int(rgb_hex[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb)


def brushed_image(name, color):
    """Pack a fine directional finish derived from repeatable random grains."""
    size = 128
    rng = random.Random(101)
    rgb = tuple(int(color[i : i + 2], 16) / 255 for i in (0, 2, 4))
    data = array("f")
    for y in range(size):
        grain = 1 + rng.uniform(-0.085, 0.085)
        for x in range(size):
            multiplier = grain + rng.uniform(-0.033, 0.033) + 0.019 * sin(x * tau / size)
            data.extend((*[min(1.0, c * multiplier) for c in rgb], 1.0))
    image = bpy.data.images.new(f"{name} — brushed finish", size, size, alpha=False)
    image.pixels.foreach_set(data)
    image.pack()
    return image


def finish(name, color, metallic, roughness, emission=None, strength=0, coat=0, brush=None):
    material = bpy.data.materials.new(name)
    material.diffuse_color = (*linear(color), 1)
    material.use_nodes = True
    nodes = material.node_tree.nodes
    shader = nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = material.diffuse_color
    shader.inputs["Metallic"].default_value = metallic
    shader.inputs["Roughness"].default_value = roughness
    shader.inputs["Coat Weight"].default_value = coat
    shader.inputs["Coat Roughness"].default_value = 0.14
    if emission:
        shader.inputs["Emission Color"].default_value = (*linear(emission), 1)
        shader.inputs["Emission Strength"].default_value = strength
    if brush:
        image = nodes.new("ShaderNodeTexImage")
        image.image = brush
        material.node_tree.links.new(image.outputs["Color"], shader.inputs["Base Color"])
    return material


def create_mesh(name, vertices, faces, material, uv_coordinates=None, smooth=False):
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(material)
    if uv_coordinates:
        uv_layer = mesh.uv_layers.new(name="UVMap")
        for loop, uv in zip(uv_layer.data, uv_coordinates):
            loop.uv = uv
    elif any(node.type == "TEX_IMAGE" for node in material.node_tree.nodes):
        uv_layer = mesh.uv_layers.new(name="UVMap")
        for loop in mesh.loops:
            x, y, z = vertices[loop.vertex_index]
            uv_layer.data[loop.index].uv = (x * 0.22 + 0.5, (y + z * 0.8) * 0.22 + 0.5)
    for face in mesh.polygons:
        face.use_smooth = smooth
    return obj


def bevel(obj, width, segments=2):
    modifier = obj.modifiers.new("Machined edge", "BEVEL")
    modifier.width = width
    modifier.segments = segments
    modifier.limit_method = "ANGLE"
    modifier.harden_normals = True
    normals = obj.modifiers.new("Weighted surface normals", "WEIGHTED_NORMAL")
    normals.keep_sharp = True
    normals.weight = 45
    return obj


def polar(radius, angle, z):
    return (radius * cos(angle), radius * sin(angle), z)


def lathe(name, profile, material, steps=STEPS):
    vertices = [polar(radius, tau * i / steps, z) for radius, z in profile for i in range(steps)]
    faces, uvs = [], []
    for row in range(len(profile) - 1):
        for i in range(steps):
            next_i = (i + 1) % steps
            faces.append((row * steps + i, row * steps + next_i, (row + 1) * steps + next_i, (row + 1) * steps + i))
            u0, u1 = i / steps, (i + 1) / steps
            v0, v1 = row / (len(profile) - 1), (row + 1) / (len(profile) - 1)
            uvs.extend(((u0, v0), (u1, v0), (u1, v1), (u0, v1)))
    return create_mesh(name, vertices, faces, material, uvs, smooth=True)


def ring(name, radius, z, width, height, material, steps=64):
    half_w = width * 0.5
    half_h = height * 0.5
    edge = min(half_h, half_w) * 0.5
    return lathe(name, [
        (radius - half_w, z - half_h + edge), (radius - half_w + edge, z - half_h),
        (radius + half_w - edge, z - half_h), (radius + half_w, z - half_h + edge),
        (radius + half_w, z + half_h - edge), (radius + half_w - edge, z + half_h),
        (radius - half_w + edge, z + half_h), (radius - half_w, z + half_h - edge),
        (radius - half_w, z - half_h + edge),
    ], material, steps)


def sector(name, start, end, profile, material, steps=6, edge=0.012, bevel_segments=2):
    """Sweep a solid cross-section along a limited angle of the saucer."""
    vertices = []
    for step in range(steps + 1):
        t = step / steps
        angle = start + (end - start) * t
        for radius, z in profile:
            vertices.append(polar(radius, angle, z))
    n = len(profile)
    faces = [tuple(reversed(range(n))), tuple(steps * n + p for p in range(n))]
    for step in range(steps):
        for p in range(n):
            nxt = (p + 1) % n
            faces.append((step * n + p, step * n + nxt, (step + 1) * n + nxt, (step + 1) * n + p))
    signed_area = sum(
        radius * profile[(i + 1) % n][1] - z * profile[(i + 1) % n][0]
        for i, (radius, z) in enumerate(profile)
    )
    if signed_area > 0:
        faces = [tuple(reversed(face)) for face in faces]
    obj = create_mesh(name, vertices, faces, material, smooth=True)
    return bevel(obj, edge, segments=bevel_segments) if edge else obj


def bar(name, radius, angle, z, scale, material, slope=0, edge=0.013):
    bpy.ops.mesh.primitive_cube_add(size=1, location=polar(radius, angle, z))
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    obj.rotation_euler = (0, slope, angle)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(material)
    return bevel(obj, edge, segments=1)


def stud(name, radius, angle, z, size, material):
    bpy.ops.mesh.primitive_cylinder_add(vertices=6, radius=size, depth=size * 0.42, location=polar(radius, angle, z))
    obj = bpy.context.object
    obj.name = name
    obj.rotation_euler.z = angle + pi / 8
    obj.data.materials.append(material)
    return bevel(obj, size * 0.16, segments=1)


def spline(name, points, thickness, material):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 1
    curve.bevel_depth = thickness
    curve.bevel_resolution = 2
    curve.use_fill_caps = True
    spline = curve.splines.new("POLY")
    spline.points.add(len(points) - 1)
    for point, position in zip(spline.points, points):
        point.co = (*position, 1)
    obj = bpy.data.objects.new(name, curve)
    bpy.context.collection.objects.link(obj)
    obj.data.materials.append(material)
    return obj


def bezel_lens(name, position, normal, radius, frame, lamp):
    normal = Vector(normal).normalized()
    origin = Vector(position)
    rotation = normal.to_track_quat("Z", "Y").to_euler()
    bpy.ops.mesh.primitive_cone_add(vertices=10, radius1=radius * 1.03, radius2=radius * 0.79, depth=radius * 0.68, location=origin)
    obj = bpy.context.object
    obj.name = f"{name} bezel"
    obj.rotation_euler = rotation
    obj.data.materials.append(frame)
    bevel(obj, radius * 0.11, segments=1)
    bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=radius * 0.72, depth=radius * 0.14, location=origin + normal * radius * 0.37)
    obj = bpy.context.object
    obj.name = f"{name} optical element"
    obj.rotation_euler = rotation
    obj.data.materials.append(lamp)
    bevel(obj, radius * 0.05, segments=1)


def model_minidisc():
    steel = finish("Anodized titanium", "60777e", 0.72, 0.34, brush=brushed_image("Anodized titanium", "60777e"))
    light_steel = finish("Ceramic armor — storm gray", "adb9b3", 0.54, 0.31, coat=0.24, brush=brushed_image("Ceramic armor", "adb9b3"))
    graphite = finish("Recessed graphite", "26343e", 0.42, 0.46)
    black = finish("Boron heat shield", "131b23", 0.26, 0.54)
    alloy = finish("Heat-yellow alloy", "ac8760", 0.74, 0.35)
    subdued_red = finish("Deep oxide ceramic", "68212c", 0.42, 0.33, coat=0.31)
    glass = finish("Ruby sensor glass", "481221", 0.27, 0.24, coat=0.68)
    red = finish("Red ion vents", "ff4228", 0.24, 0.36, "ff311c", 3.8)
    amber = finish("Amber thruster plasma", "ff8038", 0.08, 0.30, "ff7b32", 4.5)
    warm = finish("Hot core", "ffe0a2", 0.08, 0.26, "ffad65", 5.2)
    mint = finish("Navigation phosphor", "58eeb5", 0.08, 0.32, "70ffcf", 2.9)

    lathe("Main pressure vessel", [
        (0.008, -0.41), (0.44, -0.41), (0.64, -0.42), (0.73, -0.36), (0.89, -0.32),
        (1.22, -0.276), (1.47, -0.226), (1.76, -0.168), (1.99, -0.105), (2.12, -0.056),
        (2.18, -0.038), (2.18, 0.018), (2.12, 0.072), (1.98, 0.126), (1.77, 0.153),
        (1.50, 0.167), (1.23, 0.208), (1.09, 0.268), (0.94, 0.342), (0.72, 0.376), (0.008, 0.376),
    ], steel)
    ring("Layered equatorial shock absorber", 2.12, -0.012, 0.11, 0.131, black)
    ring("Recessed ion chamber", 2.159, -0.022, 0.035, 0.057, subdued_red)
    ring("Outer cold plate", 1.94, 0.099, 0.102, 0.029, graphite)
    ring("Wing attachment collar", 1.11, 0.273, 0.12, 0.053, graphite)
    ring("Top collar locking ring", 0.97, 0.351, 0.094, 0.06, alloy)
    ring("Underside armor collar", 0.82, -0.365, 0.12, 0.091, graphite)
    ring("Underside cold plate", 1.37, -0.233, 0.111, 0.073, graphite)

    for i in range(10):
        angle = tau * i / 10
        wing_material = light_steel if i not in (2, 7) else alloy
        sector(f"Upper armor sector {i + 1:02}", angle - 0.222, angle + 0.222, [
            (1.10, 0.252), (1.52, 0.171), (1.81, 0.156), (2.15, 0.049), (2.24, 0.057),
            (2.26, 0.115), (2.19, 0.164), (1.85, 0.218), (1.53, 0.226), (1.23, 0.293), (1.10, 0.304),
        ], wing_material)
        sector(f"Underside sector {i + 1:02}", angle - 0.215, angle + 0.215, [
            (0.89, -0.313), (0.94, -0.365), (1.52, -0.265), (1.88, -0.205), (2.19, -0.085),
            (2.26, -0.072), (2.26, -0.026), (2.19, 0.008), (1.83, -0.133), (1.36, -0.219),
        ], steel, bevel_segments=1)
        sector(f"Gasket and separator {i + 1:02}", angle + 0.215, angle + 0.411, [
            (1.34, 0.185), (1.64, 0.148), (1.997, 0.067), (2.23, 0.041), (2.27, 0.091),
            (2.22, 0.138), (1.86, 0.166), (1.44, 0.234), (1.34, 0.226),
        ], graphite, bevel_segments=1)
        sector(f"Ion port recess {i + 1:02}", angle - 0.19, angle + 0.19, [
            (2.126, -0.045), (2.213, -0.041), (2.213, 0.026), (2.129, 0.033),
        ], black, steps=6, edge=0.0)
        sector(f"Ion port diffuser {i + 1:02}", angle - 0.154, angle + 0.154, [
            (2.18, -0.019), (2.223, -0.016), (2.226, 0.006), (2.18, 0.008),
        ], red, steps=6, edge=0.0)
        sector(f"Inset intake surround {i + 1:02}", angle - 0.114, angle + 0.114, [
            (1.44, 0.233), (1.54, 0.216), (1.88, 0.206), (1.91, 0.233), (1.81, 0.263),
            (1.56, 0.274), (1.45, 0.277),
        ], graphite, steps=4, edge=0.014)
        for j in range(5):
            r = 1.52 + j * 0.061
            bar("Intake grille blade", r, angle, 0.275 - 0.0038 * j, (0.027, 0.263, 0.027), steel, slope=0.22, edge=0.006)
        for offset in (-0.177, 0.177):
            stud("Upper captive fastener", 1.94, angle + offset, 0.204, 0.028, graphite)
            stud("Root captive fastener", 1.27, angle + offset, 0.295, 0.023, black)
            bar("Ion port divider", 2.226, angle + offset * 0.72, -0.001, (0.033, 0.026, 0.058), graphite, edge=0.006)
        sector("Ion port center filament", angle - 0.082, angle + 0.082, [
            (2.224, -0.008), (2.229, -0.006), (2.229, 0.003), (2.223, 0.003),
        ], warm, steps=4, edge=0.0)
        bezel_lens("Formation lamp", polar(2.24, angle + 0.314, 0.112), polar(1, angle + 0.314, 0.21), 0.035, steel, mint)
        spline("Coolant hose", [
            polar(0.91, angle + 0.295, 0.339), polar(1.07, angle + 0.315, 0.294),
            polar(1.35, angle + 0.315, 0.238), polar(1.55, angle + 0.315, 0.202),
        ], 0.022, alloy)
        sector("Belly radiator fin", angle - 0.038, angle + 0.038, [
            (0.85, -0.356), (0.91, -0.418), (1.25, -0.373), (1.50, -0.283), (1.47, -0.245),
        ], graphite, steps=2, edge=0.012, bevel_segments=1)

    lathe("Sensor dome structure", [
        (0.008, 0.357), (0.79, 0.357), (0.875, 0.381), (0.89, 0.419), (0.852, 0.501),
        (0.778, 0.601), (0.708, 0.650), (0.588, 0.712), (0.45, 0.750), (0.29, 0.767),
        (0.16, 0.769), (0.008, 0.769),
    ], glass)
    ring("Canopy base pressure seal", 0.85, 0.425, 0.11, 0.069, graphite)
    ring("Canopy weld rim", 0.92, 0.383, 0.057, 0.038, steel)
    ring("Canopy crown antenna seal", 0.31, 0.771, 0.087, 0.036, graphite, steps=56)
    lathe("Armored radar crown", [
        (0.008, 0.776), (0.31, 0.776), (0.293, 0.802), (0.211, 0.821),
        (0.134, 0.831), (0.008, 0.831),
    ], light_steel, steps=56)
    bezel_lens("Crown navigation beacon", (0, 0, 0.831), (0, 0, 1), 0.091, subdued_red, red)
    for i in range(10):
        angle = tau * (i + 0.5) / 10
        sector(f"Sensor canopy glazing {i + 1:02}", angle - 0.219, angle + 0.219, [
            (0.33, 0.746), (0.49, 0.729), (0.65, 0.682), (0.77, 0.599), (0.831, 0.511),
            (0.843, 0.478), (0.862, 0.484), (0.852, 0.523), (0.793, 0.618), (0.67, 0.702),
            (0.505, 0.750), (0.33, 0.770),
        ], subdued_red, edge=0.012)
        sector("Canopy frame rib", angle + 0.223, angle + 0.268, [
            (0.34, 0.766), (0.55, 0.732), (0.71, 0.674), (0.816, 0.585), (0.882, 0.466),
            (0.876, 0.433), (0.919, 0.436), (0.918, 0.484), (0.849, 0.613), (0.738, 0.703),
            (0.563, 0.754), (0.34, 0.789),
        ], graphite, steps=2, edge=0.012)
        bezel_lens("Forward sensor", polar(0.850, angle, 0.523), polar(1, angle, 0.38), 0.069, graphite, red)
        bezel_lens("Telemetry diode", polar(0.954, angle, 0.351), polar(1, angle, 0.49), 0.031, alloy, mint)

    lathe("Central drive nozzle", [
        (0.165, -0.510), (0.29, -0.499), (0.40, -0.553), (0.493, -0.557), (0.548, -0.523),
        (0.593, -0.465), (0.72, -0.407), (0.72, -0.366), (0.008, -0.366),
    ], graphite)
    ring("Drive nozzle refractory lip", 0.485, -0.545, 0.085, 0.043, alloy, steps=64)
    ring("Drive nozzle plasma ring", 0.423, -0.553, 0.058, 0.014, amber, steps=64)
    lathe("Central drive luminous well", [
        (0.004, -0.554), (0.156, -0.554), (0.205, -0.539), (0.283, -0.523),
        (0.344, -0.526), (0.352, -0.493), (0.004, -0.493),
    ], red, steps=64)
    ring("Drive secondary ion ring", 0.285, -0.534, 0.036, 0.016, warm, steps=64)
    for i in range(8):
        angle = tau * i / 8
        bezel_lens("Lateral attitude nozzle", polar(0.689, angle, -0.427), polar(0.61, angle, -1), 0.086, alloy, amber)


def apply_modifiers_and_join():
    objects = list(bpy.context.scene.objects)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        bpy.context.view_layer.objects.active = obj
        obj.select_set(True)
        if obj.type == "CURVE":
            bpy.ops.object.convert(target="MESH")
        for modifier in list(obj.modifiers):
            bpy.ops.object.modifier_apply(modifier=modifier.name)
        obj.select_set(False)
    bpy.ops.object.select_all(action="SELECT")
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.join()
    model = bpy.context.object
    model.name = "VegaMinidisc"
    model.data.name = "Vega — Minidisc LOD 0"


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    MODELS.mkdir(parents=True, exist_ok=True)
    SOURCES.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    model_minidisc()
    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.wm.save_as_mainfile(filepath=str(SOURCES / "vega.blend"), compress=True)
    apply_modifiers_and_join()
    bpy.ops.export_scene.gltf(filepath=str(MODELS / "vega.glb"), export_format="GLB")


if __name__ == "__main__":
    main()
