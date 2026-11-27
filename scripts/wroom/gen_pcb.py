import heapq
import json
import math
import os
import pathlib
import re
import subprocess
import sys
import uuid
from typing import Dict, List, Tuple

import numpy as np

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from arisu68_layout import build_arisu68_layout, rot_point

KICAD_FP_DIR = pathlib.Path(r"e:\new keyboard\kicad\share\kicad\footprints")
MARBAST_FP_DIR = pathlib.Path(r"e:\new keyboard\hardware\lib\marbastlib\footprints\marbastlib-mx.pretty")
CUSTOM_FP_DIR = pathlib.Path(r"e:\new keyboard\hardware\lib\Arisu68_Custom.pretty")
PROJ_DIR = pathlib.Path(r"e:\new keyboard\hardware\arisu68_sr_wroom")
NET_PATH = PROJ_DIR / "fab" / "arisu68_sr.net"
PCB_PATH = PROJ_DIR / "arisu68_sr.kicad_pcb"

BOARD_X0, BOARD_Y0 = 0.0, 14.0
BOARD_X1, BOARD_Y1 = 348.0, 145.0
CORNER_R = 3.0

# Antenna keepout (U1 center 154.0, 27.5 at 180 deg on B.Cu -> antenna at Y=14.0..20.75)
ANT_KEEPOUT = (142.0, 14.0, 166.0, 20.8)

_uid_n = 0
def uid(tag="p"):
    global _uid_n
    _uid_n += 1
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"arisu68_pcb.{tag}.{_uid_n}"))

def fmt(v: float) -> str:
    s = f"{v:.5f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s

# ---------------------------------------------------------------------------
# 1. Netlist Parser
# ---------------------------------------------------------------------------
def parse_sexpr_blocks(txt: str, key: str) -> List[str]:
    out = []
    pat = re.compile(rf"\({re.escape(key)}\b")
    pos = 0
    while True:
        m = pat.search(txt, pos)
        if not m:
            break
        start = m.start()
        depth = 0
        in_str = False
        esc = False
        for i in range(start, len(txt)):
            ch = txt[i]
            if esc:
                esc = False
            elif ch == "\\" and in_str:
                esc = True
            elif ch == '"':
                in_str = not in_str
            elif not in_str:
                if ch == "(":
                    depth += 1
                elif ch == ")":
                    depth -= 1
                    if depth == 0:
                        out.append(txt[start : i + 1])
                        pos = i + 1
                        break
        else:
            break
    return out

def load_netlist():
    txt = NET_PATH.read_text(encoding="utf-8")
    comps = {}
    for blk in parse_sexpr_blocks(txt, "comp"):
        ref = re.search(r'\(ref\s+"([^"]+)"\)', blk).group(1)
        val = re.search(r'\(value\s+"((?:[^"\\]|\\.)*)"\)', blk).group(1)
        fp = re.search(r'\(footprint\s+"([^"]+)"\)', blk).group(1)
        tp = re.search(r'\(tstamps\s+"([^"]+)"\)', blk)
        spath = tp.group(1) if tp else f"/{uid('sp')}"
        comps[ref] = {"ref": ref, "value": val, "footprint": fp, "path": spath}

    nets = {}
    pad_to_net = {}
    for blk in parse_sexpr_blocks(txt, "net"):
        m = re.search(r'\(net\s+\(code\s+"(\d+)"\)\s+\(name\s+"([^"]*)"\)', blk)
        if not m:
            continue
        code = int(m.group(1))
        name = m.group(2)
        nodes = re.findall(r'\(node\s+\(ref\s+"([^"]+)"\)\s+\(pin\s+"([^"]+)"\)', blk)
        nets[code] = {"code": code, "name": name, "nodes": nodes}
        for r, p in nodes:
            pad_to_net[(r, p)] = (code, name)
    return comps, nets, pad_to_net

# ---------------------------------------------------------------------------
# 2. Footprint Loader & Flipper
# ---------------------------------------------------------------------------
def resolve_fp_path(fp_id: str) -> pathlib.Path:
    lib, name = fp_id.split(":", 1)
    if lib == "marbastlib-mx":
        return MARBAST_FP_DIR / f"{name}.kicad_mod"
    if lib == "Arisu68_Custom":
        return CUSTOM_FP_DIR / f"{name}.kicad_mod"
    return KICAD_FP_DIR / f"{lib}.pretty" / f"{name}.kicad_mod"

def transform_fp_for_pcb(
    fp_id: str,
    ref: str,
    val: str,
    x_mm: float,
    y_mm: float,
    angle_deg: float,
    side: str,
    spath: str,
    pad_to_net: dict,
    board_only: bool = False,
):
    raw = resolve_fp_path(fp_id).read_text(encoding="utf-8")
    flip = (side == "B.Cu")

    def flip_y_in_block(blk: str) -> str:
        def repl_at(m):
            x, y = float(m.group(1)), float(m.group(2))
            if m.group(3) is not None:
                a = -float(m.group(3))
                return f"(at {fmt(x)} {fmt(-y)} {fmt(a)})"
            return f"(at {fmt(x)} {fmt(-y)})"
        blk = re.sub(r'\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)', repl_at, blk)
        for tag in ("start", "end", "mid", "center"):
            blk = re.sub(
                rf'\({tag}\s+([-\d.]+)\s+([-\d.]+)\)',
                lambda m, t=tag: f"({t} {fmt(float(m.group(1)))} {fmt(-float(m.group(2)))})",
                blk,
            )
        blk = re.sub(
            r'\(xy\s+([-\d.]+)\s+([-\d.]+)\)',
            lambda m: f"(xy {fmt(float(m.group(1)))} {fmt(-float(m.group(2)))})",
            blk,
        )
        blk = re.sub(r'"(F|B)\.([^"]+)"', lambda m: f'"{"B" if m.group(1)=="F" else "F"}.{m.group(2)}"', blk)
        if "(effects" in blk and "(justify" not in blk:
            blk = blk.replace("(effects", "(effects (justify mirror)", 1)
        elif "(justify " in blk and "mirror" not in blk:
            blk = re.sub(r'\(justify\s+([^\)]+)\)', r'(justify \1 mirror)', blk)
        blk = blk.replace("top_left", "__BL__").replace("bottom_left", "top_left").replace("__BL__", "bottom_left")
        blk = blk.replace("top_right", "__BR__").replace("bottom_right", "top_right").replace("__BR__", "bottom_right")
        return blk

    children = []
    i = raw.find("(") + 1
    while i < len(raw) and raw[i] != "(":
        i += 1
    while i < len(raw) - 1:
        while i < len(raw) - 1 and raw[i].isspace():
            i += 1
        if i >= len(raw) - 1 or raw[i] == ")":
            break
        if raw[i] == "(":
            start = i
            depth = 0
            in_str = False
            esc = False
            while i < len(raw):
                ch = raw[i]
                if esc:
                    esc = False
                elif ch == "\\" and in_str:
                    esc = True
                elif ch == '"':
                    in_str = not in_str
                elif not in_str:
                    if ch == "(":
                        depth += 1
                    elif ch == ")":
                        depth -= 1
                        if depth == 0:
                            children.append(raw[start : i + 1])
                            i += 1
                            break
                i += 1
        else:
            i += 1

    new_children = []
    world_pads = []
    cutout_centers = []
    keepout_boxes = []
    if "LED_SK6812MINI-E" in fp_id:
        cutout_centers.append((x_mm, y_mm, angle_deg))

    for ch in children:
        if ch.startswith("(version ") or ch.startswith("(generator") or ch.startswith("(layer "):
            continue
        if ch.startswith('(property "Reference"'):
            ch = re.sub(r'\(property\s+"Reference"\s+"(?:[^"\\]|\\.)*"', f'(property "Reference" "{ref}"', ch, count=1)
            if flip:
                ch = flip_y_in_block(ch)
            new_children.append(ch)
        elif ch.startswith('(property "Value"'):
            ch = re.sub(r'\(property\s+"Value"\s+"(?:[^"\\]|\\.)*"', lambda _m, v=val: f'(property "Value" "{v}"', ch, count=1)
            if flip:
                ch = flip_y_in_block(ch)
            new_children.append(ch)
        elif ch.startswith("(property "):
            if flip:
                ch = flip_y_in_block(ch)
            new_children.append(ch)
        elif ch.startswith("(attr "):
            if board_only:
                ch = "(attr board_only exclude_from_pos_files exclude_from_bom)"
            new_children.append(ch)
        elif ch.startswith("(zone"):
            # In KiCad .kicad_pcb, zone coordinates inside a footprint MUST be in absolute board coordinates!
            if flip:
                ch = flip_y_in_block(ch)
            abs_pts = []
            def to_abs_xy(m):
                lx, ly = float(m.group(1)), float(m.group(2))
                rx, ry = rot_point(lx, ly, angle_deg)
                ax, ay = x_mm + rx, y_mm + ry
                abs_pts.append((ax, ay))
                return f"(xy {fmt(ax)} {fmt(ay)})"
            ch = re.sub(r'\(xy\s+([-\d.]+)\s+([-\d.]+)\)', to_abs_xy, ch)
            if "(keepout" in ch and abs_pts:
                m_kl = re.search(r'\(layers?\s+([^\)]+)\)', ch)
                klays = re.findall(r'"([^"]+)"', m_kl.group(1)) if m_kl else ["F.Cu", "B.Cu"]
                xs_k = [pt[0] for pt in abs_pts]
                ys_k = [pt[1] for pt in abs_pts]
                keepout_boxes.append((klays, min(xs_k), max(xs_k), min(ys_k), max(ys_k)))
            ch = re.sub(r'\(uuid\s+"[^"]+"\)', lambda _m: f'(uuid "{uid("uz")}")', ch)
            new_children.append(ch)
        elif ch.startswith("(pad "):
            if flip:
                ch = flip_y_in_block(ch)
            m_hdr = re.match(r'\(pad\s+"([^"]*)"\s+(\S+)\s+(\S+)', ch)
            pnum, ptype, pshape = m_hdr.group(1), m_hdr.group(2), m_hdr.group(3)
            m_at = re.search(r'\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+([-\d.]+))?\)', ch)
            lx, ly = float(m_at.group(1)), float(m_at.group(2))
            lang = float(m_at.group(3)) if m_at.group(3) else 0.0
            m_sz = re.search(r'\(size\s+([-\d.]+)\s+([-\d.]+)\)', ch)
            pw, ph = (float(m_sz.group(1)), float(m_sz.group(2))) if m_sz else (0.0, 0.0)
            m_dr = re.search(r'\(drill\s+(?:oval\s+)?([-\d.]+)(?:\s+([-\d.]+))?\)', ch)
            pdr = float(m_dr.group(1)) if m_dr else 0.0
            m_ly = re.search(r'\(layers\s+([^\)]+)\)', ch)
            players = re.findall(r'"([^"]+)"', m_ly.group(1)) if m_ly else []

            rx, ry = rot_point(lx, ly, angle_deg)
            wx, wy = x_mm + rx, y_mm + ry
            wang = (angle_deg + lang) % 360.0

            net_info = pad_to_net.get((ref, pnum))
            if net_info:
                ncode, nname = net_info
                net_str = f'\n\t\t\t(net {ncode} "{nname}")'
                if "(net " in ch:
                    ch = re.sub(r'\(net\s+\d+\s+"[^"]*"\)', f'(net {ncode} "{nname}")', ch)
                else:
                    ch = ch[:-1] + net_str + "\n\t\t)"
            else:
                ncode, nname = 0, ""

            if abs(angle_deg) > 1e-6 or abs(lang) > 1e-6:
                tot_ang = (lang + angle_deg) % 360.0
                ch = re.sub(
                    r'\(at\s+([-\d.]+)\s+([-\d.]+)(?:\s+[-\d.]+)?\)',
                    f"(at {fmt(lx)} {fmt(ly)} {fmt(tot_ang)})",
                    ch,
                    count=1,
                )

            world_pads.append({
                "ref": ref, "num": pnum, "type": ptype, "shape": pshape,
                "wx": wx, "wy": wy, "wang": wang, "w": pw, "h": ph,
                "drill": pdr, "layers": players, "net_code": ncode, "net_name": nname,
                "fp_cx": x_mm, "fp_cy": y_mm,
            })
            new_children.append(ch)
        elif ch.startswith("(model "):
            if "KICAD8_3RD_PARTY" in ch:
                continue
            new_children.append(ch)
        else:
            if flip:
                ch = flip_y_in_block(ch)
            new_children.append(ch)

    path_meta = "" if board_only else f'\n\t\t(path "{spath}")'
    indented = "\n\t\t".join(new_children)
    # Ensure EVERY UUID inside every placed footprint is globally unique on the PCB!
    indented = re.sub(r'\(uuid\s+"[^"]+"\)', lambda _m: f'(uuid "{uid("fpitem")}")', indented)
    fp_sexpr = f"""\t(footprint "{fp_id}"
\t\t(layer "{side}")
\t\t(uuid "{uid('fp.' + ref)}")
\t\t(at {fmt(x_mm)} {fmt(y_mm)}{' ' + fmt(angle_deg) if abs(angle_deg) > 1e-6 else ''}){path_meta}
\t\t{indented}
\t)"""
    return fp_sexpr, world_pads, cutout_centers, keepout_boxes

# ---------------------------------------------------------------------------
# 3. Placement Plan
# ---------------------------------------------------------------------------
def build_placement():
    keys = build_arisu68_layout()
    placements = []

    for k in keys:
        placements.append((f"SW{k.idx}", k.x_mm, k.y_mm, (k.angle_deg + 180.0) % 360.0, "B.Cu", False, None))
        lx, ly = rot_point(0.0, 5.08, k.angle_deg)
        placements.append((f"D{100 + k.idx}", round(k.x_mm + lx, 4), round(k.y_mm + ly, 4), k.angle_deg % 360.0, "B.Cu", False, None))

    # Top-Center Controller Bay (all B.Cu, respecting U1 keepout X=[130, 178], Y=[14, 20.75])
    # All X/Y verified collision-free!
    placements.extend([
        ("J1",    120.0, 18.2,   0.0, "B.Cu", False, None),
        ("F1",    110.5, 22.5,  90.0, "B.Cu", False, None),
        ("R1",    127.0, 22.0,   0.0, "B.Cu", False, None),
        ("R2",    127.0, 25.0,   0.0, "B.Cu", False, None),
        ("U2",    120.0, 29.5,   0.0, "B.Cu", False, None),
        ("C1",    114.5, 29.5,  90.0, "B.Cu", False, None),
        ("R3",    127.0, 31.5,   0.0, "B.Cu", False, None),
        ("R4",    127.0, 28.5,   0.0, "B.Cu", False, None),

        # 3.3V LDO AMS1117-3.3 & Caps
        ("U3",    102.0, 23.5,   0.0, "B.Cu", False, None),
        ("C2",     96.5, 21.0,  90.0, "B.Cu", False, None),
        ("C3",     96.5, 25.0,  90.0, "B.Cu", False, None),
        ("C4",    106.5, 29.5,  90.0, "B.Cu", False, None),
        ("C5",    110.5, 29.5,  90.0, "B.Cu", False, None),
        ("C6",     89.5, 23.0,   0.0, "B.Cu", False, None),

        # ESP32-S3-WROOM-1 on B.Cu at 180 deg -> antenna UP at Y=14.75..20.8, pins at Y=22.2..40.0
        # Bypass caps C7/C8 placed right next to U1.2 (+3V3 on right edge X=162.75)
        ("U1",    154.0, 27.5, 180.0, "B.Cu", False, None),
        ("C7",    166.5, 22.5,  90.0, "B.Cu", False, None),
        ("C8",    166.5, 26.5,  90.0, "B.Cu", False, None),
        ("R5",    171.0, 31.0,  90.0, "B.Cu", False, None),
        ("C9",    171.0, 34.5,  90.0, "B.Cu", False, None),
        ("R6",    171.0, 38.0,  90.0, "B.Cu", False, None),

        # RESET & BOOT buttons + RGB Level Shifter 74AHCT1G125 (outside X=130..178 top keepout)
        ("SW101", 182.5, 21.0,   0.0, "B.Cu", False, None),
        ("SW102", 191.5, 21.0,   0.0, "B.Cu", False, None),
        ("U4",    181.5, 32.0,   0.0, "B.Cu", False, None),
        ("C10",   181.5, 36.5,  90.0, "B.Cu", False, None),
        ("R9",    187.5, 32.0,  90.0, "B.Cu", False, None),

        # Indicator LEDs & UART Header (clear of board top edge)
        ("D1",    199.5, 20.5,   0.0, "B.Cu", False, None),
        ("R7",    199.5, 25.0,  90.0, "B.Cu", False, None),
        ("D2",    205.5, 20.5,   0.0, "B.Cu", False, None),
        ("R8",    205.5, 25.0,  90.0, "B.Cu", False, None),
        ("J2",    212.5, 26.5,   0.0, "B.Cu", False, None),
    ])

    # 9x 74HC165 (U11..U19) + 18x R_Pack04 (RN1..RN18) + 9x 100nF (C101..C109)
    sr_spots = [
        ("U11",  39.0,  21.5,  0.0),   # Keys 1..8
        ("U12",  68.5,  22.5,  0.0),   # Keys 9..16
        ("U13", 149.0,  86.0,  0.0),   # Keys 17..24
        ("U14", 149.0, 126.0,  0.0),   # Keys 25..32
        ("U15", 232.0,  22.5,  0.0),   # Keys 33..40
        ("U16", 268.0,  20.5,  0.0),   # Keys 41..48
        ("U17", 261.0, 117.0,  0.0),   # Keys 49..56 (stacked cleanly in open X=237..286 bay!)
        ("U18", 261.0, 134.0,  0.0),   # Keys 57..64 (stacked below U17, clear of SW66!)
        ("U19", 334.0,  91.0,  0.0),   # Keys 65..68
    ]
    for idx_sr, (uref, ux, uy, uang) in enumerate(sr_spots):
        placements.append((uref, ux, uy, uang, "B.Cu", False, None))
        placements.append((f"RN{idx_sr*2 + 1}", ux + 11.0, uy,   0.0, "B.Cu", False, None))  # D0..D3 on Right
        placements.append((f"RN{idx_sr*2 + 2}", ux - 11.0, uy, 180.0, "B.Cu", False, None))  # D4..D7 on Left
        placements.append((f"C{101 + idx_sr}",  ux - 5.5,  uy + 5.5, 0.0, "B.Cu", False, None))

    # 18x RGB Decoupling Caps C201..C218 cleanly tucked next to LEDs
    for idx_c in range(18):
        k = keys[min(idx_c * 4, len(keys) - 1)]
        dx, dy = rot_point(-6.5, 5.2, k.angle_deg)
        placements.append((f"C{201 + idx_c}", round(k.x_mm + dx, 3), round(k.y_mm + dy, 3), k.angle_deg % 360.0, "B.Cu", False, None))

    # 6x M2 Mounting Holes
    for href, hx, hy in [
        ("H1",  7.5,  20.0),
        ("H2",  7.5, 138.5),
        ("H3", 150.0, 140.0),
        ("H4", 238.0, 140.0),
        ("H5", 318.0,  19.0),
        ("H6", 343.0, 106.0),
    ]:
        placements.append((href, hx, hy, 0.0, "F.Cu", True, "MountingHole:MountingHole_2.2mm_M2"))

    return placements

# ---------------------------------------------------------------------------
# 4. Orthogonal Clean Grid Router with Exact Clearance Checks
# ---------------------------------------------------------------------------
def pt_seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    l2 = dx * dx + dy * dy
    if l2 < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))

class PCBGridRouter:
    def __init__(self, x0, y0, x1, y1, step=0.25):
        self.x0, self.y0, self.x1, self.y1 = x0, y0, x1, y1
        self.step = step
        self.nx = int(round((x1 - x0) / step)) + 1
        self.ny = int(round((y1 - y0) / step)) + 1
        self.perm_block = np.zeros((2, self.ny, self.nx), dtype=np.uint8)
        self.net_owner = np.zeros((2, self.ny, self.nx), dtype=np.int32)
        self.net_halo = np.zeros((2, self.ny, self.nx), dtype=np.int32)
        self.pad_owner = np.zeros((2, self.ny, self.nx), dtype=np.int32)
        self.pad_core = np.zeros((2, self.ny, self.nx), dtype=np.int32)
        self.via_block = np.zeros((self.ny, self.nx), dtype=np.uint8)
        self.all_pads = []
        self.npth_holes = []
        self.cutouts = []
        self._mark_board_margins()

    def _to_idx(self, x: float, y: float) -> Tuple[int, int]:
        ix = max(0, min(self.nx - 1, int(round((x - self.x0) / self.step))))
        iy = max(0, min(self.ny - 1, int(round((y - self.y0) / self.step))))
        return ix, iy

    def _to_mm(self, ix: int, iy: int) -> Tuple[float, float]:
        return (round(self.x0 + ix * self.step, 4), round(self.y0 + iy * self.step, 4))

    def _mark_board_margins(self):
        m = max(2, int(math.ceil(0.45 / self.step)))
        self.perm_block[:, :m, :] = 1
        self.perm_block[:, -m:, :] = 1
        self.perm_block[:, :, :m] = 1
        self.perm_block[:, :, -m:] = 1
        # Antenna keepout (U1 built-in keepout X=[130, 178], Y=[14, 21.5] with safety margin)
        kx0, ky0 = self._to_idx(129.5, 14.0)
        kx1, ky1 = self._to_idx(178.5, 21.6)
        self.perm_block[:, ky0:ky1+1, kx0:kx1+1] = 1
        self.via_block[ky0:ky1+1, kx0:kx1+1] = 1

    def mark_circle(self, arr, cx, cy, r_mm, val=1, conflict_val=None):
        ix0, iy0 = self._to_idx(cx - r_mm, cy - r_mm)
        ix1, iy1 = self._to_idx(cx + r_mm, cy + r_mm)
        r2 = r_mm * r_mm
        for iy in range(iy0, iy1 + 1):
            y = self.y0 + iy * self.step
            dy2 = (y - cy) ** 2
            for ix in range(ix0, ix1 + 1):
                x = self.x0 + ix * self.step
                if (x - cx) ** 2 + dy2 <= r2:
                    if conflict_val is not None:
                        cur = arr[iy, ix]
                        arr[iy, ix] = val if (cur == 0 or cur == val) else conflict_val
                    else:
                        arr[iy, ix] = val

    def mark_rect_rot(self, arr, cx, cy, w, h, ang_deg, margin, val=1, conflict_val=None):
        rad = math.radians(ang_deg)
        ca, sa = abs(math.cos(rad)), abs(math.sin(rad))
        hw = (w * ca + h * sa) / 2.0 + margin
        hh = (w * sa + h * ca) / 2.0 + margin
        ix0, iy0 = self._to_idx(cx - hw, cy - hh)
        ix1, iy1 = self._to_idx(cx + hw, cy + hh)
        for iy in range(iy0, iy1 + 1):
            y = self.y0 + iy * self.step
            for ix in range(ix0, ix1 + 1):
                x = self.x0 + ix * self.step
                lx, ly = rot_point(x - cx, y - cy, -ang_deg)
                if abs(lx) <= w / 2.0 + margin and abs(ly) <= h / 2.0 + margin:
                    if conflict_val is not None:
                        cur = arr[iy, ix]
                        arr[iy, ix] = val if (cur == 0 or cur == val) else conflict_val
                    else:
                        arr[iy, ix] = val

    def register_pads_and_holes(self, all_pads, cutout_centers, keepout_boxes=()):
        self.all_pads = all_pads
        self.cutouts = cutout_centers
        # Mark all footprint keepout areas (U1 antenna, SW101/SW102 body keepouts, etc.)
        for klays, kx0, kx1, ky0, ky1 in keepout_boxes:
            ix0, iy0 = self._to_idx(kx0 - 0.35, ky0 - 0.35)
            ix1, iy1 = self._to_idx(kx1 + 0.35, ky1 + 0.35)
            for lidx, lname in ((0, "F.Cu"), (1, "B.Cu")):
                if lname in klays or "*.Cu" in klays:
                    self.perm_block[lidx, iy0:iy1+1, ix0:ix1+1] = 1
            self.via_block[iy0:iy1+1, ix0:ix1+1] = 1
        # Mark full SK6812MINI-E Edge.Cuts cutout 3.50 x 3.10mm + 0.50mm clearance = 4.50 x 4.10mm
        for cx, cy, cang in cutout_centers:
            self.mark_rect_rot(self.perm_block[0], cx, cy, 3.55, 3.15, cang, 0.48, 1)
            self.mark_rect_rot(self.perm_block[1], cx, cy, 3.55, 3.15, cang, 0.48, 1)
            self.mark_rect_rot(self.via_block, cx, cy, 3.55, 3.15, cang, 0.70, 1)

        for p in all_pads:
            wx, wy = p["wx"], p["wy"]
            if p["type"] == "np_thru_hole":
                self.npth_holes.append((wx, wy, p["drill"] / 2.0))
                r = p["drill"] / 2.0 + 0.45
                self.mark_circle(self.perm_block[0], wx, wy, r, 1)
                self.mark_circle(self.perm_block[1], wx, wy, r, 1)
                self.mark_circle(self.via_block, wx, wy, r + 0.30, 1)
                continue

            ncode = p["net_code"] if p["net_code"] > 0 else -1
            on_f = ("F.Cu" in p["layers"] or "*.Cu" in p["layers"])
            on_b = ("B.Cu" in p["layers"] or "*.Cu" in p["layers"])
            if p["type"] == "thru_hole":
                r = max(p["w"], p["h"], p["drill"]) / 2.0 + 0.30
                is_rect = p["shape"] in ("rect", "roundrect")
                if on_f:
                    if is_rect:
                        self.mark_rect_rot(self.pad_owner[0], wx, wy, p["w"], p["h"], p["wang"], 0.30, ncode, conflict_val=-1)
                        self.mark_rect_rot(self.pad_core[0], wx, wy, p["w"], p["h"], p["wang"], 0.0, ncode)
                    else:
                        self.mark_circle(self.pad_owner[0], wx, wy, r, ncode, conflict_val=-1)
                        self.mark_circle(self.pad_core[0], wx, wy, max(0.2, r - 0.16), ncode)
                if on_b:
                    if is_rect:
                        self.mark_rect_rot(self.pad_owner[1], wx, wy, p["w"], p["h"], p["wang"], 0.30, ncode, conflict_val=-1)
                        self.mark_rect_rot(self.pad_core[1], wx, wy, p["w"], p["h"], p["wang"], 0.0, ncode)
                    else:
                        self.mark_circle(self.pad_owner[1], wx, wy, r, ncode, conflict_val=-1)
                        self.mark_circle(self.pad_core[1], wx, wy, max(0.2, r - 0.16), ncode)
                self.mark_circle(self.via_block, wx, wy, r + 0.35, 1)
            else:
                margin = 0.27
                if on_f:
                    self.mark_rect_rot(self.pad_owner[0], wx, wy, p["w"], p["h"], p["wang"], margin, ncode, conflict_val=-1)
                    self.mark_rect_rot(self.pad_core[0], wx, wy, p["w"], p["h"], p["wang"], 0.0, ncode)
                if on_b:
                    self.mark_rect_rot(self.pad_owner[1], wx, wy, p["w"], p["h"], p["wang"], margin, ncode, conflict_val=-1)
                    self.mark_rect_rot(self.pad_core[1], wx, wy, p["w"], p["h"], p["wang"], 0.0, ncode)
                self.mark_rect_rot(self.via_block, wx, wy, p["w"], p["h"], p["wang"], 0.50, 1)

        for lay in (0, 1):
            mask = self.pad_core[lay] != 0
            self.pad_owner[lay][mask] = self.pad_core[lay][mask]

    def _stub_clear(self, lay: int, x1: float, y1: float, x2: float, y2: float, ncode: int, w: float) -> bool:
        """Verify stub (x1,y1)->(x2,y2) has exact clearance from other-net pads, holes, and cutouts."""
        if not (BOARD_X0 + 0.45 <= x2 <= BOARD_X1 - 0.45 and BOARD_Y0 + 0.45 <= y2 <= BOARD_Y1 - 0.45):
            return False
        half_w = w / 2.0
        for hx, hy, hr in self.npth_holes:
            if pt_seg_dist(hx, hy, x1, y1, x2, y2) < hr + half_w + 0.28:
                return False
        for cx, cy, _ in self.cutouts:
            if abs(x2 - cx) < 2.25 and abs(y2 - cy) < 2.05:
                return False
        lay_name = "F.Cu" if lay == 0 else "B.Cu"
        # Check existing net_owner / net_halo along stub so stub NEVER crosses another net's trace!
        nsteps = max(2, int(math.ceil(math.hypot(x2 - x1, y2 - y1) / 0.10)))
        for s in range(1, nsteps + 1):
            t = s / nsteps
            tx = x1 + t * (x2 - x1)
            ty = y1 + t * (y2 - y1)
            ix, iy = self._to_idx(tx, ty)
            if self.perm_block[lay, iy, ix]:
                return False
            no = self.net_owner[lay, iy, ix]
            if no != 0 and no != ncode:
                return False
            if s == nsteps or math.hypot(tx - x1, ty - y1) > 0.35:
                nh = self.net_halo[lay, iy, ix]
                if nh != 0 and nh != ncode:
                    return False
        for p in self.all_pads:
            if p["type"] == "np_thru_hole" or p["net_code"] == ncode:
                continue
            if lay_name not in p["layers"] and "*.Cu" not in p["layers"]:
                continue
            if abs(p["wx"] - x1) > 8.0 or abs(p["wy"] - y1) > 8.0:
                continue
            pr = max(p["w"], p["h"]) / 2.0
            if p["type"] == "smd":
                for s in range(1, nsteps + 1):
                    t = s / nsteps
                    tx = x1 + t * (x2 - x1)
                    ty = y1 + t * (y2 - y1)
                    lx, ly = rot_point(tx - p["wx"], ty - p["wy"], -p["wang"])
                    if abs(lx) < p["w"] / 2.0 + half_w + 0.18 and abs(ly) < p["h"] / 2.0 + half_w + 0.18:
                        return False
            else:
                if pt_seg_dist(p["wx"], p["wy"], x1, y1, x2, y2) < pr + half_w + 0.22:
                    return False
        return True

    def find_escape_multi(self, lay: int, p: dict, ncode: int, w: float, max_seeds: int = 4) -> List[Tuple[int, int]]:
        sx, sy = p.get("route_x", p["wx"]), p.get("route_y", p["wy"])
        ix0, iy0 = self._to_idx(sx, sy)
        vx, vy = sx - p.get("fp_cx", sx), sy - p.get("fp_cy", sy)
        vlen = math.hypot(vx, vy)
        out_dir = (vx / vlen, vy / vlen) if vlen > 0.1 else (0.0, 1.0)

        found_pts = []
        quads_seen = set()
        for rad in range(0, 22):
            ring = []
            for dy in range(-rad, rad + 1):
                for dx in range(-rad, rad + 1):
                    if abs(dx) != rad and abs(dy) != rad:
                        continue
                    ix, iy = ix0 + dx, iy0 + dy
                    if 1 <= ix < self.nx - 1 and 1 <= iy < self.ny - 1:
                        if self.perm_block[lay, iy, ix]:
                            continue
                        po = self.pad_owner[lay, iy, ix]
                        no = self.net_owner[lay, iy, ix]
                        nh = self.net_halo[lay, iy, ix]
                        if (po == 0 or po == ncode) and (no == 0 or no == ncode) and (nh == 0 or nh == ncode):
                            gx_mm, gy_mm = self._to_mm(ix, iy)
                            if self._stub_clear(lay, sx, sy, gx_mm, gy_mm, ncode, w):
                                align = -(dx * out_dir[0] + dy * out_dir[1])
                                ring.append((rad, align, ix, iy))
            if ring:
                ring.sort()
                for item in ring:
                    _, _, ix, iy = item
                    q = (1 if ix > ix0 else (-1 if ix < ix0 else 0), 1 if iy > iy0 else (-1 if iy < iy0 else 0))
                    if q not in quads_seen or rad <= 1:
                        quads_seen.add(q)
                        found_pts.append((ix, iy))
                        if len(found_pts) >= max_seeds:
                            return found_pts
        return found_pts if found_pts else [(ix0, iy0)]

    def build_fast_cache(self):
        self._nx = self.nx
        self._ny = self.ny
        self._plane = self.nx * self.ny
        self._perm = self.perm_block.ravel().tolist()
        self._pown = self.pad_owner.ravel().tolist()
        self._nown = self.net_owner.ravel().tolist()
        self._nhal = self.net_halo.ravel().tolist()
        self._vblk = self.via_block.ravel().tolist()

    def mark_via_fast(self, vx: float, vy: float, ncode: int):
        self.mark_circle(self.via_block, vx, vy, 0.85, 1)
        self.mark_circle(self.net_owner[0], vx, vy, 0.35, ncode)
        self.mark_circle(self.net_owner[1], vx, vy, 0.35, ncode)
        self.mark_circle(self.net_halo[0], vx, vy, 0.66, ncode)
        self.mark_circle(self.net_halo[1], vx, vy, 0.66, ncode)
        if hasattr(self, "_vblk"):
            nx, ny, plane = self._nx, self._ny, self._plane
            ix0, iy0 = self._to_idx(vx - 0.9, vy - 0.9)
            ix1, iy1 = self._to_idx(vx + 0.9, vy + 0.9)
            vb, no, nh = self._vblk, self._nown, self._nhal
            for iy in range(iy0, iy1 + 1):
                base = iy * nx
                for ix in range(ix0, ix1 + 1):
                    idx = base + ix
                    vb[idx] = self.via_block[iy, ix]
                    no[idx] = int(self.net_owner[0, iy, ix])
                    no[plane + idx] = int(self.net_owner[1, iy, ix])
                    nh[idx] = int(self.net_halo[0, iy, ix])
                    nh[plane + idx] = int(self.net_halo[1, iy, ix])

    def commit_segment(self, lay: int, x1: float, y1: float, x2: float, y2: float, ncode: int):
        steps = max(1, int(math.ceil(math.hypot(x2 - x1, y2 - y1) / (self.step * 0.5))))
        has_cache = hasattr(self, "_nown")
        nx, ny = self.nx, self.ny
        base_l = lay * (nx * ny)
        vb = self._vblk if has_cache else None
        for s in range(steps + 1):
            t = s / steps
            tx = x1 + t * (x2 - x1)
            ty = y1 + t * (y2 - y1)
            ix, iy = self._to_idx(tx, ty)
            self.net_owner[lay, iy, ix] = ncode
            if has_cache:
                self._nown[base_l + iy * nx + ix] = ncode
            for oy in range(-3, 4):
                yy = iy + oy
                if 0 <= yy < ny:
                    row = yy * nx
                    for ox in range(-3, 4):
                        if ox * ox + oy * oy <= 10:
                            xx = ix + ox
                            if 0 <= xx < nx:
                                self.via_block[yy, xx] = 1
                                if has_cache:
                                    vb[row + xx] = 1
            for oy in range(-2, 3):
                yy = iy + oy
                if 0 <= yy < ny:
                    wy_g = self.y0 + yy * self.step
                    dy2 = (wy_g - ty) * (wy_g - ty)
                    row_l = base_l + yy * nx
                    for ox in range(-2, 3):
                        xx = ix + ox
                        if 0 <= xx < nx:
                            wx_g = self.x0 + xx * self.step
                            if (wx_g - tx) * (wx_g - tx) + dy2 <= 0.13:  # r <= 0.3605mm (covers off-grid stubs!)
                                cur = self.net_halo[lay, yy, xx]
                                if cur == 0:
                                    self.net_halo[lay, yy, xx] = ncode
                                    if has_cache:
                                        self._nhal[row_l + xx] = ncode
                                elif cur != ncode:
                                    self.net_halo[lay, yy, xx] = -1
                                    if has_cache:
                                        self._nhal[row_l + xx] = -1

    def route_two_points(self, p1: dict, p2: dict, ncode: int, width: float,
                         passes=((220, 40000), (10000, 180000)), max_seeds: int = 4) -> Tuple[List, List]:
        if not hasattr(self, "_perm"):
            self.build_fast_cache()
        l1_opts = [0, 1] if ("route_lay" not in p1 and "*.Cu" in p1["layers"]) else [
            p1.get("route_lay", 1 if ("B.Cu" in p1["layers"] and "F.Cu" not in p1["layers"]) else 0)
        ]
        l2_opts = [0, 1] if ("route_lay" not in p2 and "*.Cu" in p2["layers"]) else [
            p2.get("route_lay", 1 if ("B.Cu" in p2["layers"] and "F.Cu" not in p2["layers"]) else 0)
        ]
        starts = [(l1, sx, sy) for l1 in l1_opts for sx, sy in self.find_escape_multi(l1, p1, ncode, min(width, 0.16), max_seeds)]
        goals = [(l2, gx, gy) for l2 in l2_opts for gx, gy in self.find_escape_multi(l2, p2, ncode, min(width, 0.16), max_seeds)]

        nx, ny, plane = self._nx, self._ny, self._plane
        perm = self._perm
        p_own = self._pown
        n_own = self._nown
        n_hal = self._nhal
        v_blk = self._vblk

        goal_ids = {(gl * plane + gy * nx + gx) for gl, gx, gy in goals}
        ep_same_layer = {0: set(), 1: set()}
        for pl, px, py in starts + goals:
            ep_same_layer[pl].add(pl * plane + py * nx + px)
        single_goal = len(goals) == 1
        gx0, gy0 = goals[0][1], goals[0][2]

        for box, max_iters in passes:
            all_xs = [s[1] for s in starts] + [g[1] for g in goals]
            all_ys = [s[2] for s in starts] + [g[2] for g in goals]
            min_x = max(1, min(all_xs) - box)
            max_x = min(nx - 2, max(all_xs) + box)
            min_y = max(1, min(all_ys) - box)
            max_y = min(ny - 2, max(all_ys) + box)

            pq = []
            g_score = {}
            parent = {}
            start_ids = set()
            for sl, sx, sy in starts:
                sid = sl * plane + sy * nx + sx
                h0 = 1.4 * (abs(gx0 - sx) + abs(gy0 - sy) if single_goal else min(abs(g[1] - sx) + abs(g[2] - sy) for g in goals))
                heapq.heappush(pq, (h0, 0.0, sid))
                g_score[sid] = 0.0
                start_ids.add(sid)
            found = -1
            iters = 0

            while pq and iters < max_iters:
                iters += 1
                _, cost, cur = heapq.heappop(pq)
                if cur in goal_ids:
                    found = cur
                    break
                if cost > g_score.get(cur, 1e18):
                    continue
                lay = 0 if cur < plane else 1
                rem = cur - lay * plane
                cy = rem // nx
                cx = rem - cy * nx
                base_l = lay * plane
                eps = ep_same_layer[lay]

                # 4 orthogonal neighbors
                if cx < max_x:
                    nid = cur + 1
                    if not perm[nid]:
                        po = p_own[nid]
                        if po == 0 or po == ncode:
                            no = n_own[nid]
                            if no == 0 or no == ncode:
                                if nid in eps or n_hal[nid] == 0 or n_hal[nid] == ncode:
                                    sc = (1.0 if lay == 0 else 1.15) * (0.3 if no == ncode else 1.0)
                                    nc = cost + sc
                                    if nc < g_score.get(nid, 1e18):
                                        g_score[nid] = nc
                                        parent[nid] = cur
                                        nx1 = cx + 1
                                        h = 1.4 * (abs(gx0 - nx1) + abs(gy0 - cy) if single_goal else min(abs(g[1] - nx1) + abs(g[2] - cy) + (4.0 if lay != g[0] else 0.0) for g in goals))
                                        heapq.heappush(pq, (nc + h, nc, nid))
                if cx > min_x:
                    nid = cur - 1
                    if not perm[nid]:
                        po = p_own[nid]
                        if po == 0 or po == ncode:
                            no = n_own[nid]
                            if no == 0 or no == ncode:
                                if nid in eps or n_hal[nid] == 0 or n_hal[nid] == ncode:
                                    sc = (1.0 if lay == 0 else 1.15) * (0.3 if no == ncode else 1.0)
                                    nc = cost + sc
                                    if nc < g_score.get(nid, 1e18):
                                        g_score[nid] = nc
                                        parent[nid] = cur
                                        nx1 = cx - 1
                                        h = 1.4 * (abs(gx0 - nx1) + abs(gy0 - cy) if single_goal else min(abs(g[1] - nx1) + abs(g[2] - cy) + (4.0 if lay != g[0] else 0.0) for g in goals))
                                        heapq.heappush(pq, (nc + h, nc, nid))
                if cy < max_y:
                    nid = cur + nx
                    if not perm[nid]:
                        po = p_own[nid]
                        if po == 0 or po == ncode:
                            no = n_own[nid]
                            if no == 0 or no == ncode:
                                if nid in eps or n_hal[nid] == 0 or n_hal[nid] == ncode:
                                    sc = (1.15 if lay == 0 else 1.0) * (0.3 if no == ncode else 1.0)
                                    nc = cost + sc
                                    if nc < g_score.get(nid, 1e18):
                                        g_score[nid] = nc
                                        parent[nid] = cur
                                        ny1 = cy + 1
                                        h = 1.4 * (abs(gx0 - cx) + abs(gy0 - ny1) if single_goal else min(abs(g[1] - cx) + abs(g[2] - ny1) + (4.0 if lay != g[0] else 0.0) for g in goals))
                                        heapq.heappush(pq, (nc + h, nc, nid))
                if cy > min_y:
                    nid = cur - nx
                    if not perm[nid]:
                        po = p_own[nid]
                        if po == 0 or po == ncode:
                            no = n_own[nid]
                            if no == 0 or no == ncode:
                                if nid in eps or n_hal[nid] == 0 or n_hal[nid] == ncode:
                                    sc = (1.15 if lay == 0 else 1.0) * (0.3 if no == ncode else 1.0)
                                    nc = cost + sc
                                    if nc < g_score.get(nid, 1e18):
                                        g_score[nid] = nc
                                        parent[nid] = cur
                                        ny1 = cy - 1
                                        h = 1.4 * (abs(gx0 - cx) + abs(gy0 - ny1) if single_goal else min(abs(g[1] - cx) + abs(g[2] - ny1) + (4.0 if lay != g[0] else 0.0) for g in goals))
                                        heapq.heappush(pq, (nc + h, nc, nid))

                # Via transition: enforce 3-cell clearance (ox^2+oy^2 <= 10) on BOTH layers
                olay = 1 - lay
                obas = olay * plane
                cy_nx = cy * nx + cx
                onid = obas + cy_nx
                if not v_blk[cy_nx] and not perm[onid]:
                    if (p_own[onid] == 0 or p_own[onid] == ncode) and (n_own[onid] == 0 or n_own[onid] == ncode) and (n_hal[onid] == 0 or n_hal[onid] == ncode):
                        via_clear = True
                        y0v = 0 if cy < 3 else cy - 3
                        y1v = ny - 1 if cy + 3 >= ny else cy + 3
                        x0v = 0 if cx < 3 else cx - 3
                        x1v = nx - 1 if cx + 3 >= nx else cx + 3
                        for yy in range(y0v, y1v + 1):
                            dy2 = (yy - cy) * (yy - cy)
                            r_off = yy * nx
                            for xx in range(x0v, x1v + 1):
                                if dy2 + (xx - cx) * (xx - cx) > 10:
                                    continue
                                c0 = r_off + xx
                                c1 = plane + c0
                                if ((n_own[c0] != 0 and n_own[c0] != ncode) or
                                    (n_own[c1] != 0 and n_own[c1] != ncode) or
                                    (p_own[obas + c0] != 0 and p_own[obas + c0] != ncode)):
                                    via_clear = False
                                    break
                            if not via_clear:
                                break
                        if via_clear:
                            nc = cost + 12.0
                            if nc < g_score.get(onid, 1e18):
                                g_score[onid] = nc
                                parent[onid] = cur
                                h = 1.4 * (abs(gx0 - cx) + abs(gy0 - cy) if single_goal else min(abs(g[1] - cx) + abs(g[2] - cy) for g in goals))
                                heapq.heappush(pq, (nc + h, nc, onid))

            if found != -1:
                path = []
                c = found
                while c not in start_ids:
                    cl = 0 if c < plane else 1
                    rem = c - cl * plane
                    cy_p = rem // nx
                    path.append((cl, rem - cy_p * nx, cy_p))
                    c = parent[c]
                cl = 0 if c < plane else 1
                rem = c - cl * plane
                cy_p = rem // nx
                path.append((cl, rem - cy_p * nx, cy_p))
                path.reverse()
                return self._commit_path(path, p1, p2, ncode, width)

        return [], []

    def _commit_path(self, path, p1: dict, p2: dict, ncode: int, width: float) -> Tuple[List, List]:
        l1, sx, sy = path[0]
        l2, gx, gy = path[-1]
        segs = []
        vias = []
        sx_mm, sy_mm = self._to_mm(sx, sy)
        p1x, p1y = p1.get("route_x", p1["wx"]), p1.get("route_y", p1["wy"])
        if math.hypot(sx_mm - p1x, sy_mm - p1y) > 0.01:
            segs.append(("F.Cu" if l1 == 0 else "B.Cu", p1x, p1y, sx_mm, sy_mm, min(width, 0.16)))

        run_start = path[0]
        run_dir = None
        for k in range(1, len(path)):
            pl, px, py = path[k - 1]
            cl, cx, cy = path[k]
            if cl != pl:
                if (px, py) != (run_start[1], run_start[2]):
                    ax, ay = self._to_mm(run_start[1], run_start[2])
                    bx, by = self._to_mm(px, py)
                    segs.append(("F.Cu" if pl == 0 else "B.Cu", ax, ay, bx, by, width))
                vx, vy = self._to_mm(cx, cy)
                vias.append((vx, vy, ncode))
                self.mark_via_fast(vx, vy, ncode)
                run_start = path[k]
                run_dir = None
            else:
                d = (cx - px, cy - py)
                if run_dir is None:
                    run_dir = d
                elif d != run_dir:
                    ax, ay = self._to_mm(run_start[1], run_start[2])
                    bx, by = self._to_mm(px, py)
                    segs.append(("F.Cu" if pl == 0 else "B.Cu", ax, ay, bx, by, width))
                    run_start = path[k - 1]
                    run_dir = d

        last_l, last_x, last_y = path[-1]
        if (last_x, last_y) != (run_start[1], run_start[2]):
            ax, ay = self._to_mm(run_start[1], run_start[2])
            bx, by = self._to_mm(last_x, last_y)
            segs.append(("F.Cu" if last_l == 0 else "B.Cu", ax, ay, bx, by, width))

        gx_mm, gy_mm = self._to_mm(gx, gy)
        p2x, p2y = p2.get("route_x", p2["wx"]), p2.get("route_y", p2["wy"])
        if math.hypot(p2x - gx_mm, p2y - gy_mm) > 0.01:
            segs.append(("F.Cu" if l2 == 0 else "B.Cu", gx_mm, gy_mm, p2x, p2y, min(width, 0.16)))

        for lay_name, x1s, y1s, x2s, y2s, _w in segs:
            self.commit_segment(0 if lay_name == "F.Cu" else 1, x1s, y1s, x2s, y2s, ncode)
        return segs, vias

    def _can_via(self, lay: int, cx: int, cy: int, ncode: int) -> bool:
        nx, ny, plane = self._nx, self._ny, self._plane
        olay = 1 - lay
        cy_nx = cy * nx + cx
        if self._vblk[cy_nx]:
            return False
        onid = olay * plane + cy_nx
        if self._perm[onid] or (self._pown[onid] not in (0, ncode)) or (self._nown[onid] not in (0, ncode)) or (self._nhal[onid] not in (0, ncode)):
            return False
        for yy in range(max(0, cy - 3), min(ny, cy + 4)):
            dy2 = (yy - cy) * (yy - cy)
            r_off = yy * nx
            for xx in range(max(0, cx - 3), min(nx, cx + 4)):
                if dy2 + (xx - cx) * (xx - cx) <= 10:
                    c0 = r_off + xx
                    if (self._nown[c0] not in (0, ncode)) or (self._nown[plane + c0] not in (0, ncode)) or (self._pown[olay * plane + c0] not in (0, ncode)):
                        return False
        return True

    def route_bidir_bfs(self, p1: dict, p2: dict, ncode: int, width: float, max_nodes: int = 250000) -> Tuple[List, List]:
        from collections import deque
        if not hasattr(self, "_perm"):
            self.build_fast_cache()
        l1_opts = [0, 1] if ("route_lay" not in p1 and "*.Cu" in p1["layers"]) else [
            p1.get("route_lay", 1 if ("B.Cu" in p1["layers"] and "F.Cu" not in p1["layers"]) else 0)
        ]
        l2_opts = [0, 1] if ("route_lay" not in p2 and "*.Cu" in p2["layers"]) else [
            p2.get("route_lay", 1 if ("B.Cu" in p2["layers"] and "F.Cu" not in p2["layers"]) else 0)
        ]
        starts = [(l1, sx, sy) for l1 in l1_opts for sx, sy in self.find_escape_multi(l1, p1, ncode, min(width, 0.16), 8)]
        goals = [(l2, gx, gy) for l2 in l2_opts for gx, gy in self.find_escape_multi(l2, p2, ncode, min(width, 0.16), 8)]
        nx, ny, plane = self._nx, self._ny, self._plane
        perm, p_own, n_own, n_hal = self._perm, self._pown, self._nown, self._nhal

        s_ids = [sl * plane + sy * nx + sx for sl, sx, sy in starts]
        g_ids = [gl * plane + gy * nx + gx for gl, gx, gy in goals]
        ep_set = set(s_ids) | set(g_ids)
        vis_f = {sid: -1 for sid in s_ids}
        vis_b = {gid: -1 for gid in g_ids}
        qf = deque(s_ids)
        qb = deque(g_ids)
        meet = -1
        exp = 0
        while qf and qb and exp < max_nodes:
            if len(qf) <= len(qb):
                cur = qf.popleft()
                v_self, v_other, q_cur = vis_f, vis_b, qf
            else:
                cur = qb.popleft()
                v_self, v_other, q_cur = vis_b, vis_f, qb
            exp += 1
            lay = 0 if cur < plane else 1
            rem = cur - lay * plane
            cy = rem // nx
            cx = rem - cy * nx
            nbs = []
            if cx + 1 < nx - 1: nbs.append(cur + 1)
            if cx > 1: nbs.append(cur - 1)
            if cy + 1 < ny - 1: nbs.append(cur + nx)
            if cy > 1: nbs.append(cur - nx)
            if self._can_via(lay, cx, cy, ncode):
                nbs.append((1 - lay) * plane + cy * nx + cx)
            for nid in nbs:
                if nid in v_self or perm[nid]:
                    continue
                if p_own[nid] not in (0, ncode) or n_own[nid] not in (0, ncode):
                    continue
                if nid not in ep_set and n_hal[nid] not in (0, ncode):
                    continue
                v_self[nid] = cur
                if nid in v_other:
                    meet = nid
                    break
                q_cur.append(nid)
            if meet != -1:
                break

        if meet == -1:
            return [], []
        # Reconstruct path p1 -> meet -> p2
        left = []
        c = meet
        while c != -1:
            cl = 0 if c < plane else 1
            rem = c - cl * plane
            cy_p = rem // nx
            left.append((cl, rem - cy_p * nx, cy_p))
            c = vis_f[c]
        left.reverse()
        right = []
        c = vis_b[meet]
        while c != -1:
            cl = 0 if c < plane else 1
            rem = c - cl * plane
            cy_p = rem // nx
            right.append((cl, rem - cy_p * nx, cy_p))
            c = vis_b[c]
        return self._commit_path(left + right, p1, p2, ncode, width)

    def route_to_gnd_pour(self, p1: dict, vis_l, gnd_code: int) -> Tuple[List, List]:
        from collections import deque
        if not hasattr(self, "_perm"):
            self.build_fast_cache()
        l1 = 1 if ("B.Cu" in p1["layers"] and "F.Cu" not in p1["layers"]) else 0
        seeds = [(l1, sx, sy) for sx, sy in self.find_escape_multi(l1, p1, gnd_code, 0.16, 8)]
        nx, ny, plane = self._nx, self._ny, self._plane
        perm, p_own, n_own, n_hal = self._perm, self._pown, self._nown, self._nhal
        s_ids = [sl * plane + sy * nx + sx for sl, sx, sy in seeds]
        par = {sid: -1 for sid in s_ids}
        q = deque(s_ids)
        found = -1
        exp = 0
        while q and exp < 120000:
            cur = q.popleft()
            exp += 1
            lay = 0 if cur < plane else 1
            rem = cur - lay * plane
            cy = rem // nx
            cx = rem - cy * nx
            if vis_l[lay][cy][cx]:
                found = cur
                break
            nbs = []
            if cx + 1 < nx - 1: nbs.append(cur + 1)
            if cx > 1: nbs.append(cur - 1)
            if cy + 1 < ny - 1: nbs.append(cur + nx)
            if cy > 1: nbs.append(cur - nx)
            if self._can_via(lay, cx, cy, gnd_code):
                nbs.append((1 - lay) * plane + cy * nx + cx)
            for nid in nbs:
                if nid in par or perm[nid]:
                    continue
                if p_own[nid] not in (0, gnd_code) or n_own[nid] not in (0, gnd_code):
                    continue
                if nid not in s_ids and n_hal[nid] not in (0, gnd_code):
                    continue
                par[nid] = cur
                q.append(nid)
        if found == -1:
            return [], []
        path = []
        c = found
        while c != -1:
            cl = 0 if c < plane else 1
            rem = c - cl * plane
            cy_p = rem // nx
            path.append((cl, rem - cy_p * nx, cy_p))
            c = par[c]
        path.reverse()
        fx_mm, fy_mm = self._to_mm(path[-1][1], path[-1][2])
        return self._commit_path(path, p1, {"wx": fx_mm, "wy": fy_mm}, gnd_code, 0.22)

# ---------------------------------------------------------------------------
# 5. Build Complete .kicad_pcb
# ---------------------------------------------------------------------------
def gsnap(v: float) -> float:
    return round(round(v * 5.0) * 0.2, 4)

def main():
    comps, nets, pad_to_net = load_netlist()
    placements = build_placement()

    fp_sexprs = []
    all_pads = []
    all_cutouts = []
    all_keepouts = []

    for ref, x, y, ang, side, board_only, fp_override in placements:
        if board_only:
            fp_id, val, spath = fp_override, "M2", ""
        else:
            c = comps[ref]
            fp_id, val, spath = c["footprint"], c["value"], c["path"]
        f_txt, w_pads, cuts, kos = transform_fp_for_pcb(
            fp_id, ref, val, x, y, ang, side, spath, pad_to_net, board_only=board_only
        )
        fp_sexprs.append(f_txt)
        all_pads.extend(w_pads)
        all_cutouts.extend(cuts)
        all_keepouts.extend(kos)

    print(f"Placed {len(fp_sexprs)} footprints, {len(all_pads)} pads.", flush=True)

    router = PCBGridRouter(BOARD_X0, BOARD_Y0, BOARD_X1, BOARD_Y1, step=0.20)
    router.register_pads_and_holes(all_pads, all_cutouts, all_keepouts)

    all_segs = []
    all_vias = []

    # Pre-connect RN1..RN18 common +3V3 pins (5 -> 8), bridge U<->RN directly, and drop staggered F.Cu vias for KEY_1..68!
    p_by_ref = {}
    for p in all_pads:
        p_by_ref.setdefault((p["ref"], p["num"]), []).append(p)
    v33_code = next(c for c, n in nets.items() if n["name"] == "+3V3")
    fp_info = {ref: (x, y, ang) for ref, x, y, ang, *_ in placements}

    # Pre-connect U3 (AMS1117-3.3) pin 2 (left) & tab (right) on +3V3
    u3_p2s = p_by_ref[("U3", "2")]
    if len(u3_p2s) == 2:
        pa, pb = sorted(u3_p2s, key=lambda p: (p["wx"], p["wy"]))
        all_segs.append((v33_code, "B.Cu", pa["wx"], pa["wy"], pb["wx"], pb["wy"], 0.25))
        router.commit_segment(1, pa["wx"], pa["wy"], pb["wx"], pb["wy"], v33_code)

    prewired_nets = set()
    # Pre-fanout USB-C J1 0.50mm pitch pins smoothly outward with F.Cu bridges (zero B.Cu crossings!)
    j1_a4 = p_by_ref[("J1", "A4")][0]
    j1_a9 = p_by_ref[("J1", "A9")][0]
    vbus_c = j1_a4["net_code"]
    for p_v, vx_v in ((j1_a4, 116.8), (j1_a9, 123.2)):
        for ax, ay, bx2, by2 in [(p_v["wx"], p_v["wy"], p_v["wx"], 23.6), (p_v["wx"], 23.6, vx_v, 24.4)]:
            all_segs.append((vbus_c, "B.Cu", ax, ay, bx2, by2, 0.20))
            router.commit_segment(1, ax, ay, bx2, by2, vbus_c)
        all_vias.append((vx_v, 24.4, vbus_c))
        router.mark_via_fast(vx_v, 24.4, vbus_c)
    all_segs.append((vbus_c, "F.Cu", 116.8, 24.4, 123.2, 24.4, 0.22))
    router.commit_segment(0, 116.8, 24.4, 123.2, 24.4, vbus_c)
    j1_a4["route_x"], j1_a4["route_y"], j1_a4["route_lay"] = 116.8, 24.4, 0
    for dup_n in ("B9", "A9", "B4"):
        for dp in p_by_ref[("J1", dup_n)]:
            prewired_nets.add((vbus_c, "J1", dup_n))

    j1_b7 = p_by_ref[("J1", "B7")][0]
    j1_a7 = p_by_ref[("J1", "A7")][0]
    dm_c = j1_b7["net_code"]
    for p_d, vx_d in ((j1_b7, 118.8), (j1_a7, 120.6)):
        for ax, ay, bx2, by2 in [(p_d["wx"], p_d["wy"], p_d["wx"], 23.6), (p_d["wx"], 23.6, vx_d, 25.4)]:
            all_segs.append((dm_c, "B.Cu", ax, ay, bx2, by2, 0.16))
            router.commit_segment(1, ax, ay, bx2, by2, dm_c)
        all_vias.append((vx_d, 25.4, dm_c))
        router.mark_via_fast(vx_d, 25.4, dm_c)
    all_segs.append((dm_c, "F.Cu", 118.8, 25.4, 120.6, 25.4, 0.18))
    router.commit_segment(0, 118.8, 25.4, 120.6, 25.4, dm_c)
    j1_b7["route_x"], j1_b7["route_y"], j1_b7["route_lay"] = 120.6, 25.4, 0
    prewired_nets.add((dm_c, "J1", "A7"))

    j1_a6 = p_by_ref[("J1", "A6")][0]
    j1_b6 = p_by_ref[("J1", "B6")][0]
    dp_c = j1_a6["net_code"]
    for ax, ay, bx2, by2 in [
        (j1_a6["wx"], j1_a6["wy"], 119.8, 26.4),
        (j1_b6["wx"], j1_b6["wy"], j1_b6["wx"], 23.4),
        (j1_b6["wx"], 23.4, 121.4, 24.0),
        (121.4, 24.0, 121.4, 26.4),
        (119.8, 26.4, 121.4, 26.4),
    ]:
        all_segs.append((dp_c, "B.Cu", ax, ay, bx2, by2, 0.16))
        router.commit_segment(1, ax, ay, bx2, by2, dp_c)
    j1_a6["route_x"], j1_a6["route_y"] = 121.4, 26.4
    prewired_nets.add((dp_c, "J1", "B6"))

    for cc_num, cc_x, cc_y in (("A5", 118.0, 24.6), ("B5", 122.2, 24.8)):
        p_cc = p_by_ref[("J1", cc_num)][0]
        for ax, ay, bx2, by2 in [(p_cc["wx"], p_cc["wy"], p_cc["wx"], 23.6), (p_cc["wx"], 23.6, cc_x, cc_y)]:
            all_segs.append((p_cc["net_code"], "B.Cu", ax, ay, bx2, by2, 0.16))
            router.commit_segment(1, ax, ay, bx2, by2, p_cc["net_code"])
        p_cc["route_x"], p_cc["route_y"] = cc_x, cc_y

    # Pre-fanout +3V3 around U1 (U1.2, C7.1, C8.1, R5.1, R6.2 -> all on RIGHT side of U1!)
    u1_p2 = p_by_ref[("U1", "2")][0]
    c7_p1 = p_by_ref[("C7", "1")][0]
    c8_p1 = p_by_ref[("C8", "1")][0]
    r5_p1 = p_by_ref[("R5", "1")][0]
    r6_p2 = p_by_ref[("R6", "2")][0]
    u1_vx, u1_vy = 168.4, 23.4
    c8_vx, c8_vy = 168.4, 27.4
    for ax, ay, bx2, by2, lay_i in [
        (u1_p2["wx"], u1_p2["wy"], 164.8, 23.6, 1),
        (164.8, 23.6, c7_p1["wx"], c7_p1["wy"], 1),
        (c7_p1["wx"], c7_p1["wy"], u1_vx, u1_vy, 1),
        (c8_p1["wx"], c8_p1["wy"], c8_vx, c8_vy, 1),
        (u1_vx, u1_vy, c8_vx, c8_vy, 0),
    ]:
        if math.hypot(bx2 - ax, by2 - ay) > 0.005:
            all_segs.append((v33_code, "F.Cu" if lay_i == 0 else "B.Cu", ax, ay, bx2, by2, 0.22))
            router.commit_segment(lay_i, ax, ay, bx2, by2, v33_code)
    for vx_c, vy_c, p_target in [
        (u1_vx, u1_vy, u1_p2),
        (c8_vx, c8_vy, c8_p1),
        (gsnap(r5_p1["wx"] + 1.8), gsnap(r5_p1["wy"]), r5_p1),
        (gsnap(r6_p2["wx"] + 1.8), gsnap(r6_p2["wy"]), r6_p2),
    ]:
        if p_target in (r5_p1, r6_p2):
            all_segs.append((v33_code, "B.Cu", p_target["wx"], p_target["wy"], vx_c, vy_c, 0.22))
            router.commit_segment(1, p_target["wx"], p_target["wy"], vx_c, vy_c, v33_code)
        all_vias.append((vx_c, vy_c, v33_code))
        router.mark_via_fast(vx_c, vy_c, v33_code)
        p_target["route_x"], p_target["route_y"], p_target["route_lay"] = vx_c, vy_c, 0
    prewired_nets.add((v33_code, "C7", "1"))
    prewired_nets.add((v33_code, "C8", "1"))  # already tied to U1.2 via on F.Cu!

    # Ground C8.2 cleanly to the right of C8.1 F.Cu bus at (169.8, 25.6)
    gnd_code = next((c for c, n in nets.items() if n["name"] == "GND"), 1)
    c8_p2 = p_by_ref[("C8", "2")][0]
    all_segs.append((gnd_code, "B.Cu", c8_p2["wx"], c8_p2["wy"], 169.8, 25.6, 0.22))
    router.commit_segment(1, c8_p2["wx"], c8_p2["wy"], 169.8, 25.6, gnd_code)
    all_vias.append((169.8, 25.6, gnd_code))
    router.mark_via_fast(169.8, 25.6, gnd_code)

    # Pre-bridge C2.1<->C3.1 (+5V) & C4.1<->C5.1<->U3.2 (+3V3) with clean F.Cu vias
    v5_code = next(c for c, n in nets.items() if n["name"] == "+5V")
    c2_p1 = p_by_ref[("C2", "1")][0]
    c3_p1 = p_by_ref[("C3", "1")][0]
    for ax, ay, bx2, by2 in [
        (c2_p1["wx"], c2_p1["wy"], 94.6, 21.8),
        (94.6, 21.8, 94.6, 25.8),
        (94.6, 25.8, c3_p1["wx"], c3_p1["wy"]),
    ]:
        all_segs.append((v5_code, "B.Cu", ax, ay, bx2, by2, 0.22))
        router.commit_segment(1, ax, ay, bx2, by2, v5_code)
    all_vias.append((94.6, 21.8, v5_code))
    router.mark_via_fast(94.6, 21.8, v5_code)
    c2_p1["route_x"], c2_p1["route_y"], c2_p1["route_lay"] = 94.6, 21.8, 0
    prewired_nets.add((v5_code, "C3", "1"))

    c4_p1 = p_by_ref[("C4", "1")][0]
    c5_p1 = p_by_ref[("C5", "1")][0]
    u3_pb = sorted(u3_p2s, key=lambda p: (p["wx"], p["wy"]))[-1]
    u3_bx = gsnap(u3_pb["wx"] + 4.0)
    for ax, ay, bx2, by2 in [
        (u3_pb["wx"], u3_pb["wy"], u3_bx, gsnap(u3_pb["wy"])),
        (u3_bx, gsnap(u3_pb["wy"]), u3_bx, 31.8),
        (u3_bx, 31.8, 106.4, 31.8),
        (106.4, 31.8, c4_p1["wx"], c4_p1["wy"]),
        (c4_p1["wx"], c4_p1["wy"], c5_p1["wx"], c5_p1["wy"]),
    ]:
        all_segs.append((v33_code, "B.Cu", ax, ay, bx2, by2, 0.22))
        router.commit_segment(1, ax, ay, bx2, by2, v33_code)
    all_vias.append((106.4, 31.8, v33_code))
    router.mark_via_fast(106.4, 31.8, v33_code)
    for p_u3 in u3_p2s:
        p_u3["route_x"], p_u3["route_y"], p_u3["route_lay"] = 106.4, 31.8, 0
    prewired_nets.add((v33_code, "C4", "1"))
    prewired_nets.add((v33_code, "C5", "1"))

    for i in range(1, 19):
        rn_ref = f"RN{i}"
        p5 = p_by_ref[(rn_ref, "5")][0]
        p8 = p_by_ref[(rn_ref, "8")][0]
        if math.hypot(p8["wx"] - p5["wx"], p8["wy"] - p5["wy"]) > 0.005:
            all_segs.append((v33_code, "B.Cu", p5["wx"], p5["wy"], p8["wx"], p8["wy"], 0.25))
            router.commit_segment(1, p5["wx"], p5["wy"], p8["wx"], p8["wy"], v33_code)
        rn_x, rn_y, _ = fp_info[rn_ref]
        fx = gsnap(p5["wx"] + (1.4 if p5["wx"] >= rn_x else -1.4))
        fy = gsnap(p5["wy"])
        all_segs.append((v33_code, "B.Cu", p5["wx"], p5["wy"], fx, fy, 0.22))
        router.commit_segment(1, p5["wx"], p5["wy"], fx, fy, v33_code)
        p5["route_x"], p5["route_y"] = fx, fy
        ix, iy = router._to_idx(fx, fy)
        if (2 <= ix < router.nx - 2 and 2 <= iy < router.ny - 2 and
            not router.via_block[iy, ix] and not router.perm_block[0, iy, ix] and
            router.pad_owner[0, iy, ix] in (0, v33_code) and
            router.net_halo[0, iy, ix] in (0, v33_code) and
            router.net_owner[0, iy, ix] in (0, v33_code)):
            all_vias.append((fx, fy, v33_code))
            router.mark_via_fast(fx, fy, v33_code)
            p5["route_lay"] = 0

    # Pre-fanout U2.4<->R4.1, U2.6<->R3.1, and U2.5 (+5V) to F.Cu via
    for u_pin, r_ref, r_y in [("4", "R4", 28.5), ("6", "R3", 31.5)]:
        pu2 = p_by_ref[("U2", u_pin)][0]
        prx = p_by_ref[(r_ref, "1")][0]
        nc_u = pu2["net_code"]
        pts_u = [(pu2["wx"], pu2["wy"]), (123.6, r_y), (prx["wx"], prx["wy"])]
        for (ax, ay), (bx, by) in zip(pts_u, pts_u[1:]):
            all_segs.append((nc_u, "B.Cu", ax, ay, bx, by, 0.16))
            router.commit_segment(1, ax, ay, bx, by, nc_u)
        prewired_nets.add((nc_u, r_ref, "1"))
    u2_p5 = p_by_ref[("U2", "5")][0]
    u2_vx, u2_vy = 122.4, 29.6
    if router._stub_clear(1, u2_p5["wx"], u2_p5["wy"], u2_vx, u2_vy, v5_code, 0.22):
        all_segs.append((v5_code, "B.Cu", u2_p5["wx"], u2_p5["wy"], u2_vx, u2_vy, 0.22))
        router.commit_segment(1, u2_p5["wx"], u2_p5["wy"], u2_vx, u2_vy, v5_code)
        all_vias.append((u2_vx, u2_vy, v5_code))
        router.mark_via_fast(u2_vx, u2_vy, v5_code)
        u2_p5["route_x"], u2_p5["route_y"], u2_p5["route_lay"] = u2_vx, u2_vy, 0

    # Pre-fanout D101..D168 (+5V pad 3 at +0.75 SOUTH!) & C1.1 (+5V) to F.Cu vias cleanly away from DOUT (-0.75)
    v5_code = next(c for c, n in nets.items() if n["name"] == "+5V")
    c1_p1 = p_by_ref[("C1", "1")][0]
    c1_vx, c1_vy = gsnap(c1_p1["wx"]), gsnap(c1_p1["wy"] + 1.8)
    if router._stub_clear(1, c1_p1["wx"], c1_p1["wy"], c1_vx, c1_vy, v5_code, 0.22):
        all_segs.append((v5_code, "B.Cu", c1_p1["wx"], c1_p1["wy"], c1_vx, c1_vy, 0.22))
        router.commit_segment(1, c1_p1["wx"], c1_p1["wy"], c1_vx, c1_vy, v5_code)
        all_vias.append((c1_vx, c1_vy, v5_code))
        router.mark_via_fast(c1_vx, c1_vy, v5_code)
        c1_p1["route_x"], c1_p1["route_y"], c1_p1["route_lay"] = c1_vx, c1_vy, 0

    led_vias = 0
    for d_idx in range(101, 169):
        dref = f"D{d_idx}"
        p3 = p_by_ref[(dref, "3")][0]
        dx_c, dy_c, d_ang = fp_info[dref]
        placed_via = False
        for rx_off in (1.2, 1.5, 1.8, 0.9):
            for ry_off in (0.0, 0.4, 0.8):
                ox, oy = rot_point(2.725 + rx_off, 0.75 + ry_off, d_ang)
                vx, vy = gsnap(dx_c + ox), gsnap(dy_c + oy)
                ix, iy = router._to_idx(vx, vy)
                if not (2 <= ix < router.nx - 2 and 2 <= iy < router.ny - 2):
                    continue
                if router.via_block[iy, ix] or router.perm_block[0, iy, ix] or router.perm_block[1, iy, ix]:
                    continue
                if (router.pad_owner[0, iy, ix] not in (0, v5_code) or
                    router.pad_owner[1, iy, ix] not in (0, v5_code) or
                    router.net_halo[0, iy, ix] not in (0, v5_code) or
                    router.net_halo[1, iy, ix] not in (0, v5_code)):
                    continue
                if router._stub_clear(1, p3["wx"], p3["wy"], vx, vy, v5_code, 0.22):
                    all_segs.append((v5_code, "B.Cu", p3["wx"], p3["wy"], vx, vy, 0.22))
                    router.commit_segment(1, p3["wx"], p3["wy"], vx, vy, v5_code)
                    all_vias.append((vx, vy, v5_code))
                    router.mark_via_fast(vx, vy, v5_code)
                    p3["route_x"], p3["route_y"], p3["route_lay"] = vx, vy, 0
                    placed_via = True
                    led_vias += 1
                    break
            if placed_via:
                break
    for c_idx in range(201, 219):
        p_c5 = p_by_ref[(f"C{c_idx}", "1")][0]
        for rad_mm in (1.0, 1.3, 1.6, 2.0):
            placed_cv = False
            for ang_i in range(16):
                ang_v = ang_i * math.pi / 8.0
                vx = gsnap(p_c5["wx"] + rad_mm * math.cos(ang_v))
                vy = gsnap(p_c5["wy"] + rad_mm * math.sin(ang_v))
                ix, iy = router._to_idx(vx, vy)
                if not (2 <= ix < router.nx - 2 and 2 <= iy < router.ny - 2):
                    continue
                if router.via_block[iy, ix] or router.perm_block[0, iy, ix] or router.perm_block[1, iy, ix]:
                    continue
                if (router.pad_owner[0, iy, ix] not in (0, v5_code) or
                    router.pad_owner[1, iy, ix] not in (0, v5_code) or
                    router.net_halo[0, iy, ix] not in (0, v5_code) or
                    router.net_halo[1, iy, ix] not in (0, v5_code)):
                    continue
                if router._stub_clear(1, p_c5["wx"], p_c5["wy"], vx, vy, v5_code, 0.22):
                    all_segs.append((v5_code, "B.Cu", p_c5["wx"], p_c5["wy"], vx, vy, 0.22))
                    router.commit_segment(1, p_c5["wx"], p_c5["wy"], vx, vy, v5_code)
                    all_vias.append((vx, vy, v5_code))
                    router.mark_via_fast(vx, vy, v5_code)
                    p_c5["route_x"], p_c5["route_y"], p_c5["route_lay"] = vx, vy, 0
                    placed_cv = True
                    break
            if placed_cv:
                break
    print(f"Pre-fanned {led_vias}/68 LED +5V pads to F.Cu vias.", flush=True)

    # Wire each U11..U19 directly to RN_A (D0..D3) & RN_B (D4..D7) horizontally with ZERO crossings + clean T-stub F.Cu vias!
    for sr_idx in range(9):
        uref = f"U{11 + sr_idx}"
        rn_a = f"RN{sr_idx*2 + 1}"
        rn_b = f"RN{sr_idx*2 + 2}"
        ux, uy, _ = fp_info[uref]
        # Each track stays straight on its own row y_row (-1.2, -0.4, +0.4, +1.2); outer tracks T-stub to y=+-3.6!
        bridges = [
            ("11", rn_a, "4",  7.4, -3.6),
            ("12", rn_a, "3",  8.8, -0.4),
            ("13", rn_a, "2",  5.6, +0.4),
            ("14", rn_a, "1",  7.4, +3.6),
            ("6",  rn_b, "1", -7.4, -3.6),
            ("5",  rn_b, "2", -8.8, -0.4),
            ("4",  rn_b, "3", -5.6, +0.4),
            ("3",  rn_b, "4", -7.4, +3.6),
        ]
        for u_pin, rn_ref, rn_pin, vx_off, vy_off in bridges:
            pu = p_by_ref[(uref, u_pin)][0]
            pr = p_by_ref[(rn_ref, rn_pin)][0]
            nc = pu["net_code"]
            assert nc == pr["net_code"], f"Net mismatch {uref}.{u_pin} vs {rn_ref}.{rn_pin}"
            vx = gsnap(ux + vx_off)
            vy = gsnap(uy + vy_off)
            y_row = gsnap(pr["wy"])
            x_elbow = gsnap(ux + (4.2 if vx_off > 0 else -4.2))
            # Straight non-crossing bus from U pin -> x_elbow -> RN pin at y_row
            pts = [(pu["wx"], pu["wy"]), (x_elbow, y_row), (pr["wx"], y_row)]
            for (ax, ay), (bx, by) in zip(pts, pts[1:]):
                if math.hypot(bx - ax, by - ay) > 0.005:
                    all_segs.append((nc, "B.Cu", ax, ay, bx, by, 0.16))
                    router.commit_segment(1, ax, ay, bx, by, nc)
            if "SR_UNUSED" not in pu["net_name"]:
                if abs(vy - y_row) > 0.05:
                    all_segs.append((nc, "B.Cu", vx, y_row, vx, vy, 0.16))
                    router.commit_segment(1, vx, y_row, vx, vy, nc)
                all_vias.append((vx, vy, nc))
                router.mark_via_fast(vx, vy, nc)
                pu["route_x"], pu["route_y"], pu["route_lay"] = vx, vy, 0
                pr["route_x"], pr["route_y"], pr["route_lay"] = vx, vy, 0
            prewired_nets.add((nc, uref, u_pin))
            prewired_nets.add((nc, rn_ref, rn_pin))

        # Ground U1x Pin 8 & Pin 15 internally inside empty TSSOP-16 belly (ux, uy)!
        p8_g = p_by_ref[(uref, "8")][0]
        p15_g = p_by_ref[(uref, "15")][0]
        ux_c, uy_c = gsnap(ux), gsnap(uy)
        for ax, ay, bx2, by2 in [
            (p8_g["wx"], p8_g["wy"], ux_c, gsnap(p8_g["wy"])),
            (ux_c, gsnap(p8_g["wy"]), ux_c, uy_c),
            (p15_g["wx"], p15_g["wy"], ux_c, gsnap(p15_g["wy"])),
            (ux_c, gsnap(p15_g["wy"]), ux_c, uy_c),
        ]:
            if math.hypot(bx2 - ax, by2 - ay) > 0.005:
                all_segs.append((gnd_code, "B.Cu", ax, ay, bx2, by2, 0.20))
                router.commit_segment(1, ax, ay, bx2, by2, gnd_code)
        all_vias.append((ux_c, uy_c, gnd_code))
        router.mark_via_fast(ux_c, uy_c, gnd_code)

        # Short horizontal exit stubs for 1,2,9,10 + F.Cu vias on 1 (/SR_PL) & 2 (/SR_CLK); push Pin 16 (+3V3) South!
        for pnum_i, lx1 in [(1, -3.8), (2, -4.2), (9, 3.8), (10, 4.2)]:
            p = p_by_ref[(uref, str(pnum_i))][0]
            if p["net_code"] <= 0 or p["net_name"] == "GND":
                continue
            x1s, y1s = gsnap(ux + lx1), gsnap(p["wy"])
            if math.hypot(x1s - p["wx"], y1s - p["wy"]) > 0.005:
                all_segs.append((p["net_code"], "B.Cu", p["wx"], p["wy"], x1s, y1s, 0.16))
                router.commit_segment(1, p["wx"], p["wy"], x1s, y1s, p["net_code"])
            p["route_x"], p["route_y"] = x1s, y1s
            if pnum_i in (1, 2):
                cand_v = [(-3.6, 3.8), (-4.4, 3.4), (-3.8, 2.2)] if pnum_i == 1 else [(-4.4, 1.8), (-4.0, 1.6), (-4.8, 2.0)]
                nc_s = p["net_code"]
                for vx_o, vy_o in cand_v:
                    tvx, tvy = gsnap(ux + vx_o), gsnap(uy + vy_o)
                    ixs, iys = router._to_idx(tvx, tvy)
                    if (2 <= ixs < router.nx - 2 and 2 <= iys < router.ny - 2 and
                        not router.via_block[iys, ixs] and not router.perm_block[0, iys, ixs] and
                        router.pad_owner[0, iys, ixs] in (0, nc_s) and
                        router.net_halo[0, iys, ixs] in (0, nc_s) and
                        router.net_owner[0, iys, ixs] in (0, nc_s) and
                        router._stub_clear(1, x1s, y1s, tvx, tvy, nc_s, 0.16)):
                        if math.hypot(tvx - x1s, tvy - y1s) > 0.01:
                            all_segs.append((nc_s, "B.Cu", x1s, y1s, tvx, tvy, 0.16))
                            router.commit_segment(1, x1s, y1s, tvx, tvy, nc_s)
                        all_vias.append((tvx, tvy, nc_s))
                        router.mark_via_fast(tvx, tvy, nc_s)
                        p["route_x"], p["route_y"], p["route_lay"] = tvx, tvy, 0
                        break
        p16 = p_by_ref[(uref, "16")][0]
        x16, y16 = gsnap(p16["wx"]), gsnap(uy + 4.0)
        if router._stub_clear(1, p16["wx"], p16["wy"], x16, y16, p16["net_code"], 0.22):
            all_segs.append((p16["net_code"], "B.Cu", p16["wx"], p16["wy"], x16, y16, 0.22))
            router.commit_segment(1, p16["wx"], p16["wy"], x16, y16, p16["net_code"])
            p16["route_x"], p16["route_y"] = x16, y16
        for vx16_o, vy16_o in ((0.0, 0.0), (0.6, 0.4), (-0.6, 0.4), (1.2, 0.0), (0.0, 0.8), (1.2, -1.6)):
            tvx, tvy = gsnap(p16.get("route_x", p16["wx"]) + vx16_o), gsnap(p16.get("route_y", p16["wy"]) + vy16_o)
            ix16, iy16 = router._to_idx(tvx, tvy)
            if (2 <= ix16 < router.nx - 2 and 2 <= iy16 < router.ny - 2 and
                not router.via_block[iy16, ix16] and not router.perm_block[0, iy16, ix16] and
                router.pad_owner[0, iy16, ix16] in (0, v33_code) and
                router.net_halo[0, iy16, ix16] in (0, v33_code) and
                router.net_owner[0, iy16, ix16] in (0, v33_code) and
                router._stub_clear(1, p16.get("route_x", p16["wx"]), p16.get("route_y", p16["wy"]), tvx, tvy, v33_code, 0.22)):
                if math.hypot(tvx - p16.get("route_x", p16["wx"]), tvy - p16.get("route_y", p16["wy"])) > 0.01:
                    all_segs.append((v33_code, "B.Cu", p16.get("route_x", p16["wx"]), p16.get("route_y", p16["wy"]), tvx, tvy, 0.22))
                    router.commit_segment(1, p16.get("route_x", p16["wx"]), p16.get("route_y", p16["wy"]), tvx, tvy, v33_code)
                all_vias.append((tvx, tvy, v33_code))
                router.mark_via_fast(tvx, tvy, v33_code)
                p16["route_x"], p16["route_y"], p16["route_lay"] = tvx, tvy, 0
                break
        c_p1 = p_by_ref[(f"C{101 + sr_idx}", "1")][0]
        cx1, cy1 = gsnap(c_p1["wx"]), gsnap(c_p1["wy"] + 1.4)
        ixc, iyc = router._to_idx(cx1, cy1)
        if (2 <= ixc < router.nx - 2 and 2 <= iyc < router.ny - 2 and
            not router.via_block[iyc, ixc] and not router.perm_block[0, iyc, ixc] and
            router.pad_owner[0, iyc, ixc] in (0, v33_code) and
            router.net_halo[0, iyc, ixc] in (0, v33_code) and
            router.net_owner[0, iyc, ixc] in (0, v33_code) and
            router._stub_clear(1, c_p1["wx"], c_p1["wy"], cx1, cy1, v33_code, 0.22)):
            all_segs.append((v33_code, "B.Cu", c_p1["wx"], c_p1["wy"], cx1, cy1, 0.22))
            router.commit_segment(1, c_p1["wx"], c_p1["wy"], cx1, cy1, v33_code)
            all_vias.append((cx1, cy1, v33_code))
            router.mark_via_fast(cx1, cy1, v33_code)
            c_p1["route_x"], c_p1["route_y"], c_p1["route_lay"] = cx1, cy1, 0

    # Collapse overlapping sub-pads AND already-bridged U/RN/J1/C7 duplicate nodes
    net_pads: Dict[int, List[dict]] = {}
    for p in all_pads:
        nc = p["net_code"]
        if nc <= 0:
            continue
        if p["ref"].startswith("RN") and p["num"] in ("6", "7", "8"):
            continue
        if (nc, p["ref"], p["num"]) in prewired_nets and p["ref"] != f"U{11}" and not (p["ref"].startswith("U1") and len(p["ref"]) == 3):
            continue  # U11..19 stay as the canonical node; RN/J1/C7/C8 duplicates skipped!
        lst = net_pads.setdefault(nc, [])
        if any(q["ref"] == p["ref"] and q["num"] == p["num"] and math.hypot(q["wx"] - p["wx"], q["wy"] - p["wy"]) < 2.2 for q in lst):
            continue
        lst.append(p)

    def net_priority(nc):
        nm = nets[nc]["name"]
        if nm in ("GND", ""):
            return (99, 0, nm)
        if "USB" in nm or "UART" in nm or nm.startswith("Net-(U1-") or nm.startswith("Net-(F1") or nm.startswith("Net-(J1") or nm.startswith("Net-(R3-") or nm.startswith("Net-(R4-") or "RGB_DIN" in nm:
            return (0, 0, nm)
        if "RGB_D_" in nm:
            return (1, int(nm.rsplit("_", 1)[-1]), nm)
        if "SR_CLK" in nm or "SR_PL" in nm or "SR_DATA" in nm or "SR_CHAIN_" in nm:
            return (2, 0, nm)
        if nm in ("+5V", "+3V3", "VBUS_RAW"):
            return (3, 0, nm)
        if "KEY_" in nm:
            k_idx = int(nm.rsplit("_", 1)[-1])
            inner_rank = {2: 0, 5: 0, 1: 1, 6: 1, 0: 2, 7: 2, 3: 3, 4: 3}[(k_idx - 1) % 8]
            return (4, inner_rank * 100 + k_idx, nm)
        return (5, 0, nm)

    gnd_vias = []
    seen_gnd_pts = []
    for ref_u in [f"U{11+i}" for i in range(9)] + ["C8"]:
        for p in all_pads:
            if p["ref"] == ref_u and p["net_code"] == gnd_code:
                seen_gnd_pts.append((p["wx"], p["wy"]))

    def place_local_gnd_vias(extra_segs, extra_vias):
        for p in all_pads:
            if p["net_code"] != gnd_code or p["type"] != "smd":
                continue
            if "F.Cu" in p["layers"] or "*.Cu" in p["layers"]:
                continue
            if any(math.hypot(p["wx"] - qx, p["wy"] - qy) < 1.0 for qx, qy in seen_gnd_pts):
                continue
            placed_gv = False
            for rad_mm in (0.9, 1.2, 1.5, 1.9, 2.4, 3.0):
                for ang_i in range(24):
                    ang = ang_i * math.pi / 12.0
                    vx, vy = gsnap(p["wx"] + rad_mm * math.cos(ang)), gsnap(p["wy"] + rad_mm * math.sin(ang))
                    ix, iy = router._to_idx(vx, vy)
                    if not (2 <= ix < router.nx - 2 and 2 <= iy < router.ny - 2):
                        continue
                    if router.via_block[iy, ix] or router.perm_block[0, iy, ix] or router.perm_block[1, iy, ix]:
                        continue
                    if (router.pad_owner[0, iy, ix] not in (0, gnd_code) or
                        router.pad_owner[1, iy, ix] not in (0, gnd_code) or
                        router.net_owner[0, iy, ix] not in (0, gnd_code) or
                        router.net_owner[1, iy, ix] not in (0, gnd_code) or
                        router.net_halo[0, iy, ix] not in (0, gnd_code) or
                        router.net_halo[1, iy, ix] not in (0, gnd_code)):
                        continue
                    if router._stub_clear(1, p["wx"], p["wy"], vx, vy, gnd_code, 0.22):
                        extra_segs.append((gnd_code, "B.Cu", p["wx"], p["wy"], vx, vy, 0.22))
                        router.commit_segment(1, p["wx"], p["wy"], vx, vy, gnd_code)
                        extra_vias.append((vx, vy, gnd_code))
                        router.mark_via_fast(vx, vy, gnd_code)
                        seen_gnd_pts.append((p["wx"], p["wy"]))
                        placed_gv = True
                        break
                if placed_gv:
                    break

    base_nown = router.net_owner.copy()
    base_nhal = router.net_halo.copy()
    base_vblk = router.via_block.copy()

    def route_net(nc):
        nname = nets[nc]["name"]
        plist = net_pads[nc]
        if nname == "GND" or len(plist) < 2:
            return [], [], []
        width = 0.22 if nname in ("+5V", "+3V3", "VBUS_RAW") else 0.18
        connected = [plist[0]]
        remaining = list(plist[1:])
        nsegs, nvias, nfails = [], [], []
        while remaining:
            best_dist = 1e9
            best_pair = None
            for a in connected:
                ax_r, ay_r = a.get("route_x", a["wx"]), a.get("route_y", a["wy"])
                for b in remaining:
                    bx_r, by_r = b.get("route_x", b["wx"]), b.get("route_y", b["wy"])
                    d = math.hypot(ax_r - bx_r, ay_r - by_r)
                    if d < best_dist:
                        best_dist = d
                        best_pair = (a, b)
            a, b = best_pair
            if best_dist < 0.05:
                connected.append(b)
                remaining.remove(b)
                continue
            segs, vias = router.route_two_points(a, b, nc, width)
            if not segs:
                segs, vias = router.route_two_points(b, a, nc, width, passes=((10000, 600000),), max_seeds=8)
            if not segs:
                segs, vias = router.route_bidir_bfs(a, b, nc, width, max_nodes=500000)
            if not segs:
                nfails.append((nname, a["ref"], a["num"], b["ref"], b["num"], a, b))
            else:
                for s in segs:
                    nsegs.append((nc, *s))
                nvias.extend(vias)
            connected.append(b)
            remaining.remove(b)
        return nsegs, nvias, nfails

    routed_nets: Dict[int, Tuple[List, List]] = {}
    failed_records = []
    last_tier = -1
    for nc in sorted(net_pads.keys(), key=net_priority):
        tier = net_priority(nc)[0]
        if tier != last_tier:
            print(f"[route] starting tier {tier} ({nets[nc]['name']})...", flush=True)
            last_tier = tier
        nsegs, nvias, nfails = route_net(nc)
        routed_nets[nc] = (nsegs, nvias)
        for item in nfails:
            failed_records.append((nc, *item))
            print(f"  [FAIL] {item[:5]}", flush=True)

    # Batch Rip-up & Re-route (up to 3 rounds): never rip lower tiers below the failed tier!
    for r_round in range(3):
        if not failed_records:
            break
        failed_ncs = {rec[0] for rec in failed_records}
        min_failed_tier = min(net_priority(fnc)[0] for fnc in failed_ncs)
        blocker_ncs = set()
        for fnc, _nm, _ar, _an, _br, _bn, fa, fb in failed_records:
            pts_chk = [(fa.get("route_x", fa["wx"]), fa.get("route_y", fa["wy"])),
                       (fb.get("route_x", fb["wx"]), fb.get("route_y", fb["wy"]))]
            scored = []
            for onc, (osegs, ovias) in routed_nets.items():
                if onc in failed_ncs or net_priority(onc)[0] < min_failed_tier or len(net_pads[onc]) > 3:
                    continue
                md = 1e9
                for px, py in pts_chk:
                    for _, _, sx1, sy1, sx2, sy2, _ in osegs:
                        d = pt_seg_dist(px, py, sx1, sy1, sx2, sy2)
                        if d < md: md = d
                    for vx, vy, _ in ovias:
                        d = math.hypot(px - vx, py - vy)
                        if d < md: md = d
                if md < 6.0:
                    scored.append((md, onc))
            scored.sort()
            for _, onc in scored[:6]:
                blocker_ncs.add(onc)
        if not blocker_ncs:
            break
        print(f"[rip-up round {r_round+1}] retrying {len(failed_ncs)} failed nets before {len(blocker_ncs)} blocker nets...", flush=True)
        router.net_owner[:] = base_nown
        router.net_halo[:] = base_nhal
        router.via_block[:] = base_vblk
        router.build_fast_cache()
        reroute_set = failed_ncs | blocker_ncs
        for onc, (osegs, ovias) in routed_nets.items():
            if onc in reroute_set:
                continue
            for _, lay_name, x1s, y1s, x2s, y2s, _ in osegs:
                router.commit_segment(0 if lay_name == "F.Cu" else 1, x1s, y1s, x2s, y2s, onc)
            for vx, vy, _ in ovias:
                router.mark_via_fast(vx, vy, onc)
        new_failed = []
        order = sorted(reroute_set, key=lambda nc_k: (net_priority(nc_k)[0], 0 if nc_k in failed_ncs else 1, net_priority(nc_k)[1]))
        for nc_r in order:
            nsegs, nvias, nfails = route_net(nc_r)
            routed_nets[nc_r] = (nsegs, nvias)
            for item in nfails:
                new_failed.append((nc_r, *item))
                print(f"  [RETRY FAIL] {item[:5]}", flush=True)
        failed_records = new_failed

    for nc, (nsegs, nvias) in routed_nets.items():
        all_segs.extend(nsegs)
        all_vias.extend(nvias)

    failed_edges = [rec[1:6] for rec in failed_records]
    print(f"Routed {len(all_segs)} trace segments and {len(all_vias)} signal vias. Failed edges: {len(failed_edges)}", flush=True)
    if failed_edges:
        print("Failed edges:", failed_edges[:15], flush=True)

    # Now stitch local SMD GND vias AFTER all signals & power routed + 2-layer BFS verify & route any stranded GND pads!
    from collections import deque
    place_local_gnd_vias(all_segs, gnd_vias)

    # 2-layer BFS over pourable GND copper (~0.25s) to catch any stranded GND pads & validate grid vias
    pour_f = (router.perm_block[0] == 0) & ((router.pad_owner[0] == 0) | (router.pad_owner[0] == gnd_code)) & ((router.net_owner[0] == 0) | (router.net_owner[0] == gnd_code)) & ((router.net_halo[0] == 0) | (router.net_halo[0] == gnd_code))
    pour_b = (router.perm_block[1] == 0) & ((router.pad_owner[1] == 0) | (router.pad_owner[1] == gnd_code)) & ((router.net_owner[1] == 0) | (router.net_owner[1] == gnd_code)) & ((router.net_halo[1] == 0) | (router.net_halo[1] == gnd_code))
    pour = np.stack([pour_f, pour_b], axis=0)
    # Also mark THT GND pads and ALL GND vias (both pre-placed in all_vias and gnd_vias) as dual-layer bridges
    gnd_bridges = []
    for vx, vy, nc_v in gnd_vias + [v for v in all_vias if v[2] == gnd_code]:
        ix, iy = router._to_idx(vx, vy)
        pour[0, iy, ix] = True
        pour[1, iy, ix] = True
        gnd_bridges.append((ix, iy))
    for p in all_pads:
        if p["net_code"] == gnd_code:
            ix, iy = router._to_idx(p["wx"], p["wy"])
            if "F.Cu" in p["layers"] or "*.Cu" in p["layers"]:
                pour[0, iy, ix] = True
            if "B.Cu" in p["layers"] or "*.Cu" in p["layers"]:
                pour[1, iy, ix] = True
            if p["type"] == "thru_hole":
                gnd_bridges.append((ix, iy))
    bridge_map = {}
    for bix, biy in gnd_bridges:
        bridge_map.setdefault((bix, biy), True)

    vis = np.zeros_like(pour, dtype=bool)
    seed_p = p_by_ref[("J1", "SH")][0]
    six, siy = router._to_idx(seed_p["wx"], seed_p["wy"])
    q = deque([(0, six, siy), (1, six, siy)])
    vis[0, siy, six] = True
    vis[1, siy, six] = True
    nx_g, ny_g = router.nx, router.ny
    pour_l = pour.tolist()
    vis_l = vis.tolist()
    while q:
        cl, cx, cy = q.popleft()
        if (cx, cy) in bridge_map:
            ol = 1 - cl
            if not vis_l[ol][cy][cx]:
                vis_l[ol][cy][cx] = True
                q.append((ol, cx, cy))
        row_p = pour_l[cl][cy]
        row_v = vis_l[cl][cy]
        if cx + 1 < nx_g and row_p[cx + 1] and not row_v[cx + 1]:
            row_v[cx + 1] = True; q.append((cl, cx + 1, cy))
        if cx > 0 and row_p[cx - 1] and not row_v[cx - 1]:
            row_v[cx - 1] = True; q.append((cl, cx - 1, cy))
        if cy + 1 < ny_g and pour_l[cl][cy + 1][cx] and not vis_l[cl][cy + 1][cx]:
            vis_l[cl][cy + 1][cx] = True; q.append((cl, cx, cy + 1))
        if cy > 0 and pour_l[cl][cy - 1][cx] and not vis_l[cl][cy - 1][cx]:
            vis_l[cl][cy - 1][cx] = True; q.append((cl, cx, cy - 1))

    # Route any remaining stranded GND pads directly via BFS to ANY connected vis_l[cl][y][x] cell!
    stranded_gnd = 0
    for p in all_pads:
        if p["net_code"] != gnd_code:
            continue
        ix, iy = router._to_idx(p["wx"], p["wy"])
        cl = 1 if ("B.Cu" in p["layers"] and "F.Cu" not in p["layers"]) else 0
        if not vis_l[cl][iy][ix]:
            segs, vias = router.route_to_gnd_pour(p, vis_l, gnd_code)
            if segs:
                for s in segs:
                    all_segs.append((gnd_code, *s))
                all_vias.extend(vias)
            else:
                stranded_gnd += 1
    print(f"Placed {len(gnd_vias)} local SMD GND vias. Stranded GND pads: {stranded_gnd}", flush=True)

    net_decls = ['\t(net 0 "")'] + [f'\t(net {nc} "{nets[nc]["name"]}")' for nc in sorted(nets.keys())]

    x0, y0, x1, y1, r = BOARD_X0, BOARD_Y0, BOARD_X1, BOARD_Y1, CORNER_R
    edge_items = [
        f'\t(gr_line (start {fmt(x0+r)} {fmt(y0)}) (end {fmt(x1-r)} {fmt(y0)}) (stroke (width 0.15) (type solid)) (layer "Edge.Cuts") (uuid "{uid("ec")}"))',
        f'\t(gr_line (start {fmt(x1)} {fmt(y0+r)}) (end {fmt(x1)} {fmt(y1-r)}) (stroke (width 0.15) (type solid)) (layer "Edge.Cuts") (uuid "{uid("ec")}"))',
        f'\t(gr_line (start {fmt(x1-r)} {fmt(y1)}) (end {fmt(x0+r)} {fmt(y1)}) (stroke (width 0.15) (type solid)) (layer "Edge.Cuts") (uuid "{uid("ec")}"))',
        f'\t(gr_line (start {fmt(x0)} {fmt(y1-r)}) (end {fmt(x0)} {fmt(y0+r)}) (stroke (width 0.15) (type solid)) (layer "Edge.Cuts") (uuid "{uid("ec")}"))',
    ]
    d_arc = r * (1.0 - math.sqrt(2.0) / 2.0)
    for s_pt, m_pt, e_pt in [
        ((x0, y0 + r), (x0 + d_arc, y0 + d_arc), (x0 + r, y0)),
        ((x1 - r, y0), (x1 - d_arc, y0 + d_arc), (x1, y0 + r)),
        ((x1, y1 - r), (x1 - d_arc, y1 - d_arc), (x1 - r, y1)),
        ((x0 + r, y1), (x0 + d_arc, y1 - d_arc), (x0, y1 - r)),
    ]:
        edge_items.append(
            f'\t(gr_arc (start {fmt(s_pt[0])} {fmt(s_pt[1])}) (mid {fmt(m_pt[0])} {fmt(m_pt[1])}) (end {fmt(e_pt[0])} {fmt(e_pt[1])}) (stroke (width 0.15) (type solid)) (layer "Edge.Cuts") (uuid "{uid("ea")}"))'
        )

    edge_items.append(
        f'\t(gr_text "Arisu68-SR v1.0 | ESP32-S3 + 74HC165 NKRO" (at 149.0 104.0 0) (layer "F.SilkS") (uuid "{uid("gt")}") (effects (font (size 1.6 1.6) (thickness 0.25))))'
    )
    edge_items.append(
        f'\t(gr_text "Shift-Register Non-Matrix" (at 149.0 108.0 0) (layer "B.SilkS") (uuid "{uid("gt")}") (effects (font (size 1.4 1.4) (thickness 0.22)) (justify mirror)))'
    )

    gnd_zones = []
    for zlay in ("F.Cu", "B.Cu"):
        gnd_zones.append(f"""\t(zone
\t\t(net {gnd_code})
\t\t(net_name "GND")
\t\t(layer "{zlay}")
\t\t(uuid "{uid('gz.' + zlay)}")
\t\t(hatch edge 0.508)
\t\t(connect_pads yes (clearance 0.15))
\t\t(min_thickness 0.10)
\t\t(fill yes (thermal_gap 0.18) (thermal_bridge_width 0.20) (island_removal_mode 0))
\t\t(polygon (pts (xy {fmt(x0+0.4)} {fmt(y0+0.4)}) (xy {fmt(x1-0.4)} {fmt(y0+0.4)}) (xy {fmt(x1-0.4)} {fmt(y1-0.4)}) (xy {fmt(x0+0.4)} {fmt(y1-0.4)})))
\t)""")

    def write_pcb_file():
        seg_items = [
            f'\t(segment (start {fmt(x1s)} {fmt(y1s)}) (end {fmt(x2s)} {fmt(y2s)}) (width {fmt(w)}) (layer "{lay}") (net {nc}) (uuid "{uid("seg")}"))'
            for nc, lay, x1s, y1s, x2s, y2s, w in all_segs
        ]
        via_items = [
            f'\t(via (at {fmt(vx)} {fmt(vy)}) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net {nc}) (uuid "{uid("via")}"))'
            for vx, vy, nc in (all_vias + gnd_vias)
        ]
        pcb_txt = f"""(kicad_pcb
\t(version 20260206)
\t(generator "pcbnew")
\t(generator_version "10.0")
\t(general
\t\t(thickness 1.6)
\t\t(legacy_teardrops no)
\t)
\t(paper "A3")
\t(title_block
\t\t(title "Arisu68-SR Keyboard PCB")
\t\t(date "2026-11-26")
\t\t(rev "1.0")
\t\t(comment 1 "68-Key Arisu | ESP32-S3-WROOM-1 | 9x 74HC165 Shift Register NKRO")
\t)
\t(layers
\t\t(0 "F.Cu" signal)
\t\t(2 "B.Cu" signal)
\t\t(9 "F.Adhes" user "F.Adhesive")
\t\t(11 "B.Adhes" user "B.Adhesive")
\t\t(13 "F.Paste" user)
\t\t(15 "B.Paste" user)
\t\t(5 "F.SilkS" user "F.Silkscreen")
\t\t(7 "B.SilkS" user "B.Silkscreen")
\t\t(1 "F.Mask" user)
\t\t(3 "B.Mask" user)
\t\t(17 "Dwgs.User" user "User.Drawings")
\t\t(19 "Cmts.User" user "User.Comments")
\t\t(21 "Eco1.User" user "User.Eco1")
\t\t(23 "Eco2.User" user "User.Eco2")
\t\t(25 "Edge.Cuts" user)
\t\t(27 "Margin" user)
\t\t(31 "F.CrtYd" user "F.Courtyard")
\t\t(29 "B.CrtYd" user "B.Courtyard")
\t\t(35 "F.Fab" user)
\t\t(33 "B.Fab" user)
\t)
\t(setup
\t\t(pad_to_mask_clearance 0.05)
\t\t(allow_soldermask_bridges_in_footprints no)
\t\t(pcbplotparams
\t\t\t(layerselection 0x00010fc_ffffffff)
\t\t\t(plot_on_all_layers_selection 0x0000000_00000000)
\t\t\t(disablemacros Boolean)
\t\t\t(usegerberextensions no)
\t\t\t(usegerberattributes yes)
\t\t\t(usegerberadvancedattributes yes)
\t\t\t(creategerberjobfile yes)
\t\t\t(svgprecision 4)
\t\t\t(plotframeref no)
\t\t\t(viasonmask no)
\t\t\t(mode 1)
\t\t\t(useauxorigin no)
\t\t\t(hpglpennumber 1)
\t\t\t(hpglpenspeed 20)
\t\t\t(hpglpendiameter 15.000000)
\t\t\t(pdf_front_fp_property_popups yes)
\t\t\t(pdf_back_fp_property_popups yes)
\t\t\t(dxfpolygonmode yes)
\t\t\t(dxfimperialunits yes)
\t\t\t(dxfusepcbnewfont yes)
\t\t\t(psnegative no)
\t\t\t(psa4output no)
\t\t\t(plotreference yes)
\t\t\t(plotvalue yes)
\t\t\t(plotfptext yes)
\t\t\t(plotinvisibletext no)
\t\t\t(sketchpadsonfab no)
\t\t\t(subtractmaskfromsilk no)
\t\t\t(outputformat 1)
\t\t\t(mirror no)
\t\t\t(drillshape 1)
\t\t\t(scaleselection 1)
\t\t\t(outputdirectory "fab/")
\t\t)
\t)
{chr(10).join(net_decls)}
{chr(10).join(fp_sexprs)}
{chr(10).join(edge_items)}
{chr(10).join(seg_items)}
{chr(10).join(via_items)}
{chr(10).join(gnd_zones)}
\t(embedded_fonts no)
)
"""
        PCB_PATH.write_text(pcb_txt, encoding="utf-8")

    write_pcb_file()
    print("Wrote", PCB_PATH, flush=True)

    # KiCad zone-fill stitching loop: eliminate all disconnected GND zone islands & remaining GND pads!
    kicad_cli = r"e:\new keyboard\kicad\bin\kicad-cli.exe"
    drc_json = PROJ_DIR / "fab" / "drc.json"
    k_env = os.environ.copy()
    k_env["KICAD_CONFIG_HOME"] = r"e:\new keyboard\kicad\portable_data\config"
    k_env["KICAD10_SYMBOL_DIR"] = r"e:\new keyboard\kicad\share\kicad\symbols"
    k_env["KICAD10_FOOTPRINT_DIR"] = r"e:\new keyboard\kicad\share\kicad\footprints"
    k_env["KICAD10_3DMODEL_DIR"] = r"e:\new keyboard\kicad\share\kicad\3dmodels"

    def pip(x, y, pts):
        inside = False
        n = len(pts)
        j = n - 1
        for i in range(n):
            xi, yi = pts[i]
            xj, yj = pts[j]
            if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-18) + xi):
                inside = not inside
            j = i
        return inside

    def pt_in_poly_list(x, y, plist, check_ring=False):
        pts_chk = [(x, y)]
        if check_ring:
            for dx, dy in ((0.55, 0), (-0.55, 0), (0, 0.55), (0, -0.55), (0.4, 0.4), (-0.4, 0.4), (0.4, -0.4), (-0.4, -0.4)):
                pts_chk.append((x + dx, y + dy))
        for px, py in pts_chk:
            for idx_p, d in enumerate(plist):
                x0p, x1p, y0p, y1p = d["bbox"]
                if x0p <= px <= x1p and y0p <= py <= y1p and pip(px, py, d["coords"]):
                    return idx_p
        return -1

    for stitch_pass in range(3):
        subprocess.run(
            [kicad_cli, "pcb", "drc", "--schematic-parity", "--refill-zones", "--save-board",
             "--severity-all", "--format", "json", "-o", str(drc_json), str(PCB_PATH)],
            env=k_env, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        drc_d = json.loads(drc_json.read_text(encoding="utf-8"))
        gnd_unc_cnt = sum(1 for u in drc_d.get("unconnected_items", [])
                          if "[GND]" in " ".join(it.get("description", "") for it in u.get("items", [])))
        if gnd_unc_cnt == 0:
            print(f"[stitch pass {stitch_pass}] GND unconnected = 0, done.", flush=True)
            break

        saved_txt = PCB_PATH.read_text(encoding="utf-8")
        zones_blk = saved_txt.split("\t(zone\n")
        f_polys, b_polys = [], []
        for zb in zones_blk[1:]:
            for lay, pts_s in re.findall(r'\(filled_polygon\s+\(layer\s+"([^"]+)"\)\s+\(pts(.*?)\)\s+\)', zb, re.S):
                coords = [(float(x), float(y)) for x, y in re.findall(r'\(xy\s+([0-9.-]+)\s+([0-9.-]+)\)', pts_s)]
                if len(coords) < 3:
                    continue
                xs = [c[0] for c in coords]; ys = [c[1] for c in coords]
                area = 0.5 * abs(sum(coords[i][0]*coords[(i+1)%len(coords)][1] - coords[(i+1)%len(coords)][0]*coords[i][1] for i in range(len(coords))))
                item = {"coords": coords, "bbox": (min(xs), max(xs), min(ys), max(ys)), "area": area, "lay": lay}
                (f_polys if lay == "F.Cu" else b_polys).append(item)
        f_polys.sort(key=lambda d: -d["area"])
        b_polys.sort(key=lambda d: -d["area"])
        if not f_polys or not b_polys:
            break

        uf = {}
        def uf_find(k):
            uf.setdefault(k, k)
            while uf[k] != k:
                uf[k] = uf[uf[k]]
                k = uf[k]
            return k
        def uf_union(a, b):
            ra, rb = uf_find(a), uf_find(b)
            if ra != rb:
                uf[rb] = ra

        for i in range(len(f_polys)): uf_find(("F", i))
        for j in range(len(b_polys)): uf_find(("B", j))
        for vx, vy, nc_v in (all_vias + gnd_vias):
            if nc_v == gnd_code:
                fi = pt_in_poly_list(vx, vy, f_polys, True)
                bi = pt_in_poly_list(vx, vy, b_polys, True)
                if fi >= 0 and bi >= 0:
                    uf_union(("F", fi), ("B", bi))
        for p in all_pads:
            if p["net_code"] == gnd_code and p["type"] == "thru_hole":
                fi = pt_in_poly_list(p["wx"], p["wy"], f_polys, True)
                bi = pt_in_poly_list(p["wx"], p["wy"], b_polys, True)
                if fi >= 0 and bi >= 0:
                    uf_union(("F", fi), ("B", bi))
        # Also bridge segments on F.Cu / B.Cu connecting polygons on the same layer
        for nc_s, lay_s, sx1, sy1, sx2, sy2, _ in all_segs:
            if nc_s == gnd_code:
                plist_s = f_polys if lay_s == "F.Cu" else b_polys
                tag_s = "F" if lay_s == "F.Cu" else "B"
                i1 = pt_in_poly_list(sx1, sy1, plist_s, True)
                i2 = pt_in_poly_list(sx2, sy2, plist_s, True)
                if i1 >= 0 and i2 >= 0:
                    uf_union((tag_s, i1), (tag_s, i2))

        main_root = uf_find(("F", 0))
        router.build_fast_cache()
        main_f_idxs = {i for i in range(len(f_polys)) if uf_find(("F", i)) == main_root}
        main_b_idxs = {j for j in range(len(b_polys)) if uf_find(("B", j)) == main_root}

        added_stitch = 0
        # Build real main_vis grid ONLY for fallback trace routing
        real_main_vis = None

        def get_real_main_vis():
            nonlocal real_main_vis
            if real_main_vis is None:
                real_main_vis = [[[False] * nx_g for _ in range(ny_g)] for _ in range(2)]
                for lay_i, plist_m, m_idxs in [(0, f_polys, main_f_idxs), (1, b_polys, main_b_idxs)]:
                    for mi in m_idxs:
                        mx0, mx1, my0, my1 = plist_m[mi]["bbox"]
                        gx0 = max(1, int((mx0 - router.x0) / router.step))
                        gx1 = min(nx_g - 2, int((mx1 - router.x0) / router.step))
                        gy0 = max(1, int((my0 - router.y0) / router.step))
                        gy1 = min(ny_g - 2, int((my1 - router.y0) / router.step))
                        for gyy in range(gy0, gy1 + 1):
                            wy_m = router.y0 + gyy * router.step
                            for gxx in range(gx0, gx1 + 1):
                                if pour_l[lay_i][gyy][gxx] and pip(router.x0 + gxx * router.step, wy_m, plist_m[mi]["coords"]):
                                    real_main_vis[lay_i][gyy][gxx] = True
            return real_main_vis

        for tag, plist, opp_plist, opp_main in [("B", b_polys, f_polys, main_f_idxs), ("F", f_polys, b_polys, main_b_idxs)]:
            for idx_p, poly in enumerate(plist):
                if uf_find((tag, idx_p)) == main_root:
                    continue
                x0p, x1p, y0p, y1p = poly["bbox"]
                placed_st = False
                first_inside = None
                # Step through bbox on 0.4mm grid to drop a via directly connecting this island to opposite main root
                vx_s = gsnap(x0p + 0.2)
                while vx_s <= x1p - 0.1 and not placed_st:
                    vy_s = gsnap(y0p + 0.2)
                    while vy_s <= y1p - 0.1:
                        if pip(vx_s, vy_s, poly["coords"]):
                            if first_inside is None:
                                first_inside = (vx_s, vy_s)
                            oi = pt_in_poly_list(vx_s, vy_s, opp_plist, False)
                            if oi in opp_main:
                                ix, iy = router._to_idx(vx_s, vy_s)
                                if (2 <= ix < router.nx - 2 and 2 <= iy < router.ny - 2 and
                                    not router.via_block[iy, ix] and not router.perm_block[0, iy, ix] and not router.perm_block[1, iy, ix] and
                                    router.pad_owner[0, iy, ix] in (0, gnd_code) and router.pad_owner[1, iy, ix] in (0, gnd_code) and
                                    router.net_owner[0, iy, ix] in (0, gnd_code) and router.net_owner[1, iy, ix] in (0, gnd_code) and
                                    router.net_halo[0, iy, ix] in (0, gnd_code) and router.net_halo[1, iy, ix] in (0, gnd_code) and
                                    router._can_via(0, ix, iy, gnd_code)):
                                    gnd_vias.append((vx_s, vy_s, gnd_code))
                                    router.mark_via_fast(vx_s, vy_s, gnd_code)
                                    uf_union((tag, idx_p), main_root)
                                    added_stitch += 1
                                    placed_st = True
                                    break
                        vy_s = round(vy_s + 0.4, 2)
                    vx_s = round(vx_s + 0.4, 2)
                if not placed_st and first_inside is not None:
                    lay_tag_n = "F.Cu" if tag == "F" else "B.Cu"
                    p_syn = {"wx": first_inside[0], "wy": first_inside[1], "layers": [lay_tag_n]}
                    segs, vias = router.route_to_gnd_pour(p_syn, get_real_main_vis(), gnd_code)
                    if segs:
                        for s in segs:
                            all_segs.append((gnd_code, *s))
                        all_vias.extend(vias)
                        uf_union((tag, idx_p), main_root)
                        added_stitch += len(segs)

        # Also route any truly stranded GND SMD pads directly onto real_main polygons
        for p in all_pads:
            if p["net_code"] != gnd_code or p["type"] != "smd":
                continue
            pl_tag = "F" if ("F.Cu" in p["layers"] and "B.Cu" not in p["layers"]) else "B"
            plist_p = f_polys if pl_tag == "F" else b_polys
            pi = pt_in_poly_list(p["wx"], p["wy"], plist_p, True)
            if pi >= 0 and uf_find((pl_tag, pi)) == main_root:
                continue
            segs, vias = router.route_to_gnd_pour(p, get_real_main_vis(), gnd_code)
            if segs:
                for s in segs:
                    all_segs.append((gnd_code, *s))
                all_vias.extend(vias)
                added_stitch += len(segs)

        print(f"[stitch pass {stitch_pass+1}] gnd_unconnected={gnd_unc_cnt}, added {added_stitch} stitching vias/segs.", flush=True)
        write_pcb_file()
        if added_stitch == 0:
            break

if __name__ == "__main__":
    main()
