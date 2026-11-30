"""The channel's low-poly 3D world, built in code and drawn by headless Blender.

Everything here is original and made from simple shapes: two recurring
characters, a few sets, props and a small library of movements. A scene is
described as data (see STAGE.md) and rendered frame by frame.

Axes: X is right, Y is away from the camera, Z is up. Characters face the
camera (towards -Y) when their "face" angle is 0.
"""
from __future__ import annotations

import json
import math
import os
import random
import zlib
from typing import Any, Callable

import bpy
import bmesh  # noqa: I001  (bmesh only imports after bpy)
from mathutils import Vector

from . import config, motion

FPS = 15                # low frame rate on purpose, like an old console
REMASTER = config.REMASTER
# "flat2d": the characters are flat 2D cartoons (one flat colour per part, no
# shading, thick black outlines drawn by Freestyle, dot eyes) standing in the
# detailed 3D sets, which get soft daylight, smooth shading and a shallow focus.
FLAT2D = config.FLAT2D
OUTLINE_PX = float(os.environ.get("FLAT2D_OUTLINE", "3.0"))   # line width at the render size (540 wide)
FSTOP = float(os.environ.get("FLAT2D_FSTOP", "0.8"))          # lower = blurrier background
CARTOON = "cartoon"     # collection of the parts that get outlines
_cartoon = [False]      # True while a character (or a floating head) is being built
# "remaster": rendered at half the final size with smooth edges, so the extra
# detail survives; "classic": small and chunky, scaled up with hard pixels.
RES = (540, 960) if REMASTER else (360, 640)
AMBIENT = 0.34 if REMASTER else 0.42   # fill light baked into every material
RIM = 0.32              # remaster: soft light on the outline of every shape
RES_LANDSCAPE = (RES[1], RES[0])  # long-form videos (16:9), same pixel count
LANDSCAPE_SENSOR = 25   # mm; vertical sensor size for landscape shots (portrait uses 36)

sin, cos, pi = math.sin, math.cos, math.pi
Updater = Callable[[float, float], None]   # (seconds, scene length)


# --- basics ---------------------------------------------------------------

def rgb(hex_color: str) -> tuple[float, float, float]:
    """#rrggbb to linear colour."""
    h = hex_color.lstrip("#")
    vals = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return tuple(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in vals)


_materials: dict[tuple, Any] = {}


def flat_material(color: str, glow: float = 0.0):
    """Flat 2D cartoon paint: exactly the colour, no light or shadow on it."""
    key = ("flat", color, glow)
    if key in _materials:
        return _materials[key]
    mat = bpy.data.materials.new(f"flat_{color}_{glow}")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    emission = nodes.new("ShaderNodeEmission")
    emission.inputs["Color"].default_value = (*rgb(color), 1)
    emission.inputs["Strength"].default_value = max(glow, 1.0)
    links.new(emission.outputs["Emission"], out.inputs["Surface"])
    _materials[key] = mat
    return mat


def _cartoon_collection():
    coll = bpy.data.collections.get(CARTOON)
    if coll is None:
        coll = bpy.data.collections.new(CARTOON)
        bpy.context.scene.collection.children.link(coll)
    return coll


def material(color: str, glow: float = 0.0, checker: str | None = None, tiles: float = 1.0):
    key = (color, glow, checker, tiles)
    if key in _materials:
        return _materials[key]
    mat = bpy.data.materials.new(f"m_{color}_{glow}_{checker}")
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    diffuse = nodes.new("ShaderNodeBsdfDiffuse")
    emission = nodes.new("ShaderNodeEmission")
    emission.name = "Emission"
    add = nodes.new("ShaderNodeAddShader")
    emission.inputs["Strength"].default_value = glow or AMBIENT
    if REMASTER:
        base = _painted(nodes, links, color, checker, tiles)
    elif checker:
        tex = nodes.new("ShaderNodeTexChecker")
        coord = nodes.new("ShaderNodeNewGeometry")   # world position: squares of 1/tiles metres
        tex.inputs["Color1"].default_value = (*rgb(color), 1)
        tex.inputs["Color2"].default_value = (*rgb(checker), 1)
        tex.inputs["Scale"].default_value = tiles
        links.new(coord.outputs["Position"], tex.inputs["Vector"])
        base = tex.outputs["Color"]
    else:
        base = None
    if base is not None:
        links.new(base, diffuse.inputs["Color"])
        links.new(base, emission.inputs["Color"])
    else:
        diffuse.inputs["Color"].default_value = (*rgb(color), 1)
        emission.inputs["Color"].default_value = (*rgb(color), 1)
    if REMASTER and not glow:
        # Soft rim light on the silhouette, tinted by the object's own colour.
        weight = nodes.new("ShaderNodeLayerWeight")
        weight.inputs["Blend"].default_value = 0.35
        power = nodes.new("ShaderNodeMath")
        power.operation = "POWER"
        links.new(weight.outputs["Facing"], power.inputs[0])
        power.inputs[1].default_value = 3.0
        rim = nodes.new("ShaderNodeEmission")
        tint = [0.55 + 0.45 * c for c in rgb(color)]
        rim.inputs["Color"].default_value = (*tint, 1)
        rim_k = nodes.new("ShaderNodeMath")
        rim_k.operation = "MULTIPLY"
        links.new(power.outputs[0], rim_k.inputs[0])
        rim_k.inputs[1].default_value = RIM
        links.new(rim_k.outputs[0], rim.inputs["Strength"])
        add2 = nodes.new("ShaderNodeAddShader")
        links.new(diffuse.outputs["BSDF"], add.inputs[0])
        links.new(emission.outputs["Emission"], add.inputs[1])
        links.new(add.outputs["Shader"], add2.inputs[0])
        links.new(rim.outputs["Emission"], add2.inputs[1])
        links.new(add2.outputs["Shader"], out.inputs["Surface"])
    else:
        links.new(diffuse.outputs["BSDF"], add.inputs[0])
        links.new(emission.outputs["Emission"], add.inputs[1])
        links.new(add.outputs["Shader"], out.inputs["Surface"])
    _materials[key] = mat
    return mat


def _shade(hex_color: str, k: float) -> tuple[float, float, float, float]:
    return (*[min(c * k, 1.0) for c in rgb(hex_color)], 1)


def _painted(nodes, links, color: str, checker: str | None, tiles: float):
    """Hand-painted look: soft blotches of a lighter and darker tone of the
    colour, and for floors a gentle mix of the two tile colours."""
    coord = nodes.new("ShaderNodeNewGeometry")
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 3.0
    noise.inputs["Detail"].default_value = 3.0
    noise.inputs["Roughness"].default_value = 0.55
    links.new(coord.outputs["Position"], noise.inputs["Vector"])
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "EASE"
    ramp.color_ramp.elements[0].position = 0.3
    ramp.color_ramp.elements[1].position = 0.7
    ramp.color_ramp.elements[0].color = _shade(color, 0.9)
    ramp.color_ramp.elements[1].color = _shade(color, 1.06)
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    if not checker:
        return ramp.outputs["Color"]
    # floors and paths: large painted patches of both colours, the tiles faint
    patches = nodes.new("ShaderNodeTexNoise")
    patches.inputs["Scale"].default_value = 0.35 * max(tiles, 0.2)
    patches.inputs["Detail"].default_value = 2.0
    links.new(coord.outputs["Position"], patches.inputs["Vector"])
    mix = nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    links.new(patches.outputs["Fac"], mix.inputs["Factor"])
    links.new(ramp.outputs["Color"], mix.inputs["A"])
    mix.inputs["B"].default_value = _shade(checker, 1.0)
    tex = nodes.new("ShaderNodeTexChecker")
    tex.inputs["Color1"].default_value = (1, 1, 1, 1)
    tex.inputs["Color2"].default_value = (0.9, 0.9, 0.9, 1)
    tex.inputs["Scale"].default_value = tiles
    links.new(coord.outputs["Position"], tex.inputs["Vector"])
    faint = nodes.new("ShaderNodeMix")
    faint.data_type = "RGBA"
    faint.blend_type = "MULTIPLY"
    faint.inputs["Factor"].default_value = 1.0
    links.new(mix.outputs["Result"], faint.inputs["A"])
    links.new(tex.outputs["Color"], faint.inputs["B"])
    return faint.outputs["Result"]


def joint(name: str, loc=(0, 0, 0), parent=None):
    obj = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = loc
    obj.parent = parent
    return obj


def _chamfered_box(size) -> Any:
    """A box with its edges cut off at an angle (one flat bevel), built at its
    real size (scale 1) so the cut is even. Still flat shaded: every face shows."""
    w, d, h = (max(abs(v), 1e-4) for v in size)
    mesh = bpy.data.meshes.new("box")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector((v.co.x * w, v.co.y * d, v.co.z * h))
    bevel = min(min(w, d, h) * 0.18, 0.035)
    if bevel > 0.004:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=1, profile=0.5, affect="EDGES")
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new("box", mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def shape(kind: str, color: str, size=(1, 1, 1), loc=(0, 0, 0), rot=(0, 0, 0), parent=None,
          glow: float = 0.0, sides: int = 6, top: float = 1.0, checker: str | None = None,
          tiles: float = 1.0):
    """One part. Sizes are full width, depth and height.

    Everything is flat shaded, so the polygons show. The remaster style uses
    more of them than classic: chamfered boxes, 8-sided tubes, 80-face balls.
    A tube with 4 sides or fewer keeps its shape (pyramids, roofs, flames)."""
    obj = None
    big = REMASTER and max(abs(v) for v in size) > 3   # hills, the sun: a few more faces
    toon = FLAT2D and _cartoon[0]
    if toon and kind in ("tube", "ball", "head", "ring"):   # round, smooth outlines
        return _toon_shape(kind, color, size, loc, rot, parent, glow, sides, top)
    if REMASTER and kind == "box":
        obj = _chamfered_box(size)
    elif kind == "box":
        bpy.ops.mesh.primitive_cube_add(size=1)
    elif kind == "tube":      # cylinder or cone, `top` is the top radius ratio
        n = max(8, round(sides * 1.5)) if REMASTER and sides > 4 else sides
        bpy.ops.mesh.primitive_cone_add(vertices=n, radius1=0.5, radius2=0.5 * top, depth=1)
    elif kind == "ball":
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=(3 if big else 2) if REMASTER else 1, radius=0.5)
    elif kind == "head":
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3 if big else 2, radius=0.5)
    elif kind == "ring":
        if REMASTER:
            bpy.ops.mesh.primitive_torus_add(major_segments=12, minor_segments=4,
                                             major_radius=0.5, minor_radius=0.09)
        else:
            bpy.ops.mesh.primitive_torus_add(major_segments=8, minor_segments=3,
                                             major_radius=0.5, minor_radius=0.09)
    elif kind == "plane":
        bpy.ops.mesh.primitive_plane_add(size=1)
    else:
        raise ValueError(kind)
    if obj is None:
        obj = bpy.context.active_object
        obj.scale = size
    obj.location = loc
    obj.rotation_euler = [math.radians(a) for a in rot]
    if toon:
        obj.data.materials.append(flat_material(color, glow))
        _to_cartoon(obj)
    else:
        obj.data.materials.append(material(color, glow, checker, tiles))
        if FLAT2D and kind in ("tube", "ball") and (sides > 4 or kind == "ball"):
            _smooth(obj)
    obj.parent = parent
    return obj


def _smooth(obj) -> None:
    """flat2d sets: smooth curved surfaces, crisp edges where faces meet at an angle."""
    for poly in obj.data.polygons:
        poly.use_smooth = True
    try:
        obj.data.set_sharp_from_angle(angle=math.radians(40))
    except (AttributeError, TypeError):
        pass


def _to_cartoon(obj) -> None:
    for coll in list(obj.users_collection):
        coll.objects.unlink(obj)
    _cartoon_collection().objects.link(obj)


def _toon_shape(kind, color, size, loc, rot, parent, glow, sides, top):
    """A character part for flat2d: many sides so the outline is round."""
    if kind == "tube":
        n = sides if sides <= 4 and top == 0 else 20
        bpy.ops.mesh.primitive_cone_add(vertices=max(n, 3), radius1=0.5, radius2=0.5 * top, depth=1)
    elif kind in ("ball", "head"):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=12, radius=0.5)
    else:   # ring
        bpy.ops.mesh.primitive_torus_add(major_segments=24, minor_segments=8, major_radius=0.5, minor_radius=0.09)
    obj = bpy.context.active_object
    obj.scale = size
    obj.location = loc
    obj.rotation_euler = [math.radians(a) for a in rot]
    obj.data.materials.append(flat_material(color, glow))
    obj.parent = parent
    _to_cartoon(obj)
    return obj


def deg(obj, x=0.0, y=0.0, z=0.0) -> None:
    obj.rotation_euler = (math.radians(x), math.radians(y), math.radians(z))


def ease(x: float) -> float:
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


# --- characters -----------------------------------------------------------

LOOKS: dict[str, dict[str, Any]] = {
    "youth": dict(scale=1.0, skin="#f2c39a", top="#d62828", legs="#f2c39a", shorts="#7a7f8a",
                  shoes="#f4f4f4", shoe_tip="#f08a24", hair="#1d2a6b", hair_style="spikes",
                  stripe="#ffffff", pack="#2f9e44", wide=1.0, mood="worried"),
    "philosopher": dict(scale=0.76, skin="#eab892", top="#d9a521", legs="#6b4a2f", shorts="#6b4a2f",
                        shoes="#3d2b1f", shoe_tip="#3d2b1f", hair=None, hair_style="bald",
                        beard="#f5f5f5", glasses=True, shirt="#1f9aa0", coat=True, cane=True,
                        wide=1.25, head=1.18, mood="calm"),
    "father": dict(scale=1.05, skin="#e0ac85", top="#5c6370", legs="#3f444d", shorts="#3f444d",
                   shoes="#222222", shoe_tip="#222222", hair="#4a4038", hair_style="flat",
                   tie="#b02a37", wide=1.2, mood="angry"),
    "grey": dict(scale=0.98, skin="#a9adb5", top="#8a8f98", legs="#70757d", shorts="#70757d",
                 shoes="#5a5e65", shoe_tip="#5a5e65", hair=None, hair_style="bald", wide=1.05,
                 mood="plain"),
}

HEADS: dict[str, dict[str, Any]] = {
    "mom": dict(skin="#f0c2a2", hair="#7a3b1d", hair_style="bun", mood="sad"),
    "boss": dict(skin="#e3a987", hair="#2b2b2b", hair_style="flat", mood="angry", tie="#b02a37"),
    "stranger": dict(skin="#d9b08c", hair="#e0b83a", hair_style="spikes", mood="smirk"),
}


def build_face(head, look: dict[str, Any], r: float, mood: str) -> dict[str, Any]:
    """Eyes, brows and mouth stuck on the front of the head."""
    if FLAT2D:
        return build_face_flat(head, look, r, mood)
    if REMASTER:
        return build_face_remaster(head, look, r, mood)
    front = -r * 0.92
    parts: dict[str, Any] = {"brows": [], "eyes": []}
    for side in (-1, 1):
        eye = shape("box", "#ffffff", (r * 0.42, r * 0.1, r * 0.46), (side * r * 0.36, front, r * 0.12), parent=head)
        shape("box", "#16161d", (r * 0.2, r * 0.1, r * 0.26), (side * r * 0.33, front - r * 0.04, r * 0.08), parent=head)
        tilt = {"worried": 18, "sad": 22, "angry": -24, "smirk": -8, "tired": 10}.get(mood, 0) * side
        brow_color = look.get("beard") or look.get("hair") or "#3a2d25"
        brow = shape("box", brow_color, (r * 0.5, r * 0.1, r * 0.11),
                     (side * r * 0.36, front - r * 0.02, r * 0.46), rot=(0, tilt, 0), parent=head)
        parts["eyes"].append(eye)
        parts["brows"].append(brow)
    happy = mood in ("happy", "calm", "smirk")
    mouth_w = r * (0.5 if happy else 0.3)
    parts["mouth"] = shape("box", "#5a1f1f", (mouth_w, r * 0.1, r * 0.1), (0, front, -r * 0.42), parent=head)
    if happy:
        for side in (-1, 1):
            shape("box", "#5a1f1f", (r * 0.1, r * 0.1, r * 0.1), (side * mouth_w * 0.6, front, -r * 0.34), parent=head)
    if mood in ("sad", "worried", "angry"):
        for side in (-1, 1):
            shape("box", "#5a1f1f", (r * 0.1, r * 0.1, r * 0.1), (side * mouth_w * 0.6, front, -r * 0.5), parent=head)
    return parts


def build_face_remaster(head, look: dict[str, Any], r: float, mood: str) -> dict[str, Any]:
    """Rounder face: glossy eyes with a pupil and a highlight, soft brows, a
    small nose, a mouth with a lip line and a hint of cheeks."""
    front = -r * 0.9
    parts: dict[str, Any] = {"brows": [], "eyes": []}
    tilt_of = {"worried": 18, "sad": 22, "angry": -24, "smirk": -8, "tired": 10}
    lid = {"tired": 0.55, "angry": 0.75, "smirk": 0.8}.get(mood, 1.0)
    brow_color = look.get("beard") or look.get("hair") or "#3a2d25"
    for side in (-1, 1):
        x = side * r * 0.36
        eye = shape("ball", "#fbfbf7", (r * 0.4, r * 0.2, r * 0.5 * lid), (x, front + r * 0.02, r * 0.1), parent=head)
        shape("ball", "#2a1d16", (r * 0.25, r * 0.12, r * 0.31 * lid), (x - side * r * 0.03, front - r * 0.06, r * 0.07), parent=head)
        shape("ball", "#0d0b0f", (r * 0.13, r * 0.08, r * 0.17 * lid), (x - side * r * 0.03, front - r * 0.11, r * 0.07), parent=head)
        shape("ball", "#ffffff", (r * 0.08, r * 0.05, r * 0.08), (x - side * r * 0.08, front - r * 0.15, r * 0.15), parent=head, glow=1.6)
        if lid < 1.0:   # heavy eyelid in skin colour
            shape("ball", look["skin"], (r * 0.44, r * 0.2, r * 0.2), (x, front - r * 0.02, r * 0.1 + r * 0.25 * lid), parent=head)
        tilt = tilt_of.get(mood, 0) * side
        brow = shape("box", brow_color, (r * 0.46, r * 0.1, r * 0.1),
                     (x, front - r * 0.01, r * 0.46), rot=(0, tilt, 0), parent=head)
        parts["eyes"].append(eye)
        parts["brows"].append(brow)
        shape("ball", "#e8857a", (r * 0.26, r * 0.08, r * 0.14), (side * r * 0.56, front + r * 0.12, -r * 0.22), parent=head)
    shape("ball", look["skin"], (r * 0.2, r * 0.22, r * 0.18), (0, front - r * 0.08, -r * 0.12), parent=head)
    happy = mood in ("happy", "calm", "smirk")
    mouth_w = r * (0.46 if happy else 0.3)
    parts["mouth"] = shape("box", "#5a1f24", (mouth_w, r * 0.1, r * 0.1), (0, front + r * 0.01, -r * 0.42), parent=head)
    corner = 0.08 if happy else (-0.06 if mood in ("sad", "worried", "angry") else 0.0)
    if corner:
        for side in (-1, 1):
            shape("ball", "#5a1f24", (r * 0.1, r * 0.09, r * 0.1),
                  (side * mouth_w * 0.55, front + r * 0.01, -r * 0.42 + r * corner), parent=head)
    return parts


def build_face_flat(head, look: dict[str, Any], r: float, mood: str) -> dict[str, Any]:
    """Flat 2D cartoon face: two black dot eyes, short brow strokes, a dark mouth
    line and a soft blush. Few parts, so it reads at a glance."""
    front = -r * 0.93
    parts: dict[str, Any] = {"brows": [], "eyes": []}
    tilt_of = {"worried": 18, "sad": 22, "angry": -24, "smirk": -8, "tired": 10}
    lid = {"tired": 0.6, "angry": 0.8, "smirk": 0.8}.get(mood, 1.0)
    for side in (-1, 1):
        x = side * r * 0.32
        eye = shape("ball", "#141414", (r * 0.17, r * 0.12, r * 0.24 * lid), (x, front, r * 0.08), parent=head)
        tilt = tilt_of.get(mood, 0) * side
        brow = shape("box", "#141414", (r * 0.34, r * 0.08, r * 0.07),
                     (x, front - r * 0.01, r * 0.46), rot=(0, tilt, 0), parent=head)
        parts["eyes"].append(eye)
        parts["brows"].append(brow)
        shape("ball", "#f08c84", (r * 0.22, r * 0.06, r * 0.12), (side * r * 0.55, front + r * 0.1, -r * 0.18), parent=head)
    happy = mood in ("happy", "calm", "smirk")
    mouth_w = r * (0.42 if happy else 0.28)
    parts["mouth"] = shape("box", "#3a1418", (mouth_w, r * 0.08, r * 0.08), (0, front + r * 0.02, -r * 0.4), parent=head)
    corner = 0.07 if happy else (-0.06 if mood in ("sad", "worried", "angry") else 0.0)
    if corner:
        for side in (-1, 1):
            shape("box", "#3a1418", (r * 0.12, r * 0.08, r * 0.07),
                  (side * mouth_w * 0.58, front + r * 0.02, -r * 0.4 + r * corner),
                  rot=(0, -side * (30 if corner > 0 else -30), 0), parent=head)
    return parts


def build_head(parent, look: dict[str, Any], r: float, mood: str, z: float = 0.0):
    neck = joint("neck", (0, 0, z), parent)
    head = shape("head", look["skin"], (r * 2, r * 2, r * 2.05), (0, 0, r * 0.9), parent=neck)
    # children of `head` live in its scaled space, so use unit sizes
    unit = 0.5
    style = look.get("hair_style")
    if REMASTER:
        for side in (-1, 1):   # ears
            shape("ball", look["skin"], (0.14, 0.1, 0.24), (side * 0.48, 0.04, 0.02), parent=head)
        if style in ("spikes", "flat", "bun"):   # hair hugs the skull instead of a block on top
            low = 0.08 if style == "spikes" else 0.0
            shape("ball", look["hair"], (1.06, 1.04, 0.86 - low), (0, 0.06, 0.2 - low), parent=head)
            shape("ball", look["hair"], (1.04, 0.5, 0.7), (0, 0.24, 0.02), parent=head)
    if style == "spikes":
        for x, y, tilt in ((-0.28, 0.0, 28), (0.0, -0.12, -6), (0.28, 0.0, -28), (-0.12, 0.25, 12), (0.14, 0.22, -14)):
            shape("tube", look["hair"], (0.42, 0.42, 0.6), (x, y, unit * (1.05 if REMASTER else 0.95)), rot=(-18, tilt, 0),
                  parent=head, sides=7 if REMASTER else 4, top=0.0)
    elif style == "flat" and REMASTER:   # side parting with a soft fringe
        shape("ball", look["hair"], (0.7, 0.3, 0.26), (-0.12, -0.3, 0.36), rot=(0, -12, 0), parent=head)
    elif style == "flat":
        shape("box", look["hair"], (0.92, 0.9, 0.3), (0, 0.06, unit * 0.82), parent=head)
    elif style == "bun" and REMASTER:
        shape("ball", look["hair"], (0.42, 0.42, 0.42), (0, 0.3, unit * 1.12), parent=head)
        shape("ring", look["hair"], (0.36, 0.36, 0.5), (0, 0.3, unit * 1.12), rot=(90, 0, 0), parent=head)
    elif style == "bun":
        shape("box", look["hair"], (0.96, 0.9, 0.34), (0, 0.08, unit * 0.8), parent=head)
        shape("ball", look["hair"], (0.45, 0.45, 0.45), (0, 0.2, unit * 1.35), parent=head)
    face = build_face(head, look, unit, mood)
    if look.get("beard"):
        shape("tube", look["beard"], (0.8, 0.5, 0.7), (0, -0.3, -unit * 0.95), rot=(180, 0, 0),
              parent=head, sides=5, top=0.0)
        if REMASTER:   # moustache over the lip, a fuller chin
            for side in (-1, 1):
                shape("ball", look["beard"], (0.3, 0.16, 0.13), (side * 0.12, -0.47, -0.13), rot=(0, side * 14, 0), parent=head)
            shape("ball", look["beard"], (0.74, 0.5, 0.42), (0, -0.2, -0.36), parent=head)
    if look.get("glasses"):
        for side in (-1, 1):
            shape("ring", "#2b2b33", (0.4, 0.4, 0.4), (side * 0.18, -unit * 0.99, 0.06), rot=(90, 0, 0), parent=head)
    return neck, head, face


BROW_Z = 0.5 * 0.46     # brows sit at r * 0.46 in the head's unit space


class Character:
    """A segmented low-poly figure: body parts hang from joints we can turn."""

    def __init__(self, kind: str, pos=(0.0, 0.0), face: float = 0.0, mood: str | None = None,
                 carry: str | None = None, look: dict[str, Any] | None = None):
        look = look or LOOKS[kind]
        self.kind, self.look = kind, look
        _cartoon[0] = True
        try:
            self._build(kind, look, pos, face, mood, carry)
        finally:
            _cartoon[0] = False
        self.rest()

    def _build(self, kind, look, pos, face, mood, carry) -> None:
        s = look["scale"]
        self.s = s
        w = look["wide"]
        leg, torso_h, arm = 0.6 * s, 0.52 * s, 0.5 * s
        r_head = 0.25 * s * look.get("head", 1.0) * (1.0 if kind != "youth" else 1.05)
        self.leg = leg
        self.pos = Vector((pos[0], pos[1], pos[2] if len(pos) > 2 else 0.0))
        self.face_angle = face
        self.root = joint(f"{kind}_root", self.pos)
        self.body = joint("body", (0, 0, leg), self.root)

        if look.get("coat"):   # long cardigan that widens downwards
            shape("tube", look["top"], (0.52 * s * w, 0.42 * s * w, torso_h + 0.3 * s), (0, 0, torso_h / 2 - 0.15 * s),
                  parent=self.body, sides=7, top=0.62)
            shape("box", look["shirt"], (0.14 * s, 0.05, torso_h * 0.8), (0, -0.17 * s * w, torso_h * 0.5), parent=self.body)
        else:
            shape("tube", look["top"], (0.4 * s * w, 0.3 * s * w, torso_h), (0, 0, torso_h / 2),
                  parent=self.body, sides=6, top=1.2)
        if look.get("tie"):
            shape("box", look["tie"], (0.07 * s, 0.04, torso_h * 0.6), (0, -0.17 * s * w, torso_h * 0.6), parent=self.body)
        if look.get("pack") and carry != "big_backpack":
            shape("box", look["pack"], (0.3 * s, 0.16 * s, 0.34 * s), (0, 0.2 * s, torso_h * 0.6), parent=self.body)
        if carry == "big_backpack":
            big_backpack(self.body, (0, 0.42 * s, torso_h * 0.75), 1.0 * s)

        self.neck, self.head, self.face = build_head(self.body, look, r_head, mood or look["mood"], torso_h)
        if REMASTER:   # a neck, and a rounded collar where the top meets it
            shape("tube", look["skin"], (0.13 * s, 0.13 * s, 0.12 * s), (0, 0, torso_h + 0.02 * s), parent=self.body, sides=6)
            shape("ring", look.get("shirt") or look["top"], (0.26 * s, 0.22 * s, 0.4 * s), (0, 0, torso_h - 0.01 * s), parent=self.body)

        self.arms, self.elbows, self.hands = [], [], []
        upper = arm * 0.48
        for side in (-1, 1):
            shoulder = joint("shoulder", (side * (0.24 * s * w + 0.03), 0, torso_h * 0.92), self.body)
            if REMASTER:   # round shoulder instead of the flat top of the sleeve
                shape("ball", look["top"], (0.165 * s, 0.165 * s, 0.165 * s), (0, 0, -0.01 * s), parent=shoulder)
            shape("tube", look["top"], (0.15 * s, 0.15 * s, upper + 0.03 * s), (0, 0, -upper / 2), parent=shoulder, sides=5, top=1.1)
            if look.get("stripe"):
                shape("tube", look["stripe"], (0.165 * s, 0.165 * s, 0.05 * s), (0, 0, -arm * 0.3), parent=shoulder, sides=5)
            elbow = joint("elbow", (0, 0, -upper), shoulder)
            shape("ball", look["top"], (0.15 * s, 0.15 * s, 0.15 * s), (0, 0, 0), parent=elbow)
            shape("tube", look["top"], (0.14 * s, 0.14 * s, arm - upper), (0, 0, -(arm - upper) / 2), parent=elbow, sides=5, top=1.1)
            hand = shape("ball", look["skin"], (0.16 * s, 0.16 * s, 0.16 * s), (0, 0, -(arm - upper) - 0.03 * s), parent=elbow)
            if REMASTER and not FLAT2D:   # cuff and thumb (flat2d: a plain cartoon hand)
                shape("ring", look.get("stripe") or look["top"], (0.17 * s, 0.17 * s, 0.4 * s), (0, 0, -(arm - upper) + 0.04 * s), parent=elbow)
                shape("ball", look["skin"], (0.07 * s, 0.07 * s, 0.09 * s), (-side * 0.05 * s, -0.05 * s, -(arm - upper) - 0.0 * s), parent=elbow)
            self.arms.append(shoulder)
            self.elbows.append(elbow)
            self.hands.append(hand)
        self.arm_l, self.arm_r = self.arms       # screen left, screen right when facing us
        self.arm_len = arm

        self.legs = []
        for side in (-1, 1):
            hip = joint("hip", (side * 0.11 * s * w, 0, leg), self.root)
            shape("tube", look["shorts"], (0.17 * s, 0.17 * s, leg * 0.5), (0, 0, -leg * 0.25), parent=hip, sides=5)
            shape("tube", look["legs"], (0.13 * s, 0.13 * s, leg * 0.5), (0, 0, -leg * 0.72), parent=hip, sides=5)
            shape("box", look["shoes"], (0.2 * s, 0.34 * s, 0.14 * s), (0, -0.07 * s, -leg + 0.07 * s), parent=hip)
            if REMASTER:   # rounded toe cap and a sole
                shape("ball", look["shoe_tip"], (0.2 * s, 0.2 * s, 0.13 * s), (0, -0.22 * s, -leg + 0.065 * s), parent=hip)
            else:
                shape("box", look["shoe_tip"], (0.2 * s, 0.1 * s, 0.1 * s), (0, -0.25 * s, -leg + 0.05 * s), parent=hip)
            self.legs.append(hip)

        if look.get("cane"):
            shape("tube", "#7a4a21", (0.04, 0.04, leg + torso_h * 0.75), (0.02, -0.04, -(arm - upper) - 0.02 + (leg + torso_h * 0.75) / 2 - (leg + torso_h * 0.75) + 0.12),
                  parent=self.elbows[1], sides=5)

    # pose helpers -----------------------------------------------------------
    def rest(self) -> None:
        self.root.location = self.pos
        deg(self.root, z=self.face_angle)
        self.body.location = (0, 0, self.leg)
        for part in (self.body, self.neck, *self.arms, *self.elbows, *self.legs):
            deg(part)
        for brow in self.face["brows"]:
            brow.location.z = BROW_Z
        deg(self.arm_l, y=7)
        deg(self.arm_r, y=-7)

    def breathe(self, t: float, amount: float = 1.0) -> None:
        self.body.location.z = self.leg + 0.012 * self.s * amount * sin(t * 2.6)

    def arm(self, side: int, forward: float = 0.0, out: float = 7.0) -> None:
        """Lift an arm: `forward` degrees to the front, `out` degrees sideways."""
        sign = 1 if side == 0 else -1
        deg(self.arms[side], x=-forward, y=sign * out)

    def elbow(self, side: int, bend: float = 12.0, inward: float = 0.0) -> None:
        """Bend the forearm forward, `inward` turns it towards the chest."""
        sign = 1 if side == 0 else -1
        deg(self.elbows[side], x=-bend, z=sign * inward)

    def apply(self, q: dict[str, float]) -> None:
        """Put a full pose from motion.py on the figure."""
        s = self.s
        self.body.location = (q["shift"] * s, 0, self.leg + q["lift"] * s)
        deg(self.body, x=q["lean"], y=q["side"], z=q["twist"])
        deg(self.neck, x=q["pitch"], y=q["tilt"], z=q["turn"])
        for side, pre in ((0, "l_"), (1, "r_")):
            self.arm(side, q[pre + "fwd"], q[pre + "out"])
            self.elbow(side, max(q[pre + "elbow"], 0.0), q[pre + "in"])
        deg(self.legs[0], x=q["leg_l"])
        deg(self.legs[1], x=q["leg_r"])
        for brow in self.face["brows"]:
            brow.location.z = BROW_Z + 0.05 * max(q["brow"], 0.0)


def big_backpack(parent, loc, size: float):
    pack = joint("big_backpack", loc, parent)
    shape("box", "#2f9e44", (0.8 * size, 0.6 * size, 1.0 * size), (0, 0, 0), parent=pack)
    shape("box", "#237a34", (0.6 * size, 0.2 * size, 0.4 * size), (0, 0.36 * size, -0.15 * size), parent=pack)
    shape("box", "#8a5a2b", (0.9 * size, 0.5 * size, 0.28 * size), (0, 0, 0.62 * size), rot=(0, 6, 0), parent=pack)
    shape("ball", "#c9483b", (0.4 * size, 0.4 * size, 0.4 * size), (-0.2 * size, 0.05, 0.9 * size), parent=pack)
    shape("box", "#3b6fc9", (0.3 * size, 0.3 * size, 0.3 * size), (0.22 * size, 0, 0.9 * size), rot=(0, 20, 30), parent=pack)
    return pack


# --- movements ------------------------------------------------------------
# Walking is a cycle, so it stays a loop. Every other action is posed key by
# key in motion.py (pose-to-pose with easing, overlap and moving holds).

def _walk_pose(c: Character, t, speed=1.0, swing=32.0, lean=0.0):
    phase = t * 6.0 * speed
    deg(c.legs[0], x=swing * sin(phase)); deg(c.legs[1], x=-swing * sin(phase))
    c.arm(0, swing * 0.8 * sin(phase)); c.arm(1, -swing * 0.8 * sin(phase))
    # forearms swing a beat later and bend more on the forward swing (follow-through)
    c.elbow(0, 18 + 16 * max(sin(phase - 0.6), 0)); c.elbow(1, 18 + 16 * max(-sin(phase - 0.6), 0))
    c.body.location.z = c.leg + 0.03 * c.s * abs(sin(phase))
    deg(c.body, x=lean, z=4 * sin(phase))
    deg(c.neck, z=-3 * sin(phase))


def _move(c: Character, t, T, p):
    to = p.get("to")
    if not to:
        return
    k = t / max(T, 0.01)
    c.root.location = c.pos.lerp(Vector((to[0], to[1], c.pos.z)), k)


def act_walk(c, t, T, p):
    _walk_pose(c, t, p.get("speed", 1.0))
    _move(c, t, T, p)
    c.neck.rotation_euler.x = math.radians(-4)


def act_trudge(c, t, T, p):     # walking bent forward under a heavy load
    _walk_pose(c, t, 0.55, swing=20, lean=24)
    _move(c, t, T, p)
    c.neck.rotation_euler.x = math.radians(-10)   # looks up a little from the bent body


LOCOMOTION: dict[str, Callable] = {"walk": act_walk, "trudge": act_trudge}
ACTIONS: dict[str, Any] = {**{name: "posed" for name in motion.ROUTINES}, **LOCOMOTION}


def speak(c: Character, t: float) -> None:
    """Layer on top of any action: flapping mouth and a lively head."""
    mouth = c.face["mouth"]
    base = c.__dict__.setdefault("mouth_base", tuple(mouth.scale))
    syllable = abs(sin(t * 10.5)) * (0.55 + 0.45 * abs(sin(t * 2.7)))
    mouth.scale = (base[0] * (1 - 0.25 * syllable), base[1], base[2] * (1 + 3.2 * syllable))
    c.neck.rotation_euler.x += math.radians(1.5 * sin(t * 5.2))
    c.neck.rotation_euler.y += math.radians(1.2 * sin(t * 3.1))




# --- props ----------------------------------------------------------------
# A prop builder returns an optional updater that animates it.

def prop_desk(p) -> Updater | None:
    x, y = p.get("pos", (0, 0))
    shape("box", "#9a6a3a", (1.3, 0.6, 0.07), (x, y, 0.62))
    for dx in (-0.58, 0.58):
        for dy in (-0.24, 0.24):
            shape("box", "#7a4f26", (0.07, 0.07, 0.6), (x + dx, y + dy, 0.3))
    if REMASTER:   # a drawer block with brass knobs, and a book and mug on top
        shape("box", "#8a5d31", (0.42, 0.5, 0.42), (x + 0.36, y, 0.38))
        for z in (0.48, 0.28):
            shape("box", "#a7743f", (0.36, 0.04, 0.15), (x + 0.36, y - 0.25, z))
            shape("ball", "#e0b84a", (0.05, 0.05, 0.05), (x + 0.36, y - 0.28, z))
        shape("box", "#2a6f97", (0.26, 0.2, 0.05), (x - 0.4, y + 0.05, 0.68), rot=(0, 0, 12))
        shape("box", "#f4f1e8", (0.24, 0.18, 0.02), (x - 0.4, y + 0.05, 0.71), rot=(0, 0, 12))
        shape("tube", "#e9ecef", (0.09, 0.09, 0.1), (x - 0.12, y + 0.12, 0.71), sides=8)
    return None


def prop_paper_tower(p) -> Updater:
    x, y = p.get("pos", (0, 0))
    base = p.get("z", 0.0)
    n = p.get("height", 9)
    seed = p.get("seed", 0)
    sheets = []
    for i in range(n):
        color = ("#f4f1e8", "#e6e0cf", "#c94f4f", "#f4f1e8", "#4f79c9", "#ead9a0")[(i + seed) % 6]
        thick = 0.11 if i % 3 else 0.16
        sheet = shape("box", color, (0.42, 0.32, thick), (x, y, base + 0.07 + i * 0.125), rot=(0, 0, (i * 37 + seed * 20) % 30 - 15))
        sheets.append(sheet)

    def update(t, T):
        for i, sheet in enumerate(sheets):
            sway = 0.012 * i * sin(t * 2.2 + seed) * (1 + 0.3 * sin(t * 5.1 + i))
            sheet.location.x = x + sway
            sheet.rotation_euler.y = math.radians(1.2 * i * sin(t * 2.2 + seed))
    return update


def prop_falling_paper(p) -> Updater:
    x, y = p.get("pos", (0, 0))
    sheets = [shape("box", "#f4f1e8", (0.3, 0.22, 0.012), (x, y, 2)) for _ in range(p.get("count", 4))]

    def update(t, T):
        for i, sheet in enumerate(sheets):
            cycle = ((t * 0.5 + i * 0.27) % 1.0)
            sheet.location = (x + 0.5 * sin(i * 2.4) + 0.2 * sin(t * 3 + i), y - 0.2 * i, p.get("top", 2.3) * (1 - cycle))
            sheet.rotation_euler = (t * 2 + i, 0.6 * sin(t * 3 + i), t + i)
    return update


def prop_lamp(p) -> Updater | None:
    x, y = p.get("pos", (0, 0))
    z = p.get("z", 0.66)
    shape("tube", "#3b3f4a", (0.16, 0.16, 0.04), (x, y, z + 0.02), sides=6)
    shape("tube", "#3b3f4a", (0.03, 0.03, 0.4), (x, y, z + 0.22), sides=4)
    shape("tube", "#ffd866", (0.3, 0.3, 0.2), (x, y, z + 0.48), sides=6, top=0.45, glow=2.2)
    light = bpy.data.objects.new("lamp", bpy.data.lights.new("lamp", "POINT"))
    bpy.context.scene.collection.objects.link(light)
    light.location = (x, y - 0.2, z + 0.5)
    light.data.energy = 90
    light.data.color = rgb("#ffcf70")
    light.data.shadow_soft_size = 0
    return None


def prop_floating_head(p) -> Updater:
    look = HEADS[p.get("who", "mom")]
    x, y, z = p.get("pos", (0, 0, 2.4))
    size = p.get("size", 0.42)
    anchor = joint("float", (x, y, z))
    _cartoon[0] = True
    try:
        neck, head, face = build_head(anchor, look, size, look["mood"])
        if look.get("tie"):
            shape("box", look["tie"], (size * 0.3, size * 0.15, size * 0.7), (0, -size * 0.2, -size * 0.55), parent=anchor)
    finally:
        _cartoon[0] = False
    phase = p.get("phase", x * 2.0)

    def update(t, T):
        anchor.location = (x + (p.get("follow", 0.0) * t), y, z + 0.09 * sin(t * 2.4 + phase))
        deg(neck, x=14, z=14 * sin(t * 3.4 + phase))
    return update


def prop_bookshelf(p) -> Updater | None:
    x, y = p.get("pos", (0, 0))
    w, h = p.get("w", 1.5), p.get("h", 2.6)
    shape("box", "#5a3a1f", (w, 0.35, h), (x, y, h / 2))
    colors = ("#b23a48", "#2a6f97", "#e9c46a", "#588157", "#7b2cbf", "#e76f51", "#f1faee")
    rows = int(h / 0.52)
    for row in range(rows):
        cols = int(w / 0.14) - 1
        for col in range(cols):
            tall = 0.3 + 0.1 * ((row * 5 + col * 3) % 3)
            shape("box", colors[(row * 3 + col * 2 + col // 3) % len(colors)], (0.1, 0.2, tall),
                  (x - w / 2 + 0.14 + col * 0.14, y - 0.12, 0.14 + row * 0.52 + tall / 2))
    return None


def prop_fireplace(p) -> Updater:
    x, y = p.get("pos", (0, 0))
    shape("box", "#8d5b4c", (1.5, 0.4, 1.3), (x, y, 0.65))
    shape("box", "#1c1410", (0.9, 0.1, 0.75), (x, y - 0.2, 0.42))
    shape("box", "#6e463a", (1.7, 0.5, 0.1), (x, y, 1.35))
    if REMASTER:   # stone edge, logs, a clock and candles on the mantel
        for i in range(7):
            shape("ball", "#9c8a7a" if i % 2 else "#857565", (0.3, 0.14, 0.26), (x - 0.6 + i * 0.2, y - 0.2, 0.86 + 0.02 * (i % 2)))
        for dz, turn in ((0.08, 10), (0.16, -14)):
            shape("tube", "#5a3a22", (0.12, 0.12, 0.7), (x, y - 0.2, dz), rot=(0, 90, turn), sides=6)
        shape("tube", "#c9a227", (0.22, 0.12, 0.22), (x - 0.4, y - 0.05, 1.52), rot=(90, 0, 0), sides=10)
        shape("tube", "#f4f1e8", (0.16, 0.13, 0.16), (x - 0.4, y - 0.09, 1.52), rot=(90, 0, 0), sides=10)
        for dx in (0.3, 0.5):
            shape("tube", "#f7f1dc", (0.06, 0.06, 0.22), (x + dx, y, 1.51), sides=6)
            shape("ball", "#ffcc55", (0.05, 0.05, 0.08), (x + dx, y, 1.65), glow=3.0)
    flames = [shape("tube", color, (0.24, 0.12, 0.5), (x + dx, y - 0.24, 0.3), sides=4, top=0.0, glow=3.0)
              for dx, color in ((-0.22, "#ff7b1c"), (0.0, "#ffd23f"), (0.22, "#ff7b1c"))]
    light = bpy.data.objects.new("fire", bpy.data.lights.new("fire", "POINT"))
    bpy.context.scene.collection.objects.link(light)
    light.location = (x, y - 0.9, 0.6)
    light.data.color = rgb("#ff9a3c")
    light.data.shadow_soft_size = 0

    def update(t, T):
        for i, flame in enumerate(flames):
            flame.scale.z = 0.42 + 0.16 * sin(t * 9 + i * 2.1) + 0.06 * sin(t * 23 + i)
            flame.location.z = 0.1 + flame.scale.z / 2
        light.data.energy = 130 + 40 * sin(t * 9)
    return update


def prop_door(p) -> Updater:
    x, y = p.get("pos", (0, 0))
    color = p.get("color", "#59c3ff")
    shape("box", "#6b4a2f", (0.95, 0.14, 1.9), (x, y, 0.95))
    panel = shape("box", color, (0.75, 0.06, 1.65), (x, y - 0.08, 0.9), glow=1.5)
    shape("ball", "#ffd23f", (0.09, 0.09, 0.09), (x + 0.27, y - 0.14, 0.9), glow=2)
    emission = panel.data.materials[0].node_tree.nodes["Emission"]
    panel.data.materials[0] = panel.data.materials[0].copy()
    emission = panel.data.materials[0].node_tree.nodes["Emission"]
    phase = p.get("phase", 0.0)

    def update(t, T):
        emission.inputs["Strength"].default_value = 1.4 + 0.9 * sin(t * 3 + phase)
    return update


def prop_path(p) -> Updater | None:
    """Flat strip on the ground between two points."""
    (x0, y0), (x1, y1) = p["from"], p["to"]
    length = math.hypot(x1 - x0, y1 - y0)
    angle = math.degrees(math.atan2(y1 - y0, x1 - x0))
    shape("box", p.get("color", "#e8d8a8"), (length, p.get("w", 0.8), 0.04), ((x0 + x1) / 2, (y0 + y1) / 2, 0.02),
          rot=(0, 0, angle), checker=p.get("checker", "#d1bd84"), tiles=p.get("tiles", 1.25))
    return None


def prop_easel(p) -> Updater:
    x, y = p.get("pos", (0, 0))
    for dx in (-0.3, 0.3):
        shape("box", "#7a4f26", (0.06, 0.06, 1.7), (x + dx, y, 0.85), rot=(0, -dx * 20, 0))
    shape("box", "#f4f1e8", (0.95, 0.06, 1.1), (x, y - 0.06, 1.2))
    dabs = []
    spots = (("#e63946", -0.25, 1.5), ("#ffd23f", 0.1, 1.35), ("#2a9d8f", 0.25, 1.0), ("#457b9d", -0.15, 0.95),
             ("#f4a261", 0.0, 1.15), ("#9b5de5", -0.3, 1.2), ("#e63946", 0.28, 1.5))
    for color, dx, z in spots:
        dab = shape("box", color, (0.24, 0.02, 0.22), (x + dx, y - 0.1, z))
        dab["base"] = tuple(dab.scale)
        dabs.append(dab)

    def update(t, T):
        for i, dab in enumerate(dabs):   # the painting fills in while he paints
            show = ease((t - i * T / (len(dabs) + 2)) / 0.3)
            bx, by, bz = dab["base"]
            dab.scale = (bx * show, by, bz * show)
    return update


def prop_briefcase(p) -> Updater | None:
    x, y = p.get("pos", (0, 0))
    shape("box", "#4a3426", (0.5, 0.16, 0.36), (x, y, 0.18))
    shape("box", "#2c1f17", (0.2, 0.05, 0.06), (x, y, 0.4))
    return None


def prop_big_backpack(p) -> Updater | None:
    x, y, *rest = p.get("pos", (0, 0))
    pack = big_backpack(None, (x, y, (rest[0] if rest else 0.0) + 0.5 * p.get("size", 1.0)), p.get("size", 1.0))
    deg(pack, y=p.get("tilt", 8), z=p.get("turn", 20))
    return None


def prop_tree(p) -> Updater | None:
    x, y = p.get("pos", (0, 0))
    s = p.get("size", 1.0)
    if REMASTER:   # rounded, layered crown on a tapering trunk with roots
        shape("tube", "#7a4f26", (0.3 * s, 0.3 * s, 1.3 * s), (x, y, 0.65 * s), sides=6, top=0.6)
        for a in (0, 120, 240):
            shape("ball", "#6b4422", (0.22 * s, 0.4 * s, 0.14 * s), (x + 0.16 * s * sin(math.radians(a)), y + 0.16 * s * cos(math.radians(a)), 0.04 * s),
                  rot=(0, 0, -a), )
        for dx, dy, dz, k, color in ((0, 0, 1.75, 1.25, "#2f9e44"), (-0.42, 0.1, 1.45, 0.85, "#2b8a3e"),
                                     (0.45, -0.05, 1.5, 0.9, "#37b24d"), (0.1, -0.2, 2.25, 0.8, "#40c057"),
                                     (-0.15, 0.3, 2.1, 0.75, "#2f9e44")):
            shape("ball", color, (k * s, k * s, k * 0.9 * s), (x + dx * s, y + dy * s, dz * s))
        return None
    shape("tube", "#7a4f26", (0.25 * s, 0.25 * s, 0.9 * s), (x, y, 0.45 * s), sides=5)
    shape("tube", "#2f9e44", (1.3 * s, 1.3 * s, 1.3 * s), (x, y, 1.4 * s), sides=6, top=0.0)
    shape("tube", "#37b24d", (1.0 * s, 1.0 * s, 1.1 * s), (x, y, 2.1 * s), sides=6, top=0.0)
    return None


def prop_house(p) -> Updater | None:
    x, y = p.get("pos", (0, 0))
    color = p.get("color", "#f2e3c6")
    w, h = p.get("w", 2.4), p.get("h", 2.6)
    shape("box", color, (w, 2.0, h), (x, y, h / 2))
    shape("tube", p.get("roof", "#c1440e"), (w * 1.5, 2.9, 1.2), (x, y, h + 0.6), rot=(0, 0, 45), sides=4, top=0.0)
    shape("box", "#6b4a2f", (0.6, 0.06, 1.2), (x - w * 0.2, y - 1.01, 0.6))
    shape("box", "#8ecae6", (0.6, 0.06, 0.6), (x + w * 0.22, y - 1.01, h * 0.62), glow=0.8)
    if REMASTER:   # trim, a door frame and step, a chimney, a flower box
        roof = p.get("roof", "#c1440e")
        shape("box", "#f8f4ea", (0.72, 0.1, 0.72), (x + w * 0.22, y - 0.99, h * 0.62))
        shape("box", "#f8f4ea", (0.05, 0.12, 0.6), (x + w * 0.22, y - 1.05, h * 0.62))
        shape("box", "#f8f4ea", (0.6, 0.12, 0.05), (x + w * 0.22, y - 1.05, h * 0.62))
        shape("box", "#7a5230", (0.68, 0.2, 0.14), (x + w * 0.22, y - 1.1, h * 0.62 - 0.36))
        for dx in (-0.2, 0.0, 0.2):
            shape("ball", ("#e63946", "#ffd23f", "#f78fb3")[int(dx * 10) % 3], (0.13, 0.13, 0.13), (x + w * 0.22 + dx, y - 1.12, h * 0.62 - 0.26))
        shape("box", "#f8f4ea", (0.74, 0.1, 1.32), (x - w * 0.2, y - 0.99, 0.66))
        shape("ball", "#ffd23f", (0.07, 0.07, 0.07), (x - w * 0.2 + 0.2, y - 1.06, 0.62))
        shape("box", "#b9b2a3", (0.9, 0.4, 0.1), (x - w * 0.2, y - 1.2, 0.05))
        shape("box", "#9a6a55", (0.36, 0.36, 1.1), (x + w * 0.28, y + 0.3, h + 0.75))
        shape("box", "#6e4a3a", (0.44, 0.44, 0.1), (x + w * 0.28, y + 0.3, h + 1.32))
        shape("box", _darker(roof), (w * 1.06, 2.1, 0.12), (x, y, h + 0.04))
    return None


def prop_cloud(p) -> Updater:
    x, y, z = p.get("pos", (0, 12, 6))
    s = p.get("size", 1.0)
    color = p.get("color", "#ffffff")
    anchor = joint("cloud", (x, y, z))
    for dx, dz, k in ((0, 0, 1.0), (-0.9, -0.1, 0.7), (0.9, -0.12, 0.75), (0.35, 0.3, 0.6)):
        shape("ball", color, (1.6 * s * k, 0.8 * s * k, 0.9 * s * k), (dx * s, 0, dz * s), parent=anchor, glow=0.95)

    def update(t, T):
        anchor.location.x = x + p.get("drift", 0.12) * t
    return update


def prop_sun(p) -> Updater | None:
    x, y, z = p.get("pos", (0, 30, 3))
    shape("head", p.get("color", "#ffe08a"), (p.get("size", 5),) * 3, (x, y, z), glow=1.25)
    return None


def prop_hill(p) -> Updater | None:
    x, y = p.get("pos", (0, 0))
    w, h = p.get("w", 9.0), p.get("h", 1.6)
    hill = shape("ball", p.get("color", "#52b043"), (w, w, h * 2), (x, y, 0), checker=p.get("checker"), tiles=p.get("tiles", 3))
    del hill
    return None


def prop_island(p) -> Updater | None:
    """Floating island: checkered top, rocky cone underneath."""
    x, y = p.get("pos", (0, 0))
    r = p.get("r", 4.0)
    shape("tube", "#52b043", (r * 2, r * 2, 0.3), (x, y, -0.15), sides=10, checker="#3f9a35", tiles=0.5)
    shape("tube", "#8a6a48", (r * 2, r * 2, r * 1.3), (x, y, -0.3 - r * 0.65), rot=(180, 0, 0), sides=10, top=0.12)
    return None


def prop_bed(p) -> Updater | None:
    x, y = p.get("pos", (0, 0))
    shape("box", "#6b4a2f", (1.1, 2.0, 0.3), (x, y, 0.2))
    shape("box", "#3a6ea5", (1.05, 1.5, 0.16), (x, y - 0.2, 0.42))
    shape("box", "#f4f1e8", (0.8, 0.4, 0.14), (x, y + 0.72, 0.44))
    if REMASTER:   # headboard, folded blanket edge
        shape("box", "#5a3d26", (1.15, 0.1, 0.9), (x, y + 1.0, 0.5))
        shape("box", "#e8eef5", (1.07, 0.24, 0.06), (x, y + 0.48, 0.5))
    return None


def prop_window(p) -> Updater | None:
    x, y, z = p.get("pos", (0, 0, 1.8))
    shape("box", "#6b4a2f", (1.1, 0.08, 1.1), (x, y, z))
    shape("box", p.get("color", "#1b2a55"), (0.95, 0.1, 0.95), (x, y - 0.02, z), glow=0.7)
    shape("ball", "#fff7c2", (0.28, 0.05, 0.28), (x + 0.2, y - 0.08, z + 0.2), glow=3)
    shape("box", "#6b4a2f", (0.05, 0.12, 0.95), (x, y - 0.03, z))
    shape("box", "#6b4a2f", (0.95, 0.12, 0.05), (x, y - 0.03, z))
    if REMASTER:   # sill and two soft curtains
        shape("box", "#7d5836", (1.3, 0.24, 0.07), (x, y - 0.12, z - 0.58))
        for side in (-1, 1):
            shape("tube", p.get("curtain", "#c9584c"), (0.3, 0.14, 1.35), (x + side * 0.68, y - 0.14, z - 0.05), sides=6, top=0.75)
    return None


def prop_rug(p) -> Updater | None:
    x, y = p.get("pos", (0, 0))
    shape("tube", p.get("color", "#b23a48"), (p.get("w", 2.6), p.get("d", 1.8), 0.03), (x, y, 0.015), sides=8)
    return None


def prop_chair(p) -> Updater | None:
    x, y = p.get("pos", (0, 0))
    color = p.get("color", "#2f6f4f")
    shape("box", color, (0.9, 0.8, 0.45), (x, y, 0.3))
    shape("box", color, (0.9, 0.2, 1.1), (x, y + 0.35, 0.75))
    for dx in (-0.45, 0.45):
        shape("box", color, (0.16, 0.8, 0.7), (x + dx, y, 0.4))
    if REMASTER:   # cushion and wooden feet
        shape("box", _darker(color, 1.18), (0.72, 0.7, 0.12), (x, y - 0.02, 0.57))
        for dx in (-0.4, 0.4):
            for dy in (-0.32, 0.32):
                shape("tube", "#5a3d26", (0.07, 0.07, 0.1), (x + dx, y + dy, 0.03), sides=6)
    return None


PROPS: dict[str, Callable] = {
    "desk": prop_desk, "paper_tower": prop_paper_tower, "falling_paper": prop_falling_paper,
    "lamp": prop_lamp, "floating_head": prop_floating_head, "bookshelf": prop_bookshelf,
    "fireplace": prop_fireplace, "door": prop_door, "path": prop_path,
    "easel": prop_easel, "briefcase": prop_briefcase, "big_backpack": prop_big_backpack,
    "tree": prop_tree, "house": prop_house, "cloud": prop_cloud, "sun": prop_sun, "hill": prop_hill,
    "island": prop_island, "bed": prop_bed, "window": prop_window, "rug": prop_rug, "chair": prop_chair,
}
KIT_PROPS = dict(PROPS)    # the code versions; PROPS also holds the library props of the current scene


# --- assets from the library ---------------------------------------------
# Generated assets (see assets.py) arrive inside the stage as recipes:
# stage["assets"] = {name: {"kind": "prop"|"set"|"character", "recipe": {...}}}.

def build_parts(parts: list[dict[str, Any]], parent=None) -> list[Any]:
    out = []
    for part in parts:
        obj = shape(part["shape"], part["color"], tuple(part["size"]), tuple(part.get("at", (0, 0, 0))),
                    tuple(part.get("rot", (0, 0, 0))), parent=parent, glow=part.get("glow", 0.0),
                    sides=int(part.get("sides", 6)), top=part.get("top", 1.0))
        obj["moves"] = bool(part.get("moves"))
        out.append(obj)
    return out


def library_prop(recipe: dict[str, Any], p: dict[str, Any]) -> Updater | None:
    pos = list(p.get("pos", (0, 0)))
    z = pos[2] if len(pos) > 2 else p.get("z", 0.0)
    anchor = joint("asset", (pos[0], pos[1], z))
    scale = p.get("scale", 1.0)
    anchor.scale = (scale, scale, scale)
    deg(anchor, z=p.get("turn", 0.0))
    objs = build_parts(recipe["parts"], anchor)
    motion = recipe.get("motion")
    if not motion:
        return None
    moving = [o for o in objs if o["moves"]] or objs
    kind, speed, amount = motion["type"], motion.get("speed", 1.5), motion.get("amount", 0.1)
    base = [(o.location.copy(), o.rotation_euler.copy(), o.scale.copy()) for o in moving]
    phase = pos[0] * 1.7

    def update(t, T):
        wave = sin(t * speed * 2 + phase)
        for obj, (loc, rot, size) in zip(moving, base):
            if kind == "bob":
                obj.location.z = loc.z + amount * wave
            elif kind == "spin":
                obj.rotation_euler.z = rot.z + t * speed * 2
            elif kind == "sway":
                obj.rotation_euler.y = rot.y + amount * wave
            elif kind == "pulse":
                k = 1 + amount * wave
                obj.scale = (size.x * k, size.y * k, size.z * k)
    return update


def library_set(recipe: dict[str, Any]) -> list[Updater]:
    light = recipe.get("light", {})
    sky(recipe["sky"], tuple(light.get("angle", (50, 0, 30))), light.get("color", "#fff6dd"), light.get("power", 2.4))
    if recipe.get("room"):
        room(recipe["room"]["floor"], recipe["room"]["floor2"], recipe["room"]["wall"])
    else:
        ground(recipe["ground"]["color"], recipe["ground"].get("checker"))
    build_parts(recipe.get("parts", []))
    updaters = []
    for spec in recipe.get("props", []):
        updater = PROPS[spec["type"]](spec)
        if updater:
            updaters.append(updater)
    return updaters


# --- detailed models -----------------------------------------------------
# A prop can carry a GLB model made with fal.ai (see meshgen.py):
# recipe["mesh"] = {"path": ..., "height": metres, "size": [w, d, h] of the
# built-in it replaces}. It gets the same flat retro light as everything else.

MESH_TEXTURE = int(os.environ.get("MESH_TEXTURE", "256"))


def _base_texture(mat):
    """The model's colour texture and plain colour."""
    if not mat or not mat.use_nodes:
        return None, (0.6, 0.6, 0.6, 1)
    nodes = mat.node_tree.nodes
    for node in nodes:
        if node.type == "BSDF_PRINCIPLED":
            base = node.inputs["Base Color"]
            color = tuple(base.default_value)
            if base.is_linked and base.links[0].from_node.type == "TEX_IMAGE":
                return base.links[0].from_node.image, color
            images = [n.image for n in nodes if n.type == "TEX_IMAGE" and n.image
                      and "normal" not in n.image.name.lower() and "rough" not in n.image.name.lower()]
            return (images[0] if images else None), color
    return None, (0.6, 0.6, 0.6, 1)


def retro_material(mat):
    """Diffuse + flat ambient glow like material(), with the texture shrunk and unfiltered (pixelated)."""
    image, color = _base_texture(mat)
    key = ("mesh", image.name if image else None, tuple(round(c, 3) for c in color))
    if key in _materials:
        return _materials[key]
    if image and max(image.size) > MESH_TEXTURE:
        w, h = image.size
        k = MESH_TEXTURE / max(w, h)
        image.scale(max(int(w * k), 1), max(int(h * k), 1))
    new = bpy.data.materials.new(f"m_mesh_{len(_materials)}")
    new.use_nodes = True
    nodes, links = new.node_tree.nodes, new.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    diffuse = nodes.new("ShaderNodeBsdfDiffuse")
    emission = nodes.new("ShaderNodeEmission")
    add = nodes.new("ShaderNodeAddShader")
    emission.inputs["Strength"].default_value = AMBIENT
    if image:
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = image
        tex.interpolation = "Closest"
        links.new(tex.outputs["Color"], diffuse.inputs["Color"])
        links.new(tex.outputs["Color"], emission.inputs["Color"])
    else:
        diffuse.inputs["Color"].default_value = color
        emission.inputs["Color"].default_value = color
    links.new(diffuse.outputs["BSDF"], add.inputs[0])
    links.new(emission.outputs["Emission"], add.inputs[1])
    links.new(add.outputs["Shader"], out.inputs["Surface"])
    _materials[key] = new
    return new


def mesh_prop(mesh: dict[str, Any], p: dict[str, Any]) -> Updater | None:
    """Place a GLB model: standing on the floor at pos, as tall as the prop it replaces."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=mesh["path"])
    new = [o for o in bpy.data.objects if o not in before]
    meshes = [o for o in new if o.type == "MESH"]
    if not meshes:
        raise ValueError(f"no mesh in {mesh['path']}")
    bpy.context.view_layer.update()
    corners = [o.matrix_world @ Vector(c) for o in meshes for c in o.bound_box]
    lo = Vector([min(c[i] for c in corners) for i in range(3)])
    hi = Vector([max(c[i] for c in corners) for i in range(3)])
    tall = max(hi.z - lo.z, 1e-4)
    s = float(mesh.get("height") or tall) / tall
    k = float(p.get("scale", 1.0)) * (float(p["size"]) if isinstance(p.get("size"), (int, float)) else 1.0)
    sx = sy = sz = s * k
    ref = mesh.get("size")
    if ref and isinstance(p.get("w"), (int, float)):
        sx *= p["w"] / ref[0]
    if ref and isinstance(p.get("h"), (int, float)):
        sz *= p["h"] / ref[2]
    inner = joint("mesh_inner")
    for obj in new:
        if obj.parent is None:
            obj.parent = inner
    for obj in meshes:
        for slot in obj.material_slots:
            slot.material = retro_material(slot.material)
        if not obj.material_slots:
            obj.data.materials.append(retro_material(None))
    inner.location = (-(lo.x + hi.x) / 2 * sx, -(lo.y + hi.y) / 2 * sy, -lo.z * sz)
    inner.scale = (sx, sy, sz)
    pos = list(p.get("pos", (0, 0)))
    z = pos[2] if len(pos) > 2 else p.get("z", 0.0)
    anchor = joint("mesh", (pos[0], pos[1], z))
    deg(anchor, z=float(p.get("turn", 0.0)) + float(mesh.get("turn", 0.0)))
    inner.parent = anchor
    return None


def use_library_props(library: dict[str, Any]) -> None:
    """Library props become part of the kit for this scene, so sets (built-in or
    generated) place them too; a model of a built-in prop replaces the code one."""
    PROPS.clear()
    PROPS.update(KIT_PROPS)
    for name, entry in library.items():
        recipe = entry.get("recipe") or {}
        if entry.get("kind") != "prop":
            continue
        if (recipe.get("mesh") or {}).get("path"):
            PROPS[name] = lambda p, m=recipe["mesh"]: mesh_prop(m, p)
        elif recipe.get("parts"):
            PROPS[name] = lambda p, r=recipe: library_prop(r, p)


def character_look(recipe: dict[str, Any]) -> dict[str, Any]:
    look = {"scale": 1.0, "wide": 1.0, "mood": "plain", "hair": None, "hair_style": "bald"}
    look.update(recipe)
    look.setdefault("shoe_tip", look["shoes"])
    return look


# --- sets -----------------------------------------------------------------

def sky(top: str, sun_angle=(50, 0, 30), sun_color="#ffffff", sun_power=2.6) -> None:
    world = bpy.data.worlds.new("world")
    bpy.context.scene.world = world
    world.use_nodes = True
    world.node_tree.nodes["Background"].inputs["Color"].default_value = (*rgb(top), 1)
    world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.0
    sun = bpy.data.objects.new("sun", bpy.data.lights.new("sun", "SUN"))
    bpy.context.scene.collection.objects.link(sun)
    deg(sun, *sun_angle)
    sun.data.energy = sun_power
    sun.data.color = rgb(sun_color)
    sun.data.angle = math.radians(5) if REMASTER else 0
    if FLAT2D:   # soft daylight: wide sun, warmer, a little brighter sky fill
        sun.data.angle = math.radians(12)
        sun.data.color = tuple(min(1.0, c * k) for c, k in zip(rgb(sun_color), (1.0, 0.95, 0.84)))
        world.node_tree.nodes["Background"].inputs["Strength"].default_value = 1.15


def ground(color: str, checker: str | None = None, tiles: float = 0.5, size: float = 80) -> None:
    shape("plane", color, (size, size, 1), (0, 0, 0), checker=checker, tiles=tiles)
    if REMASTER:
        scatter(color)


def _darker(hex_color: str, k: float = 0.75) -> str:
    h = hex_color.lstrip("#")
    return "#" + "".join(f"{max(0, min(255, int(int(h[i:i + 2], 16) * k))):02x}" for i in (0, 2, 4))


def _is_green(hex_color: str) -> bool:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return g > r + 12 and g > b + 12


def scatter(color: str, count: int = 90) -> None:
    """Small things on the ground so it is not an empty floor: grass tufts and
    flowers on grass, pebbles and the odd tuft on paving or sand. Always the
    same for the same ground, and never where the actors stand."""
    rng = random.Random(zlib.crc32(color.encode()))
    grass = _is_green(color)
    tuft = _darker(color, 0.78) if grass else "#5aa346"
    for _ in range(count):
        y = rng.uniform(-3, 16)
        x = rng.uniform(-1, 1) * (1.4 + 0.45 * (y + 4))    # roughly what the camera sees
        if abs(x) < 1.8 and -0.6 < y < 2.5 or abs(x) < 0.7 and y < 10:   # actors and paths
            continue
        roll = rng.random()
        if grass and roll < 0.6 or not grass and roll < 0.2:
            for i in range(3):
                shape("tube", tuft, (0.1, 0.1, rng.uniform(0.24, 0.4)), (x + (i - 1) * 0.06, y + rng.uniform(-0.04, 0.04), 0.14),
                      rot=((i - 1) * 16, (i - 1) * -10, 0), sides=4, top=0.0)
        elif grass and roll < 0.78:
            shape("tube", "#3f8f3a", (0.03, 0.03, 0.2), (x, y, 0.1), sides=4)
            shape("ball", rng.choice(("#ffd23f", "#ffffff", "#f78fb3", "#9b8cf2")), (0.13, 0.13, 0.1), (x, y, 0.22))
        else:
            k = rng.uniform(0.15, 0.4)
            shape("ball", rng.choice(("#9a9a92", "#b5ada0", "#85827a")), (k, k * 0.9, k * 0.55), (x, y, k * 0.12),
                  rot=(0, 0, rng.uniform(0, 90)))


def room(floor: str, floor2: str, wall: str, width=7.0, depth=4.5, height=7.0) -> None:
    shape("plane", floor, (width, depth + 6, 1), (0, depth / 2 - 3, 0), checker=floor2, tiles=1.0)
    shape("box", wall, (width, 0.2, height), (0, depth, height / 2))
    for side in (-1, 1):
        shape("box", wall, (0.2, depth + 6, height), (side * width / 2, depth / 2 - 3, height / 2))
    shape("box", "#4a3426", (width, 0.26, 0.18), (0, depth - 0.02, 0.09))
    if REMASTER:   # wainscot panels with a rail, and a framed picture on the back wall
        panel = _darker(wall, 0.82)
        shape("box", panel, (width, 0.08, 1.0), (0, depth - 0.12, 0.5))
        shape("box", _darker(wall, 0.65), (width, 0.14, 0.07), (0, depth - 0.14, 1.02))
        for i in range(7):
            shape("box", _darker(wall, 0.74), (0.7, 0.04, 0.6), (-3.0 + i * 1.0, depth - 0.17, 0.52))
        for side in (-1, 1):
            shape("box", panel, (0.08, depth + 6, 1.0), (side * (width / 2 - 0.12), depth / 2 - 3, 0.5))
        shape("box", "#6b4a2f", (1.1, 0.06, 0.8), (0, depth - 0.12, 2.75))
        shape("box", "#86b7c9", (0.92, 0.06, 0.62), (0, depth - 0.15, 2.75))
        shape("ball", "#5c9c55", (0.9, 0.05, 0.3), (0.05, depth - 0.19, 2.52))
        shape("ball", "#f6e3a1", (0.16, 0.04, 0.16), (0.25, depth - 0.19, 2.88), glow=1.0)


def set_bedroom_night(p):
    sky("#0b1026", (55, 0, 20), "#8fa8ff", 0.5)
    room("#7a5a3a", "#6b4e31", "#3d4a7a")
    PROPS["window"]({"pos": (-1.6, 4.38, 2.1)})
    PROPS["bed"]({"pos": (2.4, 3.2)})


def set_study(p):
    sky("#1a1210", (60, 0, -25), "#ffd9a0", 1.3)
    room("#8a5a35", "#74492a", "#7b3f2e")
    PROPS["bookshelf"]({"pos": (-2.3, 4.2), "w": 1.9, "h": 3.0})
    PROPS["bookshelf"]({"pos": (2.5, 4.2), "w": 1.5, "h": 3.0})
    PROPS["rug"]({"pos": (0, 1.2)})


def set_workshop(p):
    sky("#bfe6ff", (55, 0, 25), "#fff4d6", 2.2)
    room("#d8c7a3", "#c7b48c", "#f3e9d2")
    PROPS["window"]({"pos": (-2.0, 4.38, 2.2), "color": "#8fd3ff"})
    PROPS["window"]({"pos": (2.0, 4.38, 2.2), "color": "#8fd3ff"})


def set_town(p):
    sky("#6ec6ff", (52, 0, 35), "#fff6dd", 2.6)
    ground("#d9d2c0", "#c2b9a3")
    for x, color, roof in ((-4.2, "#f2e3c6", "#c1440e"), (-0.6, "#f7c8a0", "#3a6ea5"), (3.4, "#e9edc9", "#c1440e"),
                           (7.4, "#f2e3c6", "#7b2cbf"), (-8.0, "#f7c8a0", "#3a6ea5")):
        PROPS["house"]({"pos": (x, 7.5), "color": color, "roof": roof})
    PROPS["tree"]({"pos": (-2.4, 5.6)}); PROPS["tree"]({"pos": (5.4, 5.8), "size": 0.9})


def set_field(p):
    sky("#6ec6ff", (50, 0, 30), "#fff6dd", 2.6)
    ground("#58b947", "#4aa63b")
    PROPS["hill"]({"pos": (-7, 16), "w": 16, "h": 2.6, "color": "#4aa63b"})
    PROPS["hill"]({"pos": (8, 20), "w": 20, "h": 3.4, "color": "#3f9a35"})
    PROPS["tree"]({"pos": (-3.6, 6.5), "size": 1.2}); PROPS["tree"]({"pos": (3.9, 8.0)})


def set_island(p):
    sky("#4fb4ff", (48, 0, 30), "#fff6dd", 2.7)
    PROPS["island"]({"pos": (0, 2.5), "r": 4.6})
    PROPS["island"]({"pos": (-9, 16), "r": 2.2}); PROPS["island"]({"pos": (8, 20), "r": 2.8})


def set_hill_sunrise(p):
    sky("#ff9e6d", (78, 0, 180), "#ffb36b", 2.4)
    ground("#3f8f4f", None)
    PROPS["hill"]({"pos": (0, 1.2), "w": 11, "h": 1.0, "color": "#5cb85c", "checker": "#4fa851", "tiles": 0.5})
    PROPS["sun"]({"pos": (0, 60, 5.5), "size": 16})
    PROPS["hill"]({"pos": (-14, 30), "w": 26, "h": 3.5, "color": "#2f6f4f"})
    PROPS["hill"]({"pos": (16, 34), "w": 30, "h": 4.2, "color": "#2a6247"})


SETS: dict[str, Callable] = {
    "bedroom_night": set_bedroom_night, "study": set_study, "workshop": set_workshop,
    "town": set_town, "field": set_field, "island": set_island, "hill_sunrise": set_hill_sunrise,
}


# --- camera ---------------------------------------------------------------

def make_camera(spec: dict[str, Any], landscape: bool = False) -> Updater:
    cam = bpy.data.objects.new("camera", bpy.data.cameras.new("camera"))
    bpy.context.scene.collection.objects.link(cam)
    bpy.context.scene.camera = cam
    cam.data.lens = spec.get("lens", 30)
    cam.data.sensor_fit = "VERTICAL"
    # Landscape (long-form): a narrower vertical view, so the same stage numbers
    # frame the actors about as big as in a Short, with more of the set beside them.
    cam.data.sensor_height = LANDSCAPE_SENSOR if landscape else 36
    target = Vector(spec.get("target", (0, 0, 1.0)))
    dist, height, angle = spec.get("dist", 6.0), spec.get("height", 1.5), spec.get("angle", 0.0)
    move = spec.get("move", "push_in")
    amount = spec.get("amount", 1.0)

    def update(t, T):
        k = t / max(T, 0.01)
        d, h, a, look = dist, height, angle, target.copy()
        if move == "push_in":
            d = dist * (1 - 0.16 * amount * k)
        elif move == "pull_back":
            d = dist * (0.8 + 0.3 * amount * k)
            h = height + 0.5 * amount * k
        elif move == "orbit":
            a = angle + 22 * amount * (k - 0.5)
        elif move == "rise":
            h = height + 1.3 * amount * k
        elif move == "track":
            shift = Vector(spec.get("track", (0, 0, 0))) * k
            look = target + shift
        rad = math.radians(a)
        cam.location = look + Vector((d * sin(rad), -d * cos(rad), h - look.z))
        if move == "track":
            cam.location = Vector((look.x + d * sin(rad), look.y - d * cos(rad), h))
        direction = look - cam.location
        cam.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        if FLAT2D:   # shallow focus on what the camera looks at
            cam.data.dof.focus_distance = max(direction.length, 0.5)
    if FLAT2D:
        cam.data.dof.use_dof = True
        cam.data.dof.aperture_fstop = spec.get("fstop", FSTOP)
    return update


# --- keeping actors in the set ----------------------------------------------
# The stager places things by numbers and sometimes puts a chair where a
# character stands, or a character beyond a wall or off the island. Props make
# room for the actors (they are rebuilt a bit further away), and actors are
# kept inside rooms and on islands.

ROOM_SETS = {"bedroom_night", "study", "workshop"}
ACTOR_R = 0.32                       # how much floor a character needs
NEVER_MOVE = {"rug", "path", "window", "cloud", "sun", "hill", "island", "floating_head", "falling_paper"}


def _keep_on_set(actors: list[dict[str, Any]], set_name: str, own_set: dict[str, Any] | None) -> None:
    room = set_name in ROOM_SETS or bool(own_set and own_set.get("room"))
    for spec in actors:
        for key in ("pos", "to"):
            pos = spec.get(key)
            if not isinstance(pos, (list, tuple)) or len(pos) < 2:
                continue
            x, y = float(pos[0]), float(pos[1])
            if room:      # inside the walls (x +-3.5, back wall at y 4.5)
                x, y = max(-3.0, min(3.0, x)), min(y, 3.8)
            elif set_name == "island":   # on the main island, not over its edge
                dx, dy = x, y - 2.5
                d = math.hypot(dx, dy)
                if d > 3.9:
                    x, y = dx * 3.9 / d, 2.5 + dy * 3.9 / d
            spec[key] = [x, y, *list(pos[2:])]


def _actor_spots(actors: list[dict[str, Any]]) -> list[tuple[float, float]]:
    spots = []
    for spec in actors:
        for key in ("pos", "to"):
            pos = spec.get(key)
            if isinstance(pos, (list, tuple)) and len(pos) >= 2:
                spots.append((float(pos[0]), float(pos[1])))
    return spots or []


def _footprint(objs) -> tuple[float, float, float, float, float] | None:
    """(min x, max x, min y, max y, min z) of what a prop built, in the world."""
    bpy.context.view_layer.update()
    xs, ys, zs = [], [], []
    for obj in objs:
        if obj.type != "MESH":
            continue
        for corner in obj.bound_box:
            w = obj.matrix_world @ Vector(corner)
            xs.append(w.x); ys.append(w.y); zs.append(w.z)
    return (min(xs), max(xs), min(ys), max(ys), min(zs)) if xs else None


def _push(box, spots) -> tuple[float, float] | None:
    """The smallest shift that frees every actor spot, or None when none is hit."""
    x0, x1, y0, y1, _ = box
    hit = [(x, y) for x, y in spots if x0 - ACTOR_R < x < x1 + ACTOR_R and y0 - ACTOR_R < y < y1 + ACTOR_R]
    if not hit:
        return None
    if x1 - x0 > 2.5 or y1 - y0 > 2.5:      # a big thing (a house): move it back
        return 0.0, max(y + ACTOR_R - y0 for _, y in hit) + 0.05
    centre = (x0 + x1) / 2
    right = max(x + ACTOR_R - x0 for x, _ in hit) + 0.05      # move it right of them
    left = -(max(x1 - (x - ACTOR_R) for x, _ in hit) + 0.05)  # or left of them
    if abs(right) == abs(left):
        return (right if centre >= 0 else left), 0.0
    return (right if abs(right) < abs(left) else left), 0.0


def _place_prop(build, spec: dict[str, Any], spots) -> Updater | None:
    if spec.get("type") in NEVER_MOVE or not spots or not isinstance(spec.get("pos"), (list, tuple)):
        return build(spec)
    before = set(bpy.data.objects)
    updater = build(spec)
    made = [o for o in bpy.data.objects if o not in before]
    box = _footprint(made)
    if not box or box[4] > 0.4:          # things on a desk or hanging up do not block anyone
        return updater
    shift = _push(box, spots)
    if not shift:
        return updater
    for obj in made:
        bpy.data.objects.remove(obj, do_unlink=True)
    pos = list(spec["pos"])
    pos[0] += shift[0]
    pos[1] += shift[1]
    return build({**spec, "pos": pos})


# Built-in props whose "pos" is [x, y, z] by design; the others are built from
# [x, y] and get their height from "z" (Z_AWARE) or are lifted as a whole.
POS3 = {"floating_head", "cloud", "sun", "window"}
Z_AWARE = {"paper_tower", "lamp"}


def _flat_pos(spec: dict[str, Any], generated: bool) -> tuple[dict[str, Any], float]:
    """A stage may give any prop a pos [x, y, z] (stage.validate allows it, and
    _ground_props puts props on the hill of hill_sunrise that way), but most
    built-in props unpack two numbers. Returns the spec with a 2D pos and how
    far to lift the prop."""
    pos = spec.get("pos")
    if generated or spec.get("type") in POS3 or not isinstance(pos, (list, tuple)) or len(pos) < 3:
        return spec, 0.0
    spec["pos"] = [pos[0], pos[1]]
    if spec.get("type") in Z_AWARE:
        spec["z"] = pos[2]
        return spec, 0.0
    return spec, float(pos[2] or 0.0)


def _lifted(build, spec: dict[str, Any], lift: float) -> Updater | None:
    before = set(bpy.data.objects)
    updater = build(spec)
    for obj in bpy.data.objects:
        if obj not in before and obj.parent is None:
            obj.location.z += lift
    return updater


# --- scene ----------------------------------------------------------------

def build_scene(stage: dict[str, Any]) -> list[Updater]:
    """Build one scene from its description and return its animation steps."""
    _materials.clear()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    updaters: list[Updater] = []

    library = stage.get("assets") or {}

    def recipe(kind: str, name: str) -> dict[str, Any] | None:
        entry = library.get(name)
        return entry["recipe"] if entry and entry.get("kind") == kind and entry.get("recipe") else None

    base_seed = int(stage.get("seed", 0)) ^ zlib.crc32(json.dumps(stage, sort_keys=True).encode())
    use_library_props(library)
    set_name = stage.get("set", "field")
    if recipe("set", set_name):
        updaters.extend(library_set(recipe("set", set_name)))
    else:
        SETS[set_name](stage)
    actors = [dict(spec) for spec in stage.get("actors", [])]
    _keep_on_set(actors, set_name, recipe("set", set_name))
    spots = _actor_spots(actors)
    for spec in stage.get("props", []):
        build = PROPS[spec["type"]]        # library props are in PROPS too (use_library_props)
        own = build is not KIT_PROPS.get(spec["type"])
        spec, lift = _flat_pos(dict(spec), own)
        if lift:
            build = (lambda sp, build=build, lift=lift: _lifted(build, sp, lift))
        updater = _place_prop(build, spec, spots)
        if updater:
            updaters.append(updater)
    for index, spec in enumerate(actors):
        own = recipe("character", spec["who"]) if spec["who"] not in ("youth", "philosopher") else None
        char = Character(spec["who"], spec.get("pos", (0, 0)), spec.get("face", 0.0),
                         spec.get("mood"), spec.get("carry"), character_look(own) if own else None)
        name = spec.get("action", "idle")
        if name in LOCOMOTION:
            def animate(t, T, char=char, act=LOCOMOTION[name], spec=spec):
                char.rest()
                act(char, t + spec.get("offset", 0.0), T, spec)
                if spec.get("talking"):
                    speak(char, t)
        else:
            params = dict(spec)
            if spec.get("talking"):
                params["beats"] = stage.get("beats", [])
            mood = spec.get("mood") or char.look["mood"]
            seed = base_seed + 7919 * index

            def animate(t, T, char=char, spec=spec, params=params, mood=mood, seed=seed, name=name, cache={}):
                if "track" not in cache:      # key poses are planned once per shot
                    cache["track"] = motion.track(spec.get("actions") or name, T, params, seed, mood,
                                                  cane=bool(char.look.get("cane")))
                char.rest()
                char.apply(cache["track"].sample(t + spec.get("offset", 0.0)))
                if spec.get("talking"):
                    speak(char, t)
        updaters.append(animate)
    res = stage.get("res") or RES
    updaters.append(make_camera(stage.get("camera", {}), res[0] > res[1]))
    return updaters


def setup_render(width: int = RES[0], height: int = RES[1]) -> None:
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 12
    scene.cycles.use_adaptive_sampling = False
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 0
    scene.cycles.pixel_filter_type = "BOX"
    scene.cycles.filter_width = 0.01     # no anti-aliasing: hard jagged edges
    scene.cycles.use_light_tree = False
    if REMASTER:   # smooth edges and soft shadows, cleaned up by the denoiser
        scene.cycles.samples = 4          # the denoiser does the rest: about as fast as classic
        scene.cycles.pixel_filter_type = "BLACKMAN_HARRIS"
        scene.cycles.filter_width = 1.5
        scene.cycles.use_denoising = True
        scene.cycles.denoiser = "OPENIMAGEDENOISE"
        scene.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        scene.cycles.denoising_prefilter = "FAST"
    if FLAT2D:
        scene.cycles.samples = 8          # the blurred background needs a few more
        scene.cycles.transparent_max_bounces = 4
        _freestyle(scene, width)
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.use_persistent_data = True
    scene.view_settings.view_transform = "Standard"
    scene.render.threads_mode = "AUTO"


def _freestyle(scene, width: int) -> None:
    """Thick, clean black outlines around the cartoon characters only."""
    scene.render.use_freestyle = True
    scene.render.line_thickness_mode = "ABSOLUTE"
    scene.render.line_thickness = 1.0
    layer = scene.view_layers[0]
    layer.use_freestyle = True
    fs = layer.freestyle_settings
    fs.mode = "EDITOR"
    fs.crease_angle = math.radians(60)
    for old in list(fs.linesets):
        fs.linesets.remove(old)
    ls = fs.linesets.new("outline")
    ls.select_by_visibility = True
    ls.visibility = "VISIBLE"
    ls.select_by_edge_types = True
    ls.select_silhouette = True
    ls.select_border = True
    ls.select_crease = False
    ls.select_external_contour = True
    ls.select_by_collection = True
    ls.collection = _cartoon_collection()
    style = ls.linestyle
    style.color = (0.03, 0.03, 0.035)
    style.thickness = OUTLINE_PX * width / 540
    style.thickness_position = "CENTER"
    style.caps = "ROUND"
    style.chaining = "PLAIN"


def render_scene(stage: dict[str, Any], seconds: float, out_dir: str, fps: int = FPS,
                 only_frame: int | None = None) -> int:
    """Render a scene as numbered PNG frames. Returns the number of frames."""
    updaters = build_scene(stage)
    setup_render(*(stage.get("res") or RES))
    frames = max(int(round(seconds * fps)), 1)
    todo = [only_frame] if only_frame is not None else range(frames)
    for frame in todo:
        t = frame / fps
        for update in updaters:
            update(t, seconds)
        bpy.context.scene.render.filepath = f"{out_dir}/f_{frame:04d}.png"
        bpy.ops.render.render(write_still=True)
    return frames
