"""Pack Vega's painted metal, machining and optics into one glTF material per craft."""

from dataclasses import dataclass
from math import tau

import bpy
import numpy as np

from actarus_surfaces import coordinates, image_from_map, normal_from_height, periodic_noise


@dataclass(frozen=True)
class Finish:
    color: str
    roughness: float
    metallic: float
    pattern: str = "metal"
    emission: str | None = None


def rgb(code):
    return np.array([int(code[i:i + 2], 16) / 255 for i in (0, 2, 4)], dtype=np.float32)


def ridge(distance, width):
    return np.clip(1 - distance / width, 0, 1)


def box(x, y, half_width, half_height):
    return np.maximum(np.abs(x) - half_width, np.abs(y) - half_height)


def shell_marks(u, v):
    """Etched radial service panels, crown seams and small machined hardware."""
    x, y = (u - 0.5) / 0.30, (v - 0.5) / 0.30
    radius = np.hypot(x, y)
    angle = np.arctan2(x, -y) / tau + 0.5
    sector = (angle * 12) % 1 - 0.5
    radially_limited = np.clip((radius - 0.34) * 18, 0, 1) * np.clip((0.91 - radius) * 24, 0, 1)
    seams = ridge(np.abs(np.abs(sector) - 0.49), 0.057) * radially_limited
    cap = np.exp(-((radius - 0.37) / 0.012) ** 2) * (np.abs(sector) > 0.26)
    rim = np.exp(-((radius - 0.863) / 0.012) ** 2) * (np.abs(sector) < 0.39)
    hatch = np.exp(-(box(sector + 0.12, radius - 0.62, 0.14, 0.081) / 0.017) ** 2)
    bolts = ridge(np.hypot((np.abs(sector) - 0.31) * 0.55, radius - 0.784), 0.015)
    vents = ridge(np.abs((sector * 12 + 0.5) % 1 - 0.5), 0.23) * (box(sector - 0.11, radius - 0.509, 0.11, 0.030) < 0)
    stencil = (box(sector + 0.15, radius - 0.701, 0.058, 0.016) < 0) * (np.abs(sector) < 0.215)
    return np.maximum.reduce((seams, cap * 0.72, rim, hatch * 0.80, vents * 0.71)), bolts, stencil


def foil_marks(u, v):
    """Spanwise maintenance joints and heat slots in the alloy flight surfaces."""
    rows = (v * 8 + u * 0.64) % 1 - 0.5
    columns = (u * 6 - v * 0.36) % 1 - 0.5
    seams = ridge(np.abs(rows), 0.045)
    seams = np.maximum(seams, ridge(np.abs(columns), 0.055) * (np.abs(rows) < 0.34) * 0.68)
    vents = ridge(np.abs((rows * 7) % 1 - 0.5), 0.16) * (box(columns - 0.28, rows - 0.15, 0.099, 0.169) < 0)
    bolts = ridge(np.hypot(columns - 0.22, rows - 0.12), 0.066)
    stencil = (box(columns - 0.13, rows + 0.12, 0.078, 0.024) < 0)
    return np.maximum(seams, vents * 0.81), bolts, stencil


def bake_tile(finish, size, seed):
    u, v = coordinates(size)
    rng = np.random.default_rng(seed)
    milling = 0.54 * periodic_noise(rng, u, v, 14, 82) + 0.46 * periodic_noise(rng, u, v, 29, 58)
    blotches = periodic_noise(rng, u, v, 13, 17)
    grain = periodic_noise(rng, u, v, 61, 64)
    fine = np.maximum(0, milling - 0.27)
    seams = bolts = stencil = np.zeros_like(u)
    if finish.pattern in {"shell", "serpente"}:
        seams, bolts, stencil = shell_marks(u, v)
    elif finish.pattern == "foil":
        seams, bolts, stencil = foil_marks(u, v)

    base = rgb(finish.color)[None, None, :]
    if finish.pattern == "serpente":
        x, y = np.abs((u - 0.5) / 0.30), (v - 0.5) / 0.30
        center = 0.009 + 0.24 * np.clip((y + 0.99) / 1.70, 0, 1) ** 1.55
        shoulder = 0.62 + 0.052 * np.cos((y - 0.14) * 2.8)
        stripe = np.maximum(np.clip((center - x) * 110 + 0.5, 0, 1),
                            np.clip((x - shoulder) * 85 + 0.5, 0, 1))
        base = base + (rgb("623077") - base) * stripe[..., None]

    metallic = np.full_like(u, finish.metallic)
    height = 0.027 * milling + 0.022 * grain - 0.32 * seams + 0.15 * bolts
    variation = 1 + 0.056 * blotches + 0.022 * grain + 0.052 * fine - 0.38 * seams
    color = base * variation[..., None]
    color = color + (rgb("b8c5c6") - color) * (bolts * 0.48)[..., None]
    color = color + (rgb("c9cbc1") - color) * (stencil * 0.49)[..., None]
    roughness = np.clip(finish.roughness + 0.031 * blotches + 0.018 * milling
                        + 0.09 * seams - 0.035 * bolts, 0.10, 0.87)
    orm = np.stack((1 - 0.45 * seams, roughness, metallic), axis=-1)
    normals = normal_from_height(height, 1.12)
    emissive = np.zeros_like(color)
    if finish.emission:
        fresnel_grid = (0.72 + 0.19 * np.cos(v * tau * 6) ** 4 + 0.08 * milling)[..., None]
        emissive[:] = rgb(finish.emission) * fresnel_grid
    return color, orm, normals, emissive


class SurfaceAtlas:
    """Keep distinct editable Blender finishes and consolidate them for the GLB."""

    tile = 150
    gutter = 5
    stride = tile + 2 * gutter
    columns = 4

    def __init__(self, label, finishes):
        self.label = label
        self.transforms = {}
        self.slots = {}
        rows = (len(finishes) + self.columns - 1) // self.columns
        width, height = self.columns * self.stride, rows * self.stride
        albedo = np.zeros((height, width, 3), dtype=np.float32)
        orm = np.ones_like(albedo)
        normal = np.empty_like(albedo)
        normal[:] = (0.5, 0.5, 1)
        emission = np.zeros_like(albedo)

        for index, (name, finish) in enumerate(finishes.items()):
            x, y = index % self.columns * self.stride, index // self.columns * self.stride
            patch = slice(y, y + self.stride), slice(x, x + self.stride)
            for image, texels in zip((albedo, orm, normal, emission), bake_tile(finish, self.tile, 1405 + index)):
                image[patch] = np.pad(texels, ((self.gutter, self.gutter), (self.gutter, self.gutter), (0, 0)),
                                      mode="edge")
            self.transforms[name] = (
                ((self.tile - 1) / width, (self.tile - 1) / height),
                ((x + self.gutter + 0.5) / width, (y + self.gutter + 0.5) / height),
            )

        self.maps = (
            image_from_map(f"{label} · anodized paint and stencils", albedo, srgb=True),
            image_from_map(f"{label} · occlusion roughness metalness", orm),
            image_from_map(f"{label} · engraved tangent detail", normal),
            image_from_map(f"{label} · avionics emission", emission, srgb=True),
        )
        for name, finish in finishes.items():
            tint = rgb(finish.color)
            tint = np.where(tint <= 0.04045, tint / 12.92, ((tint + 0.055) / 1.055) ** 2.4)
            self.slots[name] = self.make_shader(f"{label} · {name}", tint, self.transforms[name])

    def make_shader(self, name, tint=(1, 1, 1), transform=None):
        mat = bpy.data.materials.new(name)
        mat.diffuse_color = (*tint, 1)
        mat.use_nodes = True
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        shader = nodes.get("Principled BSDF")
        shader.inputs["Coat Weight"].default_value = 0.12
        shader.inputs["Coat Roughness"].default_value = 0.28
        shader.inputs["Emission Strength"].default_value = 1.65

        if transform:
            uv = nodes.new("ShaderNodeTexCoord")
            mapping = nodes.new("ShaderNodeMapping")
            scale, offset = transform
            mapping.inputs["Scale"].default_value = (*scale, 1)
            mapping.inputs["Location"].default_value = (*offset, 0)
            links.new(uv.outputs["UV"], mapping.inputs["Vector"])

        channels = []
        for image in self.maps:
            texture = nodes.new("ShaderNodeTexImage")
            texture.image = image
            texture.extension = "EXTEND"
            if transform:
                links.new(mapping.outputs["Vector"], texture.inputs["Vector"])
            channels.append(texture.outputs["Color"])

        links.new(channels[0], shader.inputs["Base Color"])
        split = nodes.new("ShaderNodeSeparateColor")
        links.new(channels[1], split.inputs["Color"])
        links.new(split.outputs["Green"], shader.inputs["Roughness"])
        links.new(split.outputs["Blue"], shader.inputs["Metallic"])
        normal_map = nodes.new("ShaderNodeNormalMap")
        normal_map.inputs["Strength"].default_value = 0.67
        links.new(channels[2], normal_map.inputs["Color"])
        links.new(normal_map.outputs["Normal"], shader.inputs["Normal"])
        links.new(channels[3], shader.inputs["Emission Color"])

        # Blender's glTF exporter recognises the Occlusion input on this group.
        group = bpy.data.node_groups.get("glTF Material Output")
        if group is None:
            group = bpy.data.node_groups.new("glTF Material Output", "ShaderNodeTree")
            group.interface.new_socket(name="Occlusion", in_out="INPUT", socket_type="NodeSocketFloat")
        gltf = nodes.new("ShaderNodeGroup")
        gltf.node_tree = group
        links.new(split.outputs["Red"], gltf.inputs["Occlusion"])
        return mat

    def consolidate(self, obj):
        mats = {mat: self.transforms[key] for key, mat in self.slots.items()}
        mesh = obj.data
        uv = mesh.uv_layers.active.data
        for face in mesh.polygons:
            scale, offset = mats[mesh.materials[face.material_index]]
            for index in face.loop_indices:
                coordinate = uv[index].uv
                coordinate.x = coordinate.x * scale[0] + offset[0]
                coordinate.y = coordinate.y * scale[1] + offset[1]
            face.material_index = 0
        mesh.materials.clear()
        mesh.materials.append(self.make_shader(f"{self.label} · packed flight armor"))
