import math
from dataclasses import dataclass
from typing import List, Tuple

U = 19.05  # 1u standard Cherry MX pitch in mm
CAP_MARGIN = 0.45  # keycap skirt half-gap: 18.15mm cap on 19.05mm grid -> 0.45mm margin each side

@dataclass
class KeySpec:
    idx: int          # 1..68
    label: str        # Legend
    name: str         # Net/ref suffix
    w_u: float        # Key width in U
    x_mm: float       # Center X in mm (PCB top view, +X right)
    y_mm: float       # Center Y in mm (PCB top view, +Y down)
    angle_deg: float  # KiCad footprint rotation in deg (CCW positive in KiCad)
    group: str        # 'left_flat', 'left_tilt', 'right_tilt', 'right_flat'

def rot_point(lx: float, ly: float, angle_kicad_deg: float) -> Tuple[float, float]:
    r"""
    In KiCad Y-down coordinate system, positive footprint rotation rotates CCW on screen:
      x' = x*cos(a) + y*sin(a)
      y' = -x*sin(a) + y*cos(a)
    Let's verify: if a = -10 deg (CW rotation on screen):
      x_local=(1,0) -> (cos(-10), -sin(-10)) = (+0.985, +0.174) -> slopes DOWN-RIGHT (\)!
      y_local=(0,1) -> (sin(-10), cos(-10)) = (-0.174, +0.985) -> column leans DOWN-LEFT (/)!
    If a = +10 deg (CCW rotation on screen):
      x_local=(1,0) -> (cos(10), -sin(10)) = (+0.985, -0.174) -> slopes UP-RIGHT (/)!
      y_local=(0,1) -> (sin(10), cos(10)) = (+0.174, +0.985) -> column leans DOWN-RIGHT (\)!
    This matches Keychron Q8 / TGR Alice ergonomic V-split!
    """
    rad = math.radians(angle_kicad_deg)
    c, s = math.cos(rad), math.sin(rad)
    return (lx * c + ly * s, -lx * s + ly * c)

def build_arisu68_layout() -> List[KeySpec]:
    keys: List[KeySpec] = []
    idx = 1

    def add_key(label, name, w_u, cx_u, cy_u, origin_x_mm, origin_y_mm, angle_deg, group):
        nonlocal idx
        rx, ry = rot_point(cx_u * U, cy_u * U, angle_deg)
        keys.append(KeySpec(
            idx=idx,
            label=label,
            name=name,
            w_u=w_u,
            x_mm=round(origin_x_mm + rx, 4),
            y_mm=round(origin_y_mm + ry, 4),
            angle_deg=angle_deg,
            group=group,
        ))
        idx += 1

    # Left outer keys (Esc, Tab, Caps, LShift, LCtrl, LAlt) can either follow left tilt
    # or stay slightly offset; in Arisu (like Keychron Q8 / FateNozomi Arisu),
    # the entire left cluster tilts -10 deg (or Esc/LCtrl stay flat/tilted).
    # Let's check classic Arisu where left block tilts -10 deg and right alpha block tilts +10 deg,
    # while right nav/arrow cluster (Del, PgUp, PgDn, Up, Left, Down, Right) stays at 0 deg!
    # Wait: in FateNozomi Arisu, let's check both left-flat outer edge vs tilted left block:
    # Tilting the entire left block by -10 deg and right alpha block by +10 deg around symmetric pivots,
    # with flat right-hand nav/arrows (Del, PgUp, PgDn, Up, Left, Down, Right) OR flat outer modifiers
    # keeps keycap spacing uniform! Let's check standard Arisu:
    # Left pivot: (20.0, 20.0), angle = -10 deg
    # Right pivot: computed symmetrically so center gap between 6/T/G/B and 7/Y/H/B2 is clean!

    # Let's place Left Block with pivot at local (0, 0) = top-left corner of Row 0 Esc (0.5u, 0.5u)
    L_ANG = -10.0
    R_ANG = +10.0
    L_OX, L_OY = 18.0, 22.0

    # Left block keys in local U coordinates (center x_u, y_u relative to (L_OX, L_OY)):
    # Row 0 (y=0.5): Esc(1u) at x=0.5, 1..6 at x=1.5..6.5 -> width = 7u
    left_rows = [
        # (y_u, [(label, name, w_u, x_start_u), ...])
        (0.5, [
            ("Esc", "ESC", 1.0, 0.0),
            ("1", "1", 1.0, 1.0),
            ("2", "2", 1.0, 2.0),
            ("3", "3", 1.0, 3.0),
            ("4", "4", 1.0, 4.0),
            ("5", "5", 1.0, 5.0),
            ("6", "6", 1.0, 6.0),
        ]),
        (1.5, [
            ("Tab", "TAB", 1.5, 0.0),
            ("Q", "Q", 1.0, 1.5),
            ("W", "W", 1.0, 2.5),
            ("E", "E", 1.0, 3.5),
            ("R", "R", 1.0, 4.5),
            ("T", "T", 1.0, 5.5),
        ]),
        (2.5, [
            ("Caps", "CAPS", 1.75, 0.0),
            ("A", "A", 1.0, 1.75),
            ("S", "S", 1.0, 2.75),
            ("D", "D", 1.0, 3.75),
            ("F", "F", 1.0, 4.75),
            ("G", "G", 1.0, 5.75),
        ]),
        (3.5, [
            ("LShift", "LSHIFT", 2.25, 0.0),
            ("Z", "Z", 1.0, 2.25),
            ("X", "X", 1.0, 3.25),
            ("C", "C", 1.0, 4.25),
            ("V", "V", 1.0, 5.25),
            ("B", "B_L", 1.0, 6.25),
        ]),
        (4.5, [
            ("LCtrl", "LCTRL", 1.25, 0.0),
            ("LGui", "LGUI", 1.25, 1.25),
            ("LAlt", "LALT", 1.25, 2.50),
            ("Space_L", "SPACE_L", 2.25, 3.75),
            ("Fn1", "FN1", 1.0, 6.00),
        ]),
    ]

    for cy_u, row in left_rows:
        for label, name, w_u, x0_u in row:
            cx_u = x0_u + w_u / 2.0
            add_key(label, name, w_u, cx_u, cy_u, L_OX, L_OY, L_ANG, 'left_tilt')

    # Wait: count left block keys: 7 + 6 + 6 + 6 + 5 = 30 keys!
    # So right side needs 38 keys to reach 68 keys total!
    # Let's check right side:
    # Row 0: 7, 8, 9, 0, -, =, Backspace(2u) -> 7 keys (tilt +10) + Del(1u) -> 1 key (flat) = 8 keys
    # Row 1: Y, U, I, O, P, [, ], \(1.5u) -> 8 keys (tilt +10) + PgUp(1u) -> 1 key (flat) = 9 keys
    # Row 2: H, J, K, L, ;, ', Enter(2.25u) -> 7 keys (tilt +10) + PgDn(1u) -> 1 key (flat) = 8 keys
    # Row 3: B_R, N, M, ,, ., /, RShift(1.75u) -> 7 keys (tilt +10) + Up(1u) -> 1 key (flat) = 8 keys
    # Row 4: Space_R(2.75u), RAlt(1.25u) -> 2 keys (tilt +10) + Left, Down, Right -> 3 keys (flat) = 5 keys
    # Total right = 8 + 9 + 8 + 8 + 5 = 38 keys!
    # 30 + 38 = 68 keys!!
    # Look at that symmetry & practicality:
    # Left bottom row: LCtrl(1.25u), LGui(1.25u), LAlt(1.25u), Space_L(2.25u), Fn1(1u) -> full standard modifiers + split space + Fn!
    # Right bottom row: Space_R(2.75u), RAlt(1.25u) + Left(1u), Down(1u), Right(1u) -> full arrows!
    # Wait: let's place Right Block pivot cleanly so:
    #  - Top gap between '6' (left x=7u) and '7' (right x=0u) is ~1.1U (~21 mm) at top,
    #    widening gracefully down to Space_L / Space_R!
    # Let's compute R_OX, R_OY symmetrically:
    # Bottom-right corner of Left '6' is at local (7.0*U, 1.0*U) -> let's see where 'B_L' (7.25*U, 4.0*U) lands,
    # and make sure 'B_R' (x=0..1u at y=3.5u) and 'Space_R' (x=-0.25..2.5u at y=4.5u) have generous gap!
    # Let's place R_OX = L_OX + 7.95 * U (wait: let's match Y height of '6' and '7'!).
    # Left '6' center is at (6.5*U, 0.5*U) rotated by -10 deg:
    l6x, l6y = rot_point(6.5 * U, 0.5 * U, L_ANG)
    l6_abs_x, l6_abs_y = L_OX + l6x, L_OY + l6y
    # For '7' (at local (0.5*U, 0.5*U) rotated by +10 deg) to be at the EXACT same Y as '6' and ~1.6U center-to-center horizontally:
    r7x, r7y = rot_point(0.5 * U, 0.5 * U, R_ANG)
    # Wait: '6' has right edge ~0.5U from its center, '7' has left edge ~0.5U from its center.
    # Let's give 1.85U center-to-center at '6'..'7', or check bottom row ('Fn1' at local x=6.0..7.0, y=4.5 vs 'Space_R' at local x=0..2.75, y=4.5):
    # Actually at y=4.5 (bottom row), rotated -10 vs +10 brings the bottoms CLOSER or FURTHER APART?
    # Let's check! For left half (-10 deg), y_local=+4.5 shifts X LEFT by +4.5*U*sin(-10) = -0.78*U!
    # For right half (+10 deg), y_local=+4.5 shifts X RIGHT by +4.5*U*sin(+10) = +0.78*U!
    # SO AT THE BOTTOM, THE TWO HALVES SPREAD APART BY 1.56U (~30 mm)!! That's why Alice has a V-gap wide at the bottom and closer at the top!
    # Therefore, '6' and '7' at the TOP are the closest keys between the two halves!
    # Setting center-to-center distance between '6' and '7' to ~1.55U (gap ~0.55U = 10.5mm) means at the bottom:
    # 'Fn1' (local 6.5u, 4.5u) and 'Space_R' (starts at local -0.25u, 4.5u) will have plenty of space!
    R_OX = round(l6_abs_x + 1.55 * U - r7x, 4)
    R_OY = round(l6_abs_y - r7y, 4)

    right_rows = [
        (0.5, [
            ("7", "7", 1.0, 0.0),
            ("8", "8", 1.0, 1.0),
            ("9", "9", 1.0, 2.0),
            ("0", "0", 1.0, 3.0),
            ("-", "MINUS", 1.0, 4.0),
            ("=", "EQUAL", 1.0, 5.0),
            ("Backsp", "BSPC", 2.0, 6.0),
        ]),
        (1.5, [
            ("Y", "Y", 1.0, -0.25),
            ("U", "U", 1.0, 0.75),
            ("I", "I", 1.0, 1.75),
            ("O", "O", 1.0, 2.75),
            ("P", "P", 1.0, 3.75),
            ("[", "LBRC", 1.0, 4.75),
            ("]", "RBRC", 1.0, 5.75),
            ("\\", "BSLS", 1.5, 6.75),
        ]),
        (2.5, [
            ("H", "H", 1.0, 0.0),
            ("J", "J", 1.0, 1.0),
            ("K", "K", 1.0, 2.0),
            ("L", "L", 1.0, 3.0),
            (";", "SCLN", 1.0, 4.0),
            ("'", "QUOT", 1.0, 5.0),
            ("Enter", "ENTER", 2.25, 6.0),
        ]),
        (3.5, [
            ("B", "B_R", 1.0, -0.5),
            ("N", "N", 1.0, 0.5),
            ("M", "M", 1.0, 1.5),
            (",", "COMM", 1.0, 2.5),
            (".", "DOT", 1.0, 3.5),
            ("/", "SLSH", 1.0, 4.5),
            ("RShift", "RSHIFT", 1.75, 5.5),
        ]),
        (4.5, [
            ("Space_R", "SPACE_R", 2.75, -0.25),
            ("RAlt", "RALT", 1.25, 2.50),
        ]),
    ]
    # Wait: check Right block stagger!
    # Look at row 0..3 x_start:
    # Row 0: 7 at 0.0 .. Backsp(2u) ends at 8.0
    # Row 1: Y at -0.25 .. \(1.5u) ends at 8.25 -> wait: in standard ANSI, Tab(1.5)+Q..T(5) = 6.5, then Y..](7)+BSLS(1.5) = 8.5 -> 6.5+8.5=15.0!
    # And in Row 0: Esc(1)+1..6(6) = 7.0, then 7..=(6)+BSPC(2) = 8.0 -> 7.0+8.0=15.0!
    # So Row 1 right should start at x_start = -0.25? No:
    # In ANSI:
    #   '1' is at 1.0..2.0, 'Q' is at 1.5..2.5 (+0.5 from 1), 'A' is at 1.75..2.75 (+0.25 from Q), 'Z' is at 2.25..3.25 (+0.5 from A)
    #   '6' is at 6.0..7.0, 'T' is at 5.5..6.5, 'G' is at 5.75..6.75, 'B_L' is at 6.25..7.25!
    #   Continuing ANSI stagger onto the right half:
    #   '7' is at 0.0..1.0 -> 'Y' should be at -0.5..+0.5? Look at q8_ref.json lines 93, 108, 124, 139:
    #     '6' at 6.75, '7' at 9.5 (gap 1.75u between edges!)
    #     'T' at 6.25, 'Y' at 9.0 (-0.5u from '7'!),
    #     'G' at 6.50, 'H' at 9.25 (+0.25u from 'Y', -0.25u from '7'!),
    #     'B_L' at 6.75, 'B_R' at 8.50 (-0.75u from 'H' = -1.0u from '7'!) -> or 'N' at 9.50!
    #     'BSPC' ends at 17.5, 'BSLS' ends at 17.75, 'ENTER' ends at 18.0, 'RSHIFT' ends at 17.0!
    # Let's check exact ANSI stagger on right half:
    #   Row 0: 7 at 0.0..1.0, ..., BSPC(2.0) at 6.0..8.0 (ends 8.0)
    #   Row 1: Y at -0.5..0.5, U..](6), BSLS(1.5) at 6.5..8.0 (ends 8.0!! All right edges flush at 8.0? Wait: on ANSI, right edge of BSPC, BSLS, ENTER is ALL flush at 15.0u!)
    #     Wait: let's check!
    #     ANSI Row 0: 15u total -> 7..= (6u) + BSPC (2u) = 8.0u -> if 7 starts at 0.0, right edge = 8.0u!
    #     ANSI Row 1: Y..](7u) + BSLS(1.5u) = 8.5u -> to end flush at 8.0u, Y starts at -0.5u! (0.5u left of '7', EXACT ANSI!)
    #     ANSI Row 2: H..'(6u) + ENTER(2.25u) = 8.25u -> to end flush at 8.0u, H starts at -0.25u! (+0.25u right of 'Y', EXACT ANSI!)
    #     ANSI Row 3: B_R(1u) + N../(5u) + RSHIFT(1.75u) = 7.75u -> if N starts at +0.25u (+0.5u right of 'H', EXACT ANSI!), then B_R is at -0.75u..0.25u and RSHIFT(1.75u) ends at 8.0u!!
    #     OMG!! CHECK THAT MATH!!
    #     Row 0 ends at 8.00u!
    #     Row 1 ends at 8.00u!
    #     Row 2 ends at 8.00u!
    #     Row 3 ends at 8.00u!
    #     Every single row has EXACT ANSI stagger AND aligns flush at x = 8.00u!!
    #     And at the left edge of the right half: Row 1 ('Y') is at -0.5u, Row 3 ('B_R') is at -0.75u, Row 4 ('Space_R' 2.75u) starts at -0.5u (ending at 2.25u, followed by RAlt 1.25u at 2.25..3.50u)!
    #     Let's also check Row 0 '7' vs Row 3 'B_R' at -0.75u: since Row 3 is shifted left by 0.75u relative to Row 0, we just make sure '6'..'7' gap is ~1.9u center-to-center so 'B_L' (at x=7.25u) and 'B_R' (at x=-0.75u) don't collide! Wait: at y=3.5u, left half tilts left (-0.6u) and right half tilts right (+0.6u), so 'B_L' and 'B_R' gain +1.2u EXTRA separation compared to '6' and '7'! Even at 1.65u between '6' and '7', 'B_L' and 'B_R' will have >1.5u (~28mm) separation!

    right_rows = [
        (0.5, [
            ("7", "7", 1.0, 0.0),
            ("8", "8", 1.0, 1.0),
            ("9", "9", 1.0, 2.0),
            ("0", "0", 1.0, 3.0),
            ("-", "MINUS", 1.0, 4.0),
            ("=", "EQUAL", 1.0, 5.0),
            ("Backsp", "BSPC", 2.0, 6.0),
        ]),
        (1.5, [
            ("Y", "Y", 1.0, -0.5),
            ("U", "U", 1.0, 0.5),
            ("I", "I", 1.0, 1.5),
            ("O", "O", 1.0, 2.5),
            ("P", "P", 1.0, 3.5),
            ("[", "LBRC", 1.0, 4.5),
            ("]", "RBRC", 1.0, 5.5),
            ("\\", "BSLS", 1.5, 6.5),
        ]),
        (2.5, [
            ("H", "H", 1.0, -0.25),
            ("J", "J", 1.0, 0.75),
            ("K", "K", 1.0, 1.75),
            ("L", "L", 1.0, 2.75),
            (";", "SCLN", 1.0, 3.75),
            ("'", "QUOT", 1.0, 4.75),
            ("Enter", "ENTER", 2.25, 5.75),
        ]),
        (3.5, [
            ("B", "B_R", 1.0, -0.75),
            ("N", "N", 1.0, 0.25),
            ("M", "M", 1.0, 1.25),
            (",", "COMM", 1.0, 2.25),
            (".", "DOT", 1.0, 3.25),
            ("/", "SLSH", 1.0, 4.25),
            ("RShift", "RSHIFT", 1.75, 5.25),
        ]),
        (4.5, [
            ("Space_R", "SPACE_R", 2.75, -0.50),
            ("RAlt", "RALT", 1.25, 2.25),
        ]),
    ]

    # Widen center split to 2.70U (51.44mm between '6' and '7') so the 25.4x63.3mm
    # Waveshare ESP32-S3-DEV-KIT-N16R8-M mounts vertically centered on B.Cu with top USB-C flush.
    R_OX = round(l6_abs_x + 2.75 * U - r7x, 4)
    R_OY = round(l6_abs_y - r7y, 4)

    for cy_u, row in right_rows:
        for label, name, w_u, x0_u in row:
            cx_u = x0_u + w_u / 2.0
            add_key(label, name, w_u, cx_u, cy_u, R_OX, R_OY, R_ANG, 'right_tilt')

    # Now place the 7 unrotated (0 deg) right-hand navigation & arrow cluster keys cleanly!
    # Check rightmost extent across all right-tilted rows (BSLS & ENTER extend furthest right due to +10 deg tilt)
    right_extents = [
        rot_point(8.0 * U, 1.0 * U, R_ANG)[0],   # BSPC bottom-right
        rot_point(8.0 * U, 2.0 * U, R_ANG)[0],   # BSLS bottom-right
        rot_point(8.0 * U, 3.0 * U, R_ANG)[0],   # ENTER bottom-right
    ]
    nav_base_x = R_OX + max(right_extents) + 0.30 * U  # left edge of Del/PgUp/PgDn column
    nav_base_y = R_OY + rot_point(8.0 * U, 0.0 * U, R_ANG)[1] + 0.05 * U

    # Align arrows cleanly with bottom edge of keyboard
    arrow_y_bottom = max(
        L_OY + rot_point(0.0, 5.0 * U, L_ANG)[1],
        R_OY + rot_point(3.5 * U, 5.0 * U, R_ANG)[1],
    ) - 0.5 * U
    flat_keys = [
        ("Del", "DEL", 1.0, nav_base_x + 0.5 * U, nav_base_y + 0.5 * U),
        ("PgUp", "PGUP", 1.0, nav_base_x + 0.5 * U, nav_base_y + 1.55 * U),
        ("PgDn", "PGDN", 1.0, nav_base_x + 0.5 * U, nav_base_y + 2.60 * U),
        ("Up", "UP", 1.0, nav_base_x - 0.55 * U, arrow_y_bottom - 1.0 * U),
        ("Left", "LEFT", 1.0, nav_base_x - 1.55 * U, arrow_y_bottom),
        ("Down", "DOWN", 1.0, nav_base_x - 0.55 * U, arrow_y_bottom),
        ("Right", "RIGHT", 1.0, nav_base_x + 0.45 * U, arrow_y_bottom),
    ]
    for label, name, w_u, cx_mm, cy_mm in flat_keys:
        keys.append(KeySpec(
            idx=idx, label=label, name=name, w_u=w_u,
            x_mm=round(cx_mm, 4), y_mm=round(cy_mm, 4),
            angle_deg=0.0, group='right_flat'
        ))
        idx += 1

    return keys

def poly_for_key(k: KeySpec):
    hw = (k.w_u * U) / 2.0 - CAP_MARGIN
    hh = U / 2.0 - CAP_MARGIN
    corners = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
    pts = []
    for lx, ly in corners:
        rx, ry = rot_point(lx, ly, k.angle_deg)
        pts.append((k.x_mm + rx, k.y_mm + ry))
    return pts

def polys_intersect(p1, p2) -> bool:
    for poly in (p1, p2):
        for i in range(4):
            x1, y1 = poly[i]
            x2, y2 = poly[(i + 1) % 4]
            nx, ny = -(y2 - y1), (x2 - x1)
            proj1 = [nx * x + ny * y for x, y in p1]
            proj2 = [nx * x + ny * y for x, y in p2]
            if max(proj1) < min(proj2) or max(proj2) < min(proj1):
                return False
    return True

def poly_min_dist(p1, p2) -> float:
    # Approximate min vertex/edge distance when disjoint
    if polys_intersect(p1, p2):
        return 0.0
    def seg_pt_dist(ax, ay, bx, by, px, py):
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2)) if l2 > 0 else 0.0
        qx, qy = ax + t * dx, ay + t * dy
        return math.hypot(px - qx, py - qy)
    best = 1e9
    for pa, pb in ((p1, p2), (p2, p1)):
        for px, py in pa:
            for i in range(4):
                ax, ay = pb[i]
                bx, by = pb[(i + 1) % 4]
                best = min(best, seg_pt_dist(ax, ay, bx, by, px, py))
    return best

if __name__ == "__main__":
    from PIL import Image, ImageDraw
    keys = build_arisu68_layout()
    print(f"Total keys: {len(keys)}")
    polys = [poly_for_key(k) for k in keys]
    overlaps = []
    min_gap = 1e9
    min_pair = None
    for i in range(len(keys)):
        for j in range(i + 1, len(keys)):
            if polys_intersect(polys[i], polys[j]):
                overlaps.append((keys[i].name, keys[j].name))
            else:
                d = poly_min_dist(polys[i], polys[j])
                if d < min_gap:
                    min_gap = d
                    min_pair = (keys[i].name, keys[j].name)
    print(f"Overlaps: {overlaps}")
    print(f"Min edge-to-edge keycap gap: {min_gap:.3f} mm between {min_pair}")

    xs = [x for p in polys for x, _ in p]
    ys = [y for p in polys for _, y in p]
    print(f"Keycap bbox: X=[{min(xs):.2f}, {max(xs):.2f}] ({max(xs)-min(xs):.2f}mm), Y=[{min(ys):.2f}, {max(ys):.2f}] ({max(ys)-min(ys):.2f}mm)")

    # Render PNG preview
    scale = 5.0
    pad = 25.0
    W = int((max(xs) - min(xs) + 2 * pad) * scale)
    H = int((max(ys) - min(ys) + 2 * pad) * scale)
    ox, oy = -min(xs) + pad, -min(ys) + pad
    img = Image.new("RGB", (W, H), (24, 26, 32))
    draw = ImageDraw.Draw(img)
    for k, poly in zip(keys, polys):
        pts = [((x + ox) * scale, (y + oy) * scale) for x, y in poly]
        fill = (55, 62, 78) if k.w_u == 1.0 else (72, 82, 104)
        if "SPACE" in k.name:
            fill = (90, 110, 145)
        draw.polygon(pts, fill=fill, outline=(180, 195, 220))
        cx, cy = (k.x_mm + ox) * scale, (k.y_mm + oy) * scale
        draw.text((cx - 12, cy - 5), k.label, fill=(240, 244, 250))
    img.save(r"e:\new keyboard\docs\arisu68_layout_preview.png")
    print("Saved layout preview PNG.")
