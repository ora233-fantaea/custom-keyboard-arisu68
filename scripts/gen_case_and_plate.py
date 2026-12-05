import importlib.util
import math
import pathlib
import struct
from collections import Counter
from typing import Dict, List, Tuple

import numpy as np
from PIL import Image, ImageDraw

ROOT = pathlib.Path(r"e:\new keyboard")
MECH_DIR = ROOT / "mechanical"

TILT_DEG = 6.0
TILT_RAD = math.radians(TILT_DEG)
TAN_TILT = math.tan(TILT_RAD)

#PCB Y=14..145 in KiCad -> CAD Y = 145 - kicad_y -> [0, 131.0]
PCB_Y_ORIGIN_KICAD = 145.0
PCB_H = 131.0
PCB_CORNER_R = 3.0

# Plate & Case shared dimensions
PLATE_THICK = 1.5
SWITCH_CUTOUT = 14.0
STAB_W = 7.1
STAB_H = 15.2
STAB_X_OFF = 11.90625
STAB_Y_KICAD_MIN = -6.8
STAB_Y_KICAD_MAX = 8.4
PLATE_MOUNT_HOLE_D = 4.6

CAVITY_CLEARANCE = 0.6
WALL_THICK = 6.5
CASE_CORNER_R = 7.0
CAVITY_CORNER_R = 3.5

Z_PARTING = 5.1          # Bottom of switch plate = top of bottom case
Z_TOP_HEIGHT = 8.0       # Total height of top bezel (Z=5.1..13.1 in PCB frame)
TOP_RECESS_H = 1.6       # Recess for 1.5mm plate + 0.1mm clearance
INSERT_DEPTH = 5.5       # Blind M2 heat-set insert hole depth in top bezel
INSERT_D = 3.2           # M2 heat-set insert hole diameter
SCREW_THROUGH_D = 2.4    # M2 screw clearance hole in bottom case
SCREW_CBORE_D = 4.4      # M2 socket head counterbore in bottom case
SCREW_CBORE_H = 2.2
STANDOFF_OD = 5.6
STANDOFF_ID = 3.2

VARIANTS = {
    "arisu68_sr_wroom": {
        "title": "Arisu68-SR v1.0 (ESP32-S3-WROOM-1)",
        "layout_py": ROOT / "scripts" / "wroom" / "arisu68_layout.py",
        "pcb_w": 348.0,
        "mounting_holes": [
            (7.5, 20.0), (7.5, 138.5), (150.0, 140.0),
            (238.0, 140.0), (318.0, 19.0), (343.0, 106.0),
        ],
        "z_floor": -6.5,
        "usb_cx": 120.0,
        "usb_w": 14.0,
        "usb_z_bot": -5.0,
        "usb_z_top": 1.5,
        "case_screws_x_front": [24.0, 174.0, 324.0],
        "case_screws_x_rear": [24.0, 210.0, 324.0],
    },
    "arisu68_sr_devkit": {
        "title": "Arisu68-SR v2.0 (Waveshare ESP32-S3-DEV-KIT-N16R8-M)",
        "layout_py": ROOT / "scripts" / "devkit" / "arisu68_layout.py",
        "pcb_w": 370.0,
        "mounting_holes": [
            (7.5, 20.0), (7.5, 138.5), (160.0, 140.0),
            (259.0, 140.0), (339.0, 19.0), (364.5, 106.0),
        ],
        "z_floor": -11.0,
        "usb_cx": 163.5,
        "usb_w": 26.0,
        "usb_z_bot": -10.0,
        "usb_z_top": -1.0,
        "case_screws_x_front": [24.0, 185.0, 346.0],
        "case_screws_x_rear": [24.0, 235.0, 346.0],
    },
}


def load_layout_module(path: pathlib.Path):
    spec = importlib.util.spec_from_file_location("layout_mod", str(path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def kicad_to_cad(kx: float, ky: float) -> Tuple[float, float]:
    return (round(kx, 6), round(PCB_Y_ORIGIN_KICAD - ky, 6))


# ---------------------------------------------------------------------------
# 2D Polygon Helpers
# ---------------------------------------------------------------------------
def signed_area(pts: List[Tuple[float, float]]) -> float:
    a = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return 0.5 * a


def ensure_ccw(pts: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
    return pts if signed_area(pts) > 0 else list(reversed(pts))


def ensure_cw(pts: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
    return pts if signed_area(pts) < 0 else list(reversed(pts))


def rounded_rect_poly(
    x0: float, y0: float, x1: float, y1: float, r: float, arc_segs: int = 8,
    extra_top_xs: List[float] = None
) -> List[Tuple[float, float]]:
    """CCW rounded rectangle. extra_top_xs are inserted along the top edge (y=y1) in descending X order."""
    pts: List[Tuple[float, float]] = []
    # Bottom-left corner (x0+r, y0+r): 180 -> 270 deg
    for i in range(arc_segs + 1):
        a = math.pi + (math.pi / 2.0) * (i / arc_segs)
        pts.append((x0 + r + r * math.cos(a), y0 + r + r * math.sin(a)))
    # Bottom-right corner (x1-r, y0+r): 270 -> 360 deg
    for i in range(arc_segs + 1):
        a = 1.5 * math.pi + (math.pi / 2.0) * (i / arc_segs)
        pts.append((x1 - r + r * math.cos(a), y0 + r + r * math.sin(a)))
    # Top-right corner (x1-r, y1-r): 0 -> 90 deg
    for i in range(arc_segs + 1):
        a = (math.pi / 2.0) * (i / arc_segs)
        pts.append((x1 - r + r * math.cos(a), y1 - r + r * math.sin(a)))
    if extra_top_xs:
        for ex in sorted(extra_top_xs, reverse=True):
            if x0 + r < ex < x1 - r:
                pts.append((ex, y1))
    # Top-left corner (x0+r, y1-r): 90 -> 180 deg
    for i in range(arc_segs + 1):
        a = 0.5 * math.pi + (math.pi / 2.0) * (i / arc_segs)
        pts.append((x0 + r + r * math.cos(a), y1 - r + r * math.sin(a)))
    return dedup_poly(pts)


def circle_poly(cx: float, cy: float, r: float, segs: int = 24, ccw: bool = True) -> List[Tuple[float, float]]:
    pts = []
    for i in range(segs):
        a = 2.0 * math.pi * (i / segs)
        if not ccw:
            a = -a
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def dedup_poly(pts: List[Tuple[float, float]], eps: float = 1e-7) -> List[Tuple[float, float]]:
    out = []
    for p in pts:
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > eps:
            out.append(p)
    if len(out) > 1 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) <= eps:
        out.pop()
    return out


def convex_hull(pts: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
    pts = sorted(set((round(x, 6), round(y, 6)) for x, y in pts))
    if len(pts) <= 2:
        return pts
    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]


def offset_convex_poly(poly_ccw: List[Tuple[float, float]], offset: float, arc_segs: int = 4) -> List[Tuple[float, float]]:
    """Outward Minkowski offset of a CCW convex polygon with rounded corners."""
    n = len(poly_ccw)
    out = []
    for i in range(n):
        p_prev = poly_ccw[(i - 1) % n]
        p_curr = poly_ccw[i]
        p_next = poly_ccw[(i + 1) % n]
        e1 = (p_curr[0] - p_prev[0], p_curr[1] - p_prev[1])
        e2 = (p_next[0] - p_curr[0], p_next[1] - p_curr[1])
        l1 = math.hypot(*e1)
        l2 = math.hypot(*e2)
        n1 = (e1[1] / l1, -e1[0] / l1)
        n2 = (e2[1] / l2, -e2[0] / l2)
        a1 = math.atan2(n1[1], n1[0])
        a2 = math.atan2(n2[1], n2[0])
        da = (a2 - a1) % (2.0 * math.pi)
        for k in range(arc_segs + 1):
            a = a1 + da * (k / arc_segs)
            out.append((p_curr[0] + offset * math.cos(a), p_curr[1] + offset * math.sin(a)))
    return dedup_poly(out)


def point_in_poly(x: float, y: float, poly: List[Tuple[float, float]]) -> bool:
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / (y2 - y1 + 1e-30) + x1):
            inside = not inside
    return inside


def poly_min_edge_dist(p1: List[Tuple[float, float]], p2: List[Tuple[float, float]]) -> float:
    def seg_pt_dist(ax, ay, bx, by, px, py):
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2)) if l2 > 0 else 0.0
        return math.hypot(px - (ax + t * dx), py - (ay + t * dy))
    best = 1e9
    for pa, pb in ((p1, p2), (p2, p1)):
        for px, py in pa:
            for i in range(len(pb)):
                ax, ay = pb[i]
                bx, by = pb[(i + 1) % len(pb)]
                best = min(best, seg_pt_dist(ax, ay, bx, by, px, py))
    return best


def union_two_ccw_polys(p1: List[Tuple[float, float]], p2: List[Tuple[float, float]]) -> List[Tuple[float, float]]:
    """Exact 2D outer boundary union of two overlapping simple CCW polygons."""
    def seg_intersect(a, b, c, d):
        ax, ay = a; bx, by = b; cx, cy = c; dx, dy = d
        den = (bx - ax) * (dy - cy) - (by - ay) * (dx - cx)
        if abs(den) < 1e-12:
            return None
        t = ((cx - ax) * (dy - cy) - (cy - ay) * (dx - cx)) / den
        u = ((cx - ax) * (by - ay) - (cy - ay) * (bx - ax)) / den
        if 1e-9 < t < 1.0 - 1e-9 and 1e-9 < u < 1.0 - 1e-9:
            return (t, u, (ax + t * (bx - ax), ay + t * (by - ay)))
        return None

    def subdivide(poly, other):
        nodes = []
        n = len(poly)
        for i in range(n):
            a, b = poly[i], poly[(i + 1) % n]
            nodes.append({"pt": a, "inter": False})
            hits = []
            for j in range(len(other)):
                res = seg_intersect(a, b, other[j], other[(j + 1) % len(other)])
                if res:
                    t, u, pt = res
                    hits.append((t, pt, j, u))
            hits.sort(key=lambda h: h[0])
            for t, pt, j, u in hits:
                nodes.append({"pt": pt, "inter": True, "other_edge": (j, u)})
        return nodes

    n1 = subdivide(p1, p2)
    n2 = subdivide(p2, p1)
    # Match intersection nodes
    for i, a in enumerate(n1):
        if a["inter"]:
            best_j = min(
                (j for j, b in enumerate(n2) if b["inter"]),
                key=lambda j: math.hypot(a["pt"][0] - n2[j]["pt"][0], a["pt"][1] - n2[j]["pt"][1]),
            )
            a["twin"] = best_j
            n2[best_j]["twin"] = i

    # Find a starting vertex of p1 strictly outside p2
    start_idx = next((i for i, a in enumerate(n1) if not a["inter"] and not point_in_poly(a["pt"][0], a["pt"][1], p2)), None)
    if start_idx is None:
        return p2
    cur_list, cur_idx = 1, start_idx
    out = []
    for _ in range(len(n1) + len(n2) + 5):
        node = (n1 if cur_list == 1 else n2)[cur_idx]
        out.append(node["pt"])
        if len(out) > 2 and math.hypot(out[-1][0] - out[0][0], out[-1][1] - out[0][1]) < 1e-7:
            out.pop()
            break
        if node["inter"]:
            # Switch to the other polygon if its next edge goes outside
            nxt = (cur_idx + 1) % (len(n1) if cur_list == 1 else len(n2))
            other_p = p2 if cur_list == 1 else p1
            cur_pts = n1 if cur_list == 1 else n2
            mid_x = 0.5 * (node["pt"][0] + cur_pts[nxt]["pt"][0])
            mid_y = 0.5 * (node["pt"][1] + cur_pts[nxt]["pt"][1])
            if point_in_poly(mid_x, mid_y, other_p):
                cur_idx = node["twin"]
                cur_list = 2 if cur_list == 1 else 1
                cur_idx = (cur_idx + 1) % (len(n1) if cur_list == 1 else len(n2))
            else:
                cur_idx = nxt
        else:
            cur_idx = (cur_idx + 1) % (len(n1) if cur_list == 1 else len(n2))
    return dedup_poly(out)


# ---------------------------------------------------------------------------
# Indexed 2D Earcut Triangulator with Hole Bridging
# ---------------------------------------------------------------------------
def _cross2(a, b, c) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _pt_in_tri(p, a, b, c) -> bool:
    c1 = _cross2(a, b, p)
    c2 = _cross2(b, c, p)
    c3 = _cross2(c, a, p)
    return (c1 >= -1e-11) and (c2 >= -1e-11) and (c3 >= -1e-11)


def _seg_proper_intersect(a, b, c, d) -> bool:
    def orient(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    o1 = orient(a, b, c)
    o2 = orient(a, b, d)
    o3 = orient(c, d, a)
    o4 = orient(c, d, b)
    if ((o1 > 1e-10 and o2 < -1e-10) or (o1 < -1e-10 and o2 > 1e-10)) and \
       ((o3 > 1e-10 and o4 < -1e-10) or (o3 < -1e-10 and o4 > 1e-10)):
        return True
    return False


def _pt_on_open_seg(p, a, b) -> bool:
    if abs(_cross2(a, b, p)) > 1e-9:
        return False
    dot = (p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])
    l2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2
    return 1e-9 < dot < l2 - 1e-9


def _bridge_hole_indexed(outer_idx: List[int], hole_idx: List[int], pts: List[Tuple[float, float]]) -> List[int]:
    """Bridge a CW hole loop into a CCW outer loop using visibility-verified vertex indices."""
    m_pos = max(range(len(hole_idx)), key=lambda i: (pts[hole_idx[i]][0], pts[hole_idx[i]][1]))
    M = pts[hole_idx[m_pos]]
    n = len(outer_idx)
    outer_poly = [pts[i] for i in outer_idx]

    # Candidate vertices on outer_idx with x >= M.x - 1e-6, sorted by distance from M
    cands = []
    for i in range(n):
        Q = pts[outer_idx[i]]
        if Q[0] >= M[0] - 1e-6:
            d = math.hypot(Q[0] - M[0], Q[1] - M[1])
            if d > 1e-9:
                cands.append((d, i))
    cands.sort()

    chosen_p = None
    for _, q_pos in cands:
        Q = pts[outer_idx[q_pos]]
        # Check midpoint is strictly inside outer_poly
        mx, my = 0.5 * (M[0] + Q[0]), 0.5 * (M[1] + Q[1])
        if not point_in_poly(mx, my, outer_poly):
            continue
        # Check no edge of outer_idx properly intersects (M, Q) and no vertex lies on open segment (M, Q)
        ok = True
        for i in range(n):
            A = pts[outer_idx[i]]
            B = pts[outer_idx[(i + 1) % n]]
            if _seg_proper_intersect(M, Q, A, B):
                ok = False
                break
            if outer_idx[i] != outer_idx[q_pos] and _pt_on_open_seg(A, M, Q):
                ok = False
                break
        if ok:
            # Also check no vertex of hole_idx lies on open segment (M, Q) or crosses hole_idx
            hn = len(hole_idx)
            for i in range(hn):
                A = pts[hole_idx[i]]
                B = pts[hole_idx[(i + 1) % hn]]
                if _seg_proper_intersect(M, Q, A, B):
                    ok = False
                    break
                if i != m_pos and _pt_on_open_seg(A, M, Q):
                    ok = False
                    break
        if ok:
            chosen_p = q_pos
            break

    if chosen_p is None:
        raise RuntimeError(f"Visibility hole bridging failed for M={M}")

    rotated_hole = hole_idx[m_pos:] + hole_idx[:m_pos]
    return outer_idx[: chosen_p + 1] + rotated_hole + [rotated_hole[0], outer_idx[chosen_p]] + outer_idx[chosen_p + 1 :]


def triangulate_polygon_indexed(
    outer_idx: List[int],
    holes_idx: List[List[int]],
    pts: List[Tuple[float, float]],
) -> List[Tuple[int, int, int]]:
    """Constrained Delaunay Triangulation for a CCW outer loop with CW hole loops."""
    used_indices = list(outer_idx) + [i for h in holes_idx for i in h]
    unique_used = sorted(set(used_indices))
    xs = [pts[i][0] for i in unique_used]
    ys = [pts[i][1] for i in unique_used]
    minx, maxx = min(xs), max(xs)
    miny, maxy = min(ys), max(ys)
    dmax = max(maxx - minx, maxy - miny, 1.0)
    mx, my = 0.5 * (minx + maxx), 0.5 * (miny + maxy)

    all_pts = [
        (x + 1e-7 * math.sin(idx * 12.9898 + 1.23), y + 1e-7 * math.cos(idx * 78.233 + 4.56))
        for idx, (x, y) in enumerate(pts)
    ]
    s0 = len(all_pts); all_pts.append((mx - 20.0 * dmax, my - dmax))
    s1 = len(all_pts); all_pts.append((mx + 20.0 * dmax, my - dmax))
    s2 = len(all_pts); all_pts.append((mx, my + 20.0 * dmax))

    def circumcircle(a, b, c):
        ax, ay = all_pts[a]; bx, by = all_pts[b]; cx, cy = all_pts[c]
        D = 2.0 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
        if abs(D) < 1e-18:
            return (0.0, 0.0, -1.0)
        a2, b2, c2 = ax * ax + ay * ay, bx * bx + by * by, cx * cx + cy * cy
        ux = (a2 * (by - cy) + b2 * (cy - ay) + c2 * (ay - by)) / D
        uy = (a2 * (cx - bx) + b2 * (ax - cx) + c2 * (bx - ax)) / D
        r2 = (ax - ux) ** 2 + (ay - uy) ** 2
        return (ux, uy, r2)

    tris = [(s0, s1, s2)]
    cc = [circumcircle(s0, s1, s2)]

    for pi in unique_used:
        px, py = all_pts[pi]
        bad = []
        keep_tris = []
        keep_cc = []
        for t, (ux, uy, r2) in zip(tris, cc):
            if (px - ux) ** 2 + (py - uy) ** 2 <= r2 + 1e-12:
                bad.append(t)
            else:
                keep_tris.append(t)
                keep_cc.append((ux, uy, r2))
        edge_cnt = {}
        for a, b, c in bad:
            for u, v in ((a, b), (b, c), (c, a)):
                key = (min(u, v), max(u, v))
                edge_cnt[key] = None if key in edge_cnt else (u, v)
        for edge in edge_cnt.values():
            if edge is not None:
                u, v = edge
                if _cross2(all_pts[u], all_pts[v], all_pts[pi]) < 0:
                    u, v = v, u
                keep_tris.append((u, v, pi))
                keep_cc.append(circumcircle(u, v, pi))
        tris, cc = keep_tris, keep_cc

    constraints = set()
    for loop in [outer_idx] + holes_idx:
        n = len(loop)
        for i in range(n):
            a, b = loop[i], loop[(i + 1) % n]
            constraints.add((min(a, b), max(a, b)))

    def earcut_simple(poly_idx):
        lp = list(poly_idx)
        out = []
        while len(lp) > 3:
            m = len(lp)
            found = False
            for i in range(m):
                ip, ic, inx = lp[(i - 1) % m], lp[i], lp[(i + 1) % m]
                A, B, C = all_pts[ip], all_pts[ic], all_pts[inx]
                if _cross2(A, B, C) <= 1e-12:
                    continue
                if all(not _pt_in_tri(all_pts[lp[j]], A, B, C) for j in range(m) if lp[j] not in (ip, ic, inx)):
                    out.append((ip, ic, inx))
                    del lp[i]
                    found = True
                    break
            if not found:
                for i in range(m):
                    ip, ic, inx = lp[(i - 1) % m], lp[i], lp[(i + 1) % m]
                    A, B, C = all_pts[ip], all_pts[ic], all_pts[inx]
                    if _cross2(A, B, C) >= -1e-12:
                        if abs(_cross2(A, B, C)) > 1e-12:
                            out.append((ip, ic, inx))
                        del lp[i]
                        found = True
                        break
                if not found:
                    raise RuntimeError(f"Simple earcut failed on {len(lp)} verts")
        if len(lp) == 3 and abs(_cross2(all_pts[lp[0]], all_pts[lp[1]], all_pts[lp[2]])) > 1e-12:
            out.append((lp[0], lp[1], lp[2]))
        return out

    tri_set = set(tris)
    for ca, cb in constraints:
        if any((ca in t and cb in t) for t in tri_set):
            continue
        A, B = all_pts[ca], all_pts[cb]
        bad_tris = []
        for t in tri_set:
            u, v, w = t
            if (_seg_proper_intersect(A, B, all_pts[u], all_pts[v]) or
                _seg_proper_intersect(A, B, all_pts[v], all_pts[w]) or
                _seg_proper_intersect(A, B, all_pts[w], all_pts[u])):
                bad_tris.append(t)
        if not bad_tris:
            continue
        for t in bad_tris:
            tri_set.remove(t)
        ec = {}
        for a, b, c in bad_tris:
            for u, v in ((a, b), (b, c), (c, a)):
                k = (min(u, v), max(u, v))
                ec[k] = None if k in ec else (u, v)
        adj = {edge[0]: edge[1] for edge in ec.values() if edge is not None}
        loop = [ca]
        cur = adj[ca]
        while cur != ca:
            loop.append(cur)
            cur = adj[cur]
        pos_b = loop.index(cb)
        lower = loop[: pos_b + 1]
        upper = loop[pos_b:] + [ca]
        for t in earcut_simple(lower) + earcut_simple(upper):
            tri_set.add(t)

    tris_list = list(tri_set)
    edge_to_tris = {}
    for ti, (a, b, c) in enumerate(tris_list):
        for u, v in ((a, b), (b, c), (c, a)):
            edge_to_tris.setdefault((min(u, v), max(u, v)), []).append(ti)

    parity = [-1] * len(tris_list)
    queue = []
    super_verts = {s0, s1, s2}
    for ti, (a, b, c) in enumerate(tris_list):
        if a in super_verts or b in super_verts or c in super_verts:
            parity[ti] = 0
            queue.append(ti)
    head = 0
    while head < len(queue):
        ti = queue[head]; head += 1
        a, b, c = tris_list[ti]
        for u, v in ((a, b), (b, c), (c, a)):
            ek = (min(u, v), max(u, v))
            flip = 1 if ek in constraints else 0
            for nb in edge_to_tris[ek]:
                if parity[nb] == -1:
                    parity[nb] = parity[ti] ^ flip
                    queue.append(nb)

    return [t for ti, t in enumerate(tris_list) if parity[ti] == 1]


# ---------------------------------------------------------------------------
# 3D Manifold Mesh Builder & STL Writer
# ---------------------------------------------------------------------------
class MeshBuilder:
    def __init__(self):
        self.verts: List[Tuple[float, float, float]] = []
        self.vmap: Dict[Tuple[int, int, int], int] = {}
        self.tris: List[Tuple[int, int, int]] = []

    def add_vertex(self, x: float, y: float, z: float) -> int:
        key = (round(x * 1e5), round(y * 1e5), round(z * 1e5))
        idx = self.vmap.get(key)
        if idx is None:
            idx = len(self.verts)
            self.verts.append((x, y, z))
            self.vmap[key] = idx
        return idx

    def add_tri(self, i0: int, i1: int, i2: int):
        if i0 == i1 or i1 == i2 or i2 == i0:
            return
        self.tris.append((i0, i1, i2))

    def add_quad(self, i0: int, i1: int, i2: int, i3: int):
        self.add_tri(i0, i1, i2)
        self.add_tri(i0, i2, i3)

    def rotate_x(self, deg: float):
        rad = math.radians(deg)
        c, s = math.cos(rad), math.sin(rad)
        new_verts = []
        for x, y, z in self.verts:
            ny = y * c - z * s
            nz = y * s + z * c
            new_verts.append((x, ny, nz))
        min_z = min(v[2] for v in new_verts)
        self.verts = [(x, y, z - min_z) for x, y, z in new_verts]

    def verify_manifold(self, name: str):
        edge_counts = Counter()
        directed_edges = Counter()
        vol6 = 0.0
        degen = 0
        for a, b, c in self.tris:
            va, vb, vc = self.verts[a], self.verts[b], self.verts[c]
            ux, uy, uz = vb[0] - va[0], vb[1] - va[1], vb[2] - va[2]
            vx, vy, vz = vc[0] - va[0], vc[1] - va[1], vc[2] - va[2]
            cx, cy, cz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            if cx * cx + cy * cy + cz * cz < 1e-18:
                degen += 1
            vol6 += va[0] * (vb[1] * vc[2] - vb[2] * vc[1]) - va[1] * (vb[0] * vc[2] - vb[2] * vc[0]) + va[2] * (vb[0] * vc[1] - vb[1] * vc[0])
            for u, v in ((a, b), (b, c), (c, a)):
                directed_edges[(u, v)] += 1
                edge_counts[(min(u, v), max(u, v))] += 1

        open_edges = sum(1 for cnt in edge_counts.values() if cnt == 1)
        non_manifold = sum(1 for cnt in edge_counts.values() if cnt > 2)
        bad_winding = sum(1 for (u, v), cnt in directed_edges.items() if cnt != 1 or directed_edges.get((v, u), 0) != 1)
        volume = vol6 / 6.0
        print(f"  [{name}] verts={len(self.verts)} tris={len(self.tris)} open={open_edges} non_manifold={non_manifold} bad_wind={bad_winding} degen={degen} vol={volume:.1f} mm^3")
        assert open_edges == 0, f"{name}: {open_edges} open edges!"
        assert non_manifold == 0, f"{name}: {non_manifold} non-manifold edges!"
        assert bad_winding == 0, f"{name}: {bad_winding} inconsistent edge windings!"
        assert degen == 0, f"{name}: {degen} degenerate triangles!"
        assert volume > 0, f"{name}: non-positive volume {volume}!"

    def write_stl(self, path: pathlib.Path, header_text: str):
        pts = np.array(self.verts, dtype=np.float32)
        tris = np.array(self.tris, dtype=np.int32)
        v0 = pts[tris[:, 0]]
        v1 = pts[tris[:, 1]]
        v2 = pts[tris[:, 2]]
        normals = np.cross(v1 - v0, v2 - v0)
        lens = np.linalg.norm(normals, axis=1, keepdims=True)
        normals = np.divide(normals, np.maximum(lens, 1e-12))

        header = header_text.encode("ascii", errors="ignore")[:80].ljust(80, b" ")
        with open(path, "wb") as f:
            f.write(header)
            f.write(struct.pack("<I", len(tris)))
            dt = np.dtype([
                ("n", "<f4", (3,)),
                ("v0", "<f4", (3,)),
                ("v1", "<f4", (3,)),
                ("v2", "<f4", (3,)),
                ("attr", "<u2"),
            ])
            buf = np.empty(len(tris), dtype=dt)
            buf["n"] = normals
            buf["v0"] = v0
            buf["v1"] = v1
            buf["v2"] = v2
            buf["attr"] = 0
            buf.tofile(f)


# ---------------------------------------------------------------------------
# DXF Writer (R2000 ASCII)
# ---------------------------------------------------------------------------
def write_dxf(path: pathlib.Path, layers_polys: Dict[str, List[List[Tuple[float, float]]]]):
    lines = [
        "0", "SECTION",
        "2", "HEADER",
        "9", "$ACADVER", "1", "AC1015",
        "9", "$INSUNITS", "70", "4",
        "0", "ENDSEC",
        "0", "SECTION",
        "2", "TABLES",
        "0", "TABLE", "2", "LAYER", "70", str(len(layers_polys)),
    ]
    colors = {
        "OUTLINE": 7, "SWITCH_CUTOUTS": 3, "STAB_CUTOUTS": 5, "MOUNTING_HOLES": 1,
        "PIN_HOLES": 4, "LED_WINDOWS": 2, "STANDOFF_HOLES": 1, "COMPONENT_RELIEF": 6,
    }
    for lname in layers_polys:
        lines += [
            "0", "LAYER",
            "2", lname,
            "70", "0",
            "62", str(colors.get(lname, 7)),
            "6", "CONTINUOUS",
        ]
    lines += ["0", "ENDTAB", "0", "ENDSEC", "0", "SECTION", "2", "ENTITIES"]
    for lname, polys in layers_polys.items():
        for poly in polys:
            lines += [
                "0", "LWPOLYLINE",
                "8", lname,
                "90", str(len(poly)),
                "70", "1",
            ]
            for x, y in poly:
                lines += ["10", f"{x:.6f}", "20", f"{y:.6f}"]
    lines += ["0", "ENDSEC", "0", "EOF"]
    path.write_text("\n".join(lines) + "\n", encoding="ascii")


# ---------------------------------------------------------------------------
# Keyboard Geometry Builders
# ---------------------------------------------------------------------------
def rect_kicad_to_cad_poly(
    kx_center: float, ky_center: float, angle_deg: float, rot_fn,
    lx0: float, ly0: float, lx1: float, ly1: float, ccw: bool = True
) -> List[Tuple[float, float]]:
    corners = [(lx0, ly0), (lx1, ly0), (lx1, ly1), (lx0, ly1)]
    pts = []
    for lx, ly in corners:
        rx, ry = rot_fn(lx, ly, angle_deg)
        pts.append(kicad_to_cad(kx_center + rx, ky_center + ry))
    return ensure_ccw(pts) if ccw else ensure_cw(pts)


def build_bezel_openings(keys, rot_fn):
    """Build Left, Right+Arrow, and Nav bezel CCW polygons with >= 1.25mm keycap clearance."""
    def keycap_pts(k, margin=1.30):
        hw = (k.w_u * 19.05) / 2.0 - 0.45 + margin
        hh = 19.05 / 2.0 - 0.45 + margin
        return rect_kicad_to_cad_poly(k.x_mm, k.y_mm, k.angle_deg, rot_fn, -hw, -hh, hw, hh, ccw=True)

    def union_key_group(group_keys, margin=1.30):
        by_ang = {}
        for k in group_keys:
            by_ang.setdefault(k.angle_deg, []).append(k)
        poly = None
        for ang, gkeys in by_ang.items():
            rows = {}
            for k in gkeys:
                rx, ry = rot_fn(k.x_mm, k.y_mm, -ang)
                r_key = round(ry / 19.05, 1)
                rows.setdefault(r_key, []).append(k)
            for rk in sorted(rows.keys()):
                r_poly = convex_hull([pt for k in rows[rk] for pt in keycap_pts(k, margin=margin)])
                poly = r_poly if poly is None else union_two_ccw_polys(poly, r_poly)
        return poly

    left_hull = union_key_group([k for k in keys if k.group == "left_tilt"], margin=1.30)

    right_hull = union_key_group([k for k in keys if k.group == "right_tilt"], margin=1.30)
    arr_up = convex_hull([pt for k in keys if k.name == "UP" for pt in keycap_pts(k, margin=1.55)])
    arr_bot = convex_hull([pt for k in keys if k.name in ("LEFT", "DOWN", "RIGHT") for pt in keycap_pts(k, margin=1.55)])
    arr_hull = union_two_ccw_polys(arr_up, arr_bot)
    right_hull = union_two_ccw_polys(right_hull, arr_hull)

    nav_keys = [k for k in keys if k.group == "right_flat" and k.name in ("DEL", "PGUP", "PGDN")]
    nav_hull = convex_hull([pt for k in nav_keys for pt in keycap_pts(k, margin=1.30)])

    bezel_hulls = [left_hull, right_hull, nav_hull]

    bridge_lr = poly_min_edge_dist(left_hull, right_hull)
    bridge_rn = poly_min_edge_dist(right_hull, nav_hull)
    assert bridge_lr >= 4.0, f"Center V-bridge too narrow: {bridge_lr:.2f} mm"
    assert bridge_rn >= 3.5, f"Right-to-Nav bridge too narrow: {bridge_rn:.2f} mm"

    min_cap_clear = 1e9
    for k in keys:
        hw = (k.w_u * 19.05) / 2.0 - 0.45
        hh = 19.05 / 2.0 - 0.45
        cap = rect_kicad_to_cad_poly(k.x_mm, k.y_mm, k.angle_deg, rot_fn, -hw, -hh, hw, hh, ccw=True)
        if k.group == "left_tilt":
            opening = left_hull
        elif k.name in ("DEL", "PGUP", "PGDN"):
            opening = nav_hull
        else:
            opening = right_hull
        for cx, cy in cap:
            assert point_in_poly(cx, cy, opening), f"Keycap {k.name} corner outside bezel opening!"
        d = poly_min_edge_dist(cap, opening)
        min_cap_clear = min(min_cap_clear, d)
    assert min_cap_clear >= 1.2, f"Keycap-to-bezel clearance too small: {min_cap_clear:.2f} mm"
    print(f"  [Bezel check] V-bridge={bridge_lr:.2f} mm, Nav-bridge={bridge_rn:.2f} mm, min keycap clearance={min_cap_clear:.2f} mm")
    return bezel_hulls


def build_plate(vcfg, keys, rot_fn, out_dir: pathlib.Path) -> MeshBuilder:
    pcb_w = vcfg["pcb_w"]
    outer = rounded_rect_poly(0.0, 0.0, pcb_w, PCB_H, PCB_CORNER_R, arc_segs=8)
    sw_holes = []
    stab_holes = []
    mnt_holes = []

    for k in keys:
        sw_holes.append(rect_kicad_to_cad_poly(k.x_mm, k.y_mm, k.angle_deg, rot_fn, -7.0, -7.0, 7.0, 7.0, ccw=False))
        if k.w_u >= 2.0:
            for sx in (-STAB_X_OFF, STAB_X_OFF):
                stab_holes.append(rect_kicad_to_cad_poly(
                    k.x_mm, k.y_mm, k.angle_deg, rot_fn,
                    sx - STAB_W / 2.0, STAB_Y_KICAD_MIN,
                    sx + STAB_W / 2.0, STAB_Y_KICAD_MAX,
                    ccw=False,
                ))
    for kx, ky in vcfg["mounting_holes"]:
        cx, cy = kicad_to_cad(kx, ky)
        mnt_holes.append(circle_poly(cx, cy, PLATE_MOUNT_HOLE_D / 2.0, segs=20, ccw=False))

    write_dxf(
        out_dir / "plate.dxf",
        {
            "OUTLINE": [outer],
            "SWITCH_CUTOUTS": sw_holes,
            "STAB_CUTOUTS": stab_holes,
            "MOUNTING_HOLES": mnt_holes,
        },
    )

    mb = MeshBuilder()
    pts_2d: List[Tuple[float, float]] = []
    def add_loop(loop_pts):
        idxs = []
        for x, y in loop_pts:
            idxs.append(len(pts_2d))
            pts_2d.append((x, y))
        return idxs

    outer_i = add_loop(outer)
    all_holes = sw_holes + stab_holes + mnt_holes
    holes_i = [add_loop(h) for h in all_holes]
    tris_2d = triangulate_polygon_indexed(outer_i, holes_i, pts_2d)

    bot_v = [mb.add_vertex(x, y, 0.0) for x, y in pts_2d]
    top_v = [mb.add_vertex(x, y, PLATE_THICK) for x, y in pts_2d]
    for a, b, c in tris_2d:
        mb.add_tri(bot_v[a], bot_v[c], bot_v[b])
        mb.add_tri(top_v[a], top_v[b], top_v[c])
    for loop in [outer_i] + holes_i:
        n = len(loop)
        for i in range(n):
            a, b = loop[i], loop[(i + 1) % n]
            mb.add_quad(bot_v[a], bot_v[b], top_v[b], top_v[a])
    mb.verify_manifold("plate")
    mb.write_stl(out_dir / "plate.stl", f"Arisu68-SR Switch Plate 1.5mm")
    return mb


def build_case_top(vcfg, bezel_hulls, out_dir: pathlib.Path) -> MeshBuilder:
    pcb_w = vcfg["pcb_w"]
    ox0, oy0 = -CAVITY_CLEARANCE - WALL_THICK, -CAVITY_CLEARANCE - WALL_THICK
    ox1, oy1 = pcb_w + CAVITY_CLEARANCE + WALL_THICK, PCB_H + CAVITY_CLEARANCE + WALL_THICK
    ix0, iy0 = -CAVITY_CLEARANCE, -CAVITY_CLEARANCE
    ix1, iy1 = pcb_w + CAVITY_CLEARANCE, PCB_H + CAVITY_CLEARANCE

    outer = rounded_rect_poly(ox0, oy0, ox1, oy1, CASE_CORNER_R, arc_segs=8)
    cavity_ccw = rounded_rect_poly(ix0, iy0, ix1, iy1, CAVITY_CORNER_R, arc_segs=8)
    cavity_cw = ensure_cw(cavity_ccw)
    bezel_cws = [ensure_cw(h) for h in bezel_hulls]

    y_front_screw = oy0 + WALL_THICK / 2.0
    y_rear_screw = oy1 - WALL_THICK / 2.0
    screw_pts = [(sx, y_front_screw) for sx in vcfg["case_screws_x_front"]] + [
        (sx, y_rear_screw) for sx in vcfg["case_screws_x_rear"]
    ]
    insert_holes_cw = [circle_poly(sx, sy, INSERT_D / 2.0, segs=20, ccw=False) for sx, sy in screw_pts]

    mb = MeshBuilder()
    pts_2d: List[Tuple[float, float]] = []
    def add_loop(loop_pts):
        idxs = []
        for x, y in loop_pts:
            idxs.append(len(pts_2d))
            pts_2d.append((x, y))
        return idxs

    outer_i = add_loop(outer)
    cav_cw_i = add_loop(cavity_cw)
    cav_ccw_i = list(reversed(cav_cw_i))
    bezel_cw_i = [add_loop(h) for h in bezel_cws]
    ins_cw_i = [add_loop(h) for h in insert_holes_cw]
    ins_ccw_i = [list(reversed(h)) for h in ins_cw_i]

    # 1. Bottom face Z=0 (normal -Z): outer \ (cavity + 6*inserts)
    bot_tris = triangulate_polygon_indexed(outer_i, [cav_cw_i] + ins_cw_i, pts_2d)
    # 2. Horizontal shelf Z=TOP_RECESS_H (normal -Z): cavity \ bezel_openings
    shelf_tris = triangulate_polygon_indexed(cav_ccw_i, bezel_cw_i, pts_2d)
    # 3. Top face Z=Z_TOP_HEIGHT (normal +Z): outer \ bezel_openings
    top_tris = triangulate_polygon_indexed(outer_i, bezel_cw_i, pts_2d)
    # 4. Blind insert hole caps at Z=INSERT_DEPTH (normal -Z)
    cap_tris_list = [triangulate_polygon_indexed(h, [], pts_2d) for h in ins_ccw_i]

    v0 = [mb.add_vertex(x, y, 0.0) for x, y in pts_2d]
    v_rec = [mb.add_vertex(x, y, TOP_RECESS_H) for x, y in pts_2d]
    v_ins = [mb.add_vertex(x, y, INSERT_DEPTH) for x, y in pts_2d]
    v_top = [mb.add_vertex(x, y, Z_TOP_HEIGHT) for x, y in pts_2d]

    for a, b, c in bot_tris:
        mb.add_tri(v0[a], v0[c], v0[b])
    for a, b, c in shelf_tris:
        mb.add_tri(v_rec[a], v_rec[c], v_rec[b])
    for a, b, c in top_tris:
        mb.add_tri(v_top[a], v_top[b], v_top[c])
    for c_tris in cap_tris_list:
        for a, b, c in c_tris:
            mb.add_tri(v_ins[a], v_ins[c], v_ins[b])

    # Vertical walls
    def extrude_wall(loop, va, vb):
        n = len(loop)
        for i in range(n):
            p, q = loop[i], loop[(i + 1) % n]
            mb.add_quad(va[p], va[q], vb[q], vb[p])

    extrude_wall(outer_i, v0, v_top)
    extrude_wall(cav_cw_i, v0, v_rec)
    for bh in bezel_cw_i:
        extrude_wall(bh, v_rec, v_top)
    for h in ins_cw_i:
        extrude_wall(h, v0, v_ins)

    mb.verify_manifold("case_top")
    mb.write_stl(out_dir / "case_top.stl", f"Arisu68-SR Top Bezel")
    return mb


def build_case_bottom(vcfg, out_dir: pathlib.Path) -> MeshBuilder:
    pcb_w = vcfg["pcb_w"]
    ox0, oy0 = -CAVITY_CLEARANCE - WALL_THICK, -CAVITY_CLEARANCE - WALL_THICK
    ox1, oy1 = pcb_w + CAVITY_CLEARANCE + WALL_THICK, PCB_H + CAVITY_CLEARANCE + WALL_THICK
    ix0, iy0 = -CAVITY_CLEARANCE, -CAVITY_CLEARANCE
    ix1, iy1 = pcb_w + CAVITY_CLEARANCE, PCB_H + CAVITY_CLEARANCE

    z_floor = vcfg["z_floor"]
    z_usb_bot = vcfg["usb_z_bot"]
    z_usb_top = vcfg["usb_z_top"]
    xu0 = vcfg["usb_cx"] - vcfg["usb_w"] / 2.0
    xu1 = vcfg["usb_cx"] + vcfg["usb_w"] / 2.0

    def z_base(y: float) -> float:
        return z_floor - 3.0 - (y - oy0) * TAN_TILT

    outer = rounded_rect_poly(ox0, oy0, ox1, oy1, CASE_CORNER_R, arc_segs=8, extra_top_xs=[xu0, xu1])
    cavity_ccw = rounded_rect_poly(ix0, iy0, ix1, iy1, CAVITY_CORNER_R, arc_segs=8, extra_top_xs=[xu0, xu1])
    cavity_cw = ensure_cw(cavity_ccw)

    y_front_screw = oy0 + WALL_THICK / 2.0
    y_rear_screw = oy1 - WALL_THICK / 2.0
    screw_pts = [(sx, y_front_screw) for sx in vcfg["case_screws_x_front"]] + [
        (sx, y_rear_screw) for sx in vcfg["case_screws_x_rear"]
    ]
    cbore_cw = [circle_poly(sx, sy, SCREW_CBORE_D / 2.0, segs=20, ccw=False) for sx, sy in screw_pts]
    cbore_ccw = [list(reversed(h)) for h in cbore_cw]
    thru_cw = [circle_poly(sx, sy, SCREW_THROUGH_D / 2.0, segs=20, ccw=False) for sx, sy in screw_pts]

    standoff_pts = [kicad_to_cad(kx, ky) for kx, ky in vcfg["mounting_holes"]]
    st_od_cw = [circle_poly(sx, sy, STANDOFF_OD / 2.0, segs=24, ccw=False) for sx, sy in standoff_pts]
    st_od_ccw = [list(reversed(h)) for h in st_od_cw]
    st_id_cw = [circle_poly(sx, sy, STANDOFF_ID / 2.0, segs=20, ccw=False) for sx, sy in standoff_pts]
    st_id_ccw = [list(reversed(h)) for h in st_id_cw]

    mb = MeshBuilder()
    pts_2d: List[Tuple[float, float]] = []
    def add_loop(loop_pts):
        idxs = []
        for x, y in loop_pts:
            idxs.append(len(pts_2d))
            pts_2d.append((x, y))
        return idxs

    outer_i = add_loop(outer)
    cav_ccw_i = add_loop(cavity_ccw)
    cav_cw_i = list(reversed(cav_ccw_i))
    cbore_cw_i = [add_loop(h) for h in cbore_cw]
    cbore_ccw_i = [list(reversed(h)) for h in cbore_cw_i]
    thru_cw_i = [add_loop(h) for h in thru_cw]
    st_od_cw_i = [add_loop(h) for h in st_od_cw]
    st_od_ccw_i = [list(reversed(h)) for h in st_od_cw_i]
    st_id_cw_i = [add_loop(h) for h in st_id_cw]
    st_id_ccw_i = [list(reversed(h)) for h in st_id_cw_i]

    # 2D triangulations
    bot_tris = triangulate_polygon_indexed(outer_i, cbore_cw_i, pts_2d)
    rim_tris = triangulate_polygon_indexed(outer_i, [cav_cw_i] + thru_cw_i, pts_2d)
    floor_tris = triangulate_polygon_indexed(cav_ccw_i, st_od_cw_i, pts_2d)
    step_tris_list = [triangulate_polygon_indexed(cb_o, [th_i], pts_2d) for cb_o, th_i in zip(cbore_ccw_i, thru_cw_i)]
    st_top_tris_list = [triangulate_polygon_indexed(so, [si], pts_2d) for so, si in zip(st_od_ccw_i, st_id_cw_i)]
    st_cap_tris_list = [triangulate_polygon_indexed(si, [], pts_2d) for si in st_id_ccw_i]

    # 3D vertices
    v_base = [mb.add_vertex(x, y, z_base(y)) for x, y in pts_2d]
    v_step = [mb.add_vertex(x, y, z_base(y) + SCREW_CBORE_H) for x, y in pts_2d]
    v_floor = [mb.add_vertex(x, y, z_floor) for x, y in pts_2d]
    v_ubot = [mb.add_vertex(x, y, z_usb_bot) for x, y in pts_2d]
    v_utop = [mb.add_vertex(x, y, z_usb_top) for x, y in pts_2d]
    v_top = [mb.add_vertex(x, y, Z_PARTING) for x, y in pts_2d]
    v_st_top = [mb.add_vertex(x, y, 0.0) for x, y in pts_2d]
    v_st_cap = [mb.add_vertex(x, y, z_floor + 1.5) for x, y in pts_2d]

    # Horizontal / sloped faces
    for a, b, c in bot_tris:
        mb.add_tri(v_base[a], v_base[c], v_base[b])
    for a, b, c in rim_tris:
        mb.add_tri(v_top[a], v_top[b], v_top[c])
    for a, b, c in floor_tris:
        mb.add_tri(v_floor[a], v_floor[b], v_floor[c])
    for s_tris in step_tris_list:
        for a, b, c in s_tris:
            mb.add_tri(v_step[a], v_step[c], v_step[b])
    for st_tris in st_top_tris_list:
        for a, b, c in st_tris:
            mb.add_tri(v_st_top[a], v_st_top[b], v_st_top[c])
    for sc_tris in st_cap_tris_list:
        for a, b, c in sc_tris:
            mb.add_tri(v_st_cap[a], v_st_cap[b], v_st_cap[c])

    # Flange screw & standoff walls
    def extrude_wall(loop, va, vb):
        n = len(loop)
        for i in range(n):
            p, q = loop[i], loop[(i + 1) % n]
            mb.add_quad(va[p], va[q], vb[q], vb[p])

    for cb, th in zip(cbore_cw_i, thru_cw_i):
        extrude_wall(cb, v_base, v_step)
        extrude_wall(th, v_step, v_top)
    for so, si in zip(st_od_cw_i, st_id_cw_i):
        # Standoff outer wall faces OUTWARD (use reversed = CCW)
        extrude_wall(list(reversed(so)), v_floor, v_st_top)
        # Standoff bore wall faces INWARD (CW)
        extrude_wall(si, v_st_cap, v_st_top)

    # Outer & Inner perimeter walls with 3 Z-bands and USB-C cutout
    def is_usb_edge(p_idx, q_idx, y_target):
        x1, y1 = pts_2d[p_idx]
        x2, y2 = pts_2d[q_idx]
        if abs(y1 - y_target) < 1e-6 and abs(y2 - y_target) < 1e-6:
            mx = 0.5 * (x1 + x2)
            if xu0 < mx < xu1:
                return True
        return False

    for i in range(len(outer_i)):
        p, q = outer_i[i], outer_i[(i + 1) % len(outer_i)]
        mb.add_quad(v_base[p], v_base[q], v_ubot[q], v_ubot[p])
        if not is_usb_edge(p, q, oy1):
            mb.add_quad(v_ubot[p], v_ubot[q], v_utop[q], v_utop[p])
        mb.add_quad(v_utop[p], v_utop[q], v_top[q], v_top[p])

    for i in range(len(cav_cw_i)):
        p, q = cav_cw_i[i], cav_cw_i[(i + 1) % len(cav_cw_i)]
        mb.add_quad(v_floor[p], v_floor[q], v_ubot[q], v_ubot[p])
        if not is_usb_edge(p, q, iy1):
            mb.add_quad(v_ubot[p], v_ubot[q], v_utop[q], v_utop[p])
        mb.add_quad(v_utop[p], v_utop[q], v_top[q], v_top[p])

    # USB-C tunnel walls (sill, lintel, left cheek, right cheek)
    def find_idx(loop, x_t, y_t):
        for idx in loop:
            if abs(pts_2d[idx][0] - x_t) < 1e-5 and abs(pts_2d[idx][1] - y_t) < 1e-5:
                return idx
        raise RuntimeError(f"USB vertex not found: {(x_t, y_t)}")

    u_or = find_idx(outer_i, xu1, oy1)
    u_ol = find_idx(outer_i, xu0, oy1)
    u_ir = find_idx(cav_cw_i, xu1, iy1)
    u_il = find_idx(cav_cw_i, xu0, iy1)

    # Sill at Z_usb_bot (normal +Z)
    mb.add_quad(v_ubot[u_ir], v_ubot[u_or], v_ubot[u_ol], v_ubot[u_il])
    # Lintel at Z_usb_top (normal -Z)
    mb.add_quad(v_utop[u_ir], v_utop[u_il], v_utop[u_ol], v_utop[u_or])
    # Right cheek at x=xu1 (normal -X)
    mb.add_quad(v_ubot[u_or], v_ubot[u_ir], v_utop[u_ir], v_utop[u_or])
    # Left cheek at x=xu0 (normal +X)
    mb.add_quad(v_ubot[u_il], v_ubot[u_ol], v_utop[u_ol], v_utop[u_il])

    # Rotate -6 deg around X so the sloped desk-facing bottom sits flat on Z=0 for 3D printing!
    mb.rotate_x(-TILT_DEG)
    mb.verify_manifold("case_bottom")
    mb.write_stl(out_dir / "case_bottom.stl", f"Arisu68-SR Bottom Case (6 deg)")
    return mb


# ---------------------------------------------------------------------------
# OpenSCAD Source Export
# ---------------------------------------------------------------------------
def write_scad_files(vcfg, out_dir: pathlib.Path):
    pcb_w = vcfg["pcb_w"]
    z_floor = vcfg["z_floor"]
    (out_dir / "plate.scad").write_text(
        f'// {vcfg["title"]} - Switch Plate (1.5mm)\n'
        f'// Print / laser-cut flat on Z=0\n'
        f'import("plate.stl");\n',
        encoding="utf-8",
    )
    (out_dir / "case_top.scad").write_text(
        f'// {vcfg["title"]} - Top Frame / Bezel\n'
        f'// Print-ready flat on Z=0 (total height {Z_TOP_HEIGHT} mm)\n'
        f'import("case_top.stl");\n',
        encoding="utf-8",
    )
    (out_dir / "case_bottom.scad").write_text(
        f'// {vcfg["title"]} - 6 deg Bottom Case (cavity floor Z={z_floor} mm)\n'
        f'// Print-ready with desk-facing bottom flat on Z=0\n'
        f'import("case_bottom.stl");\n',
        encoding="utf-8",
    )


# ---------------------------------------------------------------------------
# High-Res Multi-View Preview Renderer
# ---------------------------------------------------------------------------
def render_preview(vname: str, vcfg, keys, rot_fn, bezel_hulls,
                   mb_plate: MeshBuilder, mb_top: MeshBuilder, mb_bot: MeshBuilder, out_dir: pathlib.Path):
    W, H = 2200, 1400
    img = Image.new("RGB", (W, H), (22, 24, 30))
    draw = ImageDraw.Draw(img)
    pcb_w = vcfg["pcb_w"]

    # Panel 1 (Top-Left): 2D Top-Down Plate + Stabilizer + Keycap + Bezel Overlay
    s2 = min(1050.0 / (pcb_w + 24.0), 580.0 / (PCB_H + 24.0))
    ox2, oy2 = 55.0, 560.0  # CAD (0,0) -> pixel (ox2, oy2), Y goes UP
    def p2(x, y):
        return (ox2 + (x + 10.0) * s2, oy2 - (y + 10.0) * s2)

    draw.text((30, 18), f"{vcfg['title']}  |  CAD Verification Preview", fill=(235, 240, 248))
    draw.text((30, 42), "1. Top-Down Assembly: Outer Case + Top Bezel + 1.5mm Plate + 68x MX + 5x PCB Stabilizers", fill=(160, 175, 198))

    # Case outer
    ox0, oy0 = -CAVITY_CLEARANCE - WALL_THICK, -CAVITY_CLEARANCE - WALL_THICK
    ox1, oy1 = pcb_w + CAVITY_CLEARANCE + WALL_THICK, PCB_H + CAVITY_CLEARANCE + WALL_THICK
    case_poly = rounded_rect_poly(ox0, oy0, ox1, oy1, CASE_CORNER_R, 6)
    draw.polygon([p2(x, y) for x, y in case_poly], fill=(42, 46, 56), outline=(120, 132, 155))
    plate_poly = rounded_rect_poly(0, 0, pcb_w, PCB_H, PCB_CORNER_R, 6)
    draw.polygon([p2(x, y) for x, y in plate_poly], fill=(54, 62, 76), outline=(150, 170, 200))

    for h in bezel_hulls:
        draw.polygon([p2(x, y) for x, y in h], outline=(105, 210, 170))

    for k in keys:
        sw = rect_kicad_to_cad_poly(k.x_mm, k.y_mm, k.angle_deg, rot_fn, -7.0, -7.0, 7.0, 7.0)
        draw.polygon([p2(x, y) for x, y in sw], fill=(28, 30, 36), outline=(95, 190, 240))
        if k.w_u >= 2.0:
            for sx in (-STAB_X_OFF, STAB_X_OFF):
                st = rect_kicad_to_cad_poly(
                    k.x_mm, k.y_mm, k.angle_deg, rot_fn,
                    sx - STAB_W / 2.0, STAB_Y_KICAD_MIN, sx + STAB_W / 2.0, STAB_Y_KICAD_MAX
                )
                draw.polygon([p2(x, y) for x, y in st], fill=(28, 30, 36), outline=(255, 185, 90))

    for kx, ky in vcfg["mounting_holes"]:
        cx, cy = kicad_to_cad(kx, ky)
        px, py = p2(cx, cy)
        r = 2.8 * s2
        draw.ellipse((px - r, py - r, px + r, py + r), outline=(255, 110, 110))

    # Panel 2 (Bottom-Left): 6 deg Cross-Section Schematic
    draw.text((30, 660), f"2. Side Profile (6 deg Ergonomic Angle, Cavity Floor Z={vcfg['z_floor']} mm, USB-C Cutout)", fill=(160, 175, 198))
    sx0, sy0 = 120.0, 1180.0
    ss = 3.8
    def ps(y_cad, z_cad):
        # y_cad rotated +6 deg around (0,0) for display
        return (sx0 + (y_cad + 10.0) * ss, sy0 - (z_cad + 35.0) * ss)

    # Draw bottom case profile tilted +6 deg on desk
    ys = np.linspace(oy0, oy1, 20)
    z_floor = vcfg["z_floor"]
    bot_pts_s = []
    for y in ys:
        zb = z_floor - 3.0 - (y - oy0) * TAN_TILT
        # Rotate +6 deg around (oy0, z_floor - 3.0)
        c, s = math.cos(TILT_RAD), math.sin(TILT_RAD)
        dy = y - oy0
        dz = zb - (z_floor - 3.0)
        bot_pts_s.append(ps(oy0 + dy * c - dz * s, (z_floor - 3.0) + dy * s + dz * c))
    for y in reversed(ys):
        c, s = math.cos(TILT_RAD), math.sin(TILT_RAD)
        dy = y - oy0
        dz = Z_PARTING - (z_floor - 3.0)
        bot_pts_s.append(ps(oy0 + dy * c - dz * s, (z_floor - 3.0) + dy * s + dz * c))
    draw.polygon(bot_pts_s, fill=(68, 76, 94), outline=(170, 185, 210))

    # Draw top bezel tilted +6 deg
    top_pts_s = []
    for y, z in [(oy0, Z_PARTING), (oy1, Z_PARTING), (oy1, Z_PARTING + Z_TOP_HEIGHT), (oy0, Z_PARTING + Z_TOP_HEIGHT)]:
        c, s = math.cos(TILT_RAD), math.sin(TILT_RAD)
        dy = y - oy0
        dz = z - (z_floor - 3.0)
        top_pts_s.append(ps(oy0 + dy * c - dz * s, (z_floor - 3.0) + dy * s + dz * c))
    draw.polygon(top_pts_s, fill=(92, 104, 128), outline=(200, 215, 240))

    # Panel 3 (Right Half): Shaded 3D Isometric Exploded Assembly of actual STL meshes
    draw.text((1160, 42), "3. 3D Shaded Exploded Assembly (Actual STL Meshes)", fill=(160, 175, 198))
    parts = [
        (mb_bot, (0.0, 0.0, 0.0), (110, 126, 152), False),
        (mb_plate, (0.0, 0.0, 62.0), (165, 195, 225), True),
        (mb_top, (0.0, 0.0, 124.0), (140, 165, 200), True),
    ]
    yaw = math.radians(-38.0)
    pitch = math.radians(28.0)
    cy_a, sy_a = math.cos(yaw), math.sin(yaw)
    cp_a, sp_a = math.cos(pitch), math.sin(pitch)
    lx, ly, lz = 0.45, -0.55, 0.70

    for mb, (dx, dy, dz), base_rgb, tilt_it in parts:
        part_tris = []
        v_arr = np.array(mb.verts, dtype=np.float64)
        if tilt_it:
            c6, s6 = math.cos(TILT_RAD), math.sin(TILT_RAD)
            ny = v_arr[:, 1] * c6 - v_arr[:, 2] * s6
            nz = v_arr[:, 1] * s6 + v_arr[:, 2] * c6
            v_arr[:, 1] = ny
            v_arr[:, 2] = nz
        v_arr[:, 0] += dx - pcb_w / 2.0
        v_arr[:, 1] += dy - PCB_H / 2.0
        v_arr[:, 2] += dz

        # Rotate yaw (around Z) then pitch (around X)
        x1 = v_arr[:, 0] * cy_a - v_arr[:, 1] * sy_a
        y1 = v_arr[:, 0] * sy_a + v_arr[:, 1] * cy_a
        z1 = v_arr[:, 2]
        y2 = y1 * cp_a - z1 * sp_a
        z2 = y1 * sp_a + z1 * cp_a

        t_arr = np.array(mb.tris, dtype=np.int32)
        p0 = np.stack([x1[t_arr[:, 0]], y2[t_arr[:, 0]], z2[t_arr[:, 0]]], axis=1)
        p1 = np.stack([x1[t_arr[:, 1]], y2[t_arr[:, 1]], z2[t_arr[:, 1]]], axis=1)
        p2_v = np.stack([x1[t_arr[:, 2]], y2[t_arr[:, 2]], z2[t_arr[:, 2]]], axis=1)
        nrm = np.cross(p1 - p0, p2_v - p0)
        nlen = np.linalg.norm(nrm, axis=1, keepdims=True)
        nrm = np.divide(nrm, np.maximum(nlen, 1e-9))
        # Painter's algorithm depth = mean y2 (into screen); draw back-to-front per part
        depth = (p0[:, 1] + p1[:, 1] + p2_v[:, 1]) / 3.0
        shade = np.clip(0.38 + 0.62 * np.abs(nrm[:, 0] * lx + nrm[:, 1] * ly + nrm[:, 2] * lz), 0.25, 1.0)
        for k in range(len(t_arr)):
            if nrm[k, 1] > 0.05:
                continue
            s_val = float(shade[k])
            col = (int(base_rgb[0] * s_val), int(base_rgb[1] * s_val), int(base_rgb[2] * s_val))
            pts_px = [
                (1660.0 + float(p0[k, 0]) * 2.20, 880.0 - float(p0[k, 2]) * 2.20),
                (1660.0 + float(p1[k, 0]) * 2.20, 880.0 - float(p1[k, 2]) * 2.20),
                (1660.0 + float(p2_v[k, 0]) * 2.20, 880.0 - float(p2_v[k, 2]) * 2.20),
            ]
            part_tris.append((float(depth[k]), pts_px, col))

        part_tris.sort(key=lambda item: item[0], reverse=True)
        for _, pts_px, col in part_tris:
            draw.polygon(pts_px, fill=col)

    img.save(out_dir / "preview_cad.png")
    print(f"  Saved {out_dir / 'preview_cad.png'}")


# ---------------------------------------------------------------------------
# Acoustic Dampening Kit (3.5mm PORON Plate Foam, 0.5mm IXPE / PET, Case Foam)
# ---------------------------------------------------------------------------
def build_acoustic_kit(vname: str, vcfg, keys, rot_fn, out_dir: pathlib.Path):
    pcb_w = vcfg["pcb_w"]
    foam_outer = rounded_rect_poly(0.5, 0.5, pcb_w - 0.5, PCB_H - 0.5, 2.5, arc_segs=8)

    # 1. 3.5 mm PORON Plate Foam (between PCB Z=1.6 and Plate Z=5.1)
    pf_sw = []
    for k in keys:
        if k.w_u >= 2.0:
            pf_sw.append(rect_kicad_to_cad_poly(k.x_mm, k.y_mm, k.angle_deg, rot_fn, -15.5, -7.0, 15.5, 8.6, ccw=False))
        else:
            pf_sw.append(rect_kicad_to_cad_poly(k.x_mm, k.y_mm, k.angle_deg, rot_fn, -7.0, -7.0, 7.0, 7.0, ccw=False))
    pf_mnt = [circle_poly(*kicad_to_cad(kx, ky), 3.0, segs=20, ccw=False) for kx, ky in vcfg["mounting_holes"]]
    write_dxf(
        out_dir / "foam_plate_poron_3.5mm.dxf",
        {"OUTLINE": [foam_outer], "SWITCH_CUTOUTS": pf_sw, "MOUNTING_HOLES": pf_mnt},
    )

    # 2. 0.5 mm IXPE Switch Pad (also compatible with 0.125 mm PET sound sheet)
    ix_pins = []
    ix_leds = []
    ix_stabs = []
    pin_specs = [
        (0.0, 0.0, 2.1),      # Center stem pole (Ø4.2)
        (-5.08, 0.0, 1.0),    # Left PCB pin (Ø2.0)
        (5.08, 0.0, 1.0),     # Right PCB pin (Ø2.0)
        (-3.81, -2.54, 1.1),  # Switch pin 1 (Ø2.2)
        (2.54, -5.08, 1.1),   # Switch pin 2 (Ø2.2)
    ]
    for k in keys:
        for lx, ly, rad in pin_specs:
            rx, ry = rot_fn(lx, ly, k.angle_deg)
            cx, cy = kicad_to_cad(k.x_mm + rx, k.y_mm + ry)
            ix_pins.append(circle_poly(cx, cy, rad, segs=16, ccw=False))
        # South-facing SK6812 MINI-E window at (0, +5.08) in KiCad local frame
        ix_leds.append(rect_kicad_to_cad_poly(k.x_mm, k.y_mm, k.angle_deg, rot_fn, -2.0, 3.28, 2.0, 6.78, ccw=False))
        if k.w_u >= 2.0:
            for sx in (-STAB_X_OFF, STAB_X_OFF):
                ix_stabs.append(rect_kicad_to_cad_poly(
                    k.x_mm, k.y_mm, k.angle_deg, rot_fn, sx - 3.6, -6.9, sx + 3.6, 8.5, ccw=False
                ))
            # Stabilizer wire relief slot
            ix_stabs.append(rect_kicad_to_cad_poly(k.x_mm, k.y_mm, k.angle_deg, rot_fn, -8.3, 7.3, 8.3, 9.4, ccw=False))
    ix_mnt = [circle_poly(*kicad_to_cad(kx, ky), 2.5, segs=20, ccw=False) for kx, ky in vcfg["mounting_holes"]]
    write_dxf(
        out_dir / "pad_ixpe_0.5mm.dxf",
        {
            "OUTLINE": [foam_outer],
            "PIN_HOLES": ix_pins,
            "LED_WINDOWS": ix_leds,
            "STAB_CUTOUTS": ix_stabs,
            "MOUNTING_HOLES": ix_mnt,
        },
    )

    # 3. PORON Case Foam (2.0 mm for wroom, 3.0 mm for devkit)
    cf_outer = rounded_rect_poly(-0.2, -0.2, pcb_w + 0.2, PCB_H + 0.2, 3.1, arc_segs=8)
    cf_standoffs = [circle_poly(*kicad_to_cad(kx, ky), 3.2, segs=20, ccw=False) for kx, ky in vcfg["mounting_holes"]]
    if vname == "arisu68_sr_wroom":
        # U1 ESP32-S3-WROOM-1 RF & thermal relief pocket
        cf_relief = [ensure_cw([(142.0, 103.0), (166.0, 103.0), (166.0, 129.0), (142.0, 129.0)])]
        cf_label = "3. 2.0 mm PORON Case Foam (U1 WROOM Relief)"
    else:
        # U1 Waveshare DevKit + 2x22P header drop-through cutout
        cf_relief = [ensure_cw([(148.0, 63.0), (179.0, 63.0), (179.0, 129.0), (148.0, 129.0)])]
        cf_label = "3. 3.0 mm PORON Case Foam (DevKit + Headers Cutout)"
    write_dxf(
        out_dir / "foam_case_poron.dxf",
        {"OUTLINE": [cf_outer], "STANDOFF_HOLES": cf_standoffs, "COMPONENT_RELIEF": cf_relief},
    )
    print(f"  [Acoustic kit] Generated plate foam, IXPE/PET pad, and case foam DXFs")

    # 4. Visual Preview of all 3 Acoustic Layers
    W, H = 1800, 1650
    img = Image.new("RGB", (W, H), (22, 24, 30))
    draw = ImageDraw.Draw(img)
    draw.text((30, 18), f"{vcfg['title']}  |  Acoustic Dampening Kit (PORON + IXPE/PET)", fill=(235, 240, 248))

    panels = [
        ("1. 3.5 mm PORON Plate Foam (between PCB & Plate)", 70.0, foam_outer, [
            (pf_sw, (28, 30, 36), (95, 190, 240)),
            (pf_mnt, (28, 30, 36), (255, 110, 110)),
        ]),
        ("2. 0.5 mm IXPE Switch Pad / 0.125 mm PET Sheet (on PCB top)", 590.0, foam_outer, [
            (ix_pins, (28, 30, 36), (110, 215, 165)),
            (ix_leds, (28, 30, 36), (255, 220, 100)),
            (ix_stabs, (28, 30, 36), (255, 160, 80)),
            (ix_mnt, (28, 30, 36), (255, 110, 110)),
        ]),
        (cf_label, 1110.0, cf_outer, [
            (cf_standoffs, (28, 30, 36), (255, 110, 110)),
            (cf_relief, (28, 30, 36), (210, 130, 255)),
        ]),
    ]
    scale = min(1680.0 / (pcb_w + 10.0), 430.0 / (PCB_H + 10.0))
    for title, y_top, outer_p, layers in panels:
        draw.text((40, y_top), title, fill=(180, 195, 220))
        ox = 55.0
        oy = y_top + 455.0
        def pt_px(x, y):
            return (ox + (x + 2.0) * scale, oy - (y + 2.0) * scale)
        draw.polygon([pt_px(x, y) for x, y in outer_p], fill=(48, 54, 66), outline=(160, 175, 200))
        for polys, fill_c, out_c in layers:
            for poly in polys:
                draw.polygon([pt_px(x, y) for x, y in poly], fill=fill_c, outline=out_c)

    img.save(out_dir / "preview_foams.png")
    print(f"  Saved {out_dir / 'preview_foams.png'}")


def main():
    for vname, vcfg in VARIANTS.items():
        print(f"=== Generating Mechanical CAD for {vname} ===")
        out_dir = MECH_DIR / vname
        out_dir.mkdir(parents=True, exist_ok=True)
        mod = load_layout_module(vcfg["layout_py"])
        keys = mod.build_arisu68_layout()
        rot_fn = mod.rot_point

        bezel_hulls = build_bezel_openings(keys, rot_fn)
        mb_plate = build_plate(vcfg, keys, rot_fn, out_dir)
        mb_top = build_case_top(vcfg, bezel_hulls, out_dir)
        mb_bot = build_case_bottom(vcfg, out_dir)
        write_scad_files(vcfg, out_dir)
        render_preview(vname, vcfg, keys, rot_fn, bezel_hulls, mb_plate, mb_top, mb_bot, out_dir)
        build_acoustic_kit(vname, vcfg, keys, rot_fn, out_dir)


if __name__ == "__main__":
    main()
