"""Draw original Spacecraft MFD textures and pack them into the Blender scene.

Each texture uses a purpose-built bitmap typeface and rasterized vector paths.
Run this file with Python and NumPy to render standalone PNG previews.
"""

import argparse
import math
from pathlib import Path
import struct
import tempfile
import zlib

import numpy as np


CYAN = (90, 225, 233)
PALE = (169, 236, 235)
TEAL = (42, 141, 155)
MUTED = (25, 82, 99)
GRID = (12, 42, 55)
AMBER = (253, 176, 88)

# Block glyphs remain distinct when a display occupies a small part of the frame.
GLYPHS = {
    "A": (14, 17, 17, 31, 17, 17, 17), "À": (8, 4, 14, 17, 31, 17, 17),
    "B": (30, 17, 17, 30, 17, 17, 30),
    "C": (14, 17, 16, 16, 16, 17, 14), "D": (30, 17, 17, 17, 17, 17, 30),
    "E": (31, 16, 16, 30, 16, 16, 31), "F": (31, 16, 16, 30, 16, 16, 16),
    "G": (14, 17, 16, 23, 17, 17, 15), "H": (17, 17, 17, 31, 17, 17, 17),
    "I": (31, 4, 4, 4, 4, 4, 31), "J": (7, 2, 2, 2, 2, 18, 12),
    "K": (17, 18, 20, 24, 20, 18, 17), "L": (16, 16, 16, 16, 16, 16, 31),
    "M": (17, 27, 21, 21, 17, 17, 17), "N": (17, 25, 21, 19, 17, 17, 17),
    "O": (14, 17, 17, 17, 17, 17, 14), "P": (30, 17, 17, 30, 16, 16, 16),
    "Q": (14, 17, 17, 17, 21, 18, 13), "R": (30, 17, 17, 30, 20, 18, 17),
    "S": (15, 16, 16, 14, 1, 1, 30), "T": (31, 4, 4, 4, 4, 4, 4),
    "U": (17, 17, 17, 17, 17, 17, 14), "V": (17, 17, 17, 17, 17, 10, 4),
    "W": (17, 17, 17, 21, 21, 21, 10), "X": (17, 17, 10, 4, 10, 17, 17),
    "Y": (17, 17, 10, 4, 4, 4, 4), "Z": (31, 1, 2, 4, 8, 16, 31),
    "0": (14, 17, 19, 21, 25, 17, 14), "1": (4, 12, 4, 4, 4, 4, 14),
    "2": (14, 17, 1, 6, 8, 16, 31), "3": (30, 1, 1, 14, 1, 1, 30),
    "4": (2, 6, 10, 18, 31, 2, 2), "5": (31, 16, 16, 30, 1, 1, 30),
    "6": (14, 16, 16, 30, 17, 17, 14), "7": (31, 1, 2, 4, 8, 8, 8),
    "8": (14, 17, 17, 14, 17, 17, 14), "9": (14, 17, 17, 15, 1, 1, 14),
    " ": (0, 0, 0, 0, 0, 0, 0), "-": (0, 0, 0, 31, 0, 0, 0),
    "+": (0, 4, 4, 31, 4, 4, 0), ".": (0, 0, 0, 0, 0, 12, 12),
    "/": (1, 2, 2, 4, 8, 8, 16), "%": (17, 2, 2, 4, 8, 8, 17),
}


class Display:
    def __init__(self, width, height):
        self.width = width
        self.height = height
        y, x = np.ogrid[:height, :width]
        vignette = np.maximum(0, 1 - ((x / width - 0.5) ** 2 + (y / height - 0.5) ** 2) * 1.8)
        self.pixels = np.array([3, 10, 17]) + vignette[..., None] * np.array([2, 8, 11])

    def bounds(self, x0, y0, x1, y1):
        return (
            max(0, math.floor(x0)), max(0, math.floor(y0)),
            min(self.width, math.ceil(x1)), min(self.height, math.ceil(y1)),
        )

    def line(self, start, end, color, width=2):
        x0, y0 = start
        x1, y1 = end
        radius = width / 2
        left, top, right, bottom = self.bounds(
            min(x0, x1) - radius - 1, min(y0, y1) - radius - 1,
            max(x0, x1) + radius + 1, max(y0, y1) + radius + 1,
        )
        if right <= left or bottom <= top:
            return
        y, x = np.ogrid[top:bottom, left:right]
        dx, dy = x1 - x0, y1 - y0
        projection = np.clip(((x - x0) * dx + (y - y0) * dy) / max(dx * dx + dy * dy, 1), 0, 1)
        distance = np.hypot(x - x0 - dx * projection, y - y0 - dy * projection)
        coverage = np.clip(radius + 0.5 - distance, 0, 1)[..., None]
        area = self.pixels[top:bottom, left:right]
        area[:] += (np.asarray(color) - area) * coverage

    def path(self, points, color, width=2):
        for start, end in zip(points, points[1:]):
            self.line(start, end, color, width)

    def circle(self, center, radius, color, width=2):
        self.arc(center, radius, 0, 360, color, width)

    def arc(self, center, radius, start, stop, color, width=2):
        angles = np.radians(np.linspace(start, stop, max(2, round((stop - start) / 3) + 1)))
        x, y = center
        points = list(zip(x + np.cos(angles) * radius, y + np.sin(angles) * radius))
        self.path(points, color, width)

    def fill(self, x, y, width, height, color):
        left, top, right, bottom = self.bounds(x, y, x + width, y + height)
        self.pixels[top:bottom, left:right] = color

    def text(self, x, y, value, color=CYAN, scale=3):
        for index, character in enumerate(value):
            for row, pattern in enumerate(GLYPHS[character]):
                for column in range(5):
                    if pattern & (1 << (4 - column)):
                        self.fill(x + (index * 6 + column) * scale, y + row * scale, scale, scale, color)

    def ticks(self, x, y, count, spacing, length=8):
        for index in range(count):
            tick = length if index % 5 == 0 else length / 2
            self.line((x + index * spacing, y), (x + index * spacing, y + tick), MUTED)

    def meter(self, x, y, active, count=12, color=TEAL):
        for index in range(count):
            self.fill(x + index * 25, y, 19, 9, color if index < active else GRID)

    def frame(self, title, mode, footer, channel):
        width, height = self.width, self.height
        self.path([(20, 60), (20, 36), (36, 20), (width - 36, 20),
                   (width - 20, 36), (width - 20, height - 36), (width - 36, height - 20),
                   (36, height - 20), (20, height - 36), (20, 60)], MUTED)
        self.fill(31, 32, 7, 26, CYAN)
        self.text(52, 33, title, PALE, 4)
        self.text(width - 43 - 18 * len(mode), 38, mode, TEAL)
        self.line((31, 74), (width - 31, 74), MUTED)
        self.line((31, height - 62), (width - 31, height - 62), MUTED)
        self.text(35, height - 47, footer, TEAL, 2)
        self.text(width - 38 - 12 * len(channel), height - 47, channel, CYAN, 2)

    def png(self):
        rng = np.random.default_rng(23)
        scan_lines = np.ones((self.height, 1, 1))
        scan_lines[::4] = 0.86
        grain = rng.normal(0, 0.58, (self.height, self.width, 1))
        rgb = np.clip(self.pixels * scan_lines + grain, 0, 255).astype(np.uint8)
        rows = b"".join(b"\0" + row.tobytes() for row in rgb)

        def chunk(name, data):
            return struct.pack(">I", len(data)) + name + data + struct.pack(">I", zlib.crc32(name + data))

        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", self.width, self.height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(rows, 7))
            + chunk(b"IEND", b"")
        )


def radar():
    display = Display(1024, 512)
    center = (264, 261)
    radius = 145
    x, y = center
    clipped_y, clipped_x = np.ogrid[y - radius:y + radius, x - radius:x + radius]
    offset_x, offset_y = clipped_x - x, clipped_y - y
    angles = np.degrees(np.arctan2(offset_y, offset_x))
    sweep = (angles + 37) % 360
    beam = np.clip(1 - sweep / 74, 0, 1) * (np.hypot(offset_x, offset_y) < radius)
    display.pixels[y - radius:y + radius, x - radius:x + radius] += beam[..., None] * np.array([3, 28, 29])
    for distance in (36, 72, 108, radius):
        display.circle(center, distance, MUTED if distance == radius else GRID)
    for index in range(72):
        angle = math.tau * index / 72
        direction = math.cos(angle), math.sin(angle)
        inner = radius + 6
        outer = radius + (21 if index % 6 == 0 else 13)
        display.line((x + inner * direction[0], y + inner * direction[1]),
                     (x + outer * direction[0], y + outer * direction[1]),
                     TEAL if index % 6 == 0 else MUTED)
    display.line((x - radius, y), (x + radius, y), GRID)
    display.line((x, y - radius), (x, y + radius), GRID)
    display.line(center, (x + 116, y - 87), TEAL, 2.5)
    display.path([(x - 8, y + 9), (x, y - 9), (x + 8, y + 9), (x, y + 5), (x - 8, y + 9)], PALE)
    for target_x, target_y in ((181, 309), (292, 363), (213, 177)):
        display.circle((target_x, target_y), 4, TEAL, 3)
    target_x, target_y = 341, 210
    display.path([(target_x - 8, target_y), (target_x, target_y - 8), (target_x + 8, target_y),
                  (target_x, target_y + 8), (target_x - 8, target_y)], AMBER, 2.6)
    display.path([(355, 210), (382, 198), (436, 198)], AMBER)
    display.text(394, 179, "01", AMBER, 2)
    display.text(248, 83, "000", TEAL, 2)
    display.text(468, 254, "090", TEAL, 2)
    display.text(62, 254, "270", TEAL, 2)
    display.text(248, 425, "180", TEAL, 2)

    display.line((535, 86), (535, 437), MUTED)
    display.text(568, 98, "CONTATTI", TEAL)
    display.text(568, 127, "01", PALE, 8)
    display.text(704, 149, "FIRMA VEGA", AMBER, 3)
    display.fill(704, 129, 10, 10, AMBER)
    display.line((568, 201), (976, 201), GRID)
    display.text(568, 216, "PORTATA", TEAL)
    display.text(568, 247, "24.0 KM", CYAN, 5)
    display.meter(568, 295, 15, 16)
    display.text(568, 333, "RITORNO", TEAL, 2)
    display.ticks(568, 415, 35, 12)
    for row in (362, 383, 404):
        display.line((568, row), (976, row), GRID)
    waveform = [(568 + index * 12, 404 - offset) for index, offset in enumerate(
        (5, 6, 6, 9, 5, 9, 7, 13, 9, 17, 8, 10, 14, 30, 12, 15, 7, 14,
         8, 11, 17, 7, 11, 48, 23, 7, 11, 6, 12, 6, 8, 11, 4, 7, 3))]
    display.path(waveform, TEAL)
    display.frame("RADAR TATTICO", "SR-01", "SENSORI / BANDA X", "TRACCIA 01")
    return display


def systems():
    display = Display(960, 582)
    for x in range(55, 537, 30):
        for y in range(95, 501, 30):
            display.fill(x, y, 2, 2, MUTED)
    display.line((523, 90), (523, 502), MUTED)
    center = 277
    front_to_back = [(0, 156), (24, 166), (39, 197), (52, 215), (113, 227),
                     (178, 260), (202, 293), (199, 338), (158, 369), (77, 387),
                     (56, 410), (31, 414), (24, 385), (0, 391)]
    modules = [
        [(39, 197), (31, 255), (34, 337), (24, 385)],
        [(52, 215), (74, 251), (146, 263), (178, 285), (179, 331),
         (142, 352), (77, 365), (56, 410)],
        [(64, 283), (98, 272), (155, 286), (166, 307), (154, 329),
         (99, 342), (64, 330), (64, 283)],
        [(90, 283), (104, 294), (104, 324), (90, 334)],
        [(131, 281), (143, 294), (143, 320), (131, 337)],
        [(0, 177), (15, 189), (25, 216), (17, 248), (0, 258)],
        [(0, 273), (16, 280), (18, 329), (11, 350), (0, 356)],
    ]
    for sign in (-1, 1):
        display.path([(center + sign * x, y) for x, y in front_to_back], CYAN, 3)
        for module in modules:
            display.path([(center + sign * x, y) for x, y in module], TEAL)
    display.line((center, 128), (center, 458), MUTED)
    display.path([(178, 308), (137, 308), (112, 238), (59, 238)], TEAL)
    display.text(60, 211, "A1", PALE, 3)
    display.path([(385, 307), (415, 307), (452, 387), (495, 387)], TEAL)
    display.text(459, 400, "A2", PALE, 3)
    display.circle((178, 308), 6, CYAN, 2)
    display.circle((385, 307), 6, CYAN, 2)
    display.text(60, 476, "CELLA ENERGETICA / A1-A2", TEAL, 2)

    for y, label, value, segments in ((110, "SCUDO", "98%", 12), (244, "ENERGIA", "87%", 10),
                                           (378, "TERMICO", "32%", 4)):
        display.text(559, y, label, TEAL)
        display.text(559, y + 34, value, PALE, 7)
        display.meter(559, y + 106, segments, color=TEAL if segments > 4 else AMBER)
    display.frame("SISTEMI SPACER", "S-01", "DISTRIBUZIONE ENERGIA", "BUS PRIMARIO")
    return display


def attitude():
    display = Display(960, 582)
    panel_left, panel_right = 212, 748
    panel_top, panel_bottom = 141, 451
    y, x = np.ogrid[panel_top:panel_bottom, panel_left:panel_right]
    horizon = 293 + (x - 480) * 0.14
    field = display.pixels[panel_top:panel_bottom, panel_left:panel_right]
    field[:, :] = np.where((y < horizon)[..., None], (7, 27, 37), (8, 18, 24))
    display.path([(panel_left, panel_bottom), (panel_left, panel_top), (panel_right, panel_top),
                  (panel_right, panel_bottom), (panel_left, panel_bottom)], MUTED)
    display.line((panel_left, 255.5), (panel_right, 330.5), CYAN, 3)
    roll = 0.139
    for index in (-3, -2, -1, 1, 2, 3):
        center_y = 293 + index * 40
        half_width = 56 if index % 2 == 0 else 32
        start = (480 - half_width, center_y - half_width * roll)
        end = (480 + half_width, center_y + half_width * roll)
        display.line(start, end, TEAL if index % 2 == 0 else MUTED)
        if index % 2 == 0:
            display.text(404 - half_width // 5, int(start[1]) - 8, f"{abs(index) * 5:02}", TEAL, 2)
            display.text(544 + half_width // 5, int(end[1]) - 8, f"{abs(index) * 5:02}", TEAL, 2)
    display.path([(372, 291), (431, 291), (431, 307), (455, 307)], AMBER, 3)
    display.path([(588, 291), (529, 291), (529, 307), (505, 307)], AMBER, 3)
    display.circle((480, 293), 11, AMBER, 3)
    display.fill(478, 291, 5, 5, AMBER)
    display.ticks(240, 98, 25, 20)
    for x, label in ((275, "050"), (375, "060"), (557, "080"), (657, "090")):
        display.text(x, 115, label, TEAL, 2)
    display.fill(445, 87, 71, 41, GRID)
    display.text(457, 96, "072", PALE, 3)
    display.path([(471, 129), (480, 138), (489, 129)], CYAN)
    for left, right, label, value, unit in ((54, 185, "VEL", "28", "KM/S"),
                                            (775, 906, "ROTA", "+8", "DEG")):
        display.text(left + 17, 136, label, TEAL, 3)
        for index in range(16):
            y = 175 + index * 18
            tick = 15 if index % 4 == 0 else 7
            display.line((right - tick, y), (right, y), MUTED)
            if index % 4 == 0:
                display.text(left + 8, y - 6, f"{42 - index * 2:02}", TEAL, 2)
        display.fill(left + 12, 269, 101, 51, GRID)
        display.text(left + 22, 277, value, PALE, 5)
        display.text(left + 18, 476, unit, TEAL, 2)
    display.text(352, 476, "RIFERIMENTO INERZIALE", TEAL, 2)
    display.frame("ASSETTO / INS", "NAV-02", "VETTORE PRIMARIO", "PILOTA ACTARUS")
    return display


def scope():
    display = Display(992, 640)
    y, x = np.ogrid[:display.height, :display.width]
    center_x, center_y = 496, 332
    dx, dy = x - center_x, y - center_y
    distance = np.hypot(dx, dy)
    screen_glow = np.exp(-((dx / 392) ** 2 + (dy / 280) ** 2) * 2)
    display.pixels[:] = np.array([3, 10, 7]) + screen_glow[..., None] * np.array([5, 15, 8])

    grid = (17, 47, 28)
    range_line = (31, 98, 53)
    dim = (64, 158, 85)
    green = (91, 226, 122)
    contact = (152, 255, 164)
    radius = 218
    angle = np.degrees(np.arctan2(dy, dx))
    sweep = (angle + 58) % 360
    phosphor = np.clip(1 - sweep / 88, 0, 1) ** 2 * (distance < radius)
    display.pixels[:] += phosphor[..., None] * np.array([6, 33, 13])
    for column in range(72, 936, 48):
        display.line((column, 103), (column, 563), grid)
    for row in range(117, 570, 32):
        display.line((60, row), (932, row), grid)
    center = (center_x, center_y)
    for ring in (55, 109, 164, radius):
        display.circle(center, ring, range_line, 2.4)
    for index in range(60):
        radians = math.tau * index / 60
        tick = 12 if index % 5 == 0 else 6
        direction_x, direction_y = math.cos(radians), math.sin(radians)
        display.line(
            (center_x + (radius + 4) * direction_x, center_y + (radius + 4) * direction_y),
            (center_x + (radius + 4 + tick) * direction_x, center_y + (radius + 4 + tick) * direction_y),
            dim if index % 5 == 0 else range_line,
        )
    display.line((center_x - radius, center_y), (center_x + radius, center_y), range_line)
    display.line((center_x, center_y - radius), (center_x, center_y + radius), range_line)
    for offset in (-164, -109, -55, 55, 109, 164):
        display.line((center_x + offset, center_y - 6), (center_x + offset, center_y + 6), dim)
        display.line((center_x - 6, center_y + offset), (center_x + 6, center_y + offset), dim)
    display.line(center, (center_x + 115.52, center_y - 184.88), dim, 2.8)
    display.circle(center, 9, green, 2.2)
    display.fill(center_x - 2, center_y - 2, 5, 5, contact)
    for contact_x, contact_y, label in ((577, 226, "01"), (626, 318, "02"), (459, 414, "03")):
        display.pixels[:] += np.exp(-((x - contact_x) ** 2 + (y - contact_y) ** 2) / 82)[..., None] * np.array(
            [6, 26, 13]
        )
        display.path(
            [(contact_x - 8, contact_y), (contact_x, contact_y - 8), (contact_x + 8, contact_y),
             (contact_x, contact_y + 8), (contact_x - 8, contact_y)],
            contact,
            2.6,
        )
        display.fill(contact_x - 1, contact_y - 1, 3, 3, green)
        display.text(contact_x + 14, contact_y - 8, label, green, 2)

    display.line((69, 92), (923, 92), range_line)
    display.line((69, 570), (923, 570), range_line)
    display.text(72, 56, "SENSORE DI PROSSIMITÀ", green, 3)
    display.text(733, 56, "RAGGIO 24 KM", dim, 3)
    display.text(76, 586, "SCANSIONE ATTIVA", dim, 2)
    display.text(782, 586, "3 CONTATTI", green, 2)
    display.text(82, 316, "270", dim, 3)
    display.text(856, 316, "090", dim, 3)
    return display


def energy():
    display = Display(1024, 512)
    heading = (111, 150, 237)
    scale = (61, 91, 168)
    indigo = (81, 118, 218)
    dark_indigo = (23, 45, 99)
    light = (156, 184, 255)
    gold = (243, 181, 75)
    y, x = np.ogrid[:display.height, :display.width]
    glow = np.exp(-(((x - 542) / 450) ** 2 + ((y - 270) / 215) ** 2) * 2)
    display.pixels[:] = np.array([6, 11, 24]) + glow[..., None] * np.array([7, 12, 31])
    display.path(
        [(45, 76), (45, 54), (61, 38), (963, 38), (979, 54), (979, 458), (963, 474), (61, 474),
         (45, 458), (45, 76)], dark_indigo, 2.5
    )
    display.text(67, 55, "DISTRIBUZIONE ENERGIA", light, 4)
    display.text(826, 58, "AUX / 02", heading, 3)
    display.line((64, 96), (960, 96), scale)
    display.line((532, 120), (532, 411), dark_indigo)
    for row, name, value, level, accent in (
        (124, "PROPULSIONE", "92%", 14, indigo),
        (220, "SCUDO", "81%", 13, indigo),
        (316, "CARICA", "64%", 10, gold),
    ):
        display.text(70, row, name, heading, 3)
        display.text(371, row - 4, value, light if accent == indigo else gold, 4)
        for index in range(16):
            display.fill(70 + index * 26, row + 39, 20, 17, accent if index < level else dark_indigo)
        display.line((70, row + 68), (484, row + 68), dark_indigo)

    display.text(565, 125, "ASSORBIMENTO", heading, 3)
    display.text(821, 125, "18.4 MW", gold, 3)
    for column in range(567, 949, 32):
        display.line((column, 175), (column, 365), dark_indigo)
    for row in range(175, 371, 38):
        display.line((567, row), (951, row), dark_indigo)
    sampled = (11, 16, 15, 28, 12, 21, 21, 17, 33, 27, 35, 29, 21, 55, 88, 28, 38,
               44, 71, 48, 37, 46, 22, 38, 63, 54, 46, 63, 58, 49, 50, 42, 43)
    wave = [(567 + index * 12, 360 - 1.8 * value) for index, value in enumerate(sampled)]
    wave_level = np.interp(x, [point[0] for point in wave], [point[1] for point in wave])
    wave_fill = (y >= wave_level) & (y <= 363) & (x >= 567) & (x <= 951)
    display.pixels[:] += wave_fill[..., None] * np.array([6, 12, 27])
    display.path(wave, indigo, 3)
    peak_x, peak_y = wave[sampled.index(max(sampled))]
    display.circle((peak_x, peak_y), 6, gold, 2.8)
    display.path([(peak_x + 5, peak_y - 5), (peak_x + 28, peak_y - 25), (peak_x + 68, peak_y - 25)], gold)
    display.text(567, 387, "-12 S", heading, 2)
    display.text(917, 387, "0 S", heading, 2)
    display.line((64, 426), (960, 426), scale)
    display.fill(68, 443, 8, 8, gold)
    display.text(88, 439, "CIRCUITO SECONDARIO", heading, 2)
    display.text(818, 439, "STABILE", light, 3)
    return display


DISPLAY_ART = {
    "radar": radar,
    "systems": systems,
    "attitude": attitude,
    "scope": scope,
    "energy": energy,
}


def instrument_texture(kind):
    """Return the packed sRGB Blender image for an instrument face."""
    import bpy

    name = f"spacer-{kind}.png"
    existing = bpy.data.images.get(name)
    if existing is not None:
        return existing
    with tempfile.TemporaryDirectory(prefix="spacer-instrument-") as temporary:
        path = Path(temporary) / name
        path.write_bytes(DISPLAY_ART[kind]().png())
        image = bpy.data.images.load(str(path))
        image.colorspace_settings.name = "sRGB"
        image.pack()
        image.filepath = f"//{name}"
    return image


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="directory for the PNG previews")
    arguments = parser.parse_args()
    arguments.output.mkdir(parents=True, exist_ok=True)
    for kind, draw in DISPLAY_ART.items():
        (arguments.output / f"spacer-{kind}.png").write_bytes(draw().png())
