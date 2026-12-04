"""Sculpt four PBR asteroids. Run with blender -b --python scripts/blender/build_asteroids.py."""

from array import array
from math import atan2, exp, pi, sin, sqrt
from pathlib import Path
import random

import bpy
from mathutils import Vector, noise


ROOT = Path(__file__).resolve().parents[2]
MODELS = ROOT / "public/models"
SOURCES = ROOT / "assets/blender"
VARIANTS = (
    (502, (1.13, 0.81, 0.95), 5),
    (94, (0.78, 1.07, 0.90), 5),
    (1231, (0.96, 1.16, 0.78), 4),
    (727, (1.19, 0.95, 0.72), 4),
)


def texture_value(value, side):
    """Produce a periodic, broken stone surface by interpolating lattice noise."""
    x, y = value
    ix, iy = int(x), int(y)
    fx, fy = x - ix, y - iy
    a, b = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    size = len(side)
    low = side[iy % size][ix % size] * (1 - a) + side[iy % size][(ix + 1) % size] * a
    high = side[(iy + 1) % size][ix % size] * (1 - a) + side[(iy + 1) % size][(ix + 1) % size] * a
    return low * (1 - b) + high * b


def mineral_normal_map(size=256):
    rng = random.Random(40)
    frequencies = ((11, 0.58), (23, 0.34), (58, 0.18), (103, 0.06))
    lattices = [
        (frequency, amount, [[rng.uniform(-1, 1) for _ in range(frequency)] for _ in range(frequency)])
        for frequency, amount in frequencies
    ]
    height = [
        [
            sum(
                abs(texture_value((x * freq / size, y * freq / size), lattice)) * amount
                for freq, amount, lattice in lattices
            )
            for x in range(size)
        ]
        for y in range(size)
    ]
    pixels = array("f")
    for y in range(size):
        for x in range(size):
            dx = (height[y][(x - 1) % size] - height[y][(x + 1) % size]) * 2.7
            dy = (height[(y - 1) % size][x] - height[(y + 1) % size][x]) * 2.7
            length = sqrt(dx * dx + dy * dy + 1)
            pixels.extend((0.5 + 0.5 * dx / length, 0.5 + 0.5 * dy / length, 0.5 + 0.5 / length, 1.0))
    image = bpy.data.images.new("Basalt pitting normal", size, size, alpha=False)
    image.colorspace_settings.name = "Non-Color"
    image.pixels.foreach_set(pixels)
    image.pack()
    return image


def rock_material():
    mat = bpy.data.materials.new("Iron-bearing basalt")
    mat.diffuse_color = (0.18, 0.145, 0.115, 1.0)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    shader = nodes.get("Principled BSDF")
    shader.inputs["Roughness"].default_value = 0.88
    shader.inputs["Metallic"].default_value = 0.07
    color = nodes.new("ShaderNodeVertexColor")
    color.layer_name = "Mineral Color"
    normal_image = nodes.new("ShaderNodeTexImage")
    normal_image.image = mineral_normal_map()
    normal = nodes.new("ShaderNodeNormalMap")
    normal.inputs["Strength"].default_value = 0.76
    mat.node_tree.links.new(color.outputs["Color"], shader.inputs["Base Color"])
    mat.node_tree.links.new(normal_image.outputs["Color"], normal.inputs["Color"])
    mat.node_tree.links.new(normal.outputs["Normal"], shader.inputs["Normal"])
    return mat


def unit_vector(rng):
    return Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))).normalized()


def make_rock(index, seed, shape, subdivision, mat):
    rng = random.Random(seed)
    offset = unit_vector(rng) * 55
    vein_axis = unit_vector(rng)
    craters = [
        (unit_vector(rng), rng.uniform(0.17, 0.55), rng.uniform(0.05, 0.19))
        for _ in range(10)
    ]
    break_planes = [(unit_vector(rng), rng.uniform(0.72, 0.87)) for _ in range(4)]
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdivision, radius=1)
    rock = bpy.context.object
    rock.name = f"Asteroid_{index:02}"
    rock.data.name = f"Basalt fragment {index:02}"
    rock.data.materials.append(mat)
    directions = [vertex.co.normalized() for vertex in rock.data.vertices]
    color_map = rock.data.color_attributes.new(name="Mineral Color", type="BYTE_COLOR", domain="POINT")
    rock.data.color_attributes.active_color = color_map
    rock.data.color_attributes.render_color_index = 0

    for vertex, direction in zip(rock.data.vertices, directions):
        broad = noise.noise(offset + direction * 2.0, noise_basis="PERLIN_ORIGINAL")
        stratum = noise.noise(offset + direction * 5.3, noise_basis="PERLIN_ORIGINAL")
        chips = noise.noise(offset + direction * 17.0, noise_basis="PERLIN_ORIGINAL")
        ridged = 0.5 - abs(noise.noise(offset + direction * 8.0, noise_basis="PERLIN_ORIGINAL"))
        radius = 1.0 + 0.36 * broad + 0.12 * stratum + 0.046 * chips + 0.043 * ridged
        cavity = 0.0
        for center, chord, depth in craters:
            distance = (direction - center).length / chord
            inner = depth * exp(-2.9 * distance ** 2)
            rim = depth * 0.28 * exp(-((distance - 0.89) / 0.15) ** 2)
            radius += rim - inner
            cavity += inner
        weathered = 0.0
        for normal, distance_to_origin in break_planes:
            facing = direction.dot(normal)
            if facing > 0.4:
                facet = distance_to_origin / facing
                weathered = max(weathered, radius - facet)
                radius = min(radius, facet + 0.025 * chips)
        position = direction * radius
        vertex.co = Vector(tuple(position[k] * shape[k] for k in range(3)))

        layer = 0.5 + 0.5 * sin(direction.dot(vein_axis) * 24 + stratum * 4.5 + broad * 3)
        brightness = 0.125 + 0.065 * broad + 0.053 * stratum + 0.043 * chips
        brightness += 0.037 * layer ** 3 - 0.44 * cavity + 0.12 * min(weathered, 0.2)
        brightness = max(0.035, brightness)
        mineral = max(0.0, stratum + 0.22) * layer
        color_map.data[vertex.index].color = (
            min(0.7, brightness * (1.0 + mineral * 0.39)),
            brightness * (0.92 - mineral * 0.25),
            brightness * (0.83 - mineral * 0.34),
            1.0,
        )

    uv_map = rock.data.uv_layers.active
    for face in rock.data.polygons:
        face.use_smooth = True
        loop_data = []
        for loop_index in face.loop_indices:
            direction = directions[rock.data.loops[loop_index].vertex_index]
            u = 0.5 + atan2(direction.y, direction.x) / (2 * pi)
            v = 0.5 + direction.z * 0.5
            loop_data.append((loop_index, u, v))
        crosses_seam = max(uv[1] for uv in loop_data) - min(uv[1] for uv in loop_data) > 0.5
        for loop_index, u, v in loop_data:
            if crosses_seam and u < 0.5:
                u += 1
            uv_map.data[loop_index].uv = (u * 4, v * 3)

    lower = [min(v.co[k] for v in rock.data.vertices) for k in range(3)]
    upper = [max(v.co[k] for v in rock.data.vertices) for k in range(3)]
    center = Vector(tuple((low + high) / 2 for low, high in zip(lower, upper)))
    normalization = max((v.co - center).length for v in rock.data.vertices)
    for vertex in rock.data.vertices:
        vertex.co = (vertex.co - center) / normalization
    rock.data.update()
    return rock


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    MODELS.mkdir(parents=True, exist_ok=True)
    SOURCES.mkdir(parents=True, exist_ok=True)
    bpy.context.preferences.filepaths.save_version = 0
    mat = rock_material()
    objects = [make_rock(i, seed, shape, subdivision, mat) for i, (seed, shape, subdivision) in enumerate(VARIANTS, 1)]
    for i, rock in enumerate(objects):
        rock.location.x = (i - 1.5) * 2.6
    bpy.ops.object.select_all(action="DESELECT")
    bpy.ops.wm.save_as_mainfile(filepath=str(SOURCES / "asteroids.blend"), compress=True)
    for rock in objects:
        rock.location.x = 0
    bpy.ops.export_scene.gltf(
        filepath=str(MODELS / "asteroids.glb"),
        export_format="GLB",
        export_vertex_color="MATERIAL",
    )


if __name__ == "__main__":
    main()
