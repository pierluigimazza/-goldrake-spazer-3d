"""Build the Spacer's standalone seat module and export its gameplay assemblies.

Run Blender 4.3+ from the repository root:
    blender --background --python-exit-code 1 --python scripts/blender/build_pilot_pod.py
Add ``-- --preview /absolute/path.png`` for a render with the seated Actarus asset.
All geometry is authored at the existing lever pivots, with Blender forward +Y.
"""

import argparse
from math import pi
from pathlib import Path
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_cockpit import (
    Face, MeshBuffer, ROOT, bolt, buffer, louver, material_slots, metal_texture,
    octagon, parts, pbr, print_label, round_profile, trapezoid,
)


BASE = 'PodBase'
BACK = 'PodBack'


def pod_palette():
    pbr('Pod azure enamel', '438AC0', 0.39, 0.32, 0.34,
        texture=metal_texture('Pod azure directional machining', '428AC1', 0.062, 214))
    pbr('Pod blue lip', '79B4DC', 0.43, 0.29, 0.24)
    pbr('Pod indigo shell', '28517C', 0.43, 0.41, 0.24,
        texture=metal_texture('Pod indigo anodized finish', '2A5081', 0.058, 228))
    pbr('Pod graphite padding', '292F3C', 0.08, 0.77,
        texture=metal_texture('Pod graphite upholstery grain', '292F39', 0.063, 215))
    pbr('Pod padding welt', '3A4454', 0.10, 0.70)
    pbr('Pod black gasket', '101720', 0.08, 0.69)
    pbr('Pod golden yellow', 'E8AE28', 0.39, 0.28, 0.36,
        texture=metal_texture('Pod gold ceramic enamel', 'EFB82D', 0.052, 216))
    pbr('Pod gold edge', 'EFC35A', 0.48, 0.31, 0.28)
    pbr('Pod ochre joint', '90602C', 0.45, 0.43, 0.21)
    pbr('Pod dark lens', '111C24', 0.15, 0.23, 0.45)
    pbr('Pod honey guide', '916220', 0.19, 0.34, emission='FFCB58', strength=1.6)
    pbr('Gunmetal', '364450', 0.56, 0.42)
    pbr('Carbon ceramic', '242830', 0.12, 0.61)
    pbr('Recess', '0B1119', 0.14, 0.63)
    pbr('Brushed alloy', '7D919F', 0.70, 0.39)
    pbr('Copper fastener', 'B99159', 0.71, 0.35)
    pbr('Ivory markings', 'ACC9D1', 0.14, 0.49)
    pbr('Amber paint', 'C98B38', 0.33, 0.49)
    pbr('Amber indicator', 'AC5720', 0.20, 0.33, emission='FFAF53', strength=1.55)
    pbr('Cyan aperture', '176070', 0.24, 0.44, emission='43B8CC', strength=0.65)


def loft(zone, sections, seam_materials, cap_material):
    """Join shaped cross-sections with panel strips and a closed body at each end."""
    size = len(sections[0])
    for row in range(len(sections) - 1):
        previous, following = sections[row:row + 2]
        for edge in range(size):
            end = (edge + 1) % size
            panel = [previous[edge], previous[end], following[end], following[edge]]
            uv = [(row * 0.49, 0), (row * 0.49, 0.33), ((row + 1) * 0.49, 0.33), ((row + 1) * 0.49, 0)]
            buffer(zone, seam_materials[edge]).add(panel, [(0, 1, 2, 3)], [uv])
    for section, order in [(sections[0], tuple(reversed(range(size)))), (sections[-1], tuple(range(size)))]:
        uv = [(section[index][0] * 2, section[index][2] * 2) for index in order]
        buffer(zone, cap_material).add(section, [order], [uv])


def tub():
    zone = BASE + ' · swept blue tub'
    # Rear bulkhead, waist, lever bays, and forward taper in the fixed rig space.
    stations = [
        (1.12, 0.43, 0.63, 0.42, -1.78, -1.220), (1.19, 0.55, 0.74, 0.45, -1.83, -1.138),
        (1.45, 0.64, 0.88, 0.53, -1.86, -1.047), (1.86, 0.64, 0.945, 0.525, -1.85, -1.064),
        (2.18, 0.53, 0.942, 0.509, -1.83, -1.097), (2.40, 0.47, 0.818, 0.433, -1.82, -1.240),
        (2.62, 0.41, 0.676, 0.397, -1.80, -1.444), (2.83, 0.345, 0.523, 0.343, -1.775, -1.590),
        (2.93, 0.30, 0.402, 0.301, -1.737, -1.612),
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
        uplink = Face(zone, (side * 0.806, 2.064, -1.332), across, outer.cross(across))
        uplink.prism(0, 0, 0.002, trapezoid(0.61, 0.47, 0.208, 0.040), 0.047, 0.012, 'Pod indigo shell')
        uplink.prism(0, 0.013, 0.029, trapezoid(0.532, 0.402, 0.150, 0.034), 0.019, 0.006, 'Pod black gasket')
        for i in range(6):
            uplink.panel((i - 2.5) * 0.061, 0.014, 0.041, 0.036, 0.068 - (i % 3) * 0.004,
                         0.010, 0.006, 0.002, 'Gunmetal')
        for x in (-0.221, 0.221):
            bolt(uplink, x, 0.009, 0.041, 0.010)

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
        plate = Face(zone, (side * 0.72, 2.14, -1.183), (1, 0, 0), (0, 1, 0))
        plate.panel(side * 0.009, -0.101, 0.018, 0.404, 0.631, 0.185, 0.071, 0.025, 'Pod indigo shell')
        plate.panel(side * 0.009, -0.101, 0.101, 0.362, 0.549, 0.054, 0.065, 0.017, 'Pod azure enamel')
        plate.panel(-side * 0.011, -0.106, 0.131, 0.287, 0.475, 0.019, 0.052, 0.007, 'Gunmetal')
        plate.prism(0, 0, 0.124, round_profile(0.097, 16, pi / 16), 0.049, 0.012, 'Pod blue lip')
        plate.prism(0, 0, 0.130, round_profile(0.070, 20, pi / 20), 0.019, 0.008, 'Pod black gasket')
        plate.prism(0, 0, 0.132, round_profile(0.046, 20), 0.008, 0.003, 'Recess')
        for xx, yy in [(-0.104, 0.105), (0.105, 0.104), (-0.103, -0.280), (0.103, -0.280)]:
            bolt(plate, xx, yy, 0.143, 0.010)
        for i in range(3):
            y = -0.176 - i * 0.049
            plate.panel(side * 0.057, y, 0.147, 0.109, 0.031, 0.016, 0.010, 0.005, 'Pod ochre joint')
            plate.panel(side * 0.057, y, 0.156, 0.092, 0.022, 0.009, 0.008, 0.003,
                        'Pod golden yellow' if i == 2 else 'Pod honey guide')
        for i in range(4):
            plate.panel(-side * 0.074, -0.133 - i * 0.047, 0.143, 0.075, 0.011, 0.005, 0.004, 0.002, 'Pod black gasket')
        plate.panel(side * 0.125, -0.006, 0.144, 0.019, 0.092, 0.008, 0.005, 0.002, 'Pod indigo shell')
        plate.panel(side * 0.125, -0.006, 0.150, 0.008, 0.069, 0.005, 0.003, 0.001, 'Cyan aperture')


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
        (2.107, 0.067, -1.573, -1.205), (2.237, 0.102, -1.611, -1.058),
        (2.385, 0.230, -1.642, -0.901), (2.497, 0.335, -1.661, -0.824),
        (2.641, 0.399, -1.675, -0.850), (2.789, 0.340, -1.685, -1.164),
        (2.909, 0.267, -1.681, -1.429), (2.951, 0.232, -1.653, -1.545),
    ]
    sections = []
    for fore, span, low, high in stations:
        span *= 0.86
        shoulder = min(0.054, span * 0.21)
        panel = [(-span * 0.74, low), (span * 0.74, low), (span, low + 0.072),
                 (span, high - 0.089), (span - shoulder, high - 0.015), (span * 0.60, high),
                 (-span * 0.60, high), (-span + shoulder, high - 0.015), (-span, high - 0.089), (-span, low + 0.072)]
        sections.append([(x, fore, z) for x, z in reversed(panel)])
    loft(zone, sections, ['Pod ochre joint', 'Pod golden yellow', 'Pod gold edge', 'Pod golden yellow',
                         'Pod golden yellow', 'Pod golden yellow', 'Pod gold edge', 'Pod golden yellow',
                         'Pod ochre joint', 'Pod indigo shell'], 'Pod ochre joint')

    cap = Face(zone, (0, 2.466, -0.842), (1, 0, 0), (0, 0.947, 0.321))
    cap.prism(0, -0.006, -0.013, trapezoid(0.547, 0.252, 0.219, 0.031), 0.090, 0.018, 'Pod indigo shell')
    cap.prism(0, 0, 0.042, trapezoid(0.508, 0.241, 0.191, 0.026), 0.029, 0.008, 'Pod azure enamel')
    cap.panel(0, 0.012, 0.063, 0.285, 0.054, 0.015, 0.012, 0.004, 'Pod dark lens')
    cap.panel(0, 0.013, 0.072, 0.161, 0.016, 0.004, 0.005, 0.001, 'Cyan aperture')
    for side in (-1, 1):
        bolt(cap, side * 0.181, 0.044, 0.060, 0.011)

    slope = Face(zone, (0, 2.775, -1.112), (-1, 0, 0), (0, -0.421, 0.907))
    slope.prism(0, -0.004, 0.018, trapezoid(0.464, 0.274, 0.376, 0.044), 0.029, 0.010, 'Pod gold edge')
    slope.prism(0, -0.003, 0.034, trapezoid(0.397, 0.219, 0.326, 0.037), 0.024, 0.007, 'Pod ochre joint')
    slope.prism(0, -0.003, 0.048, trapezoid(0.365, 0.189, 0.287, 0.029), 0.012, 0.004, 'Recess')
    for i in range(7):
        slope.panel(0, -0.114 + i * 0.036, 0.060, 0.169 + i * 0.025, 0.015, 0.022,
                    0.008, 0.005, 'Pod golden yellow')
    for side in (-1, 1):
        bolt(slope, side * 0.246, 0.116, 0.025, 0.012, hot=True)
        panel = Face(zone, (side * 0.330, 2.644, -1.140), (0, float(side), 0), (0, 0, 1))
        panel.panel(0, 0, 0.005, 0.198, 0.212, 0.039, 0.039, 0.009, 'Pod ochre joint')
        panel.panel(0, 0, 0.028, 0.150, 0.157, 0.016, 0.024, 0.004, 'Recess')
        for i in range(4):
            panel.panel(0, 0.044 - i * 0.028, 0.043, 0.124, 0.014, 0.016, 0.006, 0.003, 'Pod golden yellow')

    prow = Face(zone, (0, 2.928, -1.578), (-1, 0, 0), (0, 0, 1))
    prow.panel(0, 0, 0.012, 0.383, 0.096, 0.059, 0.038, 0.011, 'Pod indigo shell')
    prow.panel(0, 0.005, 0.044, 0.312, 0.044, 0.012, 0.014, 0.004, 'Gunmetal')
    print_label(prow, 0, 0.006, 0.052, 'SPZ', 0.025)


def backrest():
    zone = BACK + ' · cantilevered blue C-support'
    stations = [
        (1.275, -1.595, 0.407, 0.151), (1.242, -1.514, 0.482, 0.171),
        (1.179, -1.146, 0.544, 0.177), (1.163, -0.782, 0.483, 0.150),
        (1.187, -0.391, 0.472, 0.137), (1.239, -0.135, 0.520, 0.139),
        (1.366, 0.014, 0.591, 0.131), (1.548, 0.036, 0.639, 0.116),
        (1.799, 0.032, 0.656, 0.108), (1.949, 0.011, 0.592, 0.096),
        (2.015, -0.008, 0.533, 0.067),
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
    for fore, z, width, height, incline in [(1.372, -1.193, 0.758, 0.310, -0.18), (1.323, -0.894, 0.753, 0.321, -0.05),
                                             (1.318, -0.587, 0.659, 0.294, 0.06), (1.373, -0.330, 0.505, 0.162, 0.32)]:
        face = Face(padding, (0, fore, z), (-1, 0, 0), (0, incline, (1 - incline ** 2) ** 0.5))
        face.prism(0, 0, 0.007, trapezoid(width * 0.91, width, height, 0.066), 0.056, 0.014, 'Pod black gasket')
        face.prism(0, 0.003, 0.042, trapezoid(width * 0.84, width * 0.92, height - 0.039, 0.069), 0.067, 0.028, 'Pod padding welt')
        face.prism(0, 0.007, 0.071, trapezoid(width * 0.73, width * 0.80, height - 0.077, 0.055), 0.049, 0.022, 'Pod graphite padding')
        for sign in (-1, 1):
            face.panel(sign * width * 0.332, -0.006, 0.082, 0.008, height * 0.56, 0.007, 0.003, 0.002, 'Pod padding welt')

    outer = BACK + ' · blue armature anchor plates'
    for side in (-1, 1):
        heel = Face(outer, (side * 0.522, 1.316, -1.356), (0, float(side), 0), (0, 0.19, 0.982))
        heel.panel(0, 0, 0.012, 0.423, 0.362, 0.111, 0.066, 0.023, 'Pod azure enamel')
        heel.panel(0, 0, 0.072, 0.328, 0.276, 0.040, 0.053, 0.011, 'Pod indigo shell')
        louver(heel, 0.001, -0.022, 4, 0.192, 0.033, 0.096)
        for x in (-0.118, 0.118):
            bolt(heel, x, 0.083, 0.093, 0.011)

        crown_side = Face(outer, (side * 0.502, 1.357, -0.156), (0, float(side), 0), (0, -0.273, 0.962))
        crown_side.panel(0, 0, 0.019, 0.299, 0.237, 0.070, 0.063, 0.016, 'Pod azure enamel')
        crown_side.panel(0, 0, 0.058, 0.250, 0.166, 0.027, 0.039, 0.009, 'Pod indigo shell')
        crown_side.panel(0, 0, 0.074, 0.112, 0.020, 0.008, 0.005, 0.002, 'Pod blue lip')
        for x in (-0.087, 0.087):
            bolt(crown_side, x, 0, 0.074, 0.012)

    shade = BACK + ' · overhead optical controls'
    hood = Face(shade, (0, 1.82, -0.051), (1, 0, 0), (0, -0.899, -0.438))
    hood.prism(0, 0.0, 0.004, trapezoid(0.992, 0.865, 0.303, 0.060), 0.071, 0.014, 'Pod indigo shell')
    hood.prism(0, 0.008, 0.045, trapezoid(0.877, 0.741, 0.245, 0.048), 0.038, 0.011, 'Pod black gasket')
    hood.panel(-0.174, 0.012, 0.069, 0.240, 0.153, 0.022, 0.023, 0.007, 'Gunmetal')
    hood.panel(-0.174, 0.012, 0.082, 0.205, 0.119, 0.012, 0.020, 0.004, 'Pod dark lens')
    hood.panel(-0.174, 0.012, 0.089, 0.096, 0.020, 0.005, 0.007, 0.002, 'Cyan aperture')
    for row in range(2):
        for key in range(4):
            x, y = 0.042 + key * 0.065, 0.039 - row * 0.059
            hood.panel(x, y, 0.072, 0.057, 0.042, 0.014, 0.007, 0.004, 'Pod ochre joint')
            hood.panel(x, y, 0.083, 0.044, 0.030, 0.009, 0.006, 0.003, 'Pod honey guide')
    for side in (-1, 1):
        bolt(hood, side * 0.349, 0.018, 0.069, 0.011)

    fascia = Face(shade, (0, 1.974, -0.031), (-1, 0, 0), (0, -0.272, 0.962))
    fascia.prism(0, 0, 0.015, trapezoid(0.958, 0.837, 0.154, 0.044), 0.074, 0.014, 'Pod azure enamel')
    fascia.prism(0, -0.003, 0.057, trapezoid(0.767, 0.683, 0.105, 0.027), 0.035, 0.010, 'Pod dark lens')
    for side in (-1, 1):
        fascia.panel(side * 0.266, -0.004, 0.078, 0.098, 0.014, 0.005, 0.005, 0.002, 'Cyan aperture')
    print_label(fascia, 0, -0.005, 0.076, 'SPACER', 0.023)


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
