"""Build the Spacer's standalone seat module and export its gameplay assemblies.

Run Blender 4.3+ from the repository root:
    blender --background --python-exit-code 1 --python scripts/blender/build_pilot_pod.py
Add ``-- --preview /absolute/path.png`` for a render with the seated Actarus asset.
Seat and control mounts share the seated pilot's geometry, with Blender forward +Y.
"""

import argparse
from math import pi
from pathlib import Path
import sys

import bpy
from mathutils import Vector
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from actarus_surfaces import coordinates, image_from_map, normal_from_height, periodic_noise, tinted_map
from build_cockpit import (
    Face, MeshBuffer, ROOT, bolt, buffer, louver, material_slots, octagon, parts,
    pbr, print_label, rgb, round_profile, trapezoid,
)


BASE = 'PodBase'
BACK = 'PodBack'
LEVER_PIVOT = (0.600, 2.085, -1.135)


def anodized_finish(name, roughness, seed):
    """Keep machining in the reflection and use only faint wear in the pigment."""
    rng = np.random.default_rng(seed)
    u, v = coordinates(224)
    rolled_grain = periodic_noise(rng, u, v, 7, 94)
    cut_grain = periodic_noise(rng, u, v, 31, 83)
    substrate = periodic_noise(rng, u, v, 7, 8)
    patina = periodic_noise(rng, u, v, 15, 17)
    pores = periodic_noise(rng, u, v, 119, 105)

    scratches = np.zeros_like(u)
    for _ in range(45):
        x, y = rng.uniform(0, 1, 2)
        length = rng.uniform(0.018, 0.092)
        width = rng.uniform(0.0014, 0.0035)
        horizontal = (u - x + 0.5) % 1 - 0.5
        vertical = (v - y + 0.5) % 1 - 0.5 - horizontal * rng.uniform(-0.15, 0.15)
        scratches += rng.uniform(0.18, 0.55) * np.exp(-(horizontal / length) ** 2 - (vertical / width) ** 2)
    np.clip(scratches, 0, 1, out=scratches)

    machining = 0.50 * rolled_grain + 0.34 * cut_grain + 0.16 * pores
    rough = roughness + 0.086 * substrate + 0.037 * patina + 0.038 * machining + 0.13 * scratches
    height = 0.56 * machining + 0.13 * patina - 0.44 * scratches
    pigment = 0.053 * substrate + 0.024 * patina + 0.025 * machining + 0.083 * scratches
    return (
        image_from_map(f'{name} · roughness', rough),
        image_from_map(f'{name} · micro normal', normal_from_height(height, 0.77)),
        pigment,
    )


def upholstery_finish():
    rng = np.random.default_rng(2160)
    u, v = coordinates(160)
    twist = periodic_noise(rng, u, v, 14, 14)
    grain = periodic_noise(rng, u, v, 57, 45)
    warp = (0.5 + 0.5 * np.cos(2 * pi * (21 * u + 0.086 * twist))) ** 2
    weft = (0.5 + 0.5 * np.cos(2 * pi * (19 * v - 0.091 * twist))) ** 2
    cross = 0.5 + 0.5 * np.cos(2 * pi * (10.5 * u - 9.5 * v))
    cord = warp * cross + weft * (1 - cross)
    pile = 0.89 * cord + grain * 0.11
    name = 'Pod graphite ballistic textile'
    return (
        image_from_map(f'{name} · roughness', 0.79 - 0.094 * pile + 0.033 * grain),
        image_from_map(f'{name} · micro normal', normal_from_height(pile, 0.76)),
        0.031 * (pile - 0.4) + 0.018 * grain + 0.017 * twist,
    )


def coated_material(name, color, metallic, roughness, coat, finish, *, warmth=0.0, relief=0.62):
    rough_map, normal_map, tint = finish
    albedo = image_from_map(f'{name} · albedo', tinted_map(rgb(color), tint, red_bias=warmth), srgb=True)
    return pbr(name, color, metallic, roughness, coat, texture=albedo, roughness_map=rough_map,
               normal_map=normal_map, normal_strength=relief)


def pod_palette():
    blue = anodized_finish('Pod machined blue alloy', 0.39, 5214)
    bronze = anodized_finish('Pod sanded bronze anodization', 0.36, 5216)
    cloth = upholstery_finish()
    coated_material('Pod azure enamel', '326C96', 0.52, 0.39, 0.23, blue)
    coated_material('Pod blue lip', '6D9AB5', 0.70, 0.36, 0.20, blue, relief=0.49)
    coated_material('Pod indigo shell', '244769', 0.52, 0.43, 0.16, blue, relief=0.52)
    coated_material('Pod graphite padding', '282F38', 0.04, 0.77, 0, cloth, relief=0.78)
    pbr('Pod padding welt', '3B4652', 0.05, 0.69, normal_map=cloth[1], normal_strength=0.32)
    pbr('Pod black gasket', '111A23', 0.03, 0.76)
    coated_material('Pod golden yellow', 'C79334', 0.69, 0.36, 0.21, bronze, warmth=0.14)
    coated_material('Pod gold edge', 'E0AD56', 0.73, 0.34, 0.18, bronze, warmth=0.12, relief=0.45)
    pbr('Pod ochre joint', '74532A', 0.54, 0.48, 0.13)
    pbr('Pod dark lens', '101C26', 0.19, 0.24, 0.51)
    pbr('Pod honey guide', '916220', 0.19, 0.34, emission='FFCB58', strength=1.6)
    pbr('Gunmetal', '283743', 0.63, 0.43, roughness_map=blue[0], normal_map=blue[1], normal_strength=0.55)
    pbr('Carbon ceramic', '242830', 0.12, 0.61)
    pbr('Recess', '0B1119', 0.14, 0.63)
    pbr('Brushed alloy', '718999', 0.81, 0.38, roughness_map=blue[0], normal_map=blue[1], normal_strength=0.42)
    pbr('Copper fastener', 'AA8250', 0.77, 0.36, roughness_map=bronze[0])
    pbr('Ivory markings', 'ACC9D1', 0.14, 0.49)
    pbr('Amber paint', 'C98B38', 0.33, 0.49)
    pbr('Amber indicator', 'AC5720', 0.20, 0.33, emission='FFAF53', strength=1.55)
    pbr('Cyan aperture', '176070', 0.24, 0.44, emission='43B8CC', strength=0.65)


def loft(zone, sections, seam_materials, cap_material):
    """Join shaped cross-sections with panel strips and a closed body at each end."""
    size = len(sections[0])
    centerline = [sum((Vector(vertex) for vertex in section), Vector((0, 0, 0))) / size
                  for section in sections]
    stations = [0.0]
    for previous, following in zip(centerline, centerline[1:]):
        stations.append(stations[-1] + (following - previous).length * 2.25)
    for row in range(len(sections) - 1):
        previous, following = sections[row:row + 2]
        for edge in range(size):
            end = (edge + 1) % size
            panel = [previous[edge], previous[end], following[end], following[edge]]
            across = (edge * 0.381) % 1
            width_previous = (Vector(previous[end]) - Vector(previous[edge])).length * 2.25
            width_following = (Vector(following[end]) - Vector(following[edge])).length * 2.25
            u, next_u = stations[row:row + 2]
            uv = [(u, across), (u, across + width_previous), (next_u, across + width_following), (next_u, across)]
            buffer(zone, seam_materials[edge]).add(panel, [(0, 1, 2, 3)], [uv])
    for section, order in [(sections[0], tuple(reversed(range(size)))), (sections[-1], tuple(range(size)))]:
        uv = [(section[index][0] * 2, section[index][2] * 2) for index in order]
        buffer(zone, cap_material).add(section, [order], [uv])


def tub():
    zone = BASE + ' · swept blue tub'
    # Lower the sill under the pilot's relaxed elbow, then taper into the footwell.
    stations = [
        (1.12, 0.43, 0.59, 0.395, -1.76, -1.230), (1.19, 0.51, 0.67, 0.425, -1.81, -1.160),
        (1.45, 0.565, 0.77, 0.485, -1.83, -1.135), (1.86, 0.58, 0.805, 0.470, -1.82, -1.144),
        (2.18, 0.52, 0.785, 0.446, -1.805, -1.192), (2.40, 0.435, 0.708, 0.377, -1.80, -1.326),
        (2.62, 0.385, 0.608, 0.343, -1.79, -1.460), (2.83, 0.320, 0.489, 0.315, -1.762, -1.590),
        (2.93, 0.275, 0.411, 0.295, -1.722, -1.618),
    ]
    trims = ['Pod indigo shell', 'Pod indigo shell', 'Pod azure enamel', 'Pod azure enamel',
             'Pod blue lip', 'Pod azure enamel', 'Pod indigo shell', 'Gunmetal', 'Pod indigo shell', 'Pod indigo shell']
    for side in (-1, 1):
        sections = []
        for y, foundation, outer, inner, bottom, crown in stations:
            wall = [(inner - 0.047, bottom + 0.041), (foundation - 0.022, bottom),
                    (min(foundation + 0.061, outer - 0.029), bottom + 0.020), (outer - 0.021, bottom + (crown - bottom) * 0.30),
                    (outer, crown - 0.041), (outer - 0.029, crown), (inner + 0.04, crown - 0.015),
                    (inner, crown - 0.051), (inner - 0.012, bottom + 0.159), (inner - 0.064, bottom + 0.078)]
            ccw = [ (side * x, y, z) for x, z in wall ]
            # Cross-section normal points forward before the side panels are lofted.
            sections.append(list(reversed(ccw)) if side > 0 else ccw)
        loft(zone, sections, list(reversed(trims[0:-1])) + [trims[-1]] if side > 0 else trims, 'Pod indigo shell')

        # Slim dark panels on the swept side wall keep the blue hull readable.
        outer = Vector((float(side) * 0.981, 0.167, 0.096)).normalized()
        across = Vector((-0.168, float(side) * 0.986, 0)).normalized()
        uplink = Face(zone, (side * 0.746, 1.979, -1.378), across, outer.cross(across))
        uplink.prism(0, 0, 0.002, trapezoid(0.48, 0.405, 0.160, 0.032), 0.047, 0.012, 'Pod indigo shell')
        uplink.prism(0, 0.006, 0.029, trapezoid(0.413, 0.347, 0.112, 0.025), 0.019, 0.006, 'Pod black gasket')
        for i in range(6):
            uplink.panel((i - 2.5) * 0.046, 0.008, 0.041, 0.026, 0.047 - (i % 3) * 0.004,
                         0.010, 0.006, 0.002, 'Gunmetal')
        for x in (-0.172, 0.172):
            bolt(uplink, x, 0.006, 0.041, 0.009)

    floor = Face(zone, (0, 2.02, -1.763), (1, 0, 0), (0, 1, 0))
    floor.prism(0, 0.0, -0.003, trapezoid(0.851, 1.326, 1.798, 0.113), 0.14, 0.028, 'Pod indigo shell')
    floor.prism(0, 0.025, 0.089, trapezoid(0.717, 1.153, 1.671, 0.101), 0.061, 0.013, 'Pod azure enamel')
    floor.prism(0, -0.055, 0.132, trapezoid(0.615, 1.036, 1.492, 0.094), 0.036, 0.011, 'Pod graphite padding')
    for side in (-1, 1):
        floor.panel(side * 0.332, 0.106, 0.149, 0.042, 0.863, 0.028, 0.017, 0.006, 'Pod indigo shell')
        for yy in (-0.34, 0.18, 0.47):
            bolt(floor, side * 0.333, yy, 0.166, 0.010)

    saddle = Face(zone, (0, 1.535, -1.435), (1, 0, 0), (0, 0.995, -0.100))
    saddle.prism(0, 0, -0.023, trapezoid(0.748, 0.884, 0.674, 0.098), 0.154, 0.026, 'Pod indigo shell')
    saddle.prism(0, 0.009, 0.072, trapezoid(0.637, 0.755, 0.559, 0.099), 0.094, 0.038, 'Pod graphite padding')
    for side in (-1, 1):
        saddle.panel(side * 0.347, -0.034, 0.091, 0.095, 0.429, 0.075, 0.038, 0.023, 'Pod padding welt')


def armrests():
    zone = BASE + ' · gold lever motor housings'
    for side in (-1, 1):
        x, y, z = LEVER_PIVOT
        plate = Face(zone, (side * x, y, z - 0.147), (1, 0, 0), (0, 1, 0))
        plate.panel(side * 0.025, -0.090, 0.018, 0.330, 0.544, 0.150, 0.063, 0.024, 'Pod indigo shell')
        plate.panel(side * 0.025, -0.090, 0.090, 0.304, 0.510, 0.047, 0.052, 0.013, 'Pod azure enamel')
        plate.panel(side * 0.013, -0.094, 0.119, 0.245, 0.435, 0.018, 0.044, 0.006, 'Gunmetal')
        plate.prism(0, 0, 0.122, round_profile(0.086, 16, pi / 16), 0.049, 0.012, 'Pod blue lip')
        plate.prism(0, 0, 0.127, round_profile(0.065, 20, pi / 20), 0.019, 0.008, 'Pod black gasket')
        plate.prism(0, 0, 0.130, round_profile(0.047, 20), 0.008, 0.003, 'Recess')
        for xx in (-0.087, 0.087):
            for yy in (0.085, -0.272):
                bolt(plate, xx, yy, 0.131, 0.009)
        for i in range(3):
            row = -0.152 - i * 0.041
            plate.panel(side * 0.061, row, 0.133, 0.091, 0.028, 0.016, 0.009, 0.005, 'Pod ochre joint')
            plate.panel(side * 0.061, row, 0.142, 0.075, 0.019, 0.009, 0.007, 0.003,
                        'Pod golden yellow' if i == 2 else 'Pod honey guide')
        for i in range(4):
            plate.panel(-side * 0.052, -0.133 - i * 0.036, 0.132, 0.062, 0.009, 0.005, 0.004, 0.002, 'Pod black gasket')
        plate.panel(side * 0.102, -0.006, 0.132, 0.016, 0.083, 0.008, 0.005, 0.002, 'Pod indigo shell')
        plate.panel(side * 0.102, -0.006, 0.138, 0.007, 0.056, 0.005, 0.003, 0.001, 'Cyan aperture')


def pedals():
    zone = BASE + ' · boot rests'
    for side in (-1, 1):
        foot = Face(zone, (side * 0.194, 2.315, -1.706), (1, 0, 0), (0, 0.916, 0.402))
        foot.panel(0, 0.013, 0.015, 0.223, 0.316, 0.071, 0.041, 0.015, 'Pod indigo shell')
        foot.panel(0, 0.011, 0.059, 0.188, 0.264, 0.034, 0.034, 0.009, 'Pod ochre joint')
        foot.panel(0, 0.014, 0.082, 0.169, 0.230, 0.025, 0.032, 0.007, 'Pod golden yellow')
        for i in range(6):
            foot.panel(0, 0.015 + (i - 2.5) * 0.029, 0.097, 0.115, 0.010, 0.006, 0.004, 0.002, 'Pod black gasket')
        for xx in (-0.064, 0.064):
            bolt(foot, xx, 0.104, 0.099, 0.008, hot=True)


def center_nose():
    zone = BASE + ' · tapered gold avionics nose'
    stations = [
        (2.087, 0.049, -1.559, -1.304), (2.175, 0.082, -1.577, -1.171),
        (2.265, 0.099, -1.610, -1.088), (2.342, 0.108, -1.634, -1.078),
        (2.458, 0.153, -1.647, -1.151), (2.612, 0.196, -1.660, -1.273),
        (2.752, 0.176, -1.681, -1.392), (2.867, 0.134, -1.684, -1.490),
        (2.957, 0.105, -1.677, -1.568),
    ]
    sections = []
    for fore, span, low, high in stations:
        shoulder = min(0.046, span * 0.24)
        height = high - low
        heel = min(0.066, height * 0.17)
        bevel = min(0.050, height * 0.20)
        panel = [(-span * 0.74, low), (span * 0.74, low), (span, low + heel),
                 (span, high - bevel), (span - shoulder, high - 0.012), (span * 0.73, high),
                 (-span * 0.73, high), (-span + shoulder, high - 0.012), (-span, high - bevel), (-span, low + heel)]
        sections.append([(x, fore, z) for x, z in reversed(panel)])
    loft(zone, sections, ['Pod ochre joint', 'Pod golden yellow', 'Pod gold edge', 'Pod golden yellow',
                         'Pod golden yellow', 'Pod golden yellow', 'Pod gold edge', 'Pod golden yellow',
                         'Pod ochre joint', 'Pod indigo shell'], 'Pod ochre joint')

    cap = Face(zone, (0, 2.265, -1.087), (1, 0, 0), (0, 0.834, 0.551))
    cap.prism(0, -0.006, 0.006, trapezoid(0.216, 0.141, 0.146, 0.023), 0.050, 0.013, 'Pod indigo shell')
    cap.prism(0, 0, 0.030, trapezoid(0.196, 0.123, 0.118, 0.018), 0.022, 0.006, 'Pod azure enamel')
    cap.panel(0, 0.008, 0.042, 0.131, 0.031, 0.009, 0.008, 0.003, 'Pod dark lens')
    cap.panel(0, 0.009, 0.048, 0.068, 0.009, 0.003, 0.003, 0.001, 'Cyan aperture')
    for side in (-1, 1):
        bolt(cap, side * 0.077, 0.009, 0.044, 0.006)

    slope = Face(zone, (0, 2.521, -1.200), (1, 0, 0), (0, 0.781, -0.624))
    for side in (-1, 1):
        # Two shallow vent banks follow the wedge instead of sitting on a raised shield.
        center = side * 0.058
        slope.prism(center, 0.024, 0.006, trapezoid(0.104, 0.083, 0.212, 0.013), 0.014, 0.004, 'Pod gold edge')
        slope.prism(center, 0.024, 0.011, trapezoid(0.087, 0.066, 0.193, 0.010), 0.009, 0.003, 'Pod ochre joint')
        slope.prism(center, 0.024, 0.015, trapezoid(0.076, 0.061, 0.176, 0.008), 0.005, 0.002, 'Recess')
        for i in range(6):
            slope.panel(center, -0.039 + i * 0.025, 0.019, 0.059 + i * 0.003, 0.010,
                        0.010, 0.004, 0.002, 'Pod golden yellow')
        bolt(slope, side * 0.098, 0.147, 0.010, 0.007, hot=True)

    prow = Face(zone, (0, 2.956, -1.617), (-1, 0, 0), (0, 0, 1))
    prow.panel(0, 0, 0.010, 0.197, 0.082, 0.027, 0.025, 0.008, 'Pod indigo shell')
    prow.panel(0, 0, 0.024, 0.158, 0.040, 0.010, 0.010, 0.004, 'Gunmetal')
    print_label(prow, 0, 0.001, 0.032, 'SPZ', 0.019)


def backrest():
    zone = BACK + ' · cantilevered blue C-support'
    stations = [
        (1.258, -1.595, 0.368, 0.116), (1.217, -1.494, 0.443, 0.129),
        (1.179, -1.146, 0.487, 0.133), (1.156, -0.790, 0.428, 0.108),
        (1.136, -0.388, 0.407, 0.097), (1.175, -0.067, 0.439, 0.097),
        (1.284, 0.125, 0.478, 0.094), (1.446, 0.174, 0.502, 0.085),
        (1.676, 0.190, 0.504, 0.078), (1.838, 0.173, 0.466, 0.071),
        (1.901, 0.153, 0.419, 0.057),
    ]
    sections = []
    for i, (fore, height, span, gauge) in enumerate(stations):
        before = stations[max(i - 1, 0)]
        after = stations[min(i + 1, len(stations) - 1)]
        inward = Vector((0, after[1] - before[1], before[0] - after[0])).normalized()
        center = Vector((0, fore, height))
        section = octagon(span * 2, gauge * 2, min(span * 0.13, 0.098), gauge * 0.34)
        sections.append([center + Vector((x, 0, 0)) + inward * y for x, y in section])
    loft(zone, sections, ['Pod azure enamel', 'Pod blue lip', 'Pod azure enamel', 'Pod indigo shell',
                         'Pod indigo shell', 'Pod indigo shell', 'Pod azure enamel', 'Pod blue lip'], 'Pod azure enamel')

    padding = BACK + ' · fitted graphite cushions'
    for fore, z, width, height, incline in [(1.321, -1.195, 0.722, 0.320, -0.14), (1.254, -0.871, 0.722, 0.330, -0.04),
                                             (1.225, -0.544, 0.611, 0.331, 0.02), (1.270, -0.239, 0.433, 0.223, 0.18)]:
        face = Face(padding, (0, fore, z), (-1, 0, 0), (0, incline, (1 - incline ** 2) ** 0.5))
        face.prism(0, 0, 0.007, trapezoid(width * 0.91, width, height, 0.066), 0.056, 0.014, 'Pod black gasket')
        face.prism(0, 0.003, 0.042, trapezoid(width * 0.84, width * 0.92, height - 0.039, 0.069), 0.067, 0.028, 'Pod padding welt')
        face.prism(0, 0.007, 0.071, trapezoid(width * 0.73, width * 0.80, height - 0.077, 0.055), 0.049, 0.022, 'Pod graphite padding')
        for sign in (-1, 1):
            face.panel(sign * width * 0.332, -0.006, 0.082, 0.008, height * 0.56, 0.007, 0.003, 0.002, 'Pod padding welt')

    outer = BACK + ' · blue armature anchor plates'
    for side in (-1, 1):
        heel = Face(outer, (side * 0.441, 1.272, -1.348), (0, float(side), 0), (0, 0.19, 0.982))
        heel.panel(0, 0, 0.012, 0.423, 0.362, 0.111, 0.066, 0.023, 'Pod azure enamel')
        heel.panel(0, 0, 0.072, 0.328, 0.276, 0.040, 0.053, 0.011, 'Pod indigo shell')
        louver(heel, 0.001, -0.022, 4, 0.192, 0.033, 0.096)
        for x in (-0.118, 0.118):
            bolt(heel, x, 0.083, 0.093, 0.011)

        crown_side = Face(outer, (side * 0.423, 1.235, -0.009), (0, float(side), 0), (0, -0.273, 0.962))
        crown_side.panel(0, 0, 0.019, 0.237, 0.190, 0.062, 0.045, 0.013, 'Pod azure enamel')
        crown_side.panel(0, 0, 0.054, 0.190, 0.135, 0.023, 0.025, 0.007, 'Pod indigo shell')
        crown_side.panel(0, 0, 0.068, 0.086, 0.016, 0.007, 0.007, 0.002, 'Pod blue lip')
        for x in (-0.063, 0.063):
            bolt(crown_side, x, 0, 0.068, 0.010)

    shade = BACK + ' · overhead optical controls'
    hood = Face(shade, (0, 1.69, 0.115), (1, 0, 0), (0, -0.996, -0.090))
    hood.prism(0, 0, 0.004, trapezoid(0.810, 0.710, 0.248, 0.044), 0.056, 0.011, 'Pod indigo shell')
    hood.prism(0, 0.004, 0.037, trapezoid(0.727, 0.644, 0.206, 0.034), 0.030, 0.008, 'Pod black gasket')
    hood.panel(-0.143, 0.004, 0.055, 0.171, 0.121, 0.017, 0.018, 0.006, 'Gunmetal')
    hood.panel(-0.143, 0.004, 0.066, 0.142, 0.095, 0.009, 0.013, 0.003, 'Pod dark lens')
    hood.panel(-0.143, 0.004, 0.071, 0.073, 0.016, 0.004, 0.005, 0.002, 'Cyan aperture')
    for row in range(2):
        for key in range(4):
            x, y = 0.037 + key * 0.053, 0.028 - row * 0.048
            hood.panel(x, y, 0.056, 0.046, 0.036, 0.011, 0.006, 0.003, 'Pod ochre joint')
            hood.panel(x, y, 0.064, 0.034, 0.026, 0.007, 0.005, 0.002, 'Pod honey guide')
    for side in (-1, 1):
        bolt(hood, side * 0.282, 0.013, 0.055, 0.009)

    fascia = Face(shade, (0, 1.875, 0.141), (-1, 0, 0), (0, -0.272, 0.962))
    fascia.prism(0, 0, 0.013, trapezoid(0.756, 0.667, 0.115, 0.034), 0.052, 0.012, 'Pod azure enamel')
    fascia.prism(0, -0.003, 0.046, trapezoid(0.604, 0.537, 0.079, 0.020), 0.026, 0.007, 'Pod dark lens')
    for side in (-1, 1):
        fascia.panel(side * 0.202, -0.004, 0.062, 0.074, 0.012, 0.004, 0.004, 0.002, 'Cyan aperture')
    print_label(fascia, 0, -0.005, 0.060, 'SPACER', 0.019)


def studio_scene():
    scene = bpy.context.scene
    studio = bpy.data.collections.new('Studio preview · excluded from GLB')
    scene.collection.children.link(studio)
    camera_data = bpy.data.cameras.new('Pod approach · starboard three-quarter')
    camera_data.lens_unit = 'FOV'
    camera_data.sensor_fit = 'VERTICAL'
    camera_data.angle = 38 * pi / 180
    camera = bpy.data.objects.new(camera_data.name, camera_data)
    camera.location = (3.54, 5.70, 0.65)
    camera.rotation_euler = (Vector((0, 2.05, -0.84)) - camera.location).to_track_quat('-Z', 'Y').to_euler()
    studio.objects.link(camera)
    scene.camera = camera
    world = bpy.data.worlds.new('Slate studio environment')
    world.use_nodes = True
    world.node_tree.nodes.get('Background').inputs[0].default_value = (0.11, 0.143, 0.20, 1)
    world.node_tree.nodes.get('Background').inputs[1].default_value = 0.40
    scene.world = world

    def area(name, position, color, watts, size):
        data = bpy.data.lights.new(name, 'AREA')
        data.energy, data.color, data.shape, data.size = watts, color, 'DISK', size
        light = bpy.data.objects.new(name, data)
        light.location = position
        light.rotation_euler = (Vector((0, 2.0, -0.75)) - light.location).to_track_quat('-Z', 'Y').to_euler()
        studio.objects.link(light)

    area('Large cool key', (2.76, 4.35, 2.17), (0.83, 0.92, 1), 410, 3.9)
    area('Soft frontal fill', (-3.15, 3.8, 0.92), (0.71, 0.84, 1), 340, 3.2)
    area('Warm hull rim', (1.42, -0.91, 1.75), (1, 0.76, 0.48), 360, 2.4)
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 48
    scene.cycles.use_denoising = False
    scene.render.resolution_x = 1100
    scene.render.resolution_y = 760
    scene.render.resolution_percentage = 100
    scene.view_settings.view_transform = 'AgX'


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    parts.clear()
    material_slots.clear()
    pod_palette()
    tub()
    armrests()
    pedals()
    center_nose()
    backrest()

    assemblies = bpy.data.collections.new('Spacer · pilot pod')
    bpy.context.scene.collection.children.link(assemblies)
    roots = {}
    for key in (BASE, BACK):
        root = bpy.data.objects.new(key, None)
        assemblies.objects.link(root)
        roots[key] = root
    for zone, entries in parts.items():
        collection = bpy.data.collections.new(zone)
        assemblies.children.link(collection)
        root = roots[zone.split(' · ', 1)[0]]
        for material, geometry in entries.items():
            geometry.make_object(f'{zone} · {material}', collection, material_slots[material]).parent = root

    studio_scene()
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type == 'VIEW_3D':
                area.spaces.active.region_3d.view_perspective = 'CAMERA'
                area.spaces.active.region_3d.view_camera_zoom = 16
    return roots


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--preview', type=Path)
    parser.add_argument('--draft-dir', type=Path)
    args = parser.parse_args(sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else [])
    roots = build()
    if args.draft_dir:
        blend = args.draft_dir.resolve() / 'pilot-pod.blend'
        asset = args.draft_dir.resolve() / 'pilot-pod.glb'
    else:
        blend = ROOT / 'assets/blender/pilot-pod.blend'
        asset = ROOT / 'public/models/pilot-pod.glb'
    for directory in (blend.parent, asset.parent):
        directory.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(blend), compress=True)

    batches = {key: {} for key in roots}
    for zone, entries in parts.items():
        group = batches[zone.split(' · ', 1)[0]]
        for material, geometry in entries.items():
            group.setdefault(material, MeshBuffer()).merge(geometry)
    export_collection = bpy.data.collections.new('Spacer · pilot pod runtime batches')
    bpy.context.scene.collection.children.link(export_collection)
    bpy.ops.object.select_all(action='DESELECT')
    for key, entries in batches.items():
        root = roots[key]
        root.select_set(True)
        for material, geometry in entries.items():
            obj = geometry.make_object(f'{key} · {material}', export_collection, material_slots[material])
            obj.parent = root
            obj.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(asset), export_format='GLB', use_selection=True,
                             export_animations=False, export_cameras=False, export_lights=False)
    print(f'Pilot pod exported: {asset} ({asset.stat().st_size:,} bytes)')

    if args.preview:
        export_collection.hide_render = True
        pilot = ROOT / 'public/models/actarus.glb'
        if pilot.is_file():
            bpy.ops.import_scene.gltf(filepath=str(pilot))
        args.preview.parent.mkdir(parents=True, exist_ok=True)
        bpy.context.scene.render.filepath = str(args.preview.resolve())
        bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    main()
