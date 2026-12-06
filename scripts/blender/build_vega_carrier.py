"""Model, texture and export the Vega carrier.

Run with Blender 4.3+: blender -b --python scripts/blender/build_vega_carrier.py
The coordinate helpers use glTF conventions: +Y up, +Z toward the launch bays.
"""

import argparse
from collections import defaultdict
from math import cos, pi, sin, tau
from pathlib import Path
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from actarus_surfaces import coordinates, image_from_map, normal_from_height, periodic_noise


ROOT = Path(__file__).resolve().parents[2]
RADIUS = 12.0
BAYS = {"Bay_L": (-4.2, -2.14, 10.7), "Bay_R": (4.2, -2.14, 10.7)}
UP = Vector((0, 1, 0))

BODY = (
    (0.0, 2.96, -2.51), (2.1, 2.95, -2.50), (4.4, 2.8, -2.36), (6.6, 2.46, -2.07),
    (8.5, 1.96, -1.72), (10.08, 1.42, -1.29), (11.24, 0.92, -0.93),
    (11.8, 0.57, -0.60), (12.0, 0.19, -0.23),
)


def gltf_point(coords):
    x, y, z = coords
    return (x, -z, y)


def linear(red, green, blue):
    return tuple(value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4
                 for value in (red, green, blue))


def color(hex_rgb):
    return tuple(int(hex_rgb[i:i + 2], 16) / 255 for i in (0, 2, 4))


def material(name, hex_rgb, metal, rough, *, albedo=None, maps=None, coat=0.1, emission=None):
    base = (*linear(*color(hex_rgb)), 1.0)
    result = bpy.data.materials.new(name)
    result.use_nodes = True
    result.diffuse_color = base
    tree = result.node_tree
    shader = tree.nodes.get("Principled BSDF")
    shader.inputs["Base Color"].default_value = base
    shader.inputs["Metallic"].default_value = metal
    shader.inputs["Roughness"].default_value = rough
    shader.inputs["Coat Weight"].default_value = coat
    shader.inputs["Coat Roughness"].default_value = 0.34
    if albedo:
        node = tree.nodes.new("ShaderNodeTexImage")
        node.image = albedo
        tree.links.new(node.outputs["Color"], shader.inputs["Base Color"])
    if maps:
        roughness, normal = maps
        low = tree.nodes.new("ShaderNodeTexImage")
        low.image = roughness
        tree.links.new(low.outputs["Color"], shader.inputs["Roughness"])
        high = tree.nodes.new("ShaderNodeTexImage")
        high.image = normal
        normal_node = tree.nodes.new("ShaderNodeNormalMap")
        normal_node.inputs["Strength"].default_value = 0.53
        tree.links.new(high.outputs["Color"], normal_node.inputs["Color"])
        tree.links.new(normal_node.outputs["Normal"], shader.inputs["Normal"])
    if emission:
        tint, strength = emission
        shader.inputs["Emission Color"].default_value = (*linear(*color(tint)), 1)
        shader.inputs["Emission Strength"].default_value = strength
    return result


def make_finishes():
    u, v = coordinates(512)
    rng = np.random.default_rng(4130)
    gx = np.mod(u * 4 + 0.5 * (np.floor(v * 4) % 2), 1)
    gy = np.mod(v * 4, 1)
    border = np.minimum.reduce((gx, 1 - gx, gy, 1 - gy))
    joint = np.exp(-(border / 0.013)**2)
    bevel = np.exp(-((border - 0.024) / 0.017)**2)
    corner = np.minimum.reduce((np.hypot(gx - .095, gy - .10), np.hypot(gx - .905, gy - .10),
                                np.hypot(gx - .095, gy - .90), np.hypot(gx - .905, gy - .90)))
    fastener = np.exp(-(corner / .027)**2)
    socket = np.exp(-((corner - .034) / .008)**2)
    panel_border = np.minimum(np.minimum(abs(gx - .27), abs(gx - .73)),
                              np.minimum(abs(gy - .22), abs(gy - .78)))
    inset = np.exp(-(panel_border / .012)**2) * (gx > .255) * (gx < .745) * (gy > .203) * (gy < .797)
    vent_x = np.mod(gx * 25, 1)
    micro_vents = (gx > .43) * (gx < .665) * (gy > .29) * (gy < .375) * (vent_x < .47)
    cloudy = periodic_noise(rng, u, v, 14, 13)
    machining = periodic_noise(rng, u, v, 25, 193) * 0.26
    chips = np.zeros_like(u)
    for _ in range(130):
        pos, row = rng.integers(0, chips.shape[0], size=2)
        extent = rng.integers(3, 10)
        chips[row, pos:min(chips.shape[1], pos + extent)] = rng.uniform(.14, .8)
    relief = .08 * cloudy + .10 * machining - .55 * joint + .13 * bevel - .21 * inset - .23 * micro_vents
    relief += .22 * fastener - .10 * socket + .11 * chips
    rough = image_from_map("Vega stamped laminate · microroughness",
                           .37 + .15 * joint + .09 * inset + .043 * cloudy + .044 * machining - .105 * chips)
    normal = image_from_map("Vega stamped laminate · relief normals", normal_from_height(relief, 1.60))
    maps = (rough, normal)

    def alloy(name, hex_rgb, metal, mask_scale=1.0):
        details = (.035 * cloudy + .017 * machining - .115 * joint + .043 * bevel - .058 * inset
                   + .034 * fastener - .043 * socket - .08 * micro_vents + .071 * chips)
        pixels = np.asarray(color(hex_rgb)) + mask_scale * details[..., None] * np.array((1., .68, .92))
        albedo = image_from_map(f"{name} · machined panel albedo", pixels, srgb=True)
        return material(name, hex_rgb, metal, .37, albedo=albedo, maps=maps, coat=.20)

    return {
        "pink": alloy("Vega orchid enamel", "AE579E", .51),
        "panel": alloy("Vega satin ceramic armor", "C46BB3", .44),
        "belly": alloy("Vega deep-magenta ventral alloy", "904577", .51),
        "violet": alloy("Vega midnight-indigo radial fins", "3A376C", .61, .75),
        "alloy": alloy("Vega brushed titanium", "9AA8B3", .65, .49),
        "black": material("Vega light-absorbing cavity", "0A0910", .14, .68, coat=0),
        "graphite": material("Vega graphite mechanical frame", "292037", .62, .40),
        "fastener": material("Vega flush titanium hardware", "626079", .67, .32),
        "optic": material("Vega dark jade optics", "12665F", .31, .26, emission=("2DA99A", .28)),
        "cyan": material("Vega teal running lights", "24A9AE", .14, .29, emission=("59EADC", 2.2)),
        "amber": material("Vega bay amber guides", "E48C3A", .23, .29, emission=("FFBA59", 2.8)),
    }


class MeshBatch:
    def __init__(self):
        self.vertices = []
        self.faces = []
        self.uv = []
        self.smooth = []

    def add(self, vertices, faces, *, uv=None, smooth=False):
        if uv is None:
            uv = [(0.081 * x + 0.103 * y, 0.091 * z + 0.071 * y) for x, y, z in vertices]
        start = len(self.vertices)
        self.vertices.extend(gltf_point(point) for point in vertices)
        self.uv.extend(uv)
        self.faces.extend(tuple(start + i for i in face) for face in faces)
        self.smooth.extend([smooth] * len(faces))

    def make_object(self, name, finish, collection):
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.vertices, [], self.faces)
        mesh.materials.append(finish)
        for polygon, smooth in zip(mesh.polygons, self.smooth):
            polygon.use_smooth = smooth
        # The closed pieces set their exterior normals consistently even when mirrored.
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        bm.to_mesh(mesh)
        bm.free()
        layer = mesh.uv_layers.new(name="UVMap")
        for loop in mesh.loops:
            layer.data[loop.index].uv = self.uv[loop.vertex_index]
        mesh.update()
        obj = bpy.data.objects.new(name, mesh)
        collection.objects.link(obj)
        return obj


def loft(batch, rings, *, smooth=False, closed=True, cap=False, uv=None, reverse=False):
    """Connect ordered rings. Closed rings can be sealed independently at their ends."""
    size = len(rings[0])
    faces = []
    for row in range(len(rings) - 1):
        for i in range(size if closed else size - 1):
            j = (i + 1) % size
            faces.append((row * size + i, row * size + j, (row + 1) * size + j, (row + 1) * size + i))
    if cap:
        faces.insert(0, tuple(reversed(range(size))))
        faces.append(tuple((len(rings) - 1) * size + i for i in range(size)))
    if reverse:
        faces = [tuple(reversed(face)) for face in faces]
    batch.add([point for ring in rings for point in ring], faces, uv=uv, smooth=smooth)


def radial(angle):
    return Vector((sin(angle), 0, cos(angle)))


def around(angle):
    return Vector((cos(angle), 0, -sin(angle)))


def polar(radius, angle, height):
    return radial(angle) * radius + UP * height


def body_surface(radius, upper):
    column = 1 if upper else 2
    for i, (start, end) in enumerate(zip(BODY, BODY[1:])):
        if radius <= end[0]:
            before = BODY[max(i - 1, 0)]
            after = BODY[min(i + 2, len(BODY) - 1)]
            width = end[0] - start[0]
            t = (radius - start[0]) / width
            a = (end[column] - before[column]) / (end[0] - before[0])
            b = (after[column] - start[column]) / (after[0] - start[0])
            return ((2 * t**3 - 3 * t**2 + 1) * start[column] + (t**3 - 2 * t**2 + t) * width * a
                    + (-2 * t**3 + 3 * t**2) * end[column] + (t**3 - t**2) * width * b)
    return BODY[-1][column]


def build_hull(batches):
    angles = [tau * i / 128 for i in range(128)]
    for upper in (True, False):
        radii = [0.02] + [RADIUS * i / 32 for i in range(1, 33)]
        rings = [[polar(radius, a, body_surface(radius, upper)) for a in angles] for radius in radii]
        loft(batches["pink" if upper else "belly"], rings, smooth=True, cap=True, reverse=not upper)
    lip = [(11.88, 0.34), (11.96, 0.23), (12.055, 0.12), (12.08, -0.02),
           (12.03, -0.17), (11.96, -0.26), (11.88, -0.33)]
    loft(batches["violet"], [[polar(r, a, y) for a in angles] for r, y in lip], smooth=True)
    for upper, key in [(True, "panel"), (False, "pink")]:
        side = 1 if upper else -1
        for radius, span in [(3.2, .08), (5.24, .085), (10.68, .09), (11.33, .05)]:
            rings = [[polar(r, a, body_surface(r, upper) + side * y) for a in angles]
                     for r, y in [(radius - span, .011), (radius - span * .58, .048), (radius + span, .022)]]
            loft(batches["violet"], rings, smooth=True, reverse=not upper)
        # One armored petal per rib bay; retain thin strips of the underlying layer between them.
        for panel in range(32):
            a = tau * panel / 32
            r_sequence = [3.44, 3.65, 4.31, 5.13, 5.40, 6.26, 7.18, 8.19, 9.16, 10.0, 10.37]
            gaps = [.047, .010, .010, .010, .010, .010, .010, .010, .010, .012, .032]
            rings = []
            for r, inset in zip(r_sequence, gaps):
                angle_sequence = [a + inset + (tau / 32 - 2 * inset) * i / 4 for i in range(5)]
                lift = .02 if r in (r_sequence[0], r_sequence[-1]) else .094 + .055 * sin(pi * (r - 3.4) / 7.0)
                heights = [body_surface(r, upper) + side * (lift + .018 * (1 if i == 2 else 0))
                           for i in range(5)]
                rings.append([polar(r, angle, y) for angle, y in zip(angle_sequence, heights)])
            material_key = key if panel % 5 in (0, 2) else ("pink" if upper else "belly")
            loft(batches[material_key], rings, closed=False, smooth=True, reverse=not upper)
        # A double row of relief ribs shows the circular architecture from the cockpit.
        for index in range(176):
            angle = tau * index / 176
            r = 10.94
            y = body_surface(r, upper) + side * .06
            box(batches["graphite"], polar(r, angle, y), around(angle), UP, radial(angle),
                .065, .048, .13)
        for index in range(32):
            angle = tau * (index + .5) / 32
            r = 5.35
            profile(batches["fastener"], polar(r, angle, body_surface(r, upper)),
                    UP * side, [(0, .11), (.094, .13), (.142, .11)], 12)


def box(batch, center, horizontal, vertical, forward, hx, hy, hz):
    vertices = [center + horizontal * (x * hx) + vertical * (y * hy) + forward * (z * hz)
                for z in (-1, 1) for y in (-1, 1) for x in (-1, 1)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    batch.add(vertices, faces)


def profile(batch, center, axis, sections, count=32):
    axis = Vector(axis).normalized()
    reference = Vector((1, 0, 0)) if abs(axis.x) < .75 else Vector((0, 0, 1))
    u = reference.cross(axis).normalized()
    v = axis.cross(u)
    rings = [[center + axis * height + radius * (cos(tau * i / count) * u + sin(tau * i / count) * v)
              for i in range(count)] for height, radius in sections]
    loft(batch, rings, smooth=True, cap=True)


def ellipse(center, u, v, width, height, count, square=1.0):
    return [center + u * width * signed_power(cos(tau * i / count), square)
            + v * height * signed_power(sin(tau * i / count), square) for i in range(count)]


def signed_power(value, exponent):
    return (1 if value >= 0 else -1) * abs(value)**exponent


def vents(batches):
    for index in range(36):
        angle = tau * index / 36
        if index % 9 == 0:
            width, height = .84, .39
        else:
            width, height = .42 if index % 3 else .48, .234
        center = polar(11.98, angle, -.005)
        forward = radial(angle)
        right = around(angle)
        wraps = [(0., 1.16), (.17, 1.05), (.18, .91), (.12, .80)]
        loft(batches["graphite"], [ellipse(center + forward * depth, right, UP, width * s, height * s, 28)
                                  for depth, s in wraps], smooth=True)
        disk = ellipse(center + forward * .126, right, UP, width * .81, height * .81, 28)
        batches["black"].add(disk, [tuple(range(28))])
        if index % 3 == 0:
            lens = ellipse(center + forward * .131 + UP * (.043 if index % 9 else .075),
                           right, UP, width * .74, height * .34, 24)
            batches["optic"].add(lens, [tuple(range(24))])
        r = 11.67
        for y in (body_surface(r, True) + .11, body_surface(r, False) - .11):
            small = polar(r, angle, y)
            box(batches["cyan" if index % 4 == 0 else "graphite"], small,
                right, UP, forward, .146, .041, .067)


def fins(batches):
    for base in (tau * .115, tau * .385, tau * .615, tau * .885):
        for upper in (True, False):
            side = 1 if upper else -1
            shape = [
                (1.55, .28, .15, .02), (2.85, .39, .17, .01), (4.80, .48, .21, -.012),
                (7.4, .60, .27, -.022), (9.5, .76, .27, -.052), (11.1, .95, .38, -.078),
                (12.2, 1.13, .34, -.113), (13.38, .82, .21, -.163), (14.26, .38, .113, -.214),
                (14.72, .019, .025, -.252),
            ]
            rings = []
            for radius, width, height, bend in shape:
                angle = base + bend * (1 if base <= pi else -1)
                seam = body_surface(min(11.7, radius), upper)
                center = polar(radius, angle, seam + side * (.09 + .24 * max(0, radius - 11.0)))
                rings.append(ellipse(center, around(angle), UP, width, height, 14, square=.67))
            loft(batches["violet"], rings, smooth=True, cap=True)
            for radius in [4.72, 6.36, 8.13, 9.68, 11.0, 11.9, 12.65, 13.23]:
                angle = base - .1 * max(0, radius - 4.6) / 9.2 * (1 if base <= pi else -1)
                seam = body_surface(min(11.7, radius), upper)
                offset = .30 + .18 * max(0, radius - 10.4)
                center = polar(radius, angle, seam + side * offset)
                box(batches["fastener"], center, around(angle), UP, radial(angle),
                    .30 + .045 * (radius - 4.75), .038, .054)
            for r, bend, thickness in ((11.8, .10, .35), (12.2, .113, .34), (12.63, .132, .30), (13.1, .152, .24)):
                a = base - bend * (1 if base <= pi else -1)
                y = body_surface(11.7, upper) + side * (.09 + .24 * (r - 11) + thickness)
                box(batches["cyan"], polar(r, a, y), around(a), UP, radial(a),
                    .092, .04, .13)


def launch_bays(batches):
    for index, (_, coords) in enumerate(BAYS.items()):
        mouth = Vector(coords)
        side = -1 if index == 0 else 1
        forward = Vector((.21 * side, -.12, 1)).normalized()
        right = UP.cross(forward).normalized()
        vertical = forward.cross(right)

        def ring(depth, width, height, lift=0):
            return ellipse(mouth + forward * depth + UP * lift, right, vertical, width, height, 36, square=.49)

        # A wedge blending into the ventral armor, with the opening left uncapped.
        outline = [ring(-3.12, 1.24, .46, .71), ring(-2.08, 2.09, .76, .48),
                   ring(-.58, 2.04, .80, .09), ring(-.18, 1.85, .67), ring(0, 1.71, .58)]
        loft(batches["belly"], outline, smooth=True)
        loft(batches["fastener"], [ring(-.14, 1.85, .66), ring(0, 1.71, .585),
                                   ring(.036, 1.61, .511), ring(-.01, 1.52, .47)], smooth=True)
        loft(batches["graphite"], [ring(-.01, 1.52, .47), ring(-.39, 1.48, .42),
                                   ring(-1.28, 1.38, .36)], smooth=True)
        batches["black"].add(ring(-.35, 1.495, .423), [tuple(range(36))])
        for sign in (-1, 1):
            for i in range(9):
                x = right * (-1.30 + .326 * i)
                center = mouth + x + vertical * (sign * .476) + forward * .012
                box(batches["amber"], center, right, vertical, forward, .090, .035, .043)
            for i in range(3):
                center = mouth + right * (sign * 1.48) + vertical * (i * .24 - .24) + forward * .044
                box(batches["cyan"], center, right, vertical, forward, .030, .047, .032)
            for i in range(5):
                center = mouth + right * (sign * (1.83 + .023 * i)) + vertical * (i * .16 - .32) - forward * .21
                profile(batches["fastener"], center, forward, [(0, .071), (.035, .080), (.05, .074)], 10)


def aerial(batches):
    for sign, origin in [(1, 2.85), (-1, -2.42)]:
        axis = UP * sign
        base = UP * origin
        profile(batches["graphite"], base, axis, [
            (-.08, 2.16), (.03, 2.23), (.22, 2.14), (.50, 1.86), (.56, 1.71),
            (.68, 1.61), (.78, 1.42), (.85, 1.30)], 48)
        profile(batches["violet"], base, axis, [(.12, 2.18), (.23, 2.14), (.39, 1.99), (.47, 1.87)], 48)
        for index in range(28):
            angle = tau * index / 28
            center = base + UP * (sign * .27) + radial(angle) * 2.11
            box(batches["fastener"], center, around(angle), UP, radial(angle), .122, .078, .07)
            if index % 4 == 0:
                box(batches["cyan"], center + radial(angle) * .082, around(angle), UP, radial(angle), .076, .023, .013)
        profile(batches["alloy"], base, axis, [
            (.60, 1.28), (.76, 1.31), (.88, 1.25), (1.04, 1.10), (1.42, .94),
            (1.71, .83), (2.12, .77), (2.22, .76), (2.30, .67)], 64)
        for height, radius in [(1.02, 1.10), (1.46, .933), (1.83, .822), (2.11, .775)]:
            profile(batches["fastener"], base, axis, [(height - .025, radius), (height, radius + .035),
                                                       (height + .028, radius + .015)], 48)
        sphere = base + axis * 2.55
        profile(batches["pink"], sphere, axis, [
            (-.56, .26), (-.50, .61), (-.34, .85), (-.15, .96), (.09, 1.00), (.34, .90),
            (.50, .72), (.59, .47), (.63, .18), (.64, .02)], 64)
        for sector in range(5):
            angle = tau * sector / 5
            silver = []
            for rise, radius, width in ((.56, .48, .50), (.53, .64, .54), (.44, .80, .56),
                                        (.32, .91, .54), (.19, .985, .48), (.06, 1.014, .38), (-.04, 1.0, .22)):
                silver.append([sphere + radial(angle - width + 2 * width * i / 8) * (radius + .022)
                               + axis * (rise - .034 * sin(pi * i / 8)) for i in range(9)])
            loft(batches["alloy"], silver, smooth=True, closed=False, reverse=sign > 0)
            pin = sphere + radial(angle) * .72 + axis * .29
            direction = (radial(angle) * .85 + axis * (.42 if sector % 2 else .65)).normalized()
            profile(batches["graphite"], pin, direction, [(0, .155), (.22, .16), (.41, .085), (.95, .060), (1.16, .051)], 16)
            profile(batches["fastener"], pin, direction, [(.64, .087), (.71, .095), (.76, .077)], 14)
            profile(batches["cyan"], pin, direction, [(1.11, .057), (1.18, .087), (1.24, .045)], 12)
        top = sphere + axis * .58
        profile(batches["violet"], top, axis, [(0, .14), (.18, .13), (.28, .082), (.82, .068), (1.03, .061)], 20)
        profile(batches["amber"], top, axis, [(.98, .063), (1.05, .096), (1.12, .049)], 14)


def studio_setup(scene, underside):
    def aim(obj, point):
        obj.rotation_euler = (Vector(gltf_point(point)) - obj.location).to_track_quat("-Z", "Y").to_euler()

    def area(name, xyz, tint, energy, size):
        lamp = bpy.data.lights.new(name, "AREA")
        lamp.energy = energy
        lamp.color = tint
        lamp.size = size
        obj = bpy.data.objects.new(name, lamp)
        scene.collection.objects.link(obj)
        obj.location = gltf_point(xyz)
        aim(obj, (0, 0, 0))

    area("Large lavender key", (4, 20, 17), (0.94, .82, 1), 6800, 21)
    area("Turquoise prow fill", (-17, 5, 23), (.58, .75, .95), 4400, 18)
    area("Hot rose rim", (15, 11, -16), (1, .61, .70), 5700, 15)
    area("Ventral illumination", (8, -15, 12), (.77, .70, 1), 4600, 17)
    world = bpy.data.worlds.new("Blue charcoal hangar")
    world.use_nodes = True
    backdrop = world.node_tree.nodes.get("Background")
    backdrop.inputs["Color"].default_value = (.085, .10, .145, 1)
    backdrop.inputs["Strength"].default_value = .58
    scene.world = world
    camera = bpy.data.objects.new("Carrier study camera", bpy.data.cameras.new("Carrier study camera"))
    scene.collection.objects.link(camera)
    camera.location = gltf_point((21, -11 if underside else 11.8, 32))
    camera.data.type = "ORTHO"
    camera.data.ortho_scale = 32
    aim(camera, (0, -.2, 0))
    scene.camera = camera
    scene.render.engine = "CYCLES"
    scene.cycles.samples = 32
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 1120
    scene.render.resolution_y = 840
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = "Khronos PBR Neutral"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--preview", type=Path)
    parser.add_argument("--underside", action="store_true")
    parser.add_argument("--draft-dir", type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else [])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    batches = defaultdict(MeshBatch)
    finishes = make_finishes()
    build_hull(batches)
    vents(batches)
    fins(batches)
    launch_bays(batches)
    aerial(batches)
    scene = bpy.context.scene
    fleet = bpy.data.collections.new("VEGA carrier · flight asset")
    scene.collection.children.link(fleet)
    root = bpy.data.objects.new("VegaCarrier", None)
    root["Front"] = "glTF +Z"
    fleet.objects.link(root)
    objects = [root]
    for key, batch in batches.items():
        name = finishes[key].name
        obj = batch.make_object(name, finishes[key], fleet)
        obj.parent = root
        objects.append(obj)
    for name, position in BAYS.items():
        marker = bpy.data.objects.new(name, None)
        marker.empty_display_type = "ARROWS"
        marker.empty_display_size = 1.0
        marker.location = gltf_point(position)
        fleet.objects.link(marker)
        marker.parent = root
        objects.append(marker)

    source_dir = args.draft_dir if args.draft_dir else ROOT / "assets/blender"
    model_dir = args.draft_dir if args.draft_dir else ROOT / "public/models"
    for target in (source_dir, model_dir):
        target.mkdir(parents=True, exist_ok=True)
    studio_setup(scene, args.underside)
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = root
    bpy.ops.wm.save_as_mainfile(filepath=str(source_dir.resolve() / "vega-carrier.blend"), compress=True)
    bpy.ops.export_scene.gltf(
        filepath=str(model_dir.resolve() / "vega-carrier.glb"), export_format="GLB",
        use_selection=True, export_animations=False, export_lights=False, export_cameras=False,
    )
    if args.preview:
        args.preview.parent.mkdir(parents=True, exist_ok=True)
        scene.render.filepath = str(args.preview.resolve())
        bpy.ops.render.render(write_still=True)


if __name__ == "__main__":
    main()
