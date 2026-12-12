import base64
import math
import os
import struct
import zlib
import numpy as np
import bpy
import bmesh
from mathutils import Vector, Euler

# ==============================================================================
# EXUVIA v7 — 1:1 Master Sculptural & Full-Figure Rebuild (Blender 5.4.0)
# Built directly against 1440x900 live benchmark forensics (bench_01..bench_09):
#   1. Low-seated 224-reed blade-edge Kasa Hat (z=0.043, outer_r=0.485,
#      knife-thin <1.2mm rim, 224 fine underside bamboo ribs + 16 concentric
#      dark binding rings, non-repetitive wet black-lacquer blotches)
#   2. True hard-surface faceted obsidian armor helmet (abolished egg sphere):
#      projecting brow overhang, recessed oblique almond brow sockets, deep-set
#      razor-narrow micro-V crimson dual-core visor, sharp flush brushed-titanium
#      brow wings, faceted center nasal/face shield with sharp cheek cutouts,
#      open-sided boomerang cheek-to-jaw armor with 3 countersunk ring-bolts,
#      tightly integrated silver U-chin + angular matte chin guard, refined
#      7-step dark-gunmetal concentric ear discs, and exact 180° pentagonal
#      occipital shield + gull-wing nape yoke + 3 silver nape vent slats
#   3. Zero bare mechanical neck gap: HeadRig seated at z=0.126 inside a
#      108-pleat high-density flared standing collar with crisp V-pinch &
#      asymmetric front overlap, sweeping seamlessly across broad regal shoulders
#      into a long open-front pleated draped cape (with baked Cavity AO!)
#   4. Complete glossy Urushi black-lacquer full-figure android body (sculpted
#      pectorals, 6-pack abs, matte leather belt with buckle, tiered lamellar
#      waist tassets, articulated armored arms/hands, sculpted thighs & knees)
#      so Full figure <-> Portrait mode matches bench_04_sunrise_clear_full 1:1!
# ==============================================================================

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SCRIPT_DIR)
ASSETS_DIR = os.path.join(PROJECT_DIR, "assets")
TEXTURES_DIR = os.path.join(SCRIPT_DIR, "textures")
RENDERS_DIR = os.path.join(SCRIPT_DIR, "renders")
os.makedirs(ASSETS_DIR, exist_ok=True)
os.makedirs(TEXTURES_DIR, exist_ok=True)
os.makedirs(RENDERS_DIR, exist_ok=True)

BLEND_OUT = os.path.join(SCRIPT_DIR, "exuvia_bust.blend")
GLB_OUT = os.path.join(ASSETS_DIR, "exuvia_bust.glb")
GLB_JS_OUT = os.path.join(ASSETS_DIR, "exuvia_bust.glb.js")
PLATES_DIR = os.path.join(ASSETS_DIR, "plates")
os.makedirs(PLATES_DIR, exist_ok=True)


def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def set_smooth(obj):
    if obj.type != "MESH":
        return
    for p in obj.data.polygons:
        p.use_smooth = True


def add_edge_split(obj, angle_deg=30.0):
    mod = obj.modifiers.new(name="EdgeSplit", type="EDGE_SPLIT")
    mod.split_angle = math.radians(angle_deg)
    mod.use_edge_angle = True
    return mod


def add_bevel(obj, width=0.0008, segments=2, angle_deg=30.0, clamp_overlap=True):
    mod = obj.modifiers.new(name="Bevel", type="BEVEL")
    mod.width = width
    mod.segments = segments
    mod.limit_method = "ANGLE"
    mod.angle_limit = math.radians(angle_deg)
    mod.use_clamp_overlap = clamp_overlap
    return mod


def add_weighted_normal(obj, weight=50):
    mod = obj.modifiers.new(name="WeightedNormal", type="WEIGHTED_NORMAL")
    mod.mode = "FACE_AREA"
    mod.weight = weight
    mod.keep_sharp = False
    return mod


def smoothstep(edge0, edge1, x):
    t = max(0.0, min(1.0, (x - edge0) / (edge1 - edge0)))
    return t * t * (3.0 - 2.0 * t)


# ==============================================================================
# PROCEDURAL SEAMLESS PBR TEXTURES (Urushi Ink-Black Lacquer & Micro-Knit Wool)
# ==============================================================================
def _write_png_rgba(filepath, arr_rgba_u8):
    h, w, _ = arr_rgba_u8.shape
    raw_rows = b"".join(b"\x00" + arr_rgba_u8[y].tobytes() for y in range(h))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    idat = zlib.compress(raw_rows, level=6)
    png_bytes = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")
    with open(filepath, "wb") as f:
        f.write(png_bytes)


def save_rgba_image(name, arr_rgba_float, colorspace="sRGB"):
    u8 = np.clip(np.round(arr_rgba_float[::-1] * 255.0), 0, 255).astype(np.uint8)
    filepath = os.path.join(TEXTURES_DIR, f"{name}.png")
    _write_png_rgba(filepath, u8)
    img = bpy.data.images.load(filepath)
    img.name = name
    img.colorspace_settings.name = colorspace
    img.pack()
    return img


def height_to_normal(height_map, strength=2.2):
    dx = np.roll(height_map, -1, axis=1) - np.roll(height_map, 1, axis=1)
    dy = np.roll(height_map, -1, axis=0) - np.roll(height_map, 1, axis=0)
    nx = -dx * strength
    ny = -dy * strength
    nz = np.ones_like(height_map)
    norm = np.sqrt(nx * nx + ny * ny + nz * nz) + 1e-8
    return np.stack([
        (nx / norm) * 0.5 + 0.5,
        (ny / norm) * 0.5 + 0.5,
        (nz / norm) * 0.5 + 0.5,
        np.ones_like(height_map),
    ], axis=-1)


def generate_all_pbr_textures():
    rng = np.random.default_rng(707)
    S = 1024
    u = np.linspace(0.0, 1.0, S, endpoint=False)
    v = np.linspace(0.0, 1.0, S, endpoint=False)
    uu, vv = np.meshgrid(u, v)

    textures = {}

    # 1) 148-REED WET LACQUERED KASA BAMBOO (16 reeds/tile -> crisp radiating linear corrugations + wet streaks!)
    kasa_reed = (0.5 + 0.5 * np.cos(uu * 2.0 * np.pi * 16.0)) ** 0.52
    fine_bamboo = (
        np.sin(uu * 2.0 * np.pi * 224.0) * 0.16
        + rng.normal(0.0, 0.032, (S, S))
    )
    cord_rings = np.exp(-((np.sin(vv * np.pi * 14.0)) ** 2) * 58.0) * 0.24

    # Wet rain-soaked rivulets & dark glossy lacquer water-streaks flowing down the radial flutes
    blotch_field = np.zeros((S, S), dtype=np.float64)
    for _ in range(220):
        cu = rng.random()
        cv = rng.random()
        ru = 0.006 + rng.random() * 0.020
        rv = 0.022 + rng.random() * 0.085
        du = np.minimum(np.abs(uu - cu), 1.0 - np.abs(uu - cu))
        dv = np.minimum(np.abs(vv - cv), 1.0 - np.abs(vv - cv))
        d2 = (du / ru) ** 2 + (dv / rv) ** 2
        blotch_field = np.maximum(blotch_field, np.exp(-d2 * 2.6))
    blotch_mask = np.clip((blotch_field - 0.28) * 3.4, 0.0, 1.0)

    kasa_ao = np.clip(0.10 + 0.90 * kasa_reed - cord_rings * 0.28, 0.04, 1.0)
    kasa_base = (0.020 + 0.086 * (kasa_reed ** 1.15) + 0.008 * fine_bamboo) * (1.0 - 0.85 * blotch_mask)
    kasa_albedo = np.stack([
        np.clip(kasa_base * 0.86, 0.003, 0.22),
        np.clip(kasa_base * 0.95, 0.003, 0.23),
        np.clip(kasa_base * 1.10, 0.003, 0.26),
        np.ones((S, S)),
    ], axis=-1)
    kasa_rough = np.clip(0.30 - 0.27 * blotch_mask + 0.14 * (1.0 - kasa_reed), 0.020, 0.50)
    kasa_orm = np.stack([kasa_ao, kasa_rough, np.full((S, S), 0.24), np.ones((S, S))], axis=-1)
    kasa_h = np.clip(0.5 + 0.19 * fine_bamboo + 0.20 * cord_rings - 0.09 * blotch_mask, 0.0, 1.0)
    kasa_norm = height_to_normal(kasa_h, strength=3.4)

    textures["kasa_albedo"] = save_rgba_image("kasa_albedo", kasa_albedo, "sRGB")
    textures["kasa_orm"] = save_rgba_image("kasa_orm", kasa_orm, "Non-Color")
    textures["kasa_normal"] = save_rgba_image("kasa_normal", kasa_norm, "Non-Color")

    # 2) ULTRA-DEEP JET-BLACK WET URUSHI LACQUER (Clearcoat 1.0, roughness ~0.022-0.055 + subtle micro-beaded moisture!)
    lac_wave = (
        0.5 * np.sin(uu * 2.0 * np.pi * 4.0 + np.cos(vv * 2.0 * np.pi * 4.0))
        + 0.3 * np.cos(vv * 2.0 * np.pi * 8.0 + uu * 3.0)
    )
    lac_grain = rng.normal(0.0, 0.012, (S, S))
    # Subtle micro-beaded rain droplets & wet film streaks in roughness + micro-normal!
    wet_beads = np.zeros((S, S), dtype=np.float64)
    for _ in range(340):
        cu = rng.random()
        cv = rng.random()
        rr = 0.003 + rng.random() * 0.0085
        du = np.minimum(np.abs(uu - cu), 1.0 - np.abs(uu - cu))
        dv = np.minimum(np.abs(vv - cv), 1.0 - np.abs(vv - cv))
        d2 = (du / rr) ** 2 + (dv / (rr * (1.0 + 0.45 * rng.random()))) ** 2
        wet_beads = np.maximum(wet_beads, np.exp(-d2 * 3.2))
    bead_bump = np.clip((wet_beads - 0.22) * 1.4, 0.0, 1.0)

    lac_albedo = np.stack([
        np.full((S, S), 0.0028),
        np.full((S, S), 0.0032),
        np.full((S, S), 0.0040),
        np.ones((S, S)),
    ], axis=-1)
    lac_rough = np.clip(0.044 + 0.014 * lac_wave + lac_grain * 0.12 - 0.024 * bead_bump, 0.018, 0.095)
    lac_orm = np.stack([np.ones((S, S)), lac_rough, np.full((S, S), 0.24), np.ones((S, S))], axis=-1)
    lac_h = np.clip(0.5 + 0.025 * lac_wave + lac_grain * 0.22 + 0.22 * bead_bump, 0.0, 1.0)
    lac_norm = height_to_normal(lac_h, strength=1.15)

    textures["lacquer_albedo"] = save_rgba_image("lacquer_albedo", lac_albedo, "sRGB")
    textures["lacquer_orm"] = save_rgba_image("lacquer_orm", lac_orm, "Non-Color")
    textures["lacquer_normal"] = save_rgba_image("lacquer_normal", lac_norm, "Non-Color")

    # 3) POLISHED BRUSHED SILVER TITANIUM (Crisp CNC brushed metallic grain for ear rings, brow wings & micro-rivets!)
    row_brush = rng.normal(0.0, 0.068, (S, 1))
    col_mod = np.sin(uu * 2.0 * np.pi * 8.0) * 0.020
    fine_ti = rng.normal(0.0, 0.012, (S, S))
    ti_tone = np.clip(0.83 + row_brush * 0.11 + col_mod, 0.72, 0.93)
    ti_albedo = np.stack([ti_tone * 0.96, ti_tone * 0.99, ti_tone * 1.03, np.ones((S, S))], axis=-1)
    ti_rough = np.clip(0.15 + row_brush * 0.15 + fine_ti, 0.07, 0.23)
    ti_orm = np.stack([np.ones((S, S)), ti_rough, np.full((S, S), 0.96), np.ones((S, S))], axis=-1)
    ti_h = np.clip(0.5 + row_brush * 0.58 + fine_ti * 0.22, 0.0, 1.0)
    ti_norm = height_to_normal(ti_h, strength=1.65)

    textures["titanium_albedo"] = save_rgba_image("titanium_albedo", ti_albedo, "sRGB")
    textures["titanium_orm"] = save_rgba_image("titanium_orm", ti_orm, "Non-Color")
    textures["titanium_normal"] = save_rgba_image("titanium_normal", ti_norm, "Non-Color")

    # 4) ARCHITECTURAL 78-PLEAT CORRUGATED COMPOSITE-WOOL (Ultra-fine horizontal micro-ribbed weave + deep valley AO!)
    pleat_phase = uu * 2.0 * np.pi * 4.0
    pleat_crown = (0.5 + 0.5 * np.cos(pleat_phase)) ** 0.56
    knit_horiz = np.sin(vv * 2.0 * np.pi * 260.0) * 0.30 + np.sin((uu * 64.0 + vv * 260.0) * 2.0 * np.pi) * 0.08
    wool_fuzz = rng.normal(0.0, 0.065, (S, S))

    wool_ao = np.clip(0.03 + 0.97 * (pleat_crown ** 1.22), 0.025, 1.0)
    wool_val = np.clip(0.0035 + 0.048 * (pleat_crown ** 1.18) + 0.0090 * knit_horiz, 0.0028, 0.068)
    wool_albedo = np.stack([wool_val * 0.94, wool_val * 0.98, wool_val * 1.06, np.ones((S, S))], axis=-1)
    wool_rough = np.clip(0.86 - 0.18 * pleat_crown + wool_fuzz * 0.05, 0.62, 0.96)
    wool_orm = np.stack([wool_ao, wool_rough, np.full((S, S), 0.04), np.ones((S, S))], axis=-1)
    wool_h = np.clip(0.5 + 0.30 * knit_horiz + 0.12 * wool_fuzz, 0.0, 1.0)
    wool_norm = height_to_normal(wool_h, strength=3.4)

    textures["wool_albedo"] = save_rgba_image("wool_albedo", wool_albedo, "sRGB")
    textures["wool_orm"] = save_rgba_image("wool_orm", wool_orm, "Non-Color")
    textures["wool_normal"] = save_rgba_image("wool_normal", wool_norm, "Non-Color")

    # 5) RAZOR-THIN CRIMSON OPTICAL BLADE (#ff1a1a outer scarlet -> hot orange-red center core!)
    vw, vh = 512, 128
    vu = np.linspace(-1.0, 1.0, vw)
    vv_g = np.linspace(-1.0, 1.0, vh)
    vuu, vvv = np.meshgrid(vu, vv_g)

    # Focused razor horizontal line slightly above vertical center (vvv ~ +0.16), cleanly tapered at ends
    horiz_env = np.clip(1.0 - (np.abs(vuu) ** 3.2), 0.0, 1.0) * np.exp(-(vuu ** 2) / 0.42)
    center_hot = 0.65 + 0.55 * np.exp(-(vuu ** 2) / 0.14)
    vert_blade = np.exp(-((vvv - 0.16) ** 2) / 0.014)
    vert_glow = np.exp(-((vvv - 0.14) ** 2) / 0.12)
    lower_bounce = np.exp(-((vvv + 0.72) ** 2) / 0.055) * np.exp(-(vuu ** 2) / 0.48) * 0.24

    blade = np.clip(horiz_env * center_hot * vert_blade, 0.0, 1.35)
    halo = horiz_env * vert_glow * 0.34 + lower_bounce

    visor_r = np.clip(blade * 1.0 + halo * 0.92, 0.0, 1.0)
    visor_g = np.clip((blade ** 2.15) * 0.34 + halo * 0.025, 0.0, 1.0)
    visor_b = np.clip((blade ** 3.0) * 0.10 + halo * 0.008, 0.0, 1.0)
    visor_img = np.stack([visor_r, visor_g, visor_b, np.ones((vh, vw))], axis=-1)
    textures["visor_emission"] = save_rgba_image("visor_emission", visor_img, "sRGB")

    return textures


def make_textured_pbr_material(
    name,
    albedo_img=None,
    orm_img=None,
    normal_img=None,
    emission_img=None,
    base_color=(0.01, 0.01, 0.012, 1.0),
    metallic=0.0,
    roughness=0.25,
    coat_weight=0.0,
    coat_roughness=0.03,
    coat_ior=1.55,
    sheen_weight=0.0,
    sheen_roughness=0.5,
    emission_color=(0.0, 0.0, 0.0, 1.0),
    emission_strength=0.0,
    normal_strength=0.65,
    use_vertex_ao=False,
    alpha=1.0,
):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nodes = nt.nodes
    links = nt.links
    bsdf = nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = base_color
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Coat Weight"].default_value = coat_weight
    bsdf.inputs["Coat Roughness"].default_value = coat_roughness
    if "Coat IOR" in bsdf.inputs:
        bsdf.inputs["Coat IOR"].default_value = coat_ior
    bsdf.inputs["Sheen Weight"].default_value = sheen_weight
    bsdf.inputs["Sheen Roughness"].default_value = sheen_roughness
    bsdf.inputs["Sheen Tint"].default_value = (0.14, 0.16, 0.20, 1.0)
    bsdf.inputs["Emission Color"].default_value = emission_color
    bsdf.inputs["Emission Strength"].default_value = emission_strength
    if alpha < 0.999:
        bsdf.inputs["Alpha"].default_value = alpha
        if hasattr(mat, "blend_method"):
            mat.blend_method = "BLEND"

    tex_coord = nodes.new("ShaderNodeTexCoord")

    color_out = None
    if albedo_img is not None:
        tex_a = nodes.new("ShaderNodeTexImage")
        tex_a.image = albedo_img
        links.new(tex_coord.outputs["UV"], tex_a.inputs["Vector"])
        color_out = tex_a.outputs["Color"]

    if use_vertex_ao and color_out is not None:
        vcol = nodes.new("ShaderNodeVertexColor")
        vcol.layer_name = "Col"
        mix_ao = nodes.new("ShaderNodeMix")
        mix_ao.data_type = "RGBA"
        mix_ao.blend_type = "MULTIPLY"
        mix_ao.inputs["Factor"].default_value = 1.0
        links.new(color_out, mix_ao.inputs["A"])
        links.new(vcol.outputs["Color"], mix_ao.inputs["B"])
        links.new(mix_ao.outputs["Result"], bsdf.inputs["Base Color"])
    elif color_out is not None:
        links.new(color_out, bsdf.inputs["Base Color"])

    if orm_img is not None:
        tex_orm = nodes.new("ShaderNodeTexImage")
        tex_orm.image = orm_img
        links.new(tex_coord.outputs["UV"], tex_orm.inputs["Vector"])
        sep = nodes.new("ShaderNodeSeparateColor")
        links.new(tex_orm.outputs["Color"], sep.inputs["Color"])
        links.new(sep.outputs["Green"], bsdf.inputs["Roughness"])
        links.new(sep.outputs["Blue"], bsdf.inputs["Metallic"])

    if normal_img is not None:
        tex_n = nodes.new("ShaderNodeTexImage")
        tex_n.image = normal_img
        links.new(tex_coord.outputs["UV"], tex_n.inputs["Vector"])
        nmap = nodes.new("ShaderNodeNormalMap")
        nmap.inputs["Strength"].default_value = normal_strength
        links.new(tex_n.outputs["Color"], nmap.inputs["Color"])
        links.new(nmap.outputs["Normal"], bsdf.inputs["Normal"])

    if emission_img is not None:
        tex_e = nodes.new("ShaderNodeTexImage")
        tex_e.image = emission_img
        links.new(tex_coord.outputs["UV"], tex_e.inputs["Vector"])
        links.new(tex_e.outputs["Color"], bsdf.inputs["Emission Color"])
        links.new(tex_e.outputs["Color"], bsdf.inputs["Base Color"])

    return mat


def create_materials(tex):
    return {
        "lacquer_black": make_textured_pbr_material(
            "Mat_Lacquer_Black",
            albedo_img=tex["lacquer_albedo"],
            orm_img=tex["lacquer_orm"],
            normal_img=tex["lacquer_normal"],
            coat_weight=1.0,
            coat_roughness=0.014,
            coat_ior=1.56,
            normal_strength=0.34,
        ),
        # Sculpted cool graphite metallic lacquer (#292f38 sRGB -> razor-crisp metallic bevel planes!)
        "lacquer_satin": make_textured_pbr_material(
            "Mat_Lacquer_Satin",
            base_color=(0.024, 0.029, 0.039, 1.0),
            metallic=0.68,
            roughness=0.23,
            coat_weight=0.72,
            coat_roughness=0.045,
            coat_ior=1.55,
            normal_img=tex["lacquer_normal"],
            normal_strength=0.18,
        ),
        "lacquer_matte": make_textured_pbr_material(
            "Mat_Lacquer_Matte",
            base_color=(0.012, 0.014, 0.019, 1.0),
            metallic=0.26,
            roughness=0.42,
            coat_weight=0.14,
            coat_roughness=0.24,
            normal_img=tex["lacquer_normal"],
            normal_strength=0.18,
        ),
        # Ultra-dark matte inner chassis (#07080a sRGB -> deep architectural shadow contrast inside armor gaps!)
        "inner_core": make_textured_pbr_material(
            "Mat_Inner_Core",
            base_color=(0.0022, 0.0025, 0.0032, 1.0),
            metallic=0.20,
            roughness=0.78,
            coat_weight=0.02,
            coat_roughness=0.35,
        ),
        # Sculpted bright graphite-gunmetal armor (#3c4450 sRGB -> bold CNC highlights on jaw arms, chin, bezel & ear base!)
        "gunmetal": make_textured_pbr_material(
            "Mat_Gunmetal_Satin",
            base_color=(0.045, 0.053, 0.070, 1.0),
            metallic=0.78,
            roughness=0.21,
            coat_weight=0.38,
            coat_roughness=0.08,
            normal_img=tex["titanium_normal"],
            normal_strength=0.26,
        ),
        "titanium": make_textured_pbr_material(
            "Mat_Titanium_Brushed",
            albedo_img=tex["titanium_albedo"],
            orm_img=tex["titanium_orm"],
            normal_img=tex["titanium_normal"],
            coat_weight=0.34,
            coat_roughness=0.055,
            normal_strength=0.44,
        ),
        "chrome": make_textured_pbr_material(
            "Mat_Chrome_Polished",
            base_color=(0.68, 0.72, 0.79, 1.0),
            metallic=0.97,
            roughness=0.11,
        ),
        "kasa": make_textured_pbr_material(
            "Mat_Kasa_Lacquer",
            albedo_img=tex["kasa_albedo"],
            orm_img=tex["kasa_orm"],
            normal_img=tex["kasa_normal"],
            coat_weight=0.72,
            coat_roughness=0.055,
            coat_ior=1.55,
            normal_strength=0.90,
        ),
        "kasa_under": make_textured_pbr_material(
            "Mat_Kasa_Underside",
            base_color=(0.0045, 0.0055, 0.0075, 1.0),
            metallic=0.05,
            roughness=0.56,
            coat_weight=0.16,
            coat_roughness=0.26,
            normal_img=tex["kasa_normal"],
            normal_strength=0.75,
        ),
        "kasa_rim_matte": make_textured_pbr_material(
            "Mat_Kasa_Rim_Matte",
            base_color=(0.014, 0.017, 0.023, 1.0),
            metallic=0.22,
            roughness=0.24,
            coat_weight=0.78,
            coat_roughness=0.05,
            coat_ior=1.55,
            normal_img=tex["lacquer_normal"],
            normal_strength=0.28,
        ),
        "wool": make_textured_pbr_material(
            "Mat_Pleated_Wool",
            albedo_img=tex["wool_albedo"],
            orm_img=tex["wool_orm"],
            normal_img=tex["wool_normal"],
            sheen_weight=0.45,
            sheen_roughness=0.48,
            normal_strength=0.92,
            use_vertex_ao=True,
        ),
        # Smoked glossy semi-transparent visor glass revealing deeply recessed crimson optical blade!
        "visor_glass": make_textured_pbr_material(
            "Mat_Visor_Glass",
            base_color=(0.003, 0.0035, 0.005, 1.0),
            metallic=0.12,
            roughness=0.015,
            coat_weight=1.0,
            coat_roughness=0.012,
            coat_ior=1.58,
            alpha=0.42,
        ),
        "visor_glow": make_textured_pbr_material(
            "Mat_Visor_Glow",
            emission_img=tex["visor_emission"],
            emission_strength=9.5,
        ),
        "neck_cable": make_textured_pbr_material(
            "Mat_Neck_Cable",
            base_color=(0.006, 0.007, 0.009, 1.0),
            metallic=0.30,
            roughness=0.24,
            coat_weight=0.45,
            coat_roughness=0.10,
        ),
        "leather_belt": make_textured_pbr_material(
            "Mat_Leather_Belt",
            base_color=(0.009, 0.010, 0.013, 1.0),
            metallic=0.12,
            roughness=0.40,
            coat_weight=0.24,
            coat_roughness=0.18,
            normal_img=tex["lacquer_normal"],
            normal_strength=0.30,
        ),
        "finial_red": make_textured_pbr_material(
            "Mat_Finial_Red",
            base_color=(0.45, 0.05, 0.05, 1.0),
            metallic=0.28,
            roughness=0.16,
            coat_weight=0.90,
            coat_roughness=0.04,
        ),
    }


def make_empty(name, location=(0.0, 0.0, 0.0), parent=None):
    empty = bpy.data.objects.new(name, None)
    empty.empty_display_type = "PLAIN_AXES"
    empty.empty_display_size = 0.035
    empty.location = Vector(location)
    bpy.context.collection.objects.link(empty)
    if parent is not None:
        empty.parent = parent
    return empty


def link_mesh_object(name, mesh, mat, parent=None, location=(0.0, 0.0, 0.0), rotation=(0.0, 0.0, 0.0)):
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(location)
    obj.rotation_euler = Euler(rotation, "XYZ")
    bpy.context.collection.objects.link(obj)
    if mat is not None:
        if isinstance(mat, (list, tuple)):
            for m in mat:
                obj.data.materials.append(m)
        else:
            obj.data.materials.append(mat)
    if parent is not None:
        obj.parent = parent
    set_smooth(obj)
    return obj


def assign_box_uvs(bm, scale=4.0):
    uv_layer = bm.loops.layers.uv.verify()
    for f in bm.faces:
        n = f.normal
        ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
        for loop in f.loops:
            co = loop.vert.co
            if az >= ax and az >= ay:
                loop[uv_layer].uv = (co.x * scale, co.y * scale)
            elif ax >= ay:
                loop[uv_layer].uv = (co.y * scale, co.z * scale)
            else:
                loop[uv_layer].uv = (co.x * scale, co.z * scale)


# ==============================================================================
# 1. 108-PLEAT HIGH-DENSITY BLADE COLLAR & SEAMLESS LONG DRAPED PLEATED CAPE
#    - Zero bare neck gap: rises tightly right under & around the chin guard
#    - Asymmetric subtle lapel meeting at center sternum, fanning broadly into
#      regal shoulders filling the lower 1440x900 Portrait frame edge-to-edge
#    - Transitions seamlessly into the dramatic open-front long pleated cloak
#      draping over the glossy black android body in Full Figure mode (bench_04!)
#    - Bakes deep Cavity AO into vertex color 'Col' for ink-black valleys!
# ==============================================================================
def build_pleated_collar_cape(parent, mat):
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    col_layer = bm.loops.layers.color.new("Col")

    n_pleats = 78
    samples_per_pleat = 8
    n_u = n_pleats * samples_per_pleat + 1  # 625 razor-clean quad sinusoidal corrugated folds!

    def eval_collar_outer(s, v, rad_offset=0.0, z_offset=0.0, pleat_scale=1.0):
        # COLOSSAL ARCHITECTURAL HOURGLASS 78-PLEAT CORRUGATED RUFF (1:1 to 4-view Blueprint + Detail C!):
        #   - Flared crisp corrugated rim (rx=0.156m) curves dramatically INWARD to a sculpted concave
        #     hourglass waist (rx=0.106m at v=0.135), then swoops dramatically OUTWARD in a sweeping
        #     horizontal bell curve across upper chest & shoulders!
        #   - High sculpted rear (z=+0.088) & side crests (z=+0.104) plunge cleanly to a razor-sharp
        #     symmetrical front V-cleft (z=+0.016) directly beneath the chin & segmented mechanical throat!
        if v < 0.14:
            t = v / 0.14
            gap_deg = 16.5 * ((1.0 - t) ** 1.65) + 0.35
        elif v < 0.36:
            gap_deg = 0.35 + 0.65 * smoothstep(0.26, 0.36, v)
        else:
            t = (v - 0.36) / 0.64
            gap_deg = 1.00 + 84.0 * (smoothstep(0.0, 0.42, t) * 0.78 + t * 0.22)
        gap_rad = math.radians(gap_deg)

        # Symmetrical crisp architectural front V-seam (matching Front 0° & Detail C!)
        phi = gap_rad + s * (2.0 * math.pi - 2.0 * gap_rad)
        sinp = math.sin(phi)
        cosp = math.cos(phi)
        dir_x = sinp
        dir_y = -cosp
        back_factor = 0.5 * (1.0 - cosp)

        # Rear rim (+0.074) exposes complete 180° nape block & silver clips (Image 1!), elevated sides (+0.102), sharp front V (+0.016)!
        z_top = 0.074 + 0.028 * (sinp ** 2.0) - 0.058 * (max(0.0, cosp) ** 1.35)

        # Tier-1 Upper Pleated Shawl/Mantle hem (sweeps dramatically out over shoulders, draping cleanly below!)
        hem_undul = (
            0.026 * math.sin(phi * 5.0 + 0.45)
            + 0.018 * math.cos(phi * 3.0 - 0.3)
            - 0.012 * (abs(sinp) ** 2.0)
        ) * smoothstep(0.45, 1.0, v)
        z_bot = -0.690 - 0.155 * (back_factor ** 1.10) + hem_undul

        z_frac = v ** 1.16
        z = z_top * (1.0 - z_frac) + z_bot * z_frac + z_offset

        # ICONIC HOURGLASS FUNNEL -> DRAMATIC BELL SHOULDER SWEEP (Images 1, 2, 4, 5!):
        #   v=0.00 -> flared corrugated rim (+0.050 above waist -> rx=0.156!)
        #   v=0.135 -> pinched sculpted neck waist (rx=0.106, ry=0.102!)
        #   v=0.135..0.40 -> colossal sweeping bell flare across shoulders & chest (rx -> 0.355!)
        rim_flare = ((1.0 - smoothstep(0.0, 0.145, v)) ** 1.45) * 0.050
        waist_pinch = math.exp(-((v - 0.135) / 0.075) ** 2) * 0.012
        neck_rx = 0.118 + rim_flare - waist_pinch
        neck_ry = 0.110 + rim_flare * 0.84 - waist_pinch * 0.85

        shoulder_t = smoothstep(0.125, 0.39, v)
        cloak_t = smoothstep(0.37, 1.0, v)

        rx = neck_rx + 0.228 * (shoulder_t ** 0.84) + 0.018 * (cloak_t ** 1.15)
        ry_front = neck_ry + 0.098 * (shoulder_t ** 0.88) + 0.014 * cloak_t
        ry_back = neck_ry + 0.142 * (shoulder_t ** 0.88) + 0.075 * cloak_t
        ry = ry_front * (1.0 - back_factor) + ry_back * back_factor

        base_r = 1.0 / math.sqrt((dir_x / rx) ** 2 + (dir_y / ry) ** 2)
        center_y = 0.008 * (1.0 - smoothstep(0.0, 0.42, v)) + 0.056 * back_factor * cloak_t

        drape_wave = (
            0.022 * math.sin(phi * 5.0 + 0.45)
            + 0.014 * math.cos(phi * 8.0 - 0.7)
        ) * smoothstep(0.36, 1.0, v)

        # Razor-sharp rhythmic 78-pleat sinusoidal accordion corrugations (12-18mm deep!)
        edge_dist = min(s, 1.0 - s)
        edge_taper = smoothstep(0.0, 0.012, edge_dist)
        pleat_phase = s * n_pleats * 2.0 * math.pi
        pleat_crown = (0.5 + 0.5 * math.cos(pleat_phase)) ** 0.52
        pleat_wave = 2.0 * pleat_crown - 1.0
        pleat_amp = (
            (0.0115 + 0.0068 * smoothstep(0.09, 0.34, v) + 0.0018 * cloak_t)
            * (0.48 + 0.52 * edge_taper)
            * pleat_scale
        )

        z -= 0.010 * (max(0.0, cosp) ** 1.8) * (1.0 - smoothstep(0.0, 0.20, v))

        r_final = base_r + drape_wave + pleat_wave * pleat_amp + rad_offset

        # Heavy cavity AO inside deep vertical folds + crisp charcoal crests!
        cavity_ao = 0.12 + 0.88 * (pleat_crown ** 1.12)
        if rad_offset < -0.001:
            cavity_ao *= 0.24 + 0.56 * (1.0 - smoothstep(0.0, 0.18, v))
        return (dir_x * r_final, center_y + dir_y * r_final, z), cavity_ao

    # Crisp thin double-walled corrugated sinusoidal rim (4.8mm architectural edge -> Detail C 1:1!)
    profile_rows = []
    for k in range(12):
        frac = k / 11.0
        v_in = 0.28 * (1.0 - frac) + 0.006 * frac
        profile_rows.append((v_in, -0.0052, 0.0, 0.86))

    lip_r = 0.0026
    for k in range(7):
        ang = math.pi * (1.0 - k / 6.0)
        r_off = -lip_r + math.cos(ang) * lip_r
        z_off = math.sin(ang) * lip_r
        profile_rows.append((0.0, r_off, z_off, 0.90 + 0.10 * (k / 6.0)))

    # Dense rows in collar + shoulders (0.008..0.38), smooth rows down long cloak (0.38..1.0)
    for k in range(38):
        v_out = 0.008 + (k / 37.0) * 0.372
        profile_rows.append((v_out, 0.0, 0.0, 1.0))
    for k in range(1, 22):
        v_out = 0.380 + (k / 21.0) * 0.620
        profile_rows.append((v_out, 0.0, 0.0, 1.0))

    verts_grid = []
    uv_grid = []
    ao_grid = []
    for vv, r_off, z_off, p_sc in profile_rows:
        row = []
        uv_row = []
        ao_row = []
        for iu in range(n_u):
            s = iu / (n_u - 1)
            co, ao = eval_collar_outer(s, vv, r_off, z_off, p_sc)
            row.append(bm.verts.new(co))
            uv_row.append((s * (n_pleats / 4.0), 1.0 - vv * 4.2))
            ao_row.append(ao)
        verts_grid.append(row)
        uv_grid.append(uv_row)
        ao_grid.append(ao_row)

    n_rows = len(verts_grid)
    for ir in range(n_rows - 1):
        for iu in range(n_u - 1):
            f = bm.faces.new((
                verts_grid[ir][iu],
                verts_grid[ir][iu + 1],
                verts_grid[ir + 1][iu + 1],
                verts_grid[ir + 1][iu],
            ))
            uvs = (uv_grid[ir][iu], uv_grid[ir][iu + 1], uv_grid[ir + 1][iu + 1], uv_grid[ir + 1][iu])
            aos = (ao_grid[ir][iu], ao_grid[ir][iu + 1], ao_grid[ir + 1][iu + 1], ao_grid[ir + 1][iu])
            for loop, uv_co, ao_val in zip(f.loops, uvs, aos):
                loop[uv_layer].uv = uv_co
                loop[col_layer] = (ao_val, ao_val, ao_val, 1.0)

    # Seam-close the front lapel inner-to-outer edges cleanly (12 inner + 7 rolled lip = outer starts at row 19)
    for k in range(11):
        ir_in = k
        ir_in_n = k + 1
        ir_out = 19 + min(37, int(round((11 - k) * 0.27 / 11.0 / 0.372 * 37.0)))
        ir_out_n = 19 + min(37, int(round((10 - k) * 0.27 / 11.0 / 0.372 * 37.0)))
        if ir_out != ir_out_n:
            for edge_iu in (0, n_u - 1):
                try:
                    f = bm.faces.new((
                        verts_grid[ir_in][edge_iu],
                        verts_grid[ir_in_n][edge_iu],
                        verts_grid[ir_out_n][edge_iu],
                        verts_grid[ir_out][edge_iu],
                    ))
                    for loop in f.loops:
                        loop[col_layer] = (0.35, 0.35, 0.35, 1.0)
                except ValueError:
                    pass

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new("PleatedCollarCape_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    upper_cape_obj = link_mesh_object("PleatedCollarCape", mesh, mat, parent=parent)

    # TIER 2: FLOWING OPEN-FRONT LOWER PLEATED COAT-TAIL / HAKAMA SKIRT (ff_01..ff_04!)
    # Springs from beneath the leather waist belt (z=-0.525) around sides & back,
    # billowing heroically behind the calves down to just above the boots (z=-1.48)!
    bm_sk = bmesh.new()
    uv_sk = bm_sk.loops.layers.uv.new("UVMap")
    col_sk = bm_sk.loops.layers.color.new("Col")

    n_sk_pleats = 52
    sk_u = n_sk_pleats * 5 + 1  # 261
    sk_v = 28

    def eval_skirt(s, v, rad_off=0.0):
        # Opens cleanly in front (±62° at waist -> ±58° at ankle) exposing full legs, knees & boots!
        gap_deg = 62.0 - 4.0 * smoothstep(0.0, 0.65, v)
        gap_rad = math.radians(gap_deg)
        phi = gap_rad + s * (2.0 * math.pi - 2.0 * gap_rad)
        sinp = math.sin(phi)
        cosp = math.cos(phi)
        dir_x = sinp
        dir_y = -cosp
        back_f = 0.5 * (1.0 - cosp)

        z_top = -0.528
        hem_w = (0.026 * math.sin(phi * 5.0 + 0.8) + 0.016 * math.cos(phi * 3.0)) * smoothstep(0.3, 1.0, v)
        z_bot = -1.465 - 0.045 * back_f + hem_w
        z = z_top * (1.0 - v) + z_bot * v

        # Sleek tall heroic vertical cape fall behind calves (matches LIVE ORIGINAL Full figure!)
        flare = smoothstep(0.0, 1.0, v)
        rx = 0.162 + 0.095 * (flare ** 0.94)
        ry = 0.118 + 0.145 * (flare ** 1.05) * (0.45 + 0.55 * back_f)
        base_r = 1.0 / math.sqrt((dir_x / rx) ** 2 + (dir_y / ry) ** 2)
        cy = 0.020 + 0.130 * (flare ** 1.18) * (0.35 + 0.65 * back_f)

        billow = (
            0.024 * math.sin(phi * 4.0 - 0.35)
            + 0.015 * math.cos(phi * 7.0 + 0.6)
        ) * smoothstep(0.18, 1.0, v)

        edge_t = smoothstep(0.0, 0.03, min(s, 1.0 - s))
        p_phase = s * n_sk_pleats * 2.0 * math.pi
        p_crown = (0.5 + 0.5 * math.cos(p_phase)) ** 0.46
        p_wave = 2.0 * p_crown - 1.0
        p_amp = (0.0062 + 0.0064 * flare) * (0.38 + 0.62 * edge_t)

        r_fin = base_r + billow + p_wave * p_amp + rad_off
        ao = (0.16 + 0.84 * p_crown) * (0.55 + 0.45 * smoothstep(0.0, 0.35, v))
        if rad_off < 0.0:
            ao *= 0.32
        return (dir_x * r_fin, cy + dir_y * r_fin, z), ao

    sk_out, sk_in, sk_uv_o, sk_ao_o, sk_ao_i = [], [], [], [], []
    for iv in range(sk_v):
        vv = iv / (sk_v - 1)
        ro, ri, uo, ao_o, ao_i = [], [], [], [], []
        for iu in range(sk_u):
            ss = iu / (sk_u - 1)
            co_o, a_o = eval_skirt(ss, vv, 0.0)
            co_i, a_i = eval_skirt(ss, vv, -0.0045)
            ro.append(bm_sk.verts.new(co_o))
            ri.append(bm_sk.verts.new(co_i))
            uo.append((ss * (n_sk_pleats / 4.0), 1.0 - vv * 2.6))
            ao_o.append(a_o)
            ao_i.append(a_i)
        sk_out.append(ro)
        sk_in.append(ri)
        sk_uv_o.append(uo)
        sk_ao_o.append(ao_o)
        sk_ao_i.append(ao_i)

    for iv in range(sk_v - 1):
        for iu in range(sk_u - 1):
            fo = bm_sk.faces.new((sk_out[iv][iu], sk_out[iv][iu + 1], sk_out[iv + 1][iu + 1], sk_out[iv + 1][iu]))
            for lp, uvc, aov in zip(fo.loops,
                (sk_uv_o[iv][iu], sk_uv_o[iv][iu + 1], sk_uv_o[iv + 1][iu + 1], sk_uv_o[iv + 1][iu]),
                (sk_ao_o[iv][iu], sk_ao_o[iv][iu + 1], sk_ao_o[iv + 1][iu + 1], sk_ao_o[iv + 1][iu])):
                lp[uv_sk].uv = uvc
                lp[col_sk] = (aov, aov, aov, 1.0)
            fi = bm_sk.faces.new((sk_in[iv][iu], sk_in[iv + 1][iu], sk_in[iv + 1][iu + 1], sk_in[iv][iu + 1]))
            for lp, uvc, aov in zip(fi.loops,
                (sk_uv_o[iv][iu], sk_uv_o[iv + 1][iu], sk_uv_o[iv + 1][iu + 1], sk_uv_o[iv][iu + 1]),
                (sk_ao_i[iv][iu], sk_ao_i[iv + 1][iu], sk_ao_i[iv + 1][iu + 1], sk_ao_i[iv][iu + 1])):
                lp[uv_sk].uv = uvc
                lp[col_sk] = (aov, aov, aov, 1.0)
    # Close bottom hem & front slit seams
    for iu in range(sk_u - 1):
        fb = bm_sk.faces.new((sk_out[-1][iu], sk_out[-1][iu + 1], sk_in[-1][iu + 1], sk_in[-1][iu]))
        for lp in fb.loops:
            lp[col_sk] = (0.3, 0.3, 0.3, 1.0)
    for iv in range(sk_v - 1):
        for e_u in (0, sk_u - 1):
            fs = bm_sk.faces.new((sk_out[iv][e_u], sk_in[iv][e_u], sk_in[iv + 1][e_u], sk_out[iv + 1][e_u]))
            for lp in fs.loops:
                lp[col_sk] = (0.35, 0.35, 0.35, 1.0)

    bmesh.ops.recalc_face_normals(bm_sk, faces=bm_sk.faces)
    m_sk = bpy.data.meshes.new("LowerPleatedSkirt_Mesh")
    bm_sk.to_mesh(m_sk)
    bm_sk.free()
    link_mesh_object("LowerPleatedSkirt", m_sk, mat, parent=parent)

    return upper_cape_obj


# ==============================================================================
# 2. FULL-FIGURE GLOSSY URUSHI BLACK-LACQUER ANDROID BODY (bench_04 1:1!)
#    - Sculpted pectorals, segmented 6-pack abdominal plates, dark throat core,
#      matte brown-espresso leather belt with gunmetal buckle, tiered lamellar
#      waist tassets/faulds, articulated glossy armored arms/forearms/hands,
#      and sculpted glossy thighs & knees extending past bottom of Full Figure!
# ==============================================================================
def build_full_android_body(parent, mats):
    # A) SCULPTED GLOSSY BLACK-LACQUER TORSO (Pectorals + Segmented 6-Pack Abs + Pelvis)
    bm = bmesh.new()
    n_u, n_v = 64, 42
    grid = []
    for iv in range(n_v):
        v = iv / (n_v - 1)
        z = -0.056 - 0.564 * v  # Starts cleanly buried below collar V (-0.056) down to pelvis (-0.620) -> ZERO bright V-seam dot!
        # Athletic humanoid silhouette: neck taper -> broad chest -> tapered waist -> solid hips
        if v < 0.24:
            t = v / 0.24
            rx = 0.068 + 0.122 * smoothstep(0.0, 1.0, t)
            ry = 0.062 + 0.068 * smoothstep(0.0, 1.0, t)
        elif v < 0.72:
            t = (v - 0.24) / 0.48
            rx = 0.190 - 0.048 * math.sin(t * math.pi * 0.72)
            ry = 0.130 - 0.026 * math.sin(t * math.pi * 0.78)
        else:
            t = (v - 0.72) / 0.28
            rx = 0.148 + 0.018 * smoothstep(0.0, 1.0, t)
            ry = 0.106 + 0.012 * smoothstep(0.0, 1.0, t)

        row = []
        for iu in range(n_u):
            phi = (iu / n_u) * 2.0 * math.pi
            x = math.sin(phi) * rx
            y = 0.018 - math.cos(phi) * ry

            if y < 0.0:
                front_w = smoothstep(0.0, -0.07, y)
                # Bold sculpted glossy dome pectorals (z ~ -0.145, x ~ ±0.072)
                pec = (
                    math.exp(-((abs(x) - 0.074) ** 2) / 0.0028)
                    * math.exp(-((z + 0.145) ** 2) / 0.0042)
                )
                y -= 0.032 * pec * front_w

                # Crisp vertical sternum & linea alba centerline groove
                sternum = math.exp(-(x ** 2) / 0.00018) * smoothstep(-0.04, -0.12, z) * (1.0 - smoothstep(-0.46, -0.54, z))
                y += 0.011 * sternum * front_w

                # Crisp horizontal sub-pectoral seam line (z ~ -0.228)
                sub_pec = math.exp(-((z + 0.228) ** 2) / 0.00018) * smoothstep(0.15, 0.02, abs(x))
                y += 0.009 * sub_pec * front_w

                # Segmented 3-row sculpted glossy abdominal armor plates (bench_04!)
                for row_z, row_w, row_p in ((-0.285, 0.044, 0.015), (-0.365, 0.041, 0.015), (-0.445, 0.036, 0.013)):
                    ab = (
                        math.exp(-((abs(x) - row_w) ** 2) / 0.00075)
                        * math.exp(-((z - row_z) ** 2) / 0.00085)
                    )
                    y -= row_p * ab * front_w

                # Oblique rib/flank armor bevels
                oblique = (
                    math.exp(-((abs(x) - 0.108) ** 2) / 0.0009)
                    * math.exp(-((z + 0.36) ** 2) / 0.014)
                )
                y -= 0.008 * oblique * front_w

            row.append(bm.verts.new((x, y, z)))
        grid.append(row)

    for iv in range(n_v - 1):
        for iu in range(n_u):
            iun = (iu + 1) % n_u
            bm.faces.new((grid[iv][iu], grid[iv][iun], grid[iv + 1][iun], grid[iv + 1][iu]))
    bmesh.ops.contextual_create(bm, geom=grid[0])
    bmesh.ops.contextual_create(bm, geom=list(reversed(grid[-1])))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    assign_box_uvs(bm, 3.2)
    m_t = bpy.data.meshes.new("UpperTorso_Armor_Mesh")
    bm.to_mesh(m_t)
    bm.free()
    torso_obj = link_mesh_object("UpperTorso_Armor", m_t, mats["lacquer_black"], parent=parent)

    # Flush recessed sternum seam strip (tucked cleanly inside pectoral cleft)
    bm_pl = bmesh.new()
    bmesh.ops.create_cube(bm_pl, size=1.0)
    bmesh.ops.scale(bm_pl, vec=(0.012, 0.012, 0.14), verts=bm_pl.verts)
    bmesh.ops.translate(bm_pl, vec=(0.0, -0.095, -0.150), verts=bm_pl.verts)
    assign_box_uvs(bm_pl, 6.0)
    m_pl = bpy.data.meshes.new("Torso_Placket_Mesh")
    bm_pl.to_mesh(m_pl)
    bm_pl.free()
    pl_obj = link_mesh_object("UpperTorso_Placket", m_pl, mats["lacquer_matte"], parent=parent)
    add_bevel(pl_obj, 0.0015, 2)

    # B) RECESSED DARK INNER THROAT CORE + SEGMENTED TRACHEAL RINGS + HYDRAULIC CABLES (Image 4 1:1!)
    bm_nk = bmesh.new()
    bmesh.ops.create_cone(bm_nk, cap_ends=True, cap_tris=False, segments=32, radius1=0.046, radius2=0.038, depth=0.175)
    bmesh.ops.translate(bm_nk, vec=(0.0, 0.018, 0.062), verts=bm_nk.verts)
    assign_box_uvs(bm_nk, 6.0)
    m_nk = bpy.data.meshes.new("Neck_Core_Mesh")
    bm_nk.to_mesh(m_nk)
    bm_nk.free()
    link_mesh_object("Neck_Core", m_nk, mats["inner_core"], parent=parent)

    # 5 Segmented cybernetic front throat armor collars visible inside the collar V-cleft (Image 4!)
    for rk in range(5):
        zr = 0.004 + rk * 0.0145
        bm_tr = bmesh.new()
        bmesh.ops.create_cone(bm_tr, cap_ends=True, cap_tris=False, segments=28, radius1=0.036 - rk * 0.0012, radius2=0.035 - rk * 0.0012, depth=0.0095)
        bmesh.ops.scale(bm_tr, vec=(0.86, 1.05, 1.0), verts=bm_tr.verts)
        bmesh.ops.translate(bm_tr, vec=(0.0, -0.004, zr), verts=bm_tr.verts)
        assign_box_uvs(bm_tr, 8.0)
        m_tr = bpy.data.meshes.new(f"Neck_TracheaRing_{rk}_Mesh")
        bm_tr.to_mesh(m_tr)
        bm_tr.free()
        tr_o = link_mesh_object(f"Neck_TracheaRing_{rk}", m_tr, mats["lacquer_satin"], parent=parent)
        add_bevel(tr_o, 0.0012, 2)

    # Dark shadowed sculptural throat hydraulic cables flanking the segmented trachea!
    cable_specs = [
        ((-0.018, -0.032, -0.02), (-0.016, -0.029, 0.048), (-0.014, -0.022, 0.125), 0.0036),
        (( 0.018, -0.032, -0.02), ( 0.016, -0.029, 0.048), ( 0.014, -0.022, 0.125), 0.0036),
        ((-0.032, -0.015, -0.01), (-0.028, -0.013, 0.052), (-0.024, -0.007, 0.122), 0.0032),
        (( 0.032, -0.015, -0.01), ( 0.028, -0.013, 0.052), ( 0.024, -0.007, 0.122), 0.0032),
    ]
    for idx, (p0, p1, p2, rad) in enumerate(cable_specs):
        cd = bpy.data.curves.new(f"NeckCable_{idx}", type="CURVE")
        cd.dimensions = "3D"
        cd.bevel_depth = rad
        cd.bevel_resolution = 4
        sp = cd.splines.new("NURBS")
        sp.points.add(2)
        for pi, pt in enumerate((p0, p1, p2)):
            sp.points[pi].co = (pt[0], pt[1], pt[2], 1.0)
        sp.use_endpoint_u = True
        co = bpy.data.objects.new(f"Neck_Cable_{idx}", cd)
        bpy.context.collection.objects.link(co)
        co.data.materials.append(mats["neck_cable"])
        co.parent = parent

    # C) MATTE ESPRESSO LEATHER WAIST BELT + GUNMETAL BUCKLE (bench_04!)
    bm_belt = bmesh.new()
    segs_b = 56
    z_b = -0.525
    bh = 0.024
    belt_rx, belt_ry = 0.156, 0.114
    top_o, bot_o, top_i, bot_i = [], [], [], []
    for s in range(segs_b):
        a = (s / segs_b) * 2.0 * math.pi
        sa, ca = math.sin(a), -math.cos(a)
        top_o.append(bm_belt.verts.new((sa * (belt_rx + 0.009), 0.016 + ca * (belt_ry + 0.009), z_b + bh)))
        bot_o.append(bm_belt.verts.new((sa * (belt_rx + 0.009), 0.016 + ca * (belt_ry + 0.009), z_b - bh)))
        top_i.append(bm_belt.verts.new((sa * (belt_rx - 0.004), 0.016 + ca * (belt_ry - 0.004), z_b + bh)))
        bot_i.append(bm_belt.verts.new((sa * (belt_rx - 0.004), 0.016 + ca * (belt_ry - 0.004), z_b - bh)))
    for s in range(segs_b):
        sn = (s + 1) % segs_b
        bm_belt.faces.new((top_o[s], top_o[sn], bot_o[sn], bot_o[s]))
        bm_belt.faces.new((top_i[s], top_i[sn], top_o[sn], top_o[s]))
        bm_belt.faces.new((bot_o[s], bot_o[sn], bot_i[sn], bot_i[s]))
    bmesh.ops.recalc_face_normals(bm_belt, faces=bm_belt.faces)
    assign_box_uvs(bm_belt, 8.0)
    m_belt = bpy.data.meshes.new("WaistBelt_Mesh")
    bm_belt.to_mesh(m_belt)
    bm_belt.free()
    belt_o = link_mesh_object("WaistBelt", m_belt, mats["leather_belt"], parent=parent)
    add_bevel(belt_o, 0.0020, 2)

    # Belt buckle
    bm_bk = bmesh.new()
    bmesh.ops.create_cube(bm_bk, size=1.0)
    bmesh.ops.scale(bm_bk, vec=(0.044, 0.014, 0.052), verts=bm_bk.verts)
    bmesh.ops.translate(bm_bk, vec=(0.0, 0.016 - belt_ry - 0.012, z_b), verts=bm_bk.verts)
    assign_box_uvs(bm_bk, 10.0)
    m_bk = bpy.data.meshes.new("WaistBuckle_Mesh")
    bm_bk.to_mesh(m_bk)
    bm_bk.free()
    bk_o = link_mesh_object("WaistBuckle", m_bk, mats["gunmetal"], parent=parent)
    add_bevel(bk_o, 0.0022, 2)

    # D) TIERED LAMELLAR CENTER TASSET + CURVED SIDE HIP FAULDS (bench_04!)
    for k in range(5):
        bm_tp = bmesh.new()
        w_top = 0.056 - k * 0.0035
        w_bot = 0.052 - k * 0.0055
        zt = -0.552 - k * 0.046
        zb = zt - 0.048
        yt = -0.108 - 0.004 * k
        pts_f = [
            (-w_top, yt, zt), (w_top, yt, zt),
            (w_bot, yt - 0.004, zb), (-w_bot, yt - 0.004, zb),
        ]
        # Curve slightly forward in center
        vf = [bm_tp.verts.new((p[0], p[1] + 0.014 * (p[0] / max(w_top, 0.01)) ** 2, p[2])) for p in pts_f]
        vb = [bm_tp.verts.new((p[0] * 0.94, p[1] + 0.014 * (p[0] / max(w_top, 0.01)) ** 2 + 0.012, p[2])) for p in pts_f]
        bm_tp.faces.new(vf)
        bm_tp.faces.new(list(reversed(vb)))
        for i in range(4):
            inext = (i + 1) % 4
            bm_tp.faces.new((vf[i], vf[inext], vb[inext], vb[i]))
        bmesh.ops.recalc_face_normals(bm_tp, faces=bm_tp.faces)
        assign_box_uvs(bm_tp, 6.0)
        m_tp = bpy.data.meshes.new(f"CenterTasset_{k}_Mesh")
        bm_tp.to_mesh(m_tp)
        bm_tp.free()
        tp_o = link_mesh_object(f"CenterTasset_{k}", m_tp, mats["lacquer_satin"], parent=parent)
        add_bevel(tp_o, 0.0018, 2)

    # Side curved hip fauld plates
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        bm_hf = bmesh.new()
        nu_h, nv_h = 10, 6
        go, gi = [], []
        for iv in range(nv_h):
            vv = iv / (nv_h - 1)
            zz = -0.548 - vv * 0.215
            ro, ri = [], []
            for iu in range(nu_h):
                uu = iu / (nu_h - 1)
                ang = sgn * math.radians(24.0 + uu * 66.0)
                rr_x = 0.166 + vv * 0.016
                rr_y = 0.122 + vv * 0.010
                px = math.sin(ang) * rr_x
                py = 0.016 - math.cos(ang) * rr_y
                ro.append(bm_hf.verts.new((px, py, zz)))
                ri.append(bm_hf.verts.new((px * 0.93, py * 0.93, zz)))
            go.append(ro)
            gi.append(ri)
        for iv in range(nv_h - 1):
            for iu in range(nu_h - 1):
                bm_hf.faces.new((go[iv][iu], go[iv][iu + 1], go[iv + 1][iu + 1], go[iv + 1][iu]))
                bm_hf.faces.new((gi[iv][iu], gi[iv + 1][iu], gi[iv + 1][iu + 1], gi[iv][iu + 1]))
        bmesh.ops.recalc_face_normals(bm_hf, faces=bm_hf.faces)
        assign_box_uvs(bm_hf, 5.0)
        m_hf = bpy.data.meshes.new(f"HipFauld_{side}_Mesh")
        bm_hf.to_mesh(m_hf)
        bm_hf.free()
        hf_o = link_mesh_object(f"HipFauld_{side}", m_hf, mats["lacquer_black"], parent=parent)
        add_edge_split(hf_o, 32.0)

    # E) ARTICULATED GLOSSY ARMS, FOREARMS & HANDS (bench_04!)
    def make_limb_segment(name, p_start, p_end, r_start, r_mid, r_end, mat):
        bm_l = bmesh.new()
        p0, p1 = Vector(p_start), Vector(p_end)
        axis = p1 - p0
        length = axis.length
        dir_v = axis.normalized()
        up = Vector((0, 1, 0)) if abs(dir_v.y) < 0.9 else Vector((1, 0, 0))
        t1 = dir_v.cross(up).normalized()
        t2 = dir_v.cross(t1).normalized()
        n_rings, n_segs = 14, 24
        l_grid = []
        for ir in range(n_rings):
            t = ir / (n_rings - 1)
            c = p0.lerp(p1, t)
            if t < 0.5:
                r = r_start + (r_mid - r_start) * smoothstep(0.0, 0.5, t)
            else:
                r = r_mid + (r_end - r_mid) * smoothstep(0.5, 1.0, t)
            row = []
            for s in range(n_segs):
                a = (s / n_segs) * 2.0 * math.pi
                # Slight muscular anatomical flattening
                pt = c + t1 * (math.cos(a) * r * 1.05) + t2 * (math.sin(a) * r * 0.94)
                row.append(bm_l.verts.new(pt))
            l_grid.append(row)
        for ir in range(n_rings - 1):
            for s in range(n_segs):
                sn = (s + 1) % n_segs
                bm_l.faces.new((l_grid[ir][s], l_grid[ir][sn], l_grid[ir + 1][sn], l_grid[ir + 1][s]))
        bmesh.ops.contextual_create(bm_l, geom=l_grid[0])
        bmesh.ops.contextual_create(bm_l, geom=list(reversed(l_grid[-1])))
        bmesh.ops.recalc_face_normals(bm_l, faces=bm_l.faces)
        assign_box_uvs(bm_l, 4.5)
        m_l = bpy.data.meshes.new(f"{name}_Mesh")
        bm_l.to_mesh(m_l)
        bm_l.free()
        return link_mesh_object(name, m_l, mat, parent=parent)

    for side, sgn in (("L", -1.0), ("R", 1.0)):
        # Upper arm tucked cleanly inside sleeker draped shoulder mantle (zero shoulder poke-through!)
        make_limb_segment(
            f"UpperArm_{side}",
            (sgn * 0.186, 0.006, -0.168),
            (sgn * 0.224, 0.006, -0.410),
            0.050, 0.047, 0.040,
            mats["lacquer_black"],
        )
        # Mechanical elbow joint ring
        bm_ej = bmesh.new()
        bmesh.ops.create_uvsphere(bm_ej, u_segments=20, v_segments=12, radius=0.034)
        bmesh.ops.translate(bm_ej, vec=(sgn * 0.232, 0.004, -0.422), verts=bm_ej.verts)
        m_ej = bpy.data.meshes.new(f"ElbowJoint_{side}_Mesh")
        bm_ej.to_mesh(m_ej)
        bm_ej.free()
        link_mesh_object(f"ElbowJoint_{side}", m_ej, mats["gunmetal"], parent=parent)

        # Sculpted armored forearm vambrace (elbow -> wrist)
        make_limb_segment(
            f"Forearm_{side}",
            (sgn * 0.232, 0.002, -0.435),
            (sgn * 0.218, -0.024, -0.680),
            0.042, 0.046, 0.029,
            mats["lacquer_black"],
        )
        # Articulated armored hand & curled fingers
        bm_hd = bmesh.new()
        bmesh.ops.create_cube(bm_hd, size=1.0)
        bmesh.ops.scale(bm_hd, vec=(0.022, 0.052, 0.068), verts=bm_hd.verts)
        bmesh.ops.translate(bm_hd, vec=(sgn * 0.214, -0.028, -0.730), verts=bm_hd.verts)
        for fi in range(4):
            ret = bmesh.ops.create_cone(bm_hd, cap_ends=True, cap_tris=False, segments=10, radius1=0.0052, radius2=0.0038, depth=0.064)
            bmesh.ops.translate(
                bm_hd,
                vec=(sgn * (0.207 - fi * 0.002), -0.046 + fi * 0.013, -0.788),
                verts=ret["verts"],
            )
        assign_box_uvs(bm_hd, 10.0)
        m_hd = bpy.data.meshes.new(f"Hand_{side}_Mesh")
        bm_hd.to_mesh(m_hd)
        bm_hd.free()
        hd_o = link_mesh_object(f"Hand_{side}", m_hd, mats["lacquer_satin"], parent=parent)
        add_bevel(hd_o, 0.0018, 2)

        # F) COMPLETE ATHLETIC GLOSSY BLACK LEGS, MECHANICAL KNEES, GREAVES & ARMORED BOOTS (ff_01..ff_04!)
        # Subtle natural contrapposto standing stance (left foot slightly forward, right slightly back!)
        stance_y = -0.022 if side == "L" else 0.020
        stance_x = sgn * (0.098 if side == "L" else 0.092)
        make_limb_segment(
            f"Thigh_{side}",
            (sgn * 0.094, 0.006, -0.595),
            (stance_x, stance_y - 0.008, -1.045),
            0.084, 0.078, 0.056,
            mats["lacquer_black"],
        )
        # Mechanical dual-ring knee joint + sculpted glossy knee guard (ff_01, ff_03!)
        bm_kn = bmesh.new()
        bmesh.ops.create_uvsphere(bm_kn, u_segments=22, v_segments=14, radius=0.048)
        bmesh.ops.scale(bm_kn, vec=(0.94, 1.08, 1.20), verts=bm_kn.verts)
        bmesh.ops.translate(bm_kn, vec=(stance_x, stance_y - 0.022, -1.065), verts=bm_kn.verts)
        # Outer mechanical pivot ring on knee side
        ret_p = bmesh.ops.create_cone(bm_kn, cap_ends=True, cap_tris=False, segments=20, radius1=0.022, radius2=0.022, depth=0.096)
        bmesh.ops.rotate(bm_kn, cent=(0, 0, 0), matrix=Euler((0, math.radians(90), 0)).to_matrix(), verts=ret_p["verts"])
        bmesh.ops.translate(bm_kn, vec=(stance_x, stance_y + 0.004, -1.068), verts=ret_p["verts"])
        m_kn = bpy.data.meshes.new(f"KneeCap_{side}_Mesh")
        bm_kn.to_mesh(m_kn)
        bm_kn.free()
        link_mesh_object(f"KneeCap_{side}", m_kn, mats["lacquer_satin"], parent=parent)

        # Complete sculpted armored greave / shin down to ankle (z=-1.095..-1.545)
        make_limb_segment(
            f"Shin_{side}",
            (stance_x, stance_y - 0.004, -1.095),
            (stance_x * 1.04, stance_y + 0.014, -1.545),
            0.056, 0.064, 0.039,
            mats["lacquer_black"],
        )
        # Ankle joint ring
        bm_ak = bmesh.new()
        bmesh.ops.create_uvsphere(bm_ak, u_segments=18, v_segments=10, radius=0.038)
        bmesh.ops.translate(bm_ak, vec=(stance_x * 1.04, stance_y + 0.014, -1.552), verts=bm_ak.verts)
        m_ak = bpy.data.meshes.new(f"Ankle_{side}_Mesh")
        bm_ak.to_mesh(m_ak)
        bm_ak.free()
        link_mesh_object(f"Ankle_{side}", m_ak, mats["gunmetal"], parent=parent)

        # Sleek anatomically sculpted glossy black samurai boot grounded at exact z = -1.655!
        bm_bt = bmesh.new()
        boot_profiles = [
            # (y_center, z_bot, z_top, half_w) from heel back (+0.055) to sleek rounded toe (-0.150)
            ( 0.055, -1.652, -1.588, 0.032),
            ( 0.032, -1.655, -1.552, 0.041),
            ( 0.004, -1.655, -1.558, 0.043),
            (-0.036, -1.652, -1.585, 0.042),
            (-0.082, -1.655, -1.606, 0.044),
            (-0.122, -1.654, -1.618, 0.036),
            (-0.148, -1.648, -1.628, 0.019),
        ]
        b_segs = 18
        b_rings = []
        for by, zb, zt, hw in boot_profiles:
            z_mid = 0.5 * (zb + zt)
            hz = 0.5 * (zt - zb)
            ring = []
            for s in range(b_segs):
                a = (s / b_segs) * 2.0 * math.pi
                ca, sa = math.cos(a), math.sin(a)
                # Flat sole bottom (sa < 0), smoothly arched armored upper vamp (sa > 0)
                zz = z_mid + (sa * hz if sa >= 0 else max(-hz, sa * hz * 1.15))
                xx = ca * hw * (0.94 if sa < -0.3 else 1.0)
                ring.append(bm_bt.verts.new((xx, by, zz)))
            b_rings.append(ring)
        for ir in range(len(b_rings) - 1):
            for s in range(b_segs):
                sn = (s + 1) % b_segs
                bm_bt.faces.new((b_rings[ir][s], b_rings[ir][sn], b_rings[ir + 1][sn], b_rings[ir + 1][s]))
        bmesh.ops.contextual_create(bm_bt, geom=b_rings[0])
        bmesh.ops.contextual_create(bm_bt, geom=list(reversed(b_rings[-1])))
        bmesh.ops.rotate(bm_bt, cent=(0, 0, -1.62), matrix=Euler((0, 0, sgn * math.radians(-8.0))).to_matrix(), verts=bm_bt.verts)
        bmesh.ops.translate(bm_bt, vec=(stance_x * 1.06, stance_y, 0.0), verts=bm_bt.verts)
        bmesh.ops.recalc_face_normals(bm_bt, faces=bm_bt.faces)
        assign_box_uvs(bm_bt, 9.0)
        m_bt = bpy.data.meshes.new(f"Boot_{side}_Mesh")
        bm_bt.to_mesh(m_bt)
        bm_bt.free()
        link_mesh_object(f"Boot_{side}", m_bt, mats["lacquer_black"], parent=parent)

    return torso_obj


# ==============================================================================
# 3. 1:1 HARD-SURFACE SEPARATED ARMOR HELMET (EXUVIA / ASH VEIL MASTER REBUILD)
#    Architecture: Recessed Ultra-Dark Matte Inner Skeleton (Inner_Core) +
#    Independent Floating Hard-Surface Armor Plates with Real 2.8-3.8mm Solid
#    Thickness, 3-8mm Architectural Gaps, 3-Segment CNC Bevels & Weighted Normals!
#
#    HeadRig Local Coordinates (glTF Y-up = Blender Z-up, glTF +Z = Blender -Y):
#      - Face vertical bounds: z_local in [-0.090, +0.070] (exact match to index.html!)
#      - Visor window center:  z_local in [+0.008, +0.030], |theta| <= 0.36 rad < 0.45 rad!
#      - Droplet raycast meshes preserved: Helmet_Cranium, Helmet_BrowOverhang_*,
#        Helmet_MainFaceMask, Helmet_OuterJawArm_*, Helmet_Chin*!
# ==============================================================================
def eval_head_surface(theta, z, offset=0.0):
    """
    1.28x Full-Bodied, Rounded Humanoid Ash Veil Head Envelope (abolished skinny
    pinched egg!). Broad, confident cranium & cheekbones (rx=0.106m), full athletic
    lower cheeks (NO inward pinching), tapering gracefully into a sturdy flat-bottomed
    samurai chin at HeadRig local z = -0.114m!
    """
    abs_th = abs(theta)
    sin_th = math.sin(theta)
    cos_th = math.cos(theta)
    ny_dir = -cos_th  # -1 = front, +1 = back

    z_clamped = max(-0.122, min(0.144, z))

    # 1) Full rounded lateral half-width rx(z): broad cranium -> widest at cheekbones (+0.008) -> full rounded jaw!
    if z_clamped >= 0.046:
        t_top = min(1.0, max(0.0, (z_clamped - 0.046) / (0.144 - 0.046)))
        dome = math.sqrt(max(1e-5, 1.0 - (t_top ** 2.18)))
        rx = 0.1015 * dome
        ry_front = 0.1245 * dome
        ry_back = 0.1140 * dome
        nz_out = 0.85 * t_top
    elif z_clamped >= 0.008:
        t_up = (z_clamped - 0.008) / (0.046 - 0.008)  # 0 at cheekbone -> 1 at brow
        rx = 0.1060 - 0.0045 * smoothstep(0.0, 1.0, t_up)
        ry_front = 0.1255 - 0.0010 * t_up
        ry_back = 0.1140
        nz_out = 0.04 * t_up
    else:
        sd = min(1.0, max(0.0, (0.008 - z_clamped) / (0.008 - (-0.118))))
        # Fuller, rounder lower cheek/jaw silhouette (sd**1.48 retains athletic mid-cheek volume & sturdy chin!)
        rx = 0.1060 * (1.0 - 0.54 * (sd ** 1.48))
        ry_front = 0.1255 * (1.0 - 0.185 * (sd ** 1.12))
        ry_back = 0.1140 * (1.0 - 0.38 * (sd ** 1.18))
        nz_out = -0.20 * sd

    # Sleek subtle rear cranial taper behind ear hubs (preserves full rounded silhouette!)
    if abs_th > math.radians(108.0):
        back_taper = smoothstep(math.radians(108.0), math.radians(170.0), abs_th)
        rx *= 1.0 - 0.08 * back_taper

    # Very subtle temple plane behind brow wings (NEVER pinched!)
    if math.radians(52.0) < abs_th < math.radians(96.0) and z_clamped > -0.015:
        temple_f = math.exp(-((abs_th - math.radians(74.0)) / math.radians(18.0)) ** 2) * smoothstep(-0.015, 0.038, z_clamped)
        rx *= 1.0 - 0.025 * temple_f

    # Smooth front/back depth blend
    back_w = smoothstep(-0.15, 0.25, ny_dir)
    ry = ry_front * (1.0 - back_w) + ry_back * back_w

    # Front architectural sculpting: subtle brow ledge (+0.043), recessed visor plane (+0.0245), sleek nose keel
    front_w = smoothstep(0.05, -0.78, ny_dir)
    if front_w > 0.0:
        brow_proj = math.exp(-((z_clamped - 0.043) / 0.014) ** 2) * 0.0046
        visor_flat = math.exp(-((z_clamped - 0.0245) / 0.014) ** 2) * 0.0040
        keel = math.exp(-((abs_th / 0.22) ** 2)) * smoothstep(0.012, -0.018, z_clamped) * (1.0 - smoothstep(-0.072, -0.112, z_clamped)) * 0.0028
        ry += (brow_proj - visor_flat + keel) * front_w

    x0 = sin_th * rx
    y0 = 0.006 + ny_dir * ry
    z0 = z_clamped

    if offset != 0.0:
        n_out = Vector((sin_th, ny_dir, nz_out)).normalized()
        return Vector((x0 + n_out.x * offset, y0 + n_out.y * offset, z0 + n_out.z * offset))
    return Vector((x0, y0, z0))


def eval_head_normal(theta, z, offset=0.0):
    p0 = eval_head_surface(theta, z, offset)
    p1 = eval_head_surface(theta, z, offset + 0.006)
    return (p1 - p0).normalized()


def extrude_sheet_to_solid(bm, outer_verts, inner_verts, quads):
    """
    Watertight hard-surface solidifier for ANY arbitrary 2D quad sheet (T-shaped,
    L-shaped boomerang, notched wing, etc.): stitches outer faces, reversed inner
    faces, and ONLY exact boundary edges into clean perimeter walls.
    """
    edge_counts = {}
    for q in quads:
        a, b, c, d = q
        bm.faces.new((outer_verts[a], outer_verts[b], outer_verts[c], outer_verts[d]))
        bm.faces.new((inner_verts[a], inner_verts[d], inner_verts[c], inner_verts[b]))
        for e0, e1 in ((a, b), (b, c), (c, d), (d, a)):
            edge_counts[(e0, e1)] = edge_counts.get((e0, e1), 0) + 1

    for (e0, e1), cnt in edge_counts.items():
        if cnt == 1 and (e1, e0) not in edge_counts:
            bm.faces.new((outer_verts[e0], inner_verts[e0], inner_verts[e1], outer_verts[e1]))


def build_hard_surface_grid_plate(
    name, eval_uv_fn, nu, nv, thickness, mat, parent, bevel_width=0.0012, bevel_segs=3, angle_deg=34.0
):
    bm = bmesh.new()
    outer_v = []
    inner_v = []
    for iv in range(nv):
        v = iv / (nv - 1)
        for iu in range(nu):
            u = iu / (nu - 1)
            th, zz, off_in = eval_uv_fn(u, v)
            inner_v.append(bm.verts.new(eval_head_surface(th, zz, off_in)))
            outer_v.append(bm.verts.new(eval_head_surface(th, zz, off_in + thickness)))

    quads = []
    for iv in range(nv - 1):
        for iu in range(nu - 1):
            i0 = iv * nu + iu
            i1 = i0 + 1
            i2 = (iv + 1) * nu + iu + 1
            i3 = (iv + 1) * nu + iu
            quads.append((i0, i1, i2, i3))

    extrude_sheet_to_solid(bm, outer_v, inner_v, quads)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    assign_box_uvs(bm, 7.0)
    mesh = bpy.data.meshes.new(f"{name}_Mesh")
    bm.to_mesh(mesh)
    bm.free()
    obj = link_mesh_object(name, mesh, mat, parent=parent)
    if bevel_width > 0.0:
        add_bevel(obj, width=bevel_width, segments=bevel_segs, angle_deg=angle_deg, clamp_overlap=True)
        add_weighted_normal(obj, weight=50)
    else:
        add_edge_split(obj, 28.0)
    return obj


def add_countersunk_hex_bolt(bm, pos, normal_dir, outer_r=0.0027, inner_r=0.00135, ring_h=0.0010, mat_ring=0, mat_bore=1):
    """
    Precision aerospace countersunk circular Titanium fastener ring (mat_ring)
    with genuine dark 6-sided hexagonal recessed socket cavity (mat_bore).
    """
    n = normal_dir.normalized()
    up = Vector((0, 0, 1)) if abs(n.z) < 0.9 else Vector((1, 0, 0))
    t1 = up.cross(n).normalized()
    t2 = n.cross(t1).normalized()

    segs = 18
    r_ob, r_om, r_of, r_if, r_ib = [], [], [], [], []
    chamf = outer_r * 0.18
    for s in range(segs):
        a = (s / segs) * 2.0 * math.pi
        rad = t1 * math.cos(a) + t2 * math.sin(a)
        r_ob.append(bm.verts.new(pos + rad * outer_r - n * 0.0005))
        r_om.append(bm.verts.new(pos + rad * outer_r + n * (ring_h * 0.62)))
        r_of.append(bm.verts.new(pos + rad * (outer_r - chamf) + n * ring_h))
        r_if.append(bm.verts.new(pos + rad * inner_r + n * (ring_h * 0.88)))
        r_ib.append(bm.verts.new(pos + rad * inner_r - n * 0.0004))

    for s in range(segs):
        sn = (s + 1) % segs
        f1 = bm.faces.new((r_ob[s], r_ob[sn], r_om[sn], r_om[s]))
        f2 = bm.faces.new((r_om[s], r_om[sn], r_of[sn], r_of[s]))
        f3 = bm.faces.new((r_of[s], r_of[sn], r_if[sn], r_if[s]))
        f4 = bm.faces.new((r_if[s], r_if[sn], r_ib[sn], r_ib[s]))
        f1.material_index = mat_ring
        f2.material_index = mat_ring
        f3.material_index = mat_ring
        f4.material_index = mat_bore

    # Dark 6-sided hex socket floor inside bolt center
    hex_top, hex_bot = [], []
    for k in range(6):
        a = (k / 6.0) * 2.0 * math.pi + math.pi / 6.0
        rad = t1 * math.cos(a) + t2 * math.sin(a)
        hex_top.append(bm.verts.new(pos + rad * (inner_r * 0.96) + n * (ring_h * 0.60)))
        hex_bot.append(bm.verts.new(pos + rad * (inner_r * 0.90) - n * 0.0004))
    for k in range(6):
        kn = (k + 1) % 6
        fw = bm.faces.new((hex_top[k], hex_top[kn], hex_bot[kn], hex_bot[k]))
        fw.material_index = mat_bore
    fb = bm.faces.new(list(reversed(hex_bot)))
    fb.material_index = mat_bore


def build_helmet_cranium_and_occiput(parent, mats):
    # ==========================================================================
    # A) RECESSED ULTRA-DARK MATTE INNER CHASSIS (Helmet_InnerCore)
    #    Inset 5.5-8.5mm inside the exterior armor envelope so EVERY seam, visor
    #    cavity, cheek cutout, mouth slit & ear recess displays razor-deep shadow!
    # ==========================================================================
    bm_core = bmesh.new()
    nu_c, nv_c = 64, 34
    core_grid = []
    for iv in range(nv_c):
        v = iv / (nv_c - 1)
        z = -0.118 + v * (0.134 - (-0.118))
        row = []
        for iu in range(nu_c):
            th = -math.pi + (iu / nu_c) * 2.0 * math.pi
            abs_th = abs(th)
            # Deeper inset across front visor bay & open cheek cutouts for maximum depth contrast!
            inset = -0.0065
            if abs_th < math.radians(82.0) and z < 0.042:
                inset = -0.0105
            if abs_th < math.radians(32.0) and 0.005 < z < 0.042:
                inset = -0.0155  # Deep visor optic cavity behind glass/blade
            row.append(bm_core.verts.new(eval_head_surface(th, z, inset)))
        core_grid.append(row)

    for iv in range(nv_c - 1):
        for iu in range(nu_c):
            iun = (iu + 1) % nu_c
            bm_core.faces.new((core_grid[iv][iu], core_grid[iv][iun], core_grid[iv + 1][iun], core_grid[iv + 1][iu]))
    bmesh.ops.contextual_create(bm_core, geom=list(reversed(core_grid[0])))
    bmesh.ops.contextual_create(bm_core, geom=core_grid[-1])
    bmesh.ops.recalc_face_normals(bm_core, faces=bm_core.faces)
    assign_box_uvs(bm_core, 6.0)
    m_core = bpy.data.meshes.new("Helmet_InnerCore_Mesh")
    bm_core.to_mesh(m_core)
    bm_core.free()
    link_mesh_object("Helmet_InnerCore", m_core, mats["inner_core"], parent=parent)

    # Dark inner mechanical throat pedestal anchoring HeadRig into lowered pleated collar
    bm_ped = bmesh.new()
    bmesh.ops.create_cone(bm_ped, cap_ends=True, cap_tris=False, segments=32, radius1=0.048, radius2=0.062, depth=0.145)
    bmesh.ops.scale(bm_ped, vec=(0.90, 1.02, 1.0), verts=bm_ped.verts)
    bmesh.ops.translate(bm_ped, vec=(0.0, 0.018, -0.088), verts=bm_ped.verts)
    assign_box_uvs(bm_ped, 6.0)
    m_ped = bpy.data.meshes.new("Helmet_ThroatCore_Mesh")
    bm_ped.to_mesh(m_ped)
    bm_ped.free()
    link_mesh_object("Helmet_ThroatCore", m_ped, mats["inner_core"], parent=parent)

    # ==========================================================================
    # B) SEPARATED GLOSSY BLACK FOREHEAD & CRANIUM DOME (Helmet_Cranium)
    #    - Full rounded 1.28x dome + restrained sleek 11.5° almond brow troughs
    #      (aerodynamic vents, NEVER big round cartoon eyes!)
    # ==========================================================================
    bm_cr = bmesh.new()
    nu_cr = 180
    nv_cr = 64

    def cranium_z_lower(theta):
        a = abs(theta)
        if a <= math.radians(23.0):
            return 0.0398 + 0.0022 * ((a / math.radians(23.0)) ** 1.6)
        elif a <= math.radians(72.0):
            t = (a - math.radians(23.0)) / (math.radians(72.0) - math.radians(23.0))
            return 0.0420 + 0.0290 * smoothstep(0.0, 1.0, t)
        else:
            t = min(1.0, (a - math.radians(72.0)) / (math.radians(118.0) - math.radians(72.0)))
            return 0.0710 - 0.118 * smoothstep(0.0, 1.0, t)

    def eval_cranium_pt(theta, v_frac, is_inner=False):
        z_lo = cranium_z_lower(theta)
        z_hi = 0.1425
        z = z_lo + (z_hi - z_lo) * (v_frac ** 1.32)
        a = abs(theta)

        brow_lip = 0.0046 * (1.0 - smoothstep(0.0, 0.22, v_frac)) * (1.0 - smoothstep(math.radians(18.0), math.radians(33.0), a))
        panel_seam = -0.0008 * math.exp(-((a - math.radians(37.0)) / math.radians(1.8)) ** 2) * smoothstep(0.08, 0.24, v_frac)

        # Restrained, slender, sinister inward-canted twin almond brow vents right above brow ledge!
        trough_recess = 0.0
        lip_ridge = 0.0
        if a < math.radians(46.0) and 0.042 < z < 0.076:
            sgn = 1.0 if theta >= 0.0 else -1.0
            du_m = (theta - sgn * math.radians(18.5)) * 0.106
            dz_m = z - 0.0565
            ang = sgn * math.radians(13.0)
            u_rot = du_m * math.cos(ang) + dz_m * math.sin(ang)
            v_rot = -du_m * math.sin(ang) + dz_m * math.cos(ang)
            u_norm = u_rot / 0.0155
            taper_v = 1.0 - 0.48 * min(1.0, u_norm * u_norm)
            v_half = 0.0034 * taper_v * (1.0 + 0.12 * sgn * max(-1.0, min(1.0, u_norm)))
            d2 = (u_norm ** 2) + ((v_rot / max(0.0014, v_half)) ** 2)
            if d2 < 3.6:
                trough_recess = -0.0056 * math.exp(-d2 * 1.65)
                lip_ridge = 0.00050 * math.exp(-((math.sqrt(d2) - 1.22) / 0.24) ** 2)

        thick = 0.0040
        off = (0.0014 if is_inner else (0.0014 + thick)) + brow_lip + panel_seam + trough_recess + lip_ridge
        if is_inner:
            off = min(off, 0.0014)
        return eval_head_surface(theta, z, off)

    out_rings = []
    in_rings = []
    for iv in range(nv_cr):
        vf = iv / (nv_cr - 1)
        ro, ri = [], []
        for iu in range(nu_cr):
            th = -math.pi + (iu / nu_cr) * 2.0 * math.pi
            ro.append(bm_cr.verts.new(eval_cranium_pt(th, vf, is_inner=False)))
            ri.append(bm_cr.verts.new(eval_cranium_pt(th, vf, is_inner=True)))
        out_rings.append(ro)
        in_rings.append(ri)

    for iv in range(nv_cr - 1):
        for iu in range(nu_cr):
            iun = (iu + 1) % nu_cr
            bm_cr.faces.new((out_rings[iv][iu], out_rings[iv][iun], out_rings[iv + 1][iun], out_rings[iv + 1][iu]))
            bm_cr.faces.new((in_rings[iv][iu], in_rings[iv + 1][iu], in_rings[iv + 1][iun], in_rings[iv][iun]))

    for iu in range(nu_cr):
        iun = (iu + 1) % nu_cr
        bm_cr.faces.new((out_rings[0][iu], in_rings[0][iu], in_rings[0][iun], out_rings[0][iun]))
    apex_o = bm_cr.verts.new((0.0, 0.006, 0.1475))
    apex_i = bm_cr.verts.new((0.0, 0.006, 0.1430))
    for iu in range(nu_cr):
        iun = (iu + 1) % nu_cr
        bm_cr.faces.new((out_rings[-1][iu], out_rings[-1][iun], apex_o))
        bm_cr.faces.new((in_rings[-1][iun], in_rings[-1][iu], apex_i))

    bmesh.ops.recalc_face_normals(bm_cr, faces=bm_cr.faces)
    assign_box_uvs(bm_cr, 4.5)
    m_cr = bpy.data.meshes.new("Helmet_Cranium_Mesh")
    bm_cr.to_mesh(m_cr)
    bm_cr.free()
    cr_obj = link_mesh_object("Helmet_Cranium", m_cr, mats["lacquer_black"], parent=parent)
    add_bevel(cr_obj, width=0.0011, segments=2, angle_deg=52.0, clamp_overlap=True)
    add_weighted_normal(cr_obj, weight=50)

    # Restrained dark gloss optical liner + tiny recessed chrome micro-sensor lens inside each brow slit (Detail A!)
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        tp = eval_head_surface(sgn * math.radians(18.5), 0.0565, -0.0006)
        rot_m = Euler((math.radians(9.0), sgn * math.radians(-13.0), sgn * math.radians(18.5))).to_matrix()
        bm_al = bmesh.new()
        bmesh.ops.create_uvsphere(bm_al, u_segments=24, v_segments=12, radius=1.0)
        bmesh.ops.scale(bm_al, vec=(0.0110, 0.0015, 0.0022), verts=bm_al.verts)
        bmesh.ops.rotate(bm_al, cent=(0, 0, 0), matrix=rot_m, verts=bm_al.verts)
        bmesh.ops.translate(bm_al, vec=tp, verts=bm_al.verts)
        assign_box_uvs(bm_al, 12.0)
        m_al = bpy.data.meshes.new(f"Helmet_BrowSensor_{side}_Mesh")
        bm_al.to_mesh(m_al)
        bm_al.free()
        link_mesh_object(f"Helmet_BrowSensor_{side}", m_al, mats["lacquer_black"], parent=parent)

        # Tiny circular recessed micro-optic ring nested flush inside outer brow slit hollow (Image 4 & Detail A!)
        bm_bs = bmesh.new()
        p_bs = eval_head_surface(sgn * math.radians(20.5), 0.0570, -0.0002)
        n_bs = eval_head_normal(sgn * math.radians(20.5), 0.0570, -0.0002)
        add_countersunk_hex_bolt(bm_bs, p_bs, n_bs, outer_r=0.0023, inner_r=0.0012, ring_h=0.0006, mat_ring=0, mat_bore=1)
        bmesh.ops.recalc_face_normals(bm_bs, faces=bm_bs.faces)
        assign_box_uvs(bm_bs, 16.0)
        m_bs = bpy.data.meshes.new(f"Helmet_BrowOpticPort_{side}_Mesh")
        bm_bs.to_mesh(m_bs)
        bm_bs.free()
        link_mesh_object(f"Helmet_BrowOpticPort_{side}", m_bs, [mats["gunmetal"], mats["inner_core"]], parent=parent)

    # ==========================================================================
    # C) 180° REAR OCCIPITAL ARMOR ARCHITECTURE (1:1 MATCH TO IMAGE 1 & 04 REAR!)
    #    - Upper crown plate + central hexagonal keystone shield + curved lateral
    #      ear-wrap lobes + recessed trapezoidal nape actuator block with horizontal
    #      slit + twin angled silver nape hinge clips + 6 precision silver rivets!
    # ==========================================================================
    # 1) Upper-Center Crown Occipital Plate (underneath hat brim)
    def rear_upper_fn(u, v):
        s = u * 2.0 - 1.0
        half_deg = 26.0 + 6.0 * v
        th = math.pi + s * math.radians(half_deg)
        z = 0.044 + v * 0.046
        return (th, z, 0.0046)

    build_hard_surface_grid_plate(
        "Helmet_RearUpperPlate", rear_upper_fn, nu=16, nv=10,
        thickness=0.0050, mat=mats["lacquer_black"], parent=parent,
        bevel_width=0.0013, bevel_segs=2, angle_deg=34.0,
    )

    # 2) Central Hexagonal / Keystone Occipital Shield (Image 1 centerpiece!)
    def rear_shield_fn(u, v):
        s = u * 2.0 - 1.0
        # Widest near top-mid (±28°), sharp diagonal V-taper down toward nape (±11.5°)!
        if v > 0.62:
            half_deg = 28.0 - 6.0 * ((v - 0.62) / 0.38)
        else:
            half_deg = 11.5 + 16.5 * (v / 0.62)
        th = math.pi + s * math.radians(half_deg)
        z = -0.022 + v * 0.062  # -0.022 .. +0.040 (crisp dark seam below UpperPlate!)
        return (th, z, 0.0052)

    build_hard_surface_grid_plate(
        "Helmet_RearCenterShield", rear_shield_fn, nu=16, nv=14,
        thickness=0.0054, mat=mats["lacquer_black"], parent=parent,
        bevel_width=0.0014, bevel_segs=2, angle_deg=34.0,
    )

    # 3) Twin Curved Lateral Occipital Cheek / Ear-Wrap Plates
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        def side_lobe_fn(u, v, s=sgn):
            z_lo = -0.056 + 0.028 * (1.0 - u) + 0.012 * smoothstep(0.60, 1.0, u)
            z_hi = 0.082 + 0.006 * u
            z = z_lo + v * (z_hi - z_lo)
            # Inner border hugs central keystone V-seam cleanly with ~2.5° physical dark seam!
            if v > 0.56:
                max_th_deg = 148.5
            else:
                max_th_deg = 165.0 - 16.5 * (v / 0.56)
            th = s * math.radians(106.0 + u * (max_th_deg - 106.0))
            return (th, z, 0.0046)

        build_hard_surface_grid_plate(
            f"Helmet_OccipitalLobe_{side}", side_lobe_fn, nu=14, nv=14,
            thickness=0.0052, mat=mats["lacquer_black"], parent=parent,
            bevel_width=0.0014, bevel_segs=2, angle_deg=34.0,
        )

    # 4) Lower-Center Trapezoidal Nape Actuator Block w/ crisp horizontal mechanical recess (Image 1!)
    def nape_upper_fn(u, v):
        s = u * 2.0 - 1.0
        half_deg = 15.5 - 3.5 * v
        th = math.pi + s * math.radians(half_deg)
        z = -0.042 + v * 0.016  # Upper trapezoid above horizontal slit
        return (th, z, 0.0048)

    build_hard_surface_grid_plate(
        "Helmet_RearNapeUpper", nape_upper_fn, nu=14, nv=6,
        thickness=0.0048, mat=mats["lacquer_satin"], parent=parent,
        bevel_width=0.0011, bevel_segs=2, angle_deg=34.0,
    )

    def nape_lower_fn(u, v):
        s = u * 2.0 - 1.0
        half_deg = 11.5 + 4.5 * v
        th = math.pi + s * math.radians(half_deg)
        z = -0.068 + v * 0.022  # Lower trapezoid below horizontal slit
        return (th, z, 0.0046)

    build_hard_surface_grid_plate(
        "Helmet_RearNapeLower", nape_lower_fn, nu=14, nv=6,
        thickness=0.0048, mat=mats["lacquer_black"], parent=parent,
        bevel_width=0.0011, bevel_segs=2, angle_deg=34.0,
    )

    # 5) Segmented Sub-Nape Side Plates & Twin Angled Brushed-Titanium Lower Hinge Clips (Image 1!)
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        def sub_nape_fn(u, v, s=sgn):
            th = s * math.radians(130.0 + u * 34.0)
            z = -0.072 + v * 0.024 + 0.008 * (1.0 - u)
            return (th, z, 0.0042)

        build_hard_surface_grid_plate(
            f"Helmet_RearSubNape_{side}", sub_nape_fn, nu=10, nv=5,
            thickness=0.0044, mat=mats["lacquer_black"], parent=parent,
            bevel_width=0.0010, bevel_segs=2, angle_deg=34.0,
        )

        # Bright silver/titanium angled rear hinge clip peeking right above collar rim!
        def rear_clip_fn(u, v, s=sgn):
            th = s * math.radians(122.0 + u * 11.0)
            z = -0.068 + v * 0.015 + u * 0.004
            return (th, z, 0.0068)

        build_hard_surface_grid_plate(
            f"Helmet_RearNapeClip_{side}", rear_clip_fn, nu=6, nv=4,
            thickness=0.0032, mat=mats["titanium"], parent=parent,
            bevel_width=0.0007, bevel_segs=2, angle_deg=32.0,
        )

    # 6) 6 Precision Silver Micro-Rivets along Rear Occipital & Upper Temple Panel Boundaries (Image 1 & 2!)
    bm_rr = bmesh.new()
    rear_rivet_coords = [
        # Upper crown plate corners
        (math.pi - math.radians(20.0),  0.068, 0.0098),
        (math.pi + math.radians(20.0),  0.068, 0.0098),
        # Lower occipital cheek corners flanking nape block (clearly visible in Image 1!)
        (math.pi - math.radians(31.0), -0.044, 0.0098),
        (math.pi + math.radians(31.0), -0.044, 0.0098),
        # Upper rear-temple fasteners above ear hubs (clearly visible in Image 2!)
        (-math.radians(114.0),  0.056, 0.0098),
        ( math.radians(114.0),  0.056, 0.0098),
    ]
    for r_th, r_z, r_off in rear_rivet_coords:
        p_r = eval_head_surface(r_th, r_z, r_off)
        n_r = eval_head_normal(r_th, r_z, r_off)
        add_countersunk_hex_bolt(bm_rr, p_r, n_r, outer_r=0.0023, inner_r=0.0010, ring_h=0.00075, mat_ring=0, mat_bore=1)
    bmesh.ops.recalc_face_normals(bm_rr, faces=bm_rr.faces)
    assign_box_uvs(bm_rr, 16.0)
    m_rr = bpy.data.meshes.new("Helmet_RearRivets_Mesh")
    bm_rr.to_mesh(m_rr)
    bm_rr.free()
    link_mesh_object("Helmet_RearRivets", m_rr, [mats["titanium"], mats["inner_core"]], parent=parent)


def build_visor_and_eyes(parent, mats):
    """
    1.28x Scaled INVERTED-TRAPEZOID recessed optical bay + smoked reflective glass
    + razor-thin crimson optical blade!
    HeadRig local z in [+0.0110, +0.0380], |theta| <= 0.39 rad < 0.45 rad -> synced
    1:1 with index.html droplet exclusion window!
    """
    z_ctr = 0.0245
    h_top = 0.0135   # top at z = +0.0380
    h_bot = 0.0130   # bot at z = +0.0115
    w_top = 0.0460   # ~46% of 21.2cm full face width (top wider!)
    w_bot = 0.0365   # narrower bottom inverted trapezoid!
    y_front = -0.1205

    def rounded_trapezoid_loop(wt, wb, ht, hb, corner_r=0.0032, segs_per_corner=4):
        corners = [
            ( wt,  ht),
            (-wt,  ht),
            (-wb, -hb),
            ( wb, -hb),
        ]
        pts = []
        for i in range(4):
            p_prev = Vector(corners[(i - 1) % 4])
            p_curr = Vector(corners[i])
            p_next = Vector(corners[(i + 1) % 4])
            d1 = (p_prev - p_curr).normalized()
            d2 = (p_next - p_curr).normalized()
            a_pt = p_curr + d1 * corner_r
            b_pt = p_curr + d2 * corner_r
            for k in range(segs_per_corner + 1):
                t = k / segs_per_corner
                q = (1 - t) * (1 - t) * a_pt + 2 * (1 - t) * t * p_curr + t * t * b_pt
                pts.append((q.x, z_ctr + q.y))
        return pts

    def curve_y(x, base_y):
        return base_y + 0.0092 * ((x / w_top) ** 2)

    # 1) SCULPTED INWARD-BEVELED GRAPHITE GUNMETAL VISOR BEZEL
    outer_rim = rounded_trapezoid_loop(w_top, w_bot, h_top, h_bot, corner_r=0.0034, segs_per_corner=3)
    front_edge = rounded_trapezoid_loop(w_top - 0.0026, w_bot - 0.0024, h_top - 0.0020, h_bot - 0.0020, corner_r=0.0028, segs_per_corner=3)
    inner_deep = rounded_trapezoid_loop(w_top - 0.0072, w_bot - 0.0062, h_top - 0.0046, h_bot - 0.0044, corner_r=0.0022, segs_per_corner=3)
    outer_back = rounded_trapezoid_loop(w_top + 0.0016, w_bot + 0.0014, h_top + 0.0014, h_bot + 0.0014, corner_r=0.0034, segs_per_corner=3)

    n_loop = len(outer_rim)
    bm_bz = bmesh.new()
    v_ob = [bm_bz.verts.new((x, curve_y(x, y_front + 0.0120), z)) for x, z in outer_back]
    v_or = [bm_bz.verts.new((x, curve_y(x, y_front - 0.0006), z)) for x, z in outer_rim]
    v_fe = [bm_bz.verts.new((x, curve_y(x, y_front + 0.0018), z)) for x, z in front_edge]
    v_id = [bm_bz.verts.new((x, curve_y(x, y_front + 0.0135), z)) for x, z in inner_deep]

    for i in range(n_loop):
        inext = (i + 1) % n_loop
        bm_bz.faces.new((v_ob[i], v_ob[inext], v_or[inext], v_or[i]))
        bm_bz.faces.new((v_or[i], v_or[inext], v_fe[inext], v_fe[i]))
        bm_bz.faces.new((v_fe[i], v_fe[inext], v_id[inext], v_id[i]))
        bm_bz.faces.new((v_id[i], v_id[inext], v_ob[inext], v_ob[i]))

    bmesh.ops.recalc_face_normals(bm_bz, faces=bm_bz.faces)
    assign_box_uvs(bm_bz, 9.0)
    m_bz = bpy.data.meshes.new("Helmet_VisorBezel_Mesh")
    bm_bz.to_mesh(m_bz)
    bm_bz.free()
    bz_obj = link_mesh_object("Helmet_VisorBezel", m_bz, mats["gunmetal"], parent=parent)
    add_bevel(bz_obj, width=0.0008, segments=2, angle_deg=32.0, clamp_overlap=True)
    add_weighted_normal(bz_obj, weight=50)

    # 1B) FINE POLISHED METALLIC INNER VISOR TRIM FRAME (Detail A thin metallic bezel outline!)
    trim_o = rounded_trapezoid_loop(w_top - 0.0018, w_bot - 0.0016, h_top - 0.0012, h_bot - 0.0012, corner_r=0.0030, segs_per_corner=3)
    trim_i = rounded_trapezoid_loop(w_top - 0.0034, w_bot - 0.0032, h_top - 0.0027, h_bot - 0.0027, corner_r=0.0026, segs_per_corner=3)
    bm_tr = bmesh.new()
    vt_o = [bm_tr.verts.new((x, curve_y(x, y_front - 0.0003), z)) for x, z in trim_o]
    vt_i = [bm_tr.verts.new((x, curve_y(x, y_front + 0.0016), z)) for x, z in trim_i]
    for i in range(len(vt_o)):
        inext = (i + 1) % len(vt_o)
        bm_tr.faces.new((vt_o[i], vt_o[inext], vt_i[inext], vt_i[i]))
    bmesh.ops.recalc_face_normals(bm_tr, faces=bm_tr.faces)
    assign_box_uvs(bm_tr, 12.0)
    m_tr = bpy.data.meshes.new("Helmet_VisorTrim_Mesh")
    bm_tr.to_mesh(m_tr)
    bm_tr.free()
    link_mesh_object("Helmet_VisorTrim", m_tr, mats["titanium"], parent=parent)

    # 2) DEEP DARK OPTICAL CHAMBER BACKING WALL
    bm_bk = bmesh.new()
    bk_pts = [bm_bk.verts.new((x, curve_y(x, y_front + 0.0140), z)) for x, z in inner_deep]
    bm_bk.faces.new(bk_pts)
    bmesh.ops.recalc_face_normals(bm_bk, faces=bm_bk.faces)
    m_bk = bpy.data.meshes.new("Helmet_VisorCavity_Mesh")
    bm_bk.to_mesh(m_bk)
    bm_bk.free()
    link_mesh_object("Helmet_VisorCavity", m_bk, mats["inner_core"], parent=parent)

    # 3) RAZOR-THIN CRIMSON OPTICAL BLADE (deeply recessed inside chamber!)
    bm_c = bmesh.new()
    uv_c = bm_c.loops.layers.uv.new("UVMap")
    segs = 24
    c_top, c_bot = [], []
    blade_z = z_ctr + 0.0018
    for i in range(segs):
        u = (i / (segs - 1)) * 2.0 - 1.0
        x = u * 0.0388
        y = curve_y(x, y_front + 0.0090)
        c_top.append(bm_c.verts.new((x, y, blade_z + 0.0044)))
        c_bot.append(bm_c.verts.new((x, y + 0.0005, blade_z - 0.0058)))
    for i in range(segs - 1):
        u0 = i / (segs - 1)
        u1 = (i + 1) / (segs - 1)
        f = bm_c.faces.new((c_top[i], c_top[i + 1], c_bot[i + 1], c_bot[i]))
        for lp, uv_co in zip(f.loops, ((u0, 1.0), (u1, 1.0), (u1, 0.0), (u0, 0.0))):
            lp[uv_c].uv = uv_co
    bmesh.ops.recalc_face_normals(bm_c, faces=bm_c.faces)
    m_c = bpy.data.meshes.new("Helmet_VisorCore_Mesh")
    bm_c.to_mesh(m_c)
    bm_c.free()
    link_mesh_object("Helmet_VisorCore", m_c, mats["visor_glow"], parent=parent)

    # 4) SMOKED GLOSSY REFLECTIVE VISOR GLASS
    bm_g = bmesh.new()
    g_pts = rounded_trapezoid_loop(w_top - 0.0030, w_bot - 0.0028, h_top - 0.0024, h_bot - 0.0024, corner_r=0.0024, segs_per_corner=3)
    g_ring = [bm_g.verts.new((x, curve_y(x, y_front + 0.0032), z)) for x, z in g_pts]
    g_ctr = bm_g.verts.new((0.0, curve_y(0.0, y_front + 0.0024), z_ctr))
    for i in range(len(g_ring)):
        inext = (i + 1) % len(g_ring)
        bm_g.faces.new((g_ctr, g_ring[i], g_ring[inext]))
    bmesh.ops.recalc_face_normals(bm_g, faces=bm_g.faces)
    m_g = bpy.data.meshes.new("Helmet_VisorGlass_Mesh")
    bm_g.to_mesh(m_g)
    bm_g.free()
    link_mesh_object("Helmet_VisorGlass", m_g, mats["visor_glass"], parent=parent)


def build_conformed_armor_and_hardware(parent, mats):
    # ==========================================================================
    # 1) TIGHT-HUGGING BRUSHED TITANIUM BROW WINGS (Helmet_BrowOverhang_L/R)
    #    Clean 20.5° temple sweep hugging the fuller rounded cranium!
    # ==========================================================================
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        def brow_wing_fn(u, v, s=sgn):
            th_lo = s * math.radians(21.5 + u * 43.0)
            th_hi = s * math.radians(23.0 + u * 46.5)
            th = th_lo * (1.0 - v) + th_hi * v

            # Crisp, restrained 20.5° sweep (sleek, NEVER exaggeratedly flipped up!)
            z_lo = 0.0255 + 0.0235 * (u ** 1.04)
            z_hi = 0.0345 + 0.0315 * (u ** 0.98) + 0.0022 * math.sin(u * math.pi)
            z = z_lo * (1.0 - v) + z_hi * v

            facet_crest = 0.0014 * (1.0 - abs(v - 0.55) / 0.55) * smoothstep(0.05, 0.45, u)
            off_in = 0.0040 + 0.0015 * smoothstep(0.0, 0.50, u) + facet_crest
            return (th, z, off_in)

        build_hard_surface_grid_plate(
            f"Helmet_BrowOverhang_{side}",
            brow_wing_fn,
            nu=18, nv=7,
            thickness=0.0040,
            mat=mats["titanium"],
            parent=parent,
            bevel_width=0.0014,
            bevel_segs=3,
            angle_deg=32.0,
        )

        # Diagonal upper-temple brace arm rising sharply behind brow wing above ear hub (Images 2, 3 & Detail B!)
        def temple_arm_fn(u, v, s=sgn):
            th_c = 58.0 + u * 24.0
            z_c = 0.044 + u * 0.040
            dv = v * 2.0 - 1.0
            th = s * math.radians(th_c + dv * 3.8)
            z = z_c - dv * 0.0032
            return (th, z, 0.0056)

        build_hard_surface_grid_plate(
            f"Helmet_TempleArm_{side}",
            temple_arm_fn,
            nu=12, nv=4,
            thickness=0.0042,
            mat=mats["gunmetal"],
            parent=parent,
            bevel_width=0.0010,
            bevel_segs=2,
            angle_deg=32.0,
        )

    # ==========================================================================
    # 2) FULLER CENTRAL SHIELD FACE MASK + UPTURNED CHEEKBONE WINGS (Helmet_MainFaceMask)
    #    Broader, fuller knight-visor curvature tapering smoothly into sturdy chin seam!
    # ==========================================================================
    bm_mask = bmesh.new()
    nu_sh = 10
    nv_sh = 16
    nw_wing = 10
    nv_wing = 4

    def shield_half_deg(fz):
        if fz < 0.25:
            t = fz / 0.25
            return 22.8 + 5.4 * smoothstep(0.0, 1.0, t)
        else:
            t = (fz - 0.25) / 0.75
            # Crisp knight-visor waisted cutout exposing internal diagonal struts & jaw bolts!
            waist = -3.4 * math.sin(t * math.pi * 0.88)
            return 28.2 * (1.0 - 0.38 * (t ** 0.94)) + waist

    def eval_shield_point(sgn_x, fx, fz, is_outer):
        max_d = shield_half_deg(fz)
        th = sgn_x * math.radians(fx * max_d)
        z_top = 0.0075 + 0.0038 * (fx ** 1.8)
        z_bot = -0.0805 + 0.0030 * (fx ** 2.0)
        z = z_top * (1.0 - fz) + z_bot * fz

        crown = 0.0028 * (1.0 - (fx ** 1.8)) * smoothstep(0.04, 0.25, fz) * (1.0 - 0.22 * smoothstep(0.80, 1.0, fz))
        off_in = 0.0052 + crown
        thick = 0.0045
        return eval_head_surface(th, z, off_in + (thick if is_outer else 0.0))

    def eval_wing_point(sgn_x, fw, fz_wing, is_outer):
        fz_edge = fz_wing * (nv_wing / nv_sh)
        th_start = shield_half_deg(fz_edge)
        th_end = 64.5 - 4.5 * fz_wing
        th = sgn_x * math.radians(th_start + fw * (th_end - th_start))

        z_top_start = 0.0075 + 0.0038
        z_bot_start = z_top_start * (1.0 - (nv_wing / nv_sh)) + (-0.0805 + 0.0030) * (nv_wing / nv_sh)
        z_top_end = 0.0425
        z_bot_end = 0.0235

        z_top = z_top_start + (z_top_end - z_top_start) * (fw ** 1.04)
        z_bot = z_bot_start + (z_bot_end - z_bot_start) * (fw ** 0.92)
        z = z_top * (1.0 - fz_wing) + z_bot * fz_wing

        zygo_ridge = 0.0024 * math.sin(fw * math.pi * 0.85) * (1.0 - abs(fz_wing - 0.42) / 0.58)
        off_in = 0.0052 + zygo_ridge
        thick = 0.0045
        return eval_head_surface(th, z, off_in + (thick if is_outer else 0.0))

    out_v = []
    in_v = []
    v_map = {}

    def get_v(key, pt_o, pt_i):
        if key not in v_map:
            idx = len(out_v)
            out_v.append(bm_mask.verts.new(pt_o))
            in_v.append(bm_mask.verts.new(pt_i))
            v_map[key] = idx
        return v_map[key]

    sh_idx = {}
    for iz in range(nv_sh + 1):
        fz = iz / nv_sh
        for ix in range(-nu_sh, nu_sh + 1):
            sgn_x = 1.0 if ix >= 0 else -1.0
            fx = abs(ix) / nu_sh
            po = eval_shield_point(sgn_x, fx, fz, True)
            pi = eval_shield_point(sgn_x, fx, fz, False)
            sh_idx[(ix, iz)] = get_v(("S", ix, iz), po, pi)

    mask_quads = []
    for iz in range(nv_sh):
        for ix in range(-nu_sh, nu_sh):
            mask_quads.append((
                sh_idx[(ix, iz)],
                sh_idx[(ix + 1, iz)],
                sh_idx[(ix + 1, iz + 1)],
                sh_idx[(ix, iz + 1)],
            ))

    for side_tag, sgn_x in (("R", 1.0), ("L", -1.0)):
        edge_ix = nu_sh if sgn_x > 0 else -nu_sh
        w_idx = {}
        for iz in range(nv_wing + 1):
            w_idx[(0, iz)] = sh_idx[(edge_ix, iz)]
            fz_w = iz / nv_wing
            for iw in range(1, nw_wing + 1):
                fw = iw / nw_wing
                po = eval_wing_point(sgn_x, fw, fz_w, True)
                pi = eval_wing_point(sgn_x, fw, fz_w, False)
                w_idx[(iw, iz)] = get_v((side_tag, iw, iz), po, pi)
        for iz in range(nv_wing):
            for iw in range(nw_wing):
                if sgn_x > 0:
                    mask_quads.append((w_idx[(iw, iz)], w_idx[(iw + 1, iz)], w_idx[(iw + 1, iz + 1)], w_idx[(iw, iz + 1)]))
                else:
                    mask_quads.append((w_idx[(iw + 1, iz)], w_idx[(iw, iz)], w_idx[(iw, iz + 1)], w_idx[(iw + 1, iz + 1)]))

    extrude_sheet_to_solid(bm_mask, out_v, in_v, mask_quads)
    bmesh.ops.recalc_face_normals(bm_mask, faces=bm_mask.faces)
    assign_box_uvs(bm_mask, 5.5)
    m_mask = bpy.data.meshes.new("Helmet_MainFaceMask_Mesh")
    bm_mask.to_mesh(m_mask)
    bm_mask.free()
    mask_obj = link_mesh_object("Helmet_MainFaceMask", m_mask, mats["lacquer_satin"], parent=parent)
    add_bevel(mask_obj, width=0.00205, segments=3, angle_deg=34.0, clamp_overlap=True)
    add_weighted_normal(mask_obj, weight=50)

    # ICONIC PRECISION SILVER MICRO-RIVETS ON CENTRAL FACE SHIELD & CHEEK SEAM (Images 3, 4 & Detail D!)
    bm_mr = bmesh.new()
    mask_rivets = [
        # Twin signature small silver rivets at bottom-left & bottom-right corners of central nose/mouth shield!
        (-math.radians(10.5), -0.0715, 0.0112),
        ( math.radians(10.5), -0.0715, 0.0112),
        # Twin subtle cheek-wing seam rivets beneath outer brow corner!
        (-math.radians(44.0),  0.0110, 0.0110),
        ( math.radians(44.0),  0.0110, 0.0110),
    ]
    for m_th, m_z, m_off in mask_rivets:
        p_m = eval_head_surface(m_th, m_z, m_off)
        n_m = eval_head_normal(m_th, m_z, m_off)
        add_countersunk_hex_bolt(bm_mr, p_m, n_m, outer_r=0.00215, inner_r=0.00095, ring_h=0.00075, mat_ring=0, mat_bore=1)
    bmesh.ops.recalc_face_normals(bm_mr, faces=bm_mr.faces)
    assign_box_uvs(bm_mr, 16.0)
    m_mr = bpy.data.meshes.new("Helmet_MaskRivets_Mesh")
    bm_mr.to_mesh(m_mr)
    bm_mr.free()
    link_mesh_object("Helmet_MaskRivets", m_mr, [mats["titanium"], mats["inner_core"]], parent=parent)

    # ==========================================================================
    # 3) INTERNAL DIAGONAL HYDRAULIC JAW STRUTS (Helmet_JawStrut_L/R)
    # ==========================================================================
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        p_s0 = eval_head_surface(sgn * math.radians(53.0), -0.008, -0.0045)
        p_s1 = eval_head_surface(sgn * math.radians(22.0), -0.090, -0.0032)
        axis = p_s1 - p_s0
        dir_v = axis.normalized()
        up = Vector((0, 0, 1)) if abs(dir_v.z) < 0.9 else Vector((1, 0, 0))
        t1 = dir_v.cross(up).normalized()
        t2 = dir_v.cross(t1).normalized()

        bm_st = bmesh.new()
        segs_st = 16
        r_shaft = 0.0028
        ring0 = [bm_st.verts.new(p_s0 + (t1 * math.cos(s / segs_st * 2 * math.pi) + t2 * math.sin(s / segs_st * 2 * math.pi)) * r_shaft) for s in range(segs_st)]
        ring1 = [bm_st.verts.new(p_s1 + (t1 * math.cos(s / segs_st * 2 * math.pi) + t2 * math.sin(s / segs_st * 2 * math.pi)) * r_shaft) for s in range(segs_st)]
        for s in range(segs_st):
            sn = (s + 1) % segs_st
            f = bm_st.faces.new((ring0[s], ring0[sn], ring1[sn], ring1[s]))
            f.material_index = 0

        for frac in (0.36, 0.64):
            c_mid = p_s0.lerp(p_s1, frac)
            c_a = c_mid - dir_v * 0.0028
            c_b = c_mid + dir_v * 0.0028
            r_col = 0.0039
            ra = [bm_st.verts.new(c_a + (t1 * math.cos(s / segs_st * 2 * math.pi) + t2 * math.sin(s / segs_st * 2 * math.pi)) * r_col) for s in range(segs_st)]
            rb = [bm_st.verts.new(c_b + (t1 * math.cos(s / segs_st * 2 * math.pi) + t2 * math.sin(s / segs_st * 2 * math.pi)) * r_col) for s in range(segs_st)]
            ra_i = [bm_st.verts.new(c_a + (t1 * math.cos(s / segs_st * 2 * math.pi) + t2 * math.sin(s / segs_st * 2 * math.pi)) * r_shaft) for s in range(segs_st)]
            rb_i = [bm_st.verts.new(c_b + (t1 * math.cos(s / segs_st * 2 * math.pi) + t2 * math.sin(s / segs_st * 2 * math.pi)) * r_shaft) for s in range(segs_st)]
            for s in range(segs_st):
                sn = (s + 1) % segs_st
                for f in (
                    bm_st.faces.new((ra[s], ra[sn], rb[sn], rb[s])),
                    bm_st.faces.new((ra_i[s], ra_i[sn], ra[sn], ra[s])),
                    bm_st.faces.new((rb[s], rb[sn], rb_i[sn], rb_i[s])),
                ):
                    f.material_index = 1

        bmesh.ops.recalc_face_normals(bm_st, faces=bm_st.faces)
        assign_box_uvs(bm_st, 12.0)
        m_st = bpy.data.meshes.new(f"Helmet_JawStrut_{side}_Mesh")
        bm_st.to_mesh(m_st)
        bm_st.free()
        st_obj = link_mesh_object(f"Helmet_JawStrut_{side}", m_st, [mats["gunmetal"], mats["titanium"]], parent=parent)
        add_edge_split(st_obj, 32.0)

    # ==========================================================================
    # 4) FULLER ROUNDED BOOMERANG JAW ARMS + 4 BRIGHT TITANIUM HEX BOLTS + REAR FIN
    # ==========================================================================
    for side, sgn in (("L", -1.0), ("R", 1.0)):
        def eval_jaw_spine(u):
            if u < 0.56:
                t = u / 0.56
                th_d = 66.0 - 15.5 * (t ** 1.05)   # Fuller rounded cheek wrap (66° -> 50.5°)
                z_c = 0.017 - 0.084 * t            # +0.017 -> -0.067 (full strong jaw corner!)
                half_w_deg = 11.6 - 1.5 * t
                half_w_z = 0.0102 + 0.0014 * t
            else:
                t = (u - 0.56) / 0.44
                th_d = 50.5 - 30.0 * (t ** 0.96)   # 50.5° -> 20.5° (broad solid chin lock!)
                z_c = -0.067 - 0.031 * (t ** 0.92) # -0.067 -> -0.098
                half_w_deg = 10.1 - 3.0 * t
                half_w_z = 0.0116 - 0.0032 * t
            return th_d, z_c, half_w_deg, half_w_z

        def jaw_arm_uv(u, v, s=sgn):
            th_d, z_c, hw_deg, hw_z = eval_jaw_spine(u)
            dv = v * 2.0 - 1.0
            bend_t = smoothstep(0.42, 0.70, u)
            top_slant_z = (1.0 - smoothstep(0.0, 0.14, u)) * (0.0068 * dv)
            d_th = dv * hw_deg * (1.0 - 0.68 * bend_t)
            d_z = dv * (-hw_z * (0.32 + 0.68 * bend_t)) + top_slant_z
            th = s * math.radians(th_d + d_th)
            z = z_c + d_z
            ridge = 0.0018 * (1.0 - abs(v - 0.52) / 0.52)
            off_in = 0.0056 + ridge
            return (th, z, off_in)

        build_hard_surface_grid_plate(
            f"Helmet_OuterJawArm_{side}",
            jaw_arm_uv,
            nu=28, nv=7,
            thickness=0.0046,
            mat=mats["gunmetal"],
            parent=parent,
            bevel_width=0.0015,
            bevel_segs=3,
            angle_deg=34.0,
        )

        # 4 PRECISION COUNTERSUNK BRIGHT-TITANIUM MICRO-BOLTS ON EACH JAW ARM (clearly readable in Afternoon & Sunset!)
        bm_jb = bmesh.new()
        bolt_u_stations = (0.16, 0.39, 0.64, 0.83)
        for ub in bolt_u_stations:
            th_b, z_b, off_in_b = jaw_arm_uv(ub, 0.52, sgn)
            surf_off = off_in_b + 0.0046
            p_b = eval_head_surface(th_b, z_b, surf_off)
            n_b = eval_head_normal(th_b, z_b, surf_off)
            add_countersunk_hex_bolt(
                bm_jb, p_b, n_b,
                outer_r=0.00325, inner_r=0.00155, ring_h=0.00115,
                mat_ring=0, mat_bore=1,
            )

        bmesh.ops.recalc_face_normals(bm_jb, faces=bm_jb.faces)
        assign_box_uvs(bm_jb, 16.0)
        m_jb = bpy.data.meshes.new(f"Helmet_JawBolts_{side}_Mesh")
        bm_jb.to_mesh(m_jb)
        bm_jb.free()
        jb_obj = link_mesh_object(f"Helmet_JawBolts_{side}", m_jb, [mats["titanium"], mats["inner_core"]], parent=parent)
        add_edge_split(jb_obj, 32.0)

        # REAR SLENDER SUB-JAW FIN
        def rear_fin_uv(u, v, s=sgn):
            th_c = 85.0 - 22.0 * (u ** 1.05)
            z_c = -0.010 - 0.086 * u
            dv = v * 2.0 - 1.0
            th = s * math.radians(th_c + dv * (4.4 - 1.2 * u))
            z = z_c - dv * 0.0028
            return (th, z, 0.0040)

        build_hard_surface_grid_plate(
            f"Helmet_RearJawFin_{side}",
            rear_fin_uv,
            nu=14, nv=4,
            thickness=0.0036,
            mat=mats["lacquer_satin"],
            parent=parent,
            bevel_width=0.0010,
            bevel_segs=2,
            angle_deg=34.0,
        )

        # Signature small silver pivot screw near top of rear sub-jaw hinge blade (Images 2 & 3!)
        bm_rjb = bmesh.new()
        th_rj, z_rj, off_rj = rear_fin_uv(0.18, 0.50, sgn)
        p_rj = eval_head_surface(th_rj, z_rj, off_rj + 0.0037)
        n_rj = eval_head_normal(th_rj, z_rj, off_rj + 0.0037)
        add_countersunk_hex_bolt(bm_rjb, p_rj, n_rj, outer_r=0.0024, inner_r=0.0011, ring_h=0.00085, mat_ring=0, mat_bore=1)
        bmesh.ops.recalc_face_normals(bm_rjb, faces=bm_rjb.faces)
        assign_box_uvs(bm_rjb, 16.0)
        m_rjb = bpy.data.meshes.new(f"Helmet_RearJawBolt_{side}_Mesh")
        bm_rjb.to_mesh(m_rjb)
        bm_rjb.free()
        link_mesh_object(f"Helmet_RearJawBolt_{side}", m_rjb, [mats["titanium"], mats["inner_core"]], parent=parent)

    # ==========================================================================
    # 5) BROAD, SOLID, FLAT-BOTTOMED LOCKING CHIN GUARD (Helmet_Chin*)
    #    Sturdy flat-bottomed inverted trapezoid ending cleanly at z = -0.1145m!
    # ==========================================================================
    def chin_bridge_uv(u, v):
        s = u * 2.0 - 1.0
        au = abs(s)
        th = s * math.radians(26.0)
        z_hi = -0.0855 + 0.0036 * (au ** 1.6)
        z_lo = -0.1040 + 0.0056 * (au ** 1.5)
        z = z_lo + v * (z_hi - z_lo)
        return (th, z, 0.0056)

    build_hard_surface_grid_plate(
        "Helmet_Chin_Bridge",
        chin_bridge_uv,
        nu=20, nv=6,
        thickness=0.0044,
        mat=mats["gunmetal"],
        parent=parent,
        bevel_width=0.0012,
        bevel_segs=2,
        angle_deg=34.0,
    )

    for side, sgn in (("L", -1.0), ("R", 1.0)):
        def clip_uv(u, v, s=sgn):
            th = s * math.radians(17.5 + u * 9.0)
            z_lo = -0.0990 + 0.0026 * u
            z_hi = -0.0850 + 0.0040 * u
            z = z_lo + v * (z_hi - z_lo)
            return (th, z, 0.0084)

        build_hard_surface_grid_plate(
            f"Helmet_Chin_Clips_{side}",
            clip_uv,
            nu=8, nv=5,
            thickness=0.0036,
            mat=mats["titanium"],
            parent=parent,
            bevel_width=0.0010,
            bevel_segs=3,
            angle_deg=32.0,
        )

    # Sturdy, broad, flat-bottomed INVERTED-TRAPEZOID chin shield (NO pointy tip!)
    def chin_shield_uv(u, v):
        s = u * 2.0 - 1.0
        half_deg = 13.8 + 4.4 * v  # Broad solid flat horizontal bottom (±13.8° ~ 36mm wide!) -> wider top (±18.2°)
        th = s * math.radians(half_deg)
        z = -0.1145 + v * 0.0280   # -0.1145m -> -0.0865m (cleanly exposed below EXUVIA!)
        proj = 0.0088 + 0.0018 * (1.0 - (abs(s) ** 2.2)) * (0.7 + 0.3 * v)
        return (th, z, proj)

    build_hard_surface_grid_plate(
        "Helmet_Chin",
        chin_shield_uv,
        nu=14, nv=9,
        thickness=0.0046,
        mat=mats["gunmetal"],
        parent=parent,
        bevel_width=0.0019,
        bevel_segs=3,
        angle_deg=34.0,
    )


def build_ear_discs(parent, mats):
    """
    ENLARGED 1.42x PROMINENT 6-LAYER LATHE-TURNED CONCENTRIC EAR HUBS (Helmet_EarHub_L/R)
    Diameter ~87mm! Bright gleaming Titanium + Chrome concentric rings + deep matte grooves
    forming the #1 unmistakable sculptural metal disc on the right head profile!
    """
    segs = 64

    def make_revolved_part(name, prof, mat, parent_obj, bevel_w=0.0):
        bm = bmesh.new()
        rv = []
        for r, lz in prof:
            row = [bm.verts.new((math.cos(s / segs * 2 * math.pi) * r, math.sin(s / segs * 2 * math.pi) * r, lz)) for s in range(segs)]
            rv.append(row)
        for ip in range(len(rv) - 1):
            for s in range(segs):
                sn = (s + 1) % segs
                bm.faces.new((rv[ip][s], rv[ip][sn], rv[ip + 1][sn], rv[ip + 1][s]))
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        assign_box_uvs(bm, 12.0)
        m = bpy.data.meshes.new(f"{name}_Mesh")
        bm.to_mesh(m)
        bm.free()
        o = link_mesh_object(name, m, mat, parent=parent_obj)
        if bevel_w > 0.0:
            add_bevel(o, width=bevel_w, segments=2, angle_deg=34.0, clamp_overlap=True)
            add_weighted_normal(o, weight=50)
        else:
            add_edge_split(o, 28.0)
        return o

    for side, sgn in (("L", -1.0), ("R", 1.0)):
        # 7-LAYER PROMINENT CONCENTRIC ACOUSTIC/SENSOR EAR MODULE (1:1 Match to Detail B & Images 1-4!)
        # Balanced 11.5° forward cant: symmetrical dark drums in 0° Front & 180° Rear AND gleaming concentric
        # chrome rings in 3/4 Portrait & 90° Side!
        sc_e = 1.28
        ear_root = make_empty(f"Helmet_EarHub_{side}", location=(sgn * 0.097, 0.011, 0.022), parent=parent)
        ear_root.rotation_euler = Euler((math.radians(3.0), sgn * math.radians(85.0), -sgn * math.radians(11.5)), "XYZ")

        # Layer 1: Thick dark glossy cylindrical drum housing (cleanly visible side cylinder in 0° & 180°!)
        make_revolved_part(
            f"Helmet_EarHub_Base_{side}",
            [
                (0.0365 * sc_e, -0.014),
                (0.0368 * sc_e,  0.008),
                (0.0355 * sc_e,  0.0185),
                (0.0314 * sc_e,  0.0195),
                (0.0314 * sc_e,  0.004),
            ],
            mats["lacquer_black"], ear_root, bevel_w=0.0009,
        )

        # Layer 2: Outermost thick gleaming polished-Chrome chamfered trim ring (Detail B!)
        make_revolved_part(
            f"Helmet_EarHub_OuterRing_{side}",
            [
                (0.0348 * sc_e, 0.0155),
                (0.0348 * sc_e, 0.0242),
                (0.0328 * sc_e, 0.0268),
                (0.0304 * sc_e, 0.0268),
                (0.0294 * sc_e, 0.0238),
                (0.0294 * sc_e, 0.0150),
            ],
            mats["chrome"], ear_root, bevel_w=0.0005,
        )

        # Layer 2B: 6 Perimeter Fastening Micro-Rivets spaced cleanly around the outer metallic bezel (Detail B!)
        bm_er = bmesh.new()
        r_riv = 0.0316 * sc_e
        for rk in range(6):
            ang = (rk / 6.0) * 2.0 * math.pi + math.pi / 6.0
            p_rv = Vector((math.cos(ang) * r_riv, math.sin(ang) * r_riv, 0.0268))
            add_countersunk_hex_bolt(bm_er, p_rv, Vector((0.0, 0.0, 1.0)), outer_r=0.0017, inner_r=0.0008, ring_h=0.00055, mat_ring=0, mat_bore=1)
        bmesh.ops.recalc_face_normals(bm_er, faces=bm_er.faces)
        assign_box_uvs(bm_er, 16.0)
        m_er = bpy.data.meshes.new(f"Helmet_EarHub_Rivets_{side}_Mesh")
        bm_er.to_mesh(m_er)
        bm_er.free()
        link_mesh_object(f"Helmet_EarHub_Rivets_{side}", m_er, [mats["titanium"], mats["inner_core"]], parent=ear_root)

        # Layer 3: Deep matte Inner_Core recessed annular groove
        make_revolved_part(
            f"Helmet_EarHub_OuterGroove_{side}",
            [
                (0.0298 * sc_e, 0.0220),
                (0.0294 * sc_e, 0.0152),
                (0.0240 * sc_e, 0.0152),
                (0.0238 * sc_e, 0.0220),
            ],
            mats["inner_core"], ear_root,
        )

        # Layer 4: Broad lathe-turned stepped Chrome/Titanium convex mid-dish ring
        make_revolved_part(
            f"Helmet_EarHub_MidRing_{side}",
            [
                (0.0246 * sc_e, 0.0160),
                (0.0244 * sc_e, 0.0248),
                (0.0224 * sc_e, 0.0276),
                (0.0196 * sc_e, 0.0276),
                (0.0180 * sc_e, 0.0246),
                (0.0178 * sc_e, 0.0160),
            ],
            mats["chrome"], ear_root, bevel_w=0.0005,
        )

        # Layer 5: Narrow crisp dark recessed inner groove
        make_revolved_part(
            f"Helmet_EarHub_InnerGroove_{side}",
            [
                (0.0184 * sc_e, 0.0224),
                (0.0180 * sc_e, 0.0172),
                (0.0136 * sc_e, 0.0172),
                (0.0132 * sc_e, 0.0224),
            ],
            mats["inner_core"], ear_root,
        )

        # Layer 6: Precision domed Titanium central receptor cap with subtle recessed center pinhole dimple (Detail B!)
        bm_cap = bmesh.new()
        cap_rings = []
        cap_prof = [
            (0.0138 * sc_e, 0.0178),
            (0.0138 * sc_e, 0.0242),
            (0.0128 * sc_e, 0.0262),
            (0.0098 * sc_e, 0.0276),
            (0.0056 * sc_e, 0.0285),
            (0.0036 * sc_e, 0.0285),
            (0.0028 * sc_e, 0.0264),
        ]
        for r, lz in cap_prof:
            cap_rings.append([bm_cap.verts.new((math.cos(s / segs * 2 * math.pi) * r, math.sin(s / segs * 2 * math.pi) * r, lz)) for s in range(segs)])
        for ip in range(len(cap_rings) - 1):
            for s in range(segs):
                sn = (s + 1) % segs
                bm_cap.faces.new((cap_rings[ip][s], cap_rings[ip][sn], cap_rings[ip + 1][sn], cap_rings[ip + 1][s]))
        v_ctr = bm_cap.verts.new((0.0, 0.0, 0.0262))
        for s in range(segs):
            sn = (s + 1) % segs
            bm_cap.faces.new((cap_rings[-1][s], cap_rings[-1][sn], v_ctr))
        bmesh.ops.recalc_face_normals(bm_cap, faces=bm_cap.faces)
        assign_box_uvs(bm_cap, 16.0)
        m_cap = bpy.data.meshes.new(f"Helmet_EarHub_CenterCap_{side}_Mesh")
        bm_cap.to_mesh(m_cap)
        bm_cap.free()
        cap_o = link_mesh_object(f"Helmet_EarHub_CenterCap_{side}", m_cap, mats["titanium"], parent=ear_root)
        add_weighted_normal(cap_o, weight=50)


# ==============================================================================
# 4. SHALLOW 148-REED WIDE KASA HAT + SMOOTH DOMED APEX CAP + BEVELED RIM
#    1:1 Match to Images 1-5:
#    - Wide, shallow low-pitched conical silhouette (outer_r=0.425, apex_z=0.172)
#    - Smooth shallow domed charcoal lacquer apex cap (r=0..0.090m, NO red ball!)
#    - 148 dense radiating linear bamboo ridges radiating from apex cap seam to rim
#    - Crisp 6.2mm structural beveled wet-lacquer outer rim + 14 underside hoops!
# ==============================================================================
def build_kasa_hat(parent, mats):
    hat_root = make_empty("KasaHatGroup", location=(0.0, 0.006, 0.070), parent=parent)
    hat_root.rotation_euler = Euler((math.radians(-0.2), math.radians(-2.0), 0.0), "XYZ")

    n_ribs = 148
    n_u = n_ribs * 4  # 592 crisp radiating linear bamboo ridge vertices!
    n_r = 28

    outer_r = 0.425
    apex_z = 0.172
    cap_r = 0.088

    rng = np.random.default_rng(148)
    reed_var = 0.88 + rng.random(n_ribs) * 0.24

    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    top_rings, bot_rings, uv_rings = [], [], []

    for ir in range(n_r):
        t = ir / (n_r - 1)
        r = cap_r + t * (outer_r - cap_r)
        t_full = r / outer_r
        # Shallow conical profile matching all 5 reference sheets (very subtle concave bell sweep)
        z_base = apex_z * ((1.0 - t_full) ** 1.07) + 0.0045 * math.sin(t_full * math.pi)
        local_thick = 0.0046 * (1.0 - 0.52 * (t_full ** 1.4))

        row_t, row_b, uv_row = [], [], []
        for iu in range(n_u):
            s = iu / n_u
            phi = s * 2.0 * math.pi
            reed_idx = int(s * n_ribs) % n_ribs
            reed = abs(math.cos(phi * n_ribs * 0.5)) ** 0.50
            rib_amp = (
                (0.0012 + 0.0024 * smoothstep(0.0, 0.80, t))
                * (1.0 - 0.48 * smoothstep(0.94, 1.0, t))
                * reed_var[reed_idx]
            )
            z_top = z_base + (reed - 0.5) * 2.0 * rib_amp
            z_bot = z_base - local_thick + (reed - 0.5) * 1.4 * rib_amp
            cx, cy = math.cos(phi) * r, math.sin(phi) * r
            row_t.append(bm.verts.new((cx, cy, z_top)))
            row_b.append(bm.verts.new((cx, cy, z_bot)))
            uv_row.append((s * (n_ribs / 16.0), t))
        top_rings.append(row_t)
        bot_rings.append(row_b)
        uv_rings.append(uv_row)

    # Top cone faces (material_index = 0: wet lacquered charcoal-slate radiating bamboo)
    for ir in range(n_r - 1):
        for iu in range(n_u):
            iu_next = (iu + 1) % n_u
            s_next = (iu + 1) / n_u
            f = bm.faces.new((top_rings[ir][iu], top_rings[ir + 1][iu], top_rings[ir + 1][iu_next], top_rings[ir][iu_next]))
            f.material_index = 0
            uv_quad = (
                uv_rings[ir][iu],
                uv_rings[ir + 1][iu],
                (s_next * (n_ribs / 16.0), (ir + 1) / (n_r - 1)),
                (s_next * (n_ribs / 16.0), ir / (n_r - 1)),
            )
            for loop, uv_co in zip(f.loops, uv_quad):
                loop[uv_layer].uv = uv_co

    # Underside cone faces (material_index = 1: dark charcoal ribbed bamboo underside)
    for ir in range(n_r - 1):
        for iu in range(n_u):
            iu_next = (iu + 1) % n_u
            s_next = (iu + 1) / n_u
            f = bm.faces.new((bot_rings[ir][iu], bot_rings[ir][iu_next], bot_rings[ir + 1][iu_next], bot_rings[ir + 1][iu]))
            f.material_index = 1
            uv_quad = (
                uv_rings[ir][iu],
                (s_next * (n_ribs / 16.0), ir / (n_r - 1)),
                (s_next * (n_ribs / 16.0), (ir + 1) / (n_r - 1)),
                uv_rings[ir + 1][iu],
            )
            for loop, uv_co in zip(f.loops, uv_quad):
                loop[uv_layer].uv = uv_co

    # Inner underside closure under apex cap + outer rim seam
    apex_b = bm.verts.new((0.0, 0.0, apex_z - 0.008))
    for iu in range(n_u):
        iu_next = (iu + 1) % n_u
        fb = bm.faces.new((apex_b, bot_rings[0][iu_next], bot_rings[0][iu]))
        fb.material_index = 1
        fe = bm.faces.new((top_rings[-1][iu], bot_rings[-1][iu], bot_rings[-1][iu_next], top_rings[-1][iu_next]))
        fe.material_index = 1

    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    m_hat = bpy.data.meshes.new("KasaHat_Mesh")
    bm.to_mesh(m_hat)
    bm.free()
    link_mesh_object("KasaHat", m_hat, [mats["kasa"], mats["kasa_under"]], parent=hat_root)

    # SMOOTH SHALLOW DOMED LACQUERED APEX SAUCER CAP (r = 0..0.092m — exact match to Images 1-5, NO red button!)
    bm_cap = bmesh.new()
    cap_segs = 96
    cap_rings_v = 14
    t_cap_edge = cap_r / outer_r
    z_cap_edge = apex_z * ((1.0 - t_cap_edge) ** 1.07) + 0.0045 * math.sin(t_cap_edge * math.pi)
    z_cap_top = apex_z + 0.0045
    c_grid = []
    for ir in range(cap_rings_v):
        f = ir / (cap_rings_v - 1)
        rc = (cap_r + 0.0035) * (1.0 - f * 0.94)
        # Subtle crisp bevel lip at outer seam (f=0), smooth shallow conical-dome rise to apex!
        zc = z_cap_edge + (z_cap_top - z_cap_edge) * (f ** 0.78) + (0.0022 if f > 0.06 else 0.0004)
        c_grid.append([bm_cap.verts.new((math.cos(s / cap_segs * 2 * math.pi) * rc, math.sin(s / cap_segs * 2 * math.pi) * rc, zc)) for s in range(cap_segs)])
    for ir in range(cap_rings_v - 1):
        for s in range(cap_segs):
            sn = (s + 1) % cap_segs
            bm_cap.faces.new((c_grid[ir][s], c_grid[ir][sn], c_grid[ir + 1][sn], c_grid[ir + 1][s]))
    v_top = bm_cap.verts.new((0.0, 0.0, z_cap_top + 0.0024))
    for s in range(cap_segs):
        sn = (s + 1) % cap_segs
        bm_cap.faces.new((c_grid[-1][s], c_grid[-1][sn], v_top))
    bmesh.ops.recalc_face_normals(bm_cap, faces=bm_cap.faces)
    assign_box_uvs(bm_cap, 5.0)
    m_cap = bpy.data.meshes.new("KasaHat_ApexCap_Mesh")
    bm_cap.to_mesh(m_cap)
    bm_cap.free()
    cap_o = link_mesh_object("KasaHat_ApexCap", m_cap, mats["kasa_rim_matte"], parent=hat_root)
    add_weighted_normal(cap_o, weight=50)

    # CRISP STRUCTURAL BEVELED WET-LACQUER OUTER RIM LIP (~6.2mm profile matching Images 1-4!)
    bm_rim = bmesh.new()
    segs_m = 256
    rim_sec = [
        (outer_r - 0.0030,  0.0024),
        (outer_r + 0.0024,  0.0020),
        (outer_r + 0.0040,  0.0002),
        (outer_r + 0.0036, -0.0024),
        (outer_r + 0.0014, -0.0038),
        (outer_r - 0.0032, -0.0036),
    ]
    rim_grid = []
    for im in range(segs_m):
        phi = (im / segs_m) * 2.0 * math.pi
        cp, sp_v = math.cos(phi), math.sin(phi)
        rim_grid.append([bm_rim.verts.new((cp * rr, sp_v * rr, zz)) for rr, zz in rim_sec])
    for im in range(segs_m):
        im_n = (im + 1) % segs_m
        for j in range(len(rim_sec)):
            jn = (j + 1) % len(rim_sec)
            bm_rim.faces.new((rim_grid[im][j], rim_grid[im_n][j], rim_grid[im_n][jn], rim_grid[im][jn]))
    bmesh.ops.recalc_face_normals(bm_rim, faces=bm_rim.faces)
    assign_box_uvs(bm_rim, 9.0)
    m_rim = bpy.data.meshes.new("KasaHat_Rim_Mesh")
    bm_rim.to_mesh(m_rim)
    bm_rim.free()
    rim_o = link_mesh_object("KasaHat_Rim", m_rim, mats["kasa_rim_matte"], parent=hat_root)
    add_edge_split(rim_o, 36.0)

    # 14 Fine Concentric Dark Lacquer Reinforcement Hoops underneath the kasa!
    bm_rings = bmesh.new()
    n_hoops = 14
    hoop_segs = 144
    for ih in range(n_hoops):
        t_full = 0.28 + (ih / (n_hoops - 1)) * 0.69
        r_h = t_full * outer_r
        z_h = apex_z * ((1.0 - t_full) ** 1.07) + 0.0045 * math.sin(t_full * math.pi) - 0.0046 * (1.0 - 0.52 * (t_full ** 1.4)) - 0.0005
        hr = 0.0011
        prof = [
            (r_h - hr, z_h),
            (r_h, z_h - hr * 1.15),
            (r_h + hr, z_h),
        ]
        h_grid = []
        for s in range(hoop_segs):
            a = (s / hoop_segs) * 2.0 * math.pi
            ca, sa = math.cos(a), math.sin(a)
            h_grid.append([bm_rings.verts.new((ca * rr, sa * rr, zz)) for rr, zz in prof])
        for s in range(hoop_segs):
            sn = (s + 1) % hoop_segs
            bm_rings.faces.new((h_grid[s][0], h_grid[s][1], h_grid[sn][1], h_grid[sn][0]))
            bm_rings.faces.new((h_grid[s][1], h_grid[s][2], h_grid[sn][2], h_grid[sn][1]))
    bmesh.ops.recalc_face_normals(bm_rings, faces=bm_rings.faces)
    assign_box_uvs(bm_rings, 10.0)
    m_rings = bpy.data.meshes.new("KasaHat_UnderRings_Mesh")
    bm_rings.to_mesh(m_rings)
    bm_rings.free()
    link_mesh_object("KasaHat_UnderRings", m_rings, mats["kasa_under"], parent=hat_root)

    rim_ref = make_empty("HatRimRef", location=(0.0, 0.0, -0.0036), parent=hat_root)
    rim_ref["rim_radius"] = outer_r
    rim_ref["apex_z"] = apex_z
    return hat_root


# ==============================================================================
# 5. CALIBRATED STUDIO AUDIT RENDERS (MATCHING bench_04, bench_06..09!)
# ==============================================================================
def render_verification_views():
    scene = bpy.context.scene
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.image_settings.file_format = "PNG"
    scene.view_settings.view_transform = "AgX"

    world = bpy.data.worlds.new("AfternoonAuditWorld")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.72, 0.77, 0.82, 1.0)
    bg.inputs["Strength"].default_value = 0.52  # Reduced ambient wash -> true ink-black lacquer!
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    lights = []
    def add_area_light(name, loc, target, energy, color, size):
        ld = bpy.data.lights.new(name, type="AREA")
        ld.shape = "DISK"
        ld.energy = energy
        ld.color = color
        ld.size = size
        lo = bpy.data.objects.new(name, ld)
        bpy.context.collection.objects.link(lo)
        lo.location = Vector(loc)
        lo.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        lights.append(lo)

    add_area_light("AuditKey", (1.40, -1.45, 1.40), (0.0, 0.0, 0.08), 185.0, (0.95, 0.98, 1.0), 1.6)
    add_area_light("AuditFill", (-1.55, -1.10, 0.35), (0.0, 0.0, 0.06), 42.0, (0.86, 0.91, 0.96), 2.0)
    add_area_light("AuditRim", (-1.20, 1.50, 0.85), (0.0, 0.0, 0.10), 160.0, (0.90, 0.95, 1.0), 1.4)
    add_area_light("AuditBackKey", (1.25, 1.50, 0.70), (0.0, 0.0, 0.08), 115.0, (0.92, 0.96, 1.0), 1.4)

    cam_data = bpy.data.cameras.new("PreviewCam")
    cam_obj = bpy.data.objects.new("PreviewCam", cam_data)
    bpy.context.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    dist = 1.40
    cam_z = 0.155
    tgt_z = 0.072
    lens = 74.0
    views = [
        ("v12_01_front_0.png",         (0.0, -1.65, 0.145),               (0.0, 0.0, 0.110), 82.0, 1024, 1280),
        ("v12_02_threequarter_45.png", (-1.15, -1.22, 0.150),             (0.0, 0.0, 0.110), 82.0, 1024, 1280),
        ("v12_03_side_90.png",         (-1.65, -0.18, 0.148),             (0.0, 0.0, 0.110), 82.0, 1024, 1280),
        ("v12_04_rear_180.png",        (0.0,  1.65, 0.145),               (0.0, 0.0, 0.110), 82.0, 1024, 1280),
        ("v12_detail_a_visor.png",     (0.0, -0.68, 0.185),               (0.0, 0.0, 0.188), 110.0, 960, 620),
        ("v12_detail_b_ear.png",       (-0.62, -0.22, 0.182),             (0.0, 0.0, 0.182), 110.0, 960, 620),
        ("v12_detail_c_collar.png",    (-0.46, -0.78, 0.055),             (0.0, 0.0, 0.032), 95.0,  960, 620),
        ("v12_detail_d_chin.png",      (0.0, -0.68, 0.085),               (0.0, 0.0, 0.090), 110.0, 960, 620),
    ]

    for fname, loc, tgt, fl, rx, ry in views:
        scene.render.resolution_x = rx
        scene.render.resolution_y = ry
        cam_data.lens = fl
        cam_obj.location = Vector(loc)
        cam_obj.rotation_euler = (Vector(tgt) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        scene.render.filepath = os.path.join(RENDERS_DIR, fname)
        bpy.ops.render.render(write_still=True)

    # ORIGINAL EDITORIAL PLATES FOR #practice, #archive, #story, #witnesses (100% offline self-contained!)
    # 1) Plate 057 — Ash Veil Portrait Plate
    bg.inputs["Color"].default_value = (0.78, 0.82, 0.86, 1.0)
    bg.inputs["Strength"].default_value = 0.62
    scene.render.resolution_x = 1200
    scene.render.resolution_y = 980
    cam_data.lens = 76.0
    cam_obj.location = Vector((0.36, -1.35, 0.165))
    cam_obj.rotation_euler = (Vector((0.0, 0.0, 0.065)) - cam_obj.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(PLATES_DIR, "plate_057_ash_veil.png")
    bpy.ops.render.render(write_still=True)

    # 2) Plate 064 — Argent Moult (Silver-Lit Profile Full Figure Plate)
    bg.inputs["Color"].default_value = (0.68, 0.71, 0.74, 1.0)
    bg.inputs["Strength"].default_value = 0.85
    scene.render.resolution_x = 1040
    scene.render.resolution_y = 1220
    cam_data.lens = 58.0
    cam_obj.location = Vector((2.65, -2.55, -0.45))
    cam_obj.rotation_euler = (Vector((0.0, 0.0, -0.58)) - cam_obj.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(PLATES_DIR, "plate_064_argent_moult.png")
    bpy.ops.render.render(write_still=True)

    # 3) Plate 078 — Cinder Bloom (Crimson-Lit Macro Sculpture Study on Obsidian Ground)
    bg.inputs["Color"].default_value = (0.015, 0.008, 0.010, 1.0)
    bg.inputs["Strength"].default_value = 0.25
    lights[0].data.color = (1.0, 0.22, 0.14)
    lights[0].data.energy = 260.0
    lights[2].data.color = (0.95, 0.18, 0.16)
    lights[2].data.energy = 220.0
    scene.render.resolution_x = 1200
    scene.render.resolution_y = 980
    cam_data.lens = 85.0
    cam_obj.location = Vector((-0.92, -0.78, 0.19))
    cam_obj.rotation_euler = (Vector((0.0, 0.0, 0.08)) - cam_obj.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(PLATES_DIR, "plate_078_cinder_bloom.png")
    bpy.ops.render.render(write_still=True)

    # 4) Witness Optic Prism Plate (Macro Visor Centerpiece)
    bg.inputs["Color"].default_value = (0.04, 0.05, 0.06, 1.0)
    bg.inputs["Strength"].default_value = 0.35
    lights[0].data.color = (0.95, 0.98, 1.0)
    lights[0].data.energy = 190.0
    lights[2].data.color = (0.85, 0.18, 0.15)
    lights[2].data.energy = 180.0
    scene.render.resolution_x = 900
    scene.render.resolution_y = 1200
    cam_data.lens = 105.0
    cam_obj.location = Vector((-0.34, -0.62, 0.165))
    cam_obj.rotation_euler = (Vector((0.0, 0.0, 0.135)) - cam_obj.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(PLATES_DIR, "witness_optic.png")
    bpy.ops.render.render(write_still=True)

    # 5) Shell Exploded Study Plate (Three-part disassembled collar / visor chassis / lacquer face on transparent bg!)
    bg.inputs["Color"].default_value = (0.84, 0.85, 0.86, 1.0)
    bg.inputs["Strength"].default_value = 0.90
    lights[0].data.color = (0.98, 0.99, 1.0)
    lights[0].data.energy = 210.0
    lights[2].data.color = (0.90, 0.93, 0.96)
    lights[2].data.energy = 140.0
    scene.render.film_transparent = True
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 860
    cam_data.lens = 68.0
    # Temporarily explode faceplate forward & hat hidden for dramatic disassembled studio plate!
    saved_vis = {}
    saved_loc = {}
    for o in bpy.data.objects:
        if o.type == "MESH":
            saved_vis[o.name] = o.hide_render
            saved_loc[o.name] = o.location.copy()
            if "KasaHat" in o.name or "LowerPleated" in o.name or "Thigh" in o.name or "Shin" in o.name or "Knee" in o.name or "Boot" in o.name or "Ankle" in o.name or "Hand" in o.name or "Forearm" in o.name or "UpperArm" in o.name or "Elbow" in o.name or "Waist" in o.name or "Tasset" in o.name or "Fauld" in o.name or "UpperTorso" in o.name:
                o.hide_render = True
            elif "Helmet_MainFaceMask" in o.name or "Helmet_Chin" in o.name:
                o.location.y -= 0.14
                o.location.x -= 0.08
                o.location.z -= 0.05
            elif "PleatedCollarCape" in o.name:
                o.location.y += 0.14
                o.location.x += 0.14
                o.location.z += 0.06
    cam_obj.location = Vector((-0.62, -1.12, 0.34))
    cam_obj.rotation_euler = (Vector((0.02, 0.0, 0.08)) - cam_obj.location).to_track_quat("-Z", "Y").to_euler()
    scene.render.filepath = os.path.join(PLATES_DIR, "shell_exploded.png")
    bpy.ops.render.render(write_still=True)
    # Restore exact resting transforms & visibility before saving .blend / exporting .glb!
    scene.render.film_transparent = False
    for o in bpy.data.objects:
        if o.name in saved_vis:
            o.hide_render = saved_vis[o.name]
            o.location = saved_loc[o.name]

    bpy.data.objects.remove(cam_obj, do_unlink=True)
    for lo in lights:
        bpy.data.objects.remove(lo, do_unlink=True)
    scene.world = None


def build_all():
    clear_scene()
    textures = generate_all_pbr_textures()
    mats = create_materials(textures)

    root = make_empty("ExuviaBustRoot", location=(0.0, 0.0, 0.0))
    torso_rig = make_empty("TorsoRig", location=(0.0, 0.0, 0.0), parent=root)
    # HeadRig seated at z=0.160 so 1.28x head chin (+0.046 world) floats cleanly above lowered collar V-notch (+0.026)!
    head_rig = make_empty("HeadRig", location=(0.0, 0.0, 0.160), parent=root)

    build_pleated_collar_cape(torso_rig, mats["wool"])
    build_full_android_body(torso_rig, mats)

    build_helmet_cranium_and_occiput(head_rig, mats)
    build_visor_and_eyes(head_rig, mats)
    build_conformed_armor_and_hardware(head_rig, mats)
    build_ear_discs(head_rig, mats)
    build_kasa_hat(head_rig, mats)

    render_verification_views()

    bpy.ops.wm.save_as_mainfile(filepath=BLEND_OUT)
    bpy.ops.export_scene.gltf(
        filepath=GLB_OUT,
        export_format="GLB",
        export_yup=True,
        export_apply=True,
        export_extras=True,
        export_cameras=False,
        export_lights=False,
        export_image_format="WEBP",
        export_image_quality=88,
    )

    with open(GLB_OUT, "rb") as f:
        glb_bytes = f.read()
    b64 = base64.b64encode(glb_bytes).decode("ascii")
    with open(GLB_JS_OUT, "w", encoding="ascii") as jf:
        jf.write(f'window.__EXUVIA_GLB_B64__ = "{b64}";\n')

    print(f"Exported BLEND:  {BLEND_OUT}")
    print(f"Exported GLB:    {GLB_OUT} ({len(glb_bytes)/1048576:.2f} MB)")
    print(f"Exported GLB JS: {GLB_JS_OUT}")


if __name__ == "__main__":
    build_all()
