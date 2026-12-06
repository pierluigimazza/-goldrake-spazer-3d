"""Shape and finishes of Actarus's helmet, in glTF coordinates around its neck joint."""

from math import copysign, cos, exp, pi, sin, tau

import numpy as np
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

from actarus_surfaces import (
    brushed_alloy, coordinates, normal_from_height, pack_finish, periodic_noise, tinted_map,
)


def helmet_materials(finish):
    rng = np.random.default_rng(1286)
    u, v = coordinates(224)
    enamel_flow = periodic_noise(rng, u, v, 11, 12)
    enamel_grain = periodic_noise(rng, u, v, 51, 49)
    enamel = pack_finish(
        "Actarus honey-yellow enamel",
        0.378 + 0.014 * enamel_flow + 0.012 * enamel_grain,
        normal_from_height(0.20 * enamel_flow + 0.27 * enamel_grain, 0.19),
        tinted_map((0.962, 0.652, 0.020), 0.014 * enamel_flow + 0.006 * enamel_grain),
    )
    red_flow = periodic_noise(rng, u, v, 7, 12)
    red_peel = periodic_noise(rng, u, v, 73, 71)
    red = pack_finish(
        "Actarus two-stage vermilion lacquer",
        0.348 + 0.057 * red_flow + 0.037 * red_peel,
        normal_from_height(0.39 * red_peel + 0.11 * red_flow, 0.81),
        tinted_map((0.784, 0.069, 0.116), 0.024 * red_flow + 0.009 * red_peel, red_bias=0.36),
    )
    green_film = exp(-1) + 0.63 * np.exp(-((v - 0.35) / 0.35)**2 - ((u - 0.49) / 0.47)**2)
    optical_grain = periodic_noise(rng, u, v, 10, 11)
    visor = pack_finish(
        "Actarus green visor laminate",
        0.205 + 0.012 * optical_grain,
        normal_from_height(optical_grain, 0.012),
        np.stack((0.012 + 0.010 * green_film, 0.037 + 0.239 * green_film,
                  0.027 + 0.128 * green_film), axis=-1),
    )
    finishes = {
        "helmet_shell": finish("Actarus · satin passivated titanium shell", "777c82", 0.42, metal=0.47, coat=0.095,
                               texture=brushed_alloy("Actarus directional titanium", (0.464, 0.484, 0.507), 0.417, 801),
                               normal_strength=0.26),
        "helmet_joint": finish("Actarus · recessed gray helmet joints", "62676b", 0.53, metal=0.36),
        "helmet_mount": finish("Actarus · machined satin ear surrounds", "929697", 0.37, metal=0.62, coat=0.11),
        "helmet_ear": finish("Actarus · dark titanium ear discs", "696b6b", 0.44, metal=0.45),
        "helmet_trim": finish("Actarus · visor and ear seals", "191c1b", 0.58),
        "helmet_red": finish("Actarus · vermilion fin lacquer", "c8101d", 0.35, metal=0.06, coat=0.115,
                             texture=red, normal_strength=0.23),
        "helmet_yellow": finish("Actarus · warm yellow molded face shield", "f5a605", 0.38, metal=0.02, coat=0.075,
                                texture=enamel, normal_strength=0.12),
        "helmet_visor": finish("Actarus · deep green optical laminate", "044d2b", 0.21, metal=0.08, coat=0.42,
                               texture=visor, normal_strength=0.025),
    }
    for name in ("helmet_shell", "helmet_red", "helmet_yellow"):
        nodes = finishes[name].node_tree.nodes
        nodes.get("Principled BSDF").inputs["Specular IOR Level"].default_value = 0.28
    return finishes


# Height, half width, depth in front of the ear axis, depth behind it, center offset.
# The narrowed neck and turned-out bottom are part of the continuous main shell.
SHELL = (
    (-0.173, 0.076, 0.066, 0.105, 0.019),
    (-0.167, 0.081, 0.071, 0.107, 0.017),
    (-0.158, 0.077, 0.075, 0.100, 0.015),
    (-0.144, 0.073, 0.084, 0.086, 0.012),
    (-0.126, 0.075, 0.093, 0.081, 0.010),
    (-0.102, 0.087, 0.107, 0.088, 0.007),
    (-0.077, 0.101, 0.119, 0.104, 0.006),
    (-0.043, 0.114, 0.129, 0.123, 0.005),
    (-0.007, 0.120, 0.134, 0.133, 0.004),
    ( 0.028, 0.121, 0.131, 0.133, 0.004),
    ( 0.061, 0.116, 0.121, 0.126, 0.004),
    ( 0.090, 0.104, 0.108, 0.112, 0.006),
    ( 0.114, 0.086, 0.089, 0.094, 0.009),
    ( 0.134, 0.066, 0.069, 0.073, 0.011),
    ( 0.150, 0.044, 0.046, 0.049, 0.012),
    ( 0.159, 0.024, 0.027, 0.028, 0.012),
    ( 0.163, 0.005, 0.006, 0.006, 0.012),
)


def shell_section(height):
    """Interpolate the measured sections with continuous section slopes."""
    i = next((i for i in range(len(SHELL) - 1) if height <= SHELL[i + 1][0]), len(SHELL) - 2)
    a, b = SHELL[i:i + 2]
    pre, post = SHELL[max(i - 1, 0)], SHELL[min(i + 2, len(SHELL) - 1)]
    interval = b[0] - a[0]
    t = max(0, min(1, (height - a[0]) / interval))
    result = []
    for channel in range(1, len(a)):
        tangent_a = (b[channel] - pre[channel]) * interval / (b[0] - pre[0])
        tangent_b = (post[channel] - a[channel]) * interval / (post[0] - a[0])
        result.append((2*t**3 - 3*t**2 + 1) * a[channel] + (t**3 - 2*t**2 + t) * tangent_a
                      + (-2*t**3 + 3*t**2) * b[channel] + (t**3 - t**2) * tangent_b)
    return result


def shell_point(height, angle, lift=0):
    width, forward, aft, center = shell_section(height)
    s, c = sin(angle), cos(angle)
    depth = aft if c >= 0 else forward
    shell_x = (width + lift) * copysign(abs(s)**0.94, s)
    shell_z = center + (depth + lift) * copysign(abs(c)**0.89, c)
    rise = 0.021 * max(0, min(1, (-height - 0.067) / 0.092))
    lifted_edge = rise * (0.68 * max(0, -c) + abs(s)**1.5)
    return Vector((shell_x, height + lifted_edge, shell_z))


def pressure_shell(mesh, m, loop_loft):
    angles = [-pi + tau * i / 112 for i in range(112)]
    levels = sorted({row[0] for row in SHELL} |
                    {(SHELL[0][0] + (SHELL[-1][0] - SHELL[0][0]) * i / 59) for i in range(1, 59)})
    rings = [[shell_point(height, angle) for angle in angles] for height in levels]
    uv = [(0.5 + angle * 0.449, 0.5 + height * 8.3) for height in levels for angle in angles]
    vertices, faces = loop_loft(rings)
    mesh("Continuous silver-gray dome and turned-out nape", vertices, faces, [m["helmet_shell"]], uv=uv)


def traced_joint(mesh, name, path, material, width):
    """Draw a shallow molded seam following the dome, with tapered ends."""
    ticks = []
    points = [Vector((0.118 * angle, height)) for angle, height in path]
    for a, b in zip(points, points[1:]):
        ticks.extend(a.lerp(b, i / 7) for i in range(7))
    ticks.append(points[-1])
    vertices, faces = [], []
    for i, point in enumerate(ticks):
        tangent = (ticks[min(i + 1, len(ticks) - 1)] - ticks[max(0, i - 1)]).normalized()
        across = Vector((-tangent.y, tangent.x))
        taper = 0.28 + 0.72 * sin(pi * i / (len(ticks) - 1))**0.52
        for side in (-1, 1):
            x, y = point + across * (taper * width * side * 0.5)
            vertices.append(shell_point(y, x / 0.118, 0.00072))
        if i:
            j = i * 2
            faces.append((j - 2, j - 1, j + 1, j))
    mesh(name, vertices, faces, [material])


ANGULAR_METRIC = 0.125


def panel_point(point, offset):
    angle, height = point.x / ANGULAR_METRIC, point.y
    position = shell_point(height, pi - angle)
    outward = Vector((sin(angle), 0, -cos(angle)))
    center = max(0, 1 - abs(angle) / 0.95)
    brow = 0.017 * center**1.25 * exp(-((height - 0.048) / 0.094)**2)
    keel = 0.015 * center**1.75 * exp(-((height + 0.130) / 0.062)**2)
    cheeks = 0.008 * exp(-((abs(angle) - 0.82) / 0.39)**2 - ((height + 0.050) / 0.091)**2)
    return position + outward * (offset + brow + keel + cheeks)


def contour(half, rounding):
    """Round the vertex tips selectively while keeping the brow, visor and chin angular."""
    shape = [*half, *((-angle, y) for angle, y in reversed(half[1:-1]))]
    corners = [Vector((angle * ANGULAR_METRIC, height)) for angle, height in shape]
    points = []
    for i, corner in enumerate(corners):
        previous, following = corners[i - 1], corners[(i + 1) % len(corners)]
        amount = rounding * (0.42 if abs(corner.x) < 0.0001 else 1)
        start, end = corner.lerp(previous, amount), corner.lerp(following, amount)
        points.extend(start * (1 - t)**2 + corner * 2 * t * (1 - t) + end * t**2
                      for t in (0, 0.25, 0.50, 0.75, 1))
    return points


def is_inside(point, shape):
    inside = False
    for a, b in zip(shape, (*shape[1:], shape[0])):
        if (a.y > point.y) != (b.y > point.y) and point.x < (b.x - a.x) * (point.y - a.y) / (b.y - a.y) + a.x:
            inside = not inside
    return inside


def scaled(boundary, center, size):
    return [center + (point - center) * size for point in boundary]


def screen_panel(mesh, outline, aperture, center, material):
    """Make one yellow mask with a beveled cutout and enclosed contour walls."""
    origin = Vector((0, -0.025))
    outer_face = scaled(outline, origin, 0.982)
    inner_face = scaled(aperture, center, 1.034)
    samples = outer_face + inner_face
    constraints = []
    start = 0
    for boundary in (outer_face, inner_face):
        constraints.extend((start + i, start + (i + 1) % len(boundary)) for i in range(len(boundary)))
        start += len(boundary)
    for i in range(-23, 24):
        for j in range(-21, 21):
            sample = Vector((i * 0.009, j * 0.009))
            if is_inside(sample, outer_face) and not is_inside(sample, inner_face):
                samples.append(sample)

    coordinates_2d, _, candidates, original, *_ = delaunay_2d_cdt(samples, constraints, [], 0, 1e-6, True)
    faces = []
    for face in candidates:
        centroid = sum((coordinates_2d[i] for i in face), Vector((0, 0))) / len(face)
        if is_inside(centroid, outer_face) and not is_inside(centroid, inner_face):
            faces.append(tuple(face))
    count = len(coordinates_2d)
    points = [panel_point(point, 0.016) for point in coordinates_2d]
    points += [panel_point(point, -0.005) for point in coordinates_2d]
    faces += [tuple(i + count for i in reversed(face)) for face in faces]
    uv = [(0.5 + p.x / 0.42, 0.5 + p.y / 0.34) for p in coordinates_2d] * 2
    lookup = {source: result for result, entries in enumerate(original) for source in entries}

    start = 0
    for boundary in (outline, aperture):
        size = len(boundary)
        front = [lookup[i] for i in range(start, start + size)]
        for lift in (0.013, 0.009):
            back = list(range(len(points), len(points) + size))
            points.extend(panel_point(point, lift) for point in boundary)
            uv.extend((0.5 + p.x / 0.42, 0.5 + p.y / 0.34) for p in boundary)
            faces.extend((front[i - 1], front[i], back[i], back[i - 1]) for i in range(size))
            front = back
        back = [lookup[i] + count for i in range(start, start + size)]
        faces.extend((front[i - 1], front[i], back[i], back[i - 1]) for i in range(size))
        start += size
    mesh("Yellow face shield with sculpted brow, cheek and pointed chin", points, faces, [material], uv=uv)


def optical_insert(mesh, name, aperture, center, layers, material, loop_loft):
    rings, uv = [], []
    for size, offset in layers:
        path = scaled(aperture, center, size)
        rings.append([panel_point(point, offset) for point in path])
        uv.extend((0.5 + point.x / 0.296, 0.5 + (point.y - center.y) / 0.122) for point in path)
    points, faces = loop_loft(rings)
    mesh(name, points, faces, [material], uv=uv)


def faceplate(mesh, m, loop_loft):
    outline = contour(((0, 0.138), (0.27, 0.132), (0.58, 0.119), (0.88, 0.100),
                       (1.13, 0.081), (1.36, 0.058), (1.55, 0.020), (1.61, -0.025),
                       (1.58, -0.055), (1.40, -0.092), (1.15, -0.117), (0.80, -0.140),
                       (0.46, -0.156), (0.22, -0.164), (0, -0.168)), 0.24)
    aperture = contour(((0, -0.027), (0.26, -0.020), (0.53, -0.009), (0.81, 0.006),
                         (1.04, 0.021), (1.19, 0.028), (1.24, 0.005), (1.25, -0.022),
                         (1.21, -0.048), (1.09, -0.075), (0.91, -0.084), (0.68, -0.090),
                         (0.43, -0.094), (0.21, -0.098), (0, -0.102)), 0.28)
    center = Vector((0, -0.047))
    screen_panel(mesh, outline, aperture, center, m["helmet_yellow"])
    optical_insert(mesh, "Recessed perimeter around the eye opening", aperture, center,
                   ((1.03, -0.002), (1.025, 0.0062), (0.983, 0.0080),
                    (0.94, 0.006), (0.62, 0.005), (0.045, 0.005)), m["helmet_trim"], loop_loft)
    optical_insert(mesh, "Tall curved emerald visor", aperture, center,
                   ((0.979, 0.003), (0.974, 0.0069), (0.95, 0.0081), (0.90, 0.0099),
                    (0.78, 0.0118), (0.63, 0.0132), (0.43, 0.0142), (0.24, 0.0146),
                    (0.10, 0.0148), (0.018, 0.0149)), m["helmet_visor"], loop_loft)


def crown_crest(mesh, material, loop_loft):
    """Thin red sail with an overhanging rear tip and a sharp forward sweep."""
    sections = (
        (0.032, 0.187, 0.189, 0.0007), (0.040, 0.175, 0.190, 0.0017),
        (0.050, 0.152, 0.191, 0.0034), (0.062, 0.134, 0.191, 0.0052),
        (0.073, 0.121, 0.190, 0.0068), (0.090, 0.108, 0.185, 0.0075),
        (0.111, 0.092, 0.176, 0.0083), (0.131, 0.076, 0.165, 0.0088),
        (0.151, 0.049, 0.149, 0.0085), (0.169, 0.038, 0.131, 0.0079),
        (0.186, 0.033, 0.112, 0.0071), (0.201, 0.025, 0.090, 0.0061),
        (0.215, 0.014, 0.061, 0.0046), (0.226, 0.002, 0.031, 0.0032),
        (0.233, -0.012, 0.008, 0.0019), (0.237, -0.022, -0.018, 0.0008),
    )
    rings = []
    for height, leading, trailing, thickness in sections:
        ring = []
        for i in range(44):
            phi = i * tau / 44
            chord = (1 - cos(phi)) * 0.5
            width = thickness * copysign(abs(sin(phi))**0.60, sin(phi))
            ring.append(Vector((width, height, leading + (trailing - leading) * chord)))
        rings.append(ring)
    vertices, faces = loop_loft(rings)
    mesh("Long swept vermilion crown", vertices, faces, [material])


def temple_unit(part, m, side, profile, plate):
    center = part.origin + Vector((side * 0.116, -0.048, 0.023))
    axis = Vector((side, 0.012, 0.065)).normalized()
    profile(part, "Low profile seal behind temple pivot", center, axis,
            ((-0.007, 0.035), (0, 0.040), (0.005, 0.040), (0.010, 0.037)), m["helmet_trim"], 40)
    profile(part, "Machined stepped temple bezel", center, axis,
            ((0.004, 0.034), (0.008, 0.036), (0.013, 0.036), (0.016, 0.033),
             (0.017, 0.030), (0.019, 0.027)), m["helmet_mount"], 44)
    profile(part, "Flat satin gray temple disc", center, axis,
            ((0.017, 0.030), (0.018, 0.030), (0.020, 0.028), (0.021, 0.023)), m["helmet_ear"], 44)
    points = [part.origin + Vector((side * x, height, z)) for x, height, z in
              ((0.118, -0.073, 0.034), (0.119, -0.046, 0.020), (0.120, -0.024, 0.059),
               (0.115, 0.014, 0.079), (0.108, 0.056, 0.100), (0.099, 0.103, 0.126),
               (0.097, 0.101, 0.133), (0.107, 0.049, 0.128), (0.118, -0.030, 0.111),
               (0.122, -0.063, 0.092), (0.119, -0.075, 0.056))]
    plate(part, "Upright swept red temple fin", points, (-side * 0.009, 0, 0),
          m["helmet_red"], bevel=0.0022, rounded=True)


def build_helmet(part, m, *, loop_loft, profile, plate):
    def mesh(name, vertices, faces, materials, **kwargs):
        return part.mesh(name, [part.origin + vertex for vertex in vertices], faces, materials, **kwargs)

    pressure_shell(mesh, m, loop_loft)
    faceplate(mesh, m, loop_loft)
    crown_crest(mesh, m["helmet_red"], loop_loft)
    traced_joint(mesh, "Continuous recessed seam around the rear neck",
                 ((-1.42, -0.058), (-1.35, -0.092), (-1.25, -0.129), (-1.11, -0.148),
                  (-0.88, -0.155), (-0.48, -0.156), (0, -0.156), (0.48, -0.156),
                  (0.88, -0.155), (1.11, -0.148), (1.25, -0.129), (1.35, -0.092),
                  (1.42, -0.058)), m["helmet_joint"], 0.0015)
    for side in (-1, 1):
        traced_joint(mesh, "Fine pressed temple detail",
                     [(side * angle, height) for angle, height in
                      ((2.67, 0.135), (2.43, 0.118), (2.19, 0.100), (1.99, 0.077))],
                     m["helmet_joint"], 0.0015)
        temple_unit(part, m, side, profile, plate)
