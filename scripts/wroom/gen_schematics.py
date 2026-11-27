import json
import pathlib
import re
import sys
import uuid

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from arisu68_layout import build_arisu68_layout

KICAD_SYM_DIR = pathlib.Path(r"e:\new keyboard\kicad\share\kicad\symbols")
KICAD_DEMO_PRO = pathlib.Path(r"e:\new keyboard\kicad\share\kicad\demos\stickhub\stickhub.kicad_pro")
PROJ_DIR = pathlib.Path(r"e:\new keyboard\hardware\arisu68_sr_wroom")

ROOT_UUID = "11111111-1111-4111-8111-111111111101"
SW_SHEET_UUID = "22222222-2222-4222-8222-222222222202"
RGB_SHEET_UUID = "33333333-3333-4333-8333-333333333303"

_uid_counter = 0
def uid(tag: str = "x") -> str:
    global _uid_counter
    _uid_counter += 1
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"arisu68_sr.{tag}.{_uid_counter}"))

def extract_sym_block(txt: str, sym_name: str) -> str:
    m = re.search(rf'\(symbol\s+"{re.escape(sym_name)}"', txt)
    if not m:
        raise KeyError(f"Symbol {sym_name} not found")
    start = m.start()
    depth = 0
    for i in range(start, len(txt)):
        if txt[i] == "(":
            depth += 1
        elif txt[i] == ")":
            depth -= 1
            if depth == 0:
                return txt[start : i + 1]
    raise RuntimeError(f"Unbalanced parens for {sym_name}")

def build_lib_symbol(lib_file: str, lib_alias: str, sym_name: str) -> str:
    txt = (KICAD_SYM_DIR / lib_file).read_text(encoding="utf-8", errors="ignore")
    blk = extract_sym_block(txt, sym_name)
    ext = re.search(r'\(extends\s+"([^"]+)"\)', blk)
    if ext:
        parent_name = ext.group(1)
        pblk = extract_sym_block(txt, parent_name)
        # Replace parent name in sub-symbols & outer symbol with child name, keeping child's properties
        # Find where sub-symbols start in parent
        sub_matches = list(re.finditer(rf'\(symbol\s+"{re.escape(parent_name)}_(\d+_\d+)"', pblk))
        # Collect header attributes from parent (pin_numbers, pin_names, exclude_from_sim, in_bom, on_board, in_pos_files, duplicate_pin_numbers_are_jumpers)
        # Easier: take parent block, replace header name & properties with child's properties!
        child_props = re.findall(r'\t\t\(property\s+"[^"]+".*?\n\t\t\)', blk, re.S)
        # Extract sub-symbols and embedded_fonts from parent
        first_sub = sub_matches[0].start()
        header_end = pblk.find('(property "')
        header = pblk[:header_end]
        header = header.replace(f'(symbol "{parent_name}"', f'(symbol "{lib_alias}:{sym_name}"', 1)
        tail = pblk[first_sub:]
        tail = re.sub(
            rf'\(symbol\s+"{re.escape(parent_name)}_(\d+_\d+)"',
            rf'(symbol "{sym_name}_\1"',
            tail,
        )
        return "\t\t" + header + "\n".join(child_props) + "\n\t\t" + tail
    else:
        return "\t\t" + blk.replace(f'(symbol "{sym_name}"', f'(symbol "{lib_alias}:{sym_name}"', 1)

def fmt_num(v: float) -> str:
    s = f"{v:.4f}".rstrip("0").rstrip(".")
    return "0" if s == "-0" else s

def esc_str(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')

def sym_inst(
    lib_id: str,
    ref: str,
    val: str,
    fp: str,
    x: float,
    y: float,
    sheet_path: str,
    unit: int = 1,
    angle: int = 0,
    in_bom: str = "yes",
    on_board: str = "yes",
    hide_fp: bool = True,
    ref_offset=(2.54, -2.54),
    val_offset=(2.54, 2.54),
    pins=None,
) -> str:
    suid = uid(f"sym.{ref}.{unit}")
    fp_hide = "\n\t\t\t(hide yes)" if hide_fp else ""
    pins_str = ""
    if pins:
        for p in pins:
            pins_str += f'\n\t\t(pin "{p}" (uuid "{uid("pin")}"))'
    return f"""\t(symbol
\t\t(lib_id "{lib_id}")
\t\t(at {fmt_num(x)} {fmt_num(y)} {angle})
\t\t(unit {unit})
\t\t(exclude_from_sim no)
\t\t(in_bom {in_bom})
\t\t(on_board {on_board})
\t\t(dnp no)
\t\t(fields_autoplaced yes)
\t\t(uuid "{suid}")
\t\t(property "Reference" "{esc_str(ref)}"
\t\t\t(at {fmt_num(x + ref_offset[0])} {fmt_num(y + ref_offset[1])} 0)
\t\t\t(effects (font (size 1.27 1.27)))
\t\t)
\t\t(property "Value" "{esc_str(val)}"
\t\t\t(at {fmt_num(x + val_offset[0])} {fmt_num(y + val_offset[1])} 0)
\t\t\t(effects (font (size 1.27 1.27)))
\t\t)
\t\t(property "Footprint" "{fp}"
\t\t\t(at {fmt_num(x)} {fmt_num(y)} 0){fp_hide}
\t\t\t(effects (font (size 1.27 1.27)))
\t\t)
\t\t(property "Datasheet" ""
\t\t\t(at {fmt_num(x)} {fmt_num(y)} 0)
\t\t\t(hide yes)
\t\t\t(effects (font (size 1.27 1.27)))
\t\t)
\t\t(property "Description" ""
\t\t\t(at {fmt_num(x)} {fmt_num(y)} 0)
\t\t\t(hide yes)
\t\t\t(effects (font (size 1.27 1.27)))
\t\t){pins_str}
\t\t(instances
\t\t\t(project "arisu68_sr"
\t\t\t\t(path "{sheet_path}"
\t\t\t\t\t(reference "{ref}")
\t\t\t\t\t(unit {unit})
\t\t\t\t)
\t\t\t)
\t\t)
\t)"""

_pwr_counter = 0
def pwr_sym(lib_id: str, val: str, x: float, y: float, sheet_path: str, angle: int = 0) -> str:
    global _pwr_counter
    _pwr_counter += 1
    ref = f"#PWR{_pwr_counter:04d}" if val != "PWR_FLAG" else f"#FLG{_pwr_counter:04d}"
    suid = uid(f"pwr.{ref}")
    val_dy = 2.54 if val == "GND" else -3.0
    return f"""\t(symbol
\t\t(lib_id "{lib_id}")
\t\t(at {fmt_num(x)} {fmt_num(y)} {angle})
\t\t(unit 1)
\t\t(exclude_from_sim no)
\t\t(in_bom yes)
\t\t(on_board yes)
\t\t(dnp no)
\t\t(fields_autoplaced yes)
\t\t(uuid "{suid}")
\t\t(property "Reference" "{ref}"
\t\t\t(at {fmt_num(x)} {fmt_num(y)} 0)
\t\t\t(hide yes)
\t\t\t(effects (font (size 1.27 1.27)))
\t\t)
\t\t(property "Value" "{val}"
\t\t\t(at {fmt_num(x)} {fmt_num(y + val_dy)} 0)
\t\t\t(effects (font (size 1.27 1.27)))
\t\t)
\t\t(property "Footprint" ""
\t\t\t(at {fmt_num(x)} {fmt_num(y)} 0)
\t\t\t(hide yes)
\t\t\t(effects (font (size 1.27 1.27)))
\t\t)
\t\t(property "Datasheet" ""
\t\t\t(at {fmt_num(x)} {fmt_num(y)} 0)
\t\t\t(hide yes)
\t\t\t(effects (font (size 1.27 1.27)))
\t\t)
\t\t(property "Description" ""
\t\t\t(at {fmt_num(x)} {fmt_num(y)} 0)
\t\t\t(hide yes)
\t\t\t(effects (font (size 1.27 1.27)))
\t\t)
\t\t(pin "1" (uuid "{uid('ppin')}"))
\t\t(instances
\t\t\t(project "arisu68_sr"
\t\t\t\t(path "{sheet_path}"
\t\t\t\t\t(reference "{ref}")
\t\t\t\t\t(unit 1)
\t\t\t\t)
\t\t\t)
\t\t)
\t)"""

def wire(x1: float, y1: float, x2: float, y2: float) -> str:
    return f"""\t(wire
\t\t(pts (xy {fmt_num(x1)} {fmt_num(y1)}) (xy {fmt_num(x2)} {fmt_num(y2)}))
\t\t(stroke (width 0) (type default))
\t\t(uuid "{uid('w')}")
\t)"""

def label(name: str, x: float, y: float, angle: int = 0) -> str:
    just = "right" if angle == 180 else "left"
    return f"""\t(label "{name}"
\t\t(at {fmt_num(x)} {fmt_num(y)} {angle})
\t\t(fields_autoplaced yes)
\t\t(effects (font (size 1.27 1.27)) (justify {just} bottom))
\t\t(uuid "{uid('lbl')}")
\t)"""

def hlabel(name: str, shape: str, x: float, y: float, angle: int = 0) -> str:
    just = "right" if angle == 0 else "left"
    return f"""\t(hierarchical_label "{name}"
\t\t(shape {shape})
\t\t(at {fmt_num(x)} {fmt_num(y)} {angle})
\t\t(fields_autoplaced yes)
\t\t(effects (font (size 1.27 1.27)) (justify {just}))
\t\t(uuid "{uid('hlbl')}")
\t)"""

def no_connect(x: float, y: float) -> str:
    return f"""\t(no_connect (at {fmt_num(x)} {fmt_num(y)}) (uuid "{uid('nc')}"))"""

def junction(x: float, y: float) -> str:
    return f"""\t(junction (at {fmt_num(x)} {fmt_num(y)}) (diameter 0) (color 0 0 0 0) (uuid "{uid('j')}"))"""

def text_note(txt: str, x: float, y: float, size: float = 2.0) -> str:
    return f"""\t(text "{txt}"
\t\t(exclude_from_sim no)
\t\t(at {fmt_num(x)} {fmt_num(y)} 0)
\t\t(effects (font (size {size} {size}) (bold yes)) (justify left))
\t\t(uuid "{uid('txt')}")
\t)"""

def wrap_sch(sch_uuid: str, paper: str, title: str, lib_syms: list, items: list, sheet_path_page: int, extra_sheets: str = "") -> str:
    libs_joined = "\n".join(lib_syms)
    items_joined = "\n".join(items)
    return f"""(kicad_sch
\t(version 20260306)
\t(generator "eeschema")
\t(generator_version "10.0")
\t(uuid "{sch_uuid}")
\t(paper "{paper}")
\t(title_block
\t\t(title "{title}")
\t\t(date "2026-11-26")
\t\t(rev "1.0")
\t\t(comment 1 "68-Key Arisu Ergonomic Keyboard - ESP32-S3 + 74HC165 Shift Register NKRO")
\t)
\t(lib_symbols
{libs_joined}
\t)
{items_joined}
{extra_sheets}
\t(sheet_instances
\t\t(path "/"
\t\t\t(page "1")
\t\t)
\t)
\t(embedded_fonts no)
)
"""

def switch_footprint(w_u: float) -> str:
    if abs(w_u - 1.0) < 0.01:
        return "marbastlib-mx:SW_MX_HS_CPG151101S11_1u"
    if abs(w_u - 1.25) < 0.01:
        return "marbastlib-mx:SW_MX_HS_CPG151101S11_1.25u"
    if abs(w_u - 1.5) < 0.01:
        return "marbastlib-mx:SW_MX_HS_CPG151101S11_1.5u"
    if abs(w_u - 1.75) < 0.01:
        return "marbastlib-mx:SW_MX_HS_CPG151101S11_1.75u"
    if abs(w_u - 2.0) < 0.01:
        return "Arisu68_Custom:SW_MX_HS_CPG151101S11_2u"
    if abs(w_u - 2.25) < 0.01:
        return "Arisu68_Custom:SW_MX_HS_CPG151101S11_2.25u"
    if abs(w_u - 2.75) < 0.01:
        return "Arisu68_Custom:SW_MX_HS_CPG151101S11_2.75u"
    raise ValueError(f"Unsupported key width {w_u}")

def generate_project_files():
    PROJ_DIR.mkdir(parents=True, exist_ok=True)
    pro = json.loads(KICAD_DEMO_PRO.read_text(encoding="utf-8"))
    pro["meta"] = {"filename": "arisu68_sr.kicad_pro", "version": 3}
    # Set sensible 2-layer JLCPCB design rules
    pro["board"]["design_settings"]["rules"] = {
        "min_clearance": 0.15,
        "min_track_width": 0.15,
        "min_via_diameter": 0.5,
        "min_via_drill": 0.3,
        "min_through_hole_diameter": 0.2,
        "min_copper_edge_clearance": 0.22,
        "min_hole_clearance": 0.25,
        "solder_mask_clearance": 0.05,
        "solder_mask_min_width": 0.1,
    }
    # Ignore courtyard overlap only where LED reverse mount overlaps switch courtyard (wait: LED is at +5.08 inside switch 19.05x19.05 courtyard!)
    # Wait: marbastlib SW_MX_HS_CPG151101S11 has F.CrtYd -9.525..9.525, and LED_SK6812MINI-E flipped to B.Cu has B.CrtYd inside it,
    # so keep courtyards_overlap ignored if on opposite or overlapping, or leave ignore as in stickhub!
    (PROJ_DIR / "arisu68_sr.kicad_pro").write_text(json.dumps(pro, indent=2), encoding="utf-8")

    sym_table = """(sym_lib_table
  (version 7)
)
"""
    fp_table = """(fp_lib_table
  (version 7)
  (lib (name "marbastlib-mx")(type "KiCad")(uri "${KIPRJMOD}/../lib/marbastlib/footprints/marbastlib-mx.pretty")(options "")(descr ""))
  (lib (name "Arisu68_Custom")(type "KiCad")(uri "${KIPRJMOD}/../lib/Arisu68_Custom.pretty")(options "")(descr ""))
)
"""
    (PROJ_DIR / "sym-lib-table").write_text(sym_table, encoding="utf-8")
    (PROJ_DIR / "fp-lib-table").write_text(fp_table, encoding="utf-8")

def generate_root_sheet():
    root_path = f"/{ROOT_UUID}"
    lib_specs = [
        ("RF_Module.kicad_sym", "RF_Module", "ESP32-S3-WROOM-1"),
        ("74xGxx.kicad_sym", "74xGxx", "74AHCT1G125"),
        ("Connector.kicad_sym", "Connector", "USB_C_Receptacle_USB2.0_16P"),
        ("Power_Protection.kicad_sym", "Power_Protection", "USBLC6-2SC6"),
        ("Regulator_Linear.kicad_sym", "Regulator_Linear", "AMS1117-3.3"),
        ("Device.kicad_sym", "Device", "R_Small"),
        ("Device.kicad_sym", "Device", "C_Small"),
        ("Device.kicad_sym", "Device", "C_Polarized"),
        ("Device.kicad_sym", "Device", "Polyfuse"),
        ("Device.kicad_sym", "Device", "LED"),
        ("Switch.kicad_sym", "Switch", "SW_Push"),
        ("Connector_Generic.kicad_sym", "Connector_Generic", "Conn_01x04"),
        ("power.kicad_sym", "power", "GND"),
        ("power.kicad_sym", "power", "+3V3"),
        ("power.kicad_sym", "power", "+5V"),
        ("power.kicad_sym", "power", "PWR_FLAG"),
    ]
    lib_syms = [build_lib_symbol(*s) for s in lib_specs]
    items = []

    items.append(text_note("Arisu68-SR: ESP32-S3 + 74HC165 Shift-Register Non-Matrix Mechanical Keyboard", 20, 18, 2.5))

    # --- 1. USB-C Receptacle J1 ---
    jx, jy = 50.8, 76.2
    items.append(sym_inst(
        "Connector:USB_C_Receptacle_USB2.0_16P", "J1", "USB_C_16P",
        "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", jx, jy, root_path,
        pins=["A1","A4","A5","A6","A7","A8","A9","A12","B1","B4","B5","B6","B7","B8","B9","B12","SH"],
        ref_offset=(0, -28), val_offset=(0, 28)
    ))
    # GND & SHIELD (A1/A12/B1/B12 at (0, -22.86) in sym -> sheet (jx, jy + 22.86), SH at (jx-7.62, jy+22.86))
    items.append(wire(jx, jy + 22.86, jx, jy + 27.94))
    items.append(wire(jx - 7.62, jy + 22.86, jx - 7.62, jy + 27.94))
    items.append(wire(jx - 7.62, jy + 27.94, jx, jy + 27.94))
    items.append(junction(jx, jy + 27.94))
    items.append(pwr_sym("power:GND", "GND", jx, jy + 27.94, root_path))
    items.append(pwr_sym("power:PWR_FLAG", "PWR_FLAG", jx - 7.62, jy + 27.94, root_path))

    # SBU1 (y+12.7), SBU2 (y+15.24)
    items.append(no_connect(jx + 15.24, jy + 12.7))
    items.append(no_connect(jx + 15.24, jy + 15.24))

    # CC1 at (jx+15.24, jy-10.16), CC2 at (jx+15.24, jy-7.62) -> 5.1k to GND
    items.append(wire(jx + 15.24, jy - 10.16, jx + 25.4, jy - 10.16))
    items.append(sym_inst("Device:R_Small", "R1", "5.1k", "Resistor_SMD:R_0603_1608Metric", jx + 25.4, jy - 5.08, root_path, pins=["1","2"]))
    items.append(wire(jx + 25.4, jy - 10.16, jx + 25.4, jy - 7.62))
    items.append(wire(jx + 25.4, jy - 2.54, jx + 25.4, jy + 2.54))
    items.append(pwr_sym("power:GND", "GND", jx + 25.4, jy + 2.54, root_path))

    items.append(wire(jx + 15.24, jy - 7.62, jx + 33.02, jy - 7.62))
    items.append(sym_inst("Device:R_Small", "R2", "5.1k", "Resistor_SMD:R_0603_1608Metric", jx + 33.02, jy - 2.54, root_path, pins=["1","2"]))
    items.append(wire(jx + 33.02, jy - 7.62, jx + 33.02, jy - 5.08))
    items.append(wire(jx + 33.02, jy, jx + 33.02, jy + 2.54))
    items.append(pwr_sym("power:GND", "GND", jx + 33.02, jy + 2.54, root_path))

    # VBUS (at jx+15.24, jy-15.24) -> F1 Polyfuse (90 deg horizontal) -> +5V
    # Keep Polyfuse vertical at (jx+22.86, jy-22.86): pin 1 at (x, y-3.81), pin 2 at (x, y+3.81)
    fx, fy = jx + 22.86, jy - 25.4
    items.append(wire(jx + 15.24, jy - 15.24, fx, jy - 15.24))
    items.append(wire(fx, jy - 15.24, fx, fy + 3.81))
    items.append(sym_inst("Device:Polyfuse", "F1", "1.5A", "Fuse:Fuse_1206_3216Metric", fx, fy, root_path, pins=["1","2"]))
    items.append(wire(fx, fy - 3.81, fx, fy - 10.16))
    items.append(pwr_sym("power:+5V", "+5V", fx, fy - 10.16, root_path))
    items.append(pwr_sym("power:PWR_FLAG", "PWR_FLAG", fx + 5.08, fy - 10.16, root_path))
    items.append(wire(fx, fy - 10.16, fx + 5.08, fy - 10.16))
    items.append(junction(fx, fy - 10.16))

    # USB D+ (A6 at y+2.54, B6 at y+5.08) and D- (A7 at y-2.54, B7 at y+0)
    # Wait: in .kicad_sym, y is UP, so in sheet coords:
    # A6 (D+) is sym_y = -2.54 -> sheet_y = jy + 2.54
    # B6 (D+) is sym_y = -5.08 -> sheet_y = jy + 5.08
    # A7 (D-) is sym_y = +2.54 -> sheet_y = jy - 2.54
    # B7 (D-) is sym_y = 0 -> sheet_y = jy
    # Short A6+B6 -> USB_DP_CONN, A7+B7 -> USB_DM_CONN
    items.append(wire(jx + 15.24, jy + 2.54, jx + 20.32, jy + 2.54))
    items.append(wire(jx + 15.24, jy + 5.08, jx + 20.32, jy + 5.08))
    items.append(wire(jx + 20.32, jy + 2.54, jx + 20.32, jy + 5.08))
    items.append(wire(jx + 20.32, jy + 5.08, jx + 27.94, jy + 5.08))
    items.append(label("USB_DP_CONN", jx + 27.94, jy + 5.08, 0))

    items.append(wire(jx + 15.24, jy - 2.54, jx + 20.32, jy - 2.54))
    items.append(wire(jx + 15.24, jy, jx + 20.32, jy))
    items.append(wire(jx + 20.32, jy - 2.54, jx + 20.32, jy))
    items.append(wire(jx + 20.32, jy, jx + 27.94, jy))
    items.append(label("USB_DM_CONN", jx + 27.94, jy, 0))

    # --- 2. ESD Protection USBLC6-2SC6 U2 ---
    ex, ey = 114.3, 76.2
    items.append(sym_inst(
        "Power_Protection:USBLC6-2SC6", "U2", "USBLC6-2SC6",
        "Package_TO_SOT_SMD:SOT-23-6", ex, ey, root_path,
        pins=["1","2","3","4","5","6"], ref_offset=(-3, -10), val_offset=(-3, 12)
    ))
    # pin 1 (I/O1): ex-5.08, ey; pin 3 (I/O2): ex-5.08, ey+2.54
    # pin 6 (I/O1): ex+5.08, ey; pin 4 (I/O2): ex+5.08, ey+2.54
    # pin 2 (GND): ex, ey+7.62; pin 5 (VBUS): ex, ey-5.08
    items.append(wire(ex - 10.16, ey, ex - 5.08, ey))
    items.append(label("USB_DP_CONN", ex - 10.16, ey, 0))
    items.append(wire(ex - 10.16, ey + 2.54, ex - 5.08, ey + 2.54))
    items.append(label("USB_DM_CONN", ex - 10.16, ey + 2.54, 0))
    items.append(wire(ex, ey + 7.62, ex, ey + 10.16))
    items.append(pwr_sym("power:GND", "GND", ex, ey + 10.16, root_path))
    items.append(wire(ex, ey - 5.08, ex, ey - 10.16))
    items.append(pwr_sym("power:+5V", "+5V", ex, ey - 10.16, root_path))
    # Bypass cap C1 on U2 +5V
    items.append(sym_inst("Device:C_Small", "C1", "100nF", "Capacitor_SMD:C_0603_1608Metric", ex + 7.62, ey - 7.62, root_path, pins=["1","2"]))
    items.append(wire(ex, ey - 10.16, ex + 7.62, ey - 10.16))
    items.append(junction(ex, ey - 10.16))
    items.append(wire(ex + 7.62, ey - 5.08, ex + 7.62, ey - 2.54))
    items.append(pwr_sym("power:GND", "GND", ex + 7.62, ey - 2.54, root_path))

    # Series 22R resistors R3 (D+), R4 (D-) placed vertically at ex+12.7 & ex+20.32? Better: horizontal at angle=90!
    # Wait: at angle=90, R_Small pin 1 (0, 2.54) -> (-2.54, 0) and pin 2 (0, -2.54) -> (+2.54, 0)!
    # Let's place R3 at (ex+12.7, ey, angle=90) and R4 at (ex+12.7, ey+7.62, angle=90) so pins are cleanly horizontal!
    items.append(wire(ex + 5.08, ey, ex + 10.16, ey))
    items.append(sym_inst("Device:R_Small", "R3", "22", "Resistor_SMD:R_0603_1608Metric", ex + 12.7, ey, root_path, angle=90, pins=["1","2"], ref_offset=(0, -3.5), val_offset=(0, 3.5)))
    items.append(wire(ex + 15.24, ey, ex + 22.86, ey))
    items.append(label("USB_DP", ex + 22.86, ey, 0))

    items.append(wire(ex + 5.08, ey + 2.54, ex + 7.62, ey + 2.54))
    items.append(wire(ex + 7.62, ey + 2.54, ex + 7.62, ey + 7.62))
    items.append(wire(ex + 7.62, ey + 7.62, ex + 10.16, ey + 7.62))
    items.append(sym_inst("Device:R_Small", "R4", "22", "Resistor_SMD:R_0603_1608Metric", ex + 12.7, ey + 7.62, root_path, angle=90, pins=["1","2"], ref_offset=(0, -3.5), val_offset=(0, 3.5)))
    items.append(wire(ex + 15.24, ey + 7.62, ex + 22.86, ey + 7.62))
    items.append(label("USB_DM", ex + 22.86, ey + 7.62, 0))

    # --- 3. 3.3V LDO AMS1117-3.3 U3 ---
    lx, ly = 76.2, 134.62
    items.append(sym_inst(
        "Regulator_Linear:AMS1117-3.3", "U3", "AMS1117-3.3",
        "Package_TO_SOT_SMD:SOT-223-3_TabPin2", lx, ly, root_path,
        pins=["1","2","3"], ref_offset=(0, -6), val_offset=(0, 12)
    ))
    # VI(3): lx-7.62, ly; VO(2): lx+7.62, ly; GND(1): lx, ly+7.62
    items.append(wire(lx - 17.78, ly, lx - 7.62, ly))
    items.append(pwr_sym("power:+5V", "+5V", lx - 17.78, ly - 5.08, root_path))
    items.append(wire(lx - 17.78, ly - 5.08, lx - 17.78, ly))
    items.append(wire(lx, ly + 7.62, lx, ly + 12.7))
    items.append(pwr_sym("power:GND", "GND", lx, ly + 12.7, root_path))
    items.append(wire(lx + 7.62, ly, lx + 22.86, ly))
    items.append(pwr_sym("power:+3V3", "+3V3", lx + 22.86, ly - 5.08, root_path))
    items.append(wire(lx + 22.86, ly - 5.08, lx + 22.86, ly))

    # Input caps C2 (10uF), C3 (100nF), bulk RGB cap C6 (100uF) on +5V
    for cx_off, cref, cval, cfp in [
        (-12.7, "C2", "10uF", "Capacitor_SMD:C_0805_2012Metric"),
        (-10.16, "C3", "100nF", "Capacitor_SMD:C_0603_1608Metric"),
        (-15.24, "C6", "100uF", "Capacitor_SMD:CP_Elec_6.3x5.4"),
    ]:
        cx = lx + cx_off
        cy = ly + 5.08
        sym_id = "Device:C_Polarized" if cref == "C6" else "Device:C_Small"
        top_dy = -3.81 if cref == "C6" else -2.54
        bot_dy = 3.81 if cref == "C6" else 2.54
        items.append(sym_inst(sym_id, cref, cval, cfp, cx, cy, root_path, pins=["1","2"]))
        items.append(wire(cx, ly, cx, cy + top_dy))
        items.append(junction(cx, ly))
        items.append(wire(cx, cy + bot_dy, cx, ly + 12.7))
        items.append(pwr_sym("power:GND", "GND", cx, ly + 12.7, root_path))

    # Output caps C4 (22uF), C5 (100nF) on +3V3
    for cx_off, cref, cval, cfp in [
        (12.7, "C4", "22uF", "Capacitor_SMD:C_0805_2012Metric"),
        (17.78, "C5", "100nF", "Capacitor_SMD:C_0603_1608Metric"),
    ]:
        cx = lx + cx_off
        cy = ly + 5.08
        items.append(sym_inst("Device:C_Small", cref, cval, cfp, cx, cy, root_path, pins=["1","2"]))
        items.append(wire(cx, ly, cx, cy - 2.54))
        items.append(junction(cx, ly))
        items.append(wire(cx, cy + 2.54, cx, ly + 12.7))
        items.append(pwr_sym("power:GND", "GND", cx, ly + 12.7, root_path))

    # --- 4. Main MCU ESP32-S3-WROOM-1 U1 ---
    mx, my = 215.9, 96.52
    all_u1_pins = [str(i) for i in range(1, 42)]
    items.append(sym_inst(
        "RF_Module:ESP32-S3-WROOM-1", "U1", "ESP32-S3-WROOM-1-N16R8",
        "RF_Module:ESP32-S3-WROOM-1", mx, my, root_path,
        pins=all_u1_pins, ref_offset=(-12, -32), val_offset=(4, -32)
    ))
    # Power: pin 2 (3V3) at (mx, my - 27.94); pins 1,40,41 (GND) at (mx, my + 27.94)
    items.append(wire(mx, my - 27.94, mx, my - 35.56))
    items.append(pwr_sym("power:+3V3", "+3V3", mx, my - 35.56, root_path))
    items.append(sym_inst("Device:C_Small", "C7", "10uF", "Capacitor_SMD:C_0805_2012Metric", mx + 7.62, my - 33.02, root_path, pins=["1","2"]))
    items.append(sym_inst("Device:C_Small", "C8", "100nF", "Capacitor_SMD:C_0603_1608Metric", mx + 12.7, my - 33.02, root_path, pins=["1","2"]))
    for cx in (mx + 7.62, mx + 12.7):
        items.append(wire(cx, my - 35.56, cx, my - 35.56))
        items.append(wire(mx, my - 35.56, cx, my - 35.56))
        items.append(wire(cx, my - 30.48, cx, my - 27.94))
        items.append(pwr_sym("power:GND", "GND", cx, my - 27.94, root_path))
    items.append(junction(mx, my - 35.56))
    items.append(junction(mx + 7.62, my - 35.56))

    items.append(wire(mx, my + 27.94, mx, my + 33.02))
    items.append(pwr_sym("power:GND", "GND", mx, my + 33.02, root_path))

    # EN (pin 3) at (mx - 15.24, my - 22.86): R5 10k pullup to +3V3, C9 1uF to GND, SW_RST to GND
    en_x, en_y = mx - 15.24, my - 22.86
    items.append(wire(en_x - 20.32, en_y, en_x, en_y))
    items.append(sym_inst("Device:R_Small", "R5", "10k", "Resistor_SMD:R_0603_1608Metric", en_x - 12.7, en_y - 5.08, root_path, pins=["1","2"]))
    items.append(wire(en_x - 12.7, en_y - 2.54, en_x - 12.7, en_y))
    items.append(junction(en_x - 12.7, en_y))
    items.append(wire(en_x - 12.7, en_y - 7.62, en_x - 12.7, en_y - 10.16))
    items.append(pwr_sym("power:+3V3", "+3V3", en_x - 12.7, en_y - 10.16, root_path))

    items.append(sym_inst("Device:C_Small", "C9", "1uF", "Capacitor_SMD:C_0603_1608Metric", en_x - 7.62, en_y + 5.08, root_path, pins=["1","2"]))
    items.append(wire(en_x - 7.62, en_y, en_x - 7.62, en_y + 2.54))
    items.append(junction(en_x - 7.62, en_y))
    items.append(wire(en_x - 7.62, en_y + 7.62, en_x - 7.62, en_y + 10.16))
    items.append(pwr_sym("power:GND", "GND", en_x - 7.62, en_y + 10.16, root_path))

    items.append(sym_inst("Switch:SW_Push", "SW101", "RESET", "Button_Switch_SMD:SW_SPST_SKQG_WithStem", en_x - 25.4, en_y, root_path, pins=["1","2"]))
    items.append(wire(en_x - 30.48, en_y, en_x - 35.56, en_y))
    items.append(pwr_sym("power:GND", "GND", en_x - 35.56, en_y, root_path))

    # BOOT IO0 (pin 27) at (mx - 15.24, my - 17.78): R6 10k pullup + SW_BOOT
    b_x, b_y = mx - 15.24, my - 17.78
    items.append(wire(b_x - 20.32, b_y, b_x, b_y))
    items.append(sym_inst("Device:R_Small", "R6", "10k", "Resistor_SMD:R_0603_1608Metric", b_x - 15.24, b_y + 7.62, root_path, pins=["1","2"]))
    items.append(wire(b_x - 15.24, b_y, b_x - 15.24, b_y + 5.08))
    items.append(junction(b_x - 15.24, b_y))
    items.append(wire(b_x - 15.24, b_y + 10.16, b_x - 15.24, b_y + 12.7))
    items.append(pwr_sym("power:+3V3", "+3V3", b_x - 15.24, b_y + 12.7, root_path))
    items.append(sym_inst("Switch:SW_Push", "SW102", "BOOT", "Button_Switch_SMD:SW_SPST_SKQG_WithStem", b_x - 25.4, b_y, root_path, pins=["1","2"]))
    items.append(wire(b_x - 30.48, b_y, b_x - 35.56, b_y))
    items.append(pwr_sym("power:GND", "GND", b_x - 35.56, b_y, root_path))

    # Status LEDs on IO4 (pin 4, sheet y=my-7.62) and IO5 (pin 5, sheet y=my-5.08)
    for pin_y_sym, lref, rref, lname in [(7.62, "D1", "R7", "LED_CAPS"), (5.08, "D2", "R8", "LED_LAYER")]:
        sx, sy = mx - 15.24, my - pin_y_sym
        items.append(wire(sx - 5.08, sy, sx, sy))
        items.append(sym_inst("Device:R_Small", rref, "1k", "Resistor_SMD:R_0603_1608Metric", sx - 7.62, sy, root_path, angle=90, pins=["1","2"]))
        items.append(wire(sx - 10.16, sy, sx - 12.7, sy))
        items.append(sym_inst("Device:LED", lref, lname, "LED_SMD:LED_0603_1608Metric", sx - 16.51, sy, root_path, pins=["1","2"]))
        items.append(wire(sx - 20.32, sy, sx - 25.4, sy))
        items.append(pwr_sym("power:GND", "GND", sx - 25.4, sy, root_path))

    # Shift register & RGB signals on U1 left side:
    # IO10 (pin 18, sym_y=-7.62 -> sheet y=my+7.62) -> SR_PL
    # IO12 (pin 20, sym_y=-12.7 -> sheet y=my+12.7) -> SR_CLK
    # IO13 (pin 21, sym_y=-15.24 -> sheet y=my+15.24) -> SR_DATA
    # IO14 (pin 22, sym_y=-17.78 -> sheet y=my+17.78) -> RGB_DIN_3V3
    signal_left = [
        (7.62, "SR_PL"),
        (12.70, "SR_CLK"),
        (15.24, "SR_DATA"),
        (17.78, "RGB_DIN_3V3"),
    ]
    for dy, net in signal_left:
        px, py = mx - 15.24, my + dy
        items.append(wire(px - 10.16, py, px, py))
        items.append(label(net, px - 10.16, py, 0))

    # USB on right side of U1:
    # pin 13 USB_D- (sym_y=+12.7 -> sheet y=my-12.7), pin 14 USB_D+ (sym_y=+10.16 -> sheet y=my-10.16)
    items.append(wire(mx + 15.24, my - 12.7, mx + 25.4, my - 12.7))
    items.append(label("USB_DM", mx + 25.4, my - 12.7, 180))
    items.append(wire(mx + 15.24, my - 10.16, mx + 25.4, my - 10.16))
    items.append(label("USB_DP", mx + 25.4, my - 10.16, 180))

    # UART0 debug header J2: TXD0 (pin 37, sym_y=22.86 -> sheet y=my-22.86), RXD0 (pin 36, sym_y=20.32 -> sheet y=my-20.32)
    j2x, j2y = mx + 40.64, my - 20.32
    items.append(sym_inst("Connector_Generic:Conn_01x04", "J2", "UART_DBG", "Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical", j2x, j2y, root_path, pins=["1","2","3","4"]))
    # Conn_01x04 pins: 1 at (-5.08, y-2.54), 2 at (-5.08, y), 3 at (-5.08, y+2.54), 4 at (-5.08, y+5.08)
    items.append(wire(j2x - 5.08, j2y - 2.54, j2x - 10.16, j2y - 2.54))
    items.append(pwr_sym("power:+3V3", "+3V3", j2x - 10.16, j2y - 2.54, root_path))
    items.append(wire(mx + 15.24, my - 22.86, j2x - 5.08, j2y)) # TXD0 -> pin 2 (my-22.86 == j2y-2.54? Wait: j2y = my-20.32, so pin 2 at my-20.32, pin 1 at my-22.86!)
    # Let's place J2 cleanly using labels so wires never cross!
    # Undo previous wire and use labels cleanly:
    items.pop()
    items.append(wire(mx + 15.24, my - 22.86, mx + 25.4, my - 22.86))
    items.append(label("UART_TX", mx + 25.4, my - 22.86, 180))
    items.append(wire(mx + 15.24, my - 20.32, mx + 25.4, my - 20.32))
    items.append(label("UART_RX", mx + 25.4, my - 20.32, 180))
    items.append(wire(j2x - 5.08, j2y, j2x - 12.7, j2y))
    items.append(label("UART_TX", j2x - 12.7, j2y, 0))
    items.append(wire(j2x - 5.08, j2y + 2.54, j2x - 12.7, j2y + 2.54))
    items.append(label("UART_RX", j2x - 12.7, j2y + 2.54, 0))
    items.append(wire(j2x - 5.08, j2y + 5.08, j2x - 10.16, j2y + 5.08))
    items.append(pwr_sym("power:GND", "GND", j2x - 10.16, j2y + 5.08, root_path))

    # No-connect markers on ALL unused U1 GPIOs!
    unused_left_sym_y = [-20.32, -22.86, -2.54, 2.54, 0.0, 10.16, -5.08, -10.16, 12.7, 15.24]
    # Wait: check exact unused pins on left (-15.24):
    # Used on left: EN(22.86), IO0(17.78), IO4(7.62), IO5(5.08), IO10(-7.62), IO12(-12.7), IO13(-15.24), IO14(-17.78)
    # Unused on left: IO1(15.24), IO2(12.7), IO3(10.16), IO6(2.54), IO7(0), IO8(-2.54), IO9(-5.08), IO11(-10.16), IO15(-20.32), IO16(-22.86)
    for sy in [15.24, 12.7, 10.16, 2.54, 0.0, -2.54, -5.08, -10.16, -20.32, -22.86]:
        items.append(no_connect(mx - 15.24, my - sy))
    # Unused on right (+15.24):
    # Used on right: TXD0(22.86), RXD0(20.32), USB_D-(12.7), USB_D+(10.16)
    # Unused on right: IO17(17.78), IO18(15.24), IO21(7.62), IO35(5.08), IO36(2.54), IO37(0), IO38(-2.54), IO39(-5.08), IO40(-7.62), IO41(-10.16), IO42(-12.7), IO45(-15.24), IO46(-17.78), IO47(-20.32), IO48(-22.86)
    for sy in [17.78, 15.24, 7.62, 5.08, 2.54, 0.0, -2.54, -5.08, -7.62, -10.16, -12.7, -15.24, -17.78, -20.32, -22.86]:
        items.append(no_connect(mx + 15.24, my - sy))

    # --- 5. RGB Level Shifter 74AHCT1G125 U4 ---
    ux, uy = 144.78, 144.78
    items.append(sym_inst(
        "74xGxx:74AHCT1G125", "U4", "74AHCT1G125",
        "Package_TO_SOT_SMD:SOT-23-5", ux, uy, root_path,
        pins=["1","2","3","4","5"], ref_offset=(-12, -12), val_offset=(4, -12)
    ))
    # 74AHCT1G125 pins (in sym_y):
    # 1 (~OE): (0, 10.16) -> sheet (ux, uy - 10.16)
    # 2 (A): (-15.24, 0) -> sheet (ux - 15.24, uy)
    # 3 (GND): (-5.08, -10.16) -> sheet (ux - 5.08, uy + 10.16)
    # 4 (Y): (12.7, 0) -> sheet (ux + 12.7, uy)
    # 5 (VCC): (-5.08, 10.16) -> sheet (ux - 5.08, uy - 10.16)
    items.append(wire(ux, uy - 10.16, ux + 5.08, uy - 10.16))
    items.append(pwr_sym("power:GND", "GND", ux + 5.08, uy - 10.16, root_path))
    items.append(wire(ux - 22.86, uy, ux - 15.24, uy))
    items.append(label("RGB_DIN_3V3", ux - 22.86, uy, 0))
    items.append(wire(ux - 5.08, uy + 10.16, ux - 5.08, uy + 15.24))
    items.append(pwr_sym("power:GND", "GND", ux - 5.08, uy + 15.24, root_path))
    items.append(wire(ux - 5.08, uy - 10.16, ux - 5.08, uy - 15.24))
    items.append(pwr_sym("power:+5V", "+5V", ux - 5.08, uy - 15.24, root_path))
    items.append(sym_inst("Device:C_Small", "C10", "100nF", "Capacitor_SMD:C_0603_1608Metric", ux - 12.7, uy - 12.7, root_path, pins=["1","2"]))
    items.append(wire(ux - 5.08, uy - 15.24, ux - 12.7, uy - 15.24))
    items.append(junction(ux - 5.08, uy - 15.24))
    items.append(wire(ux - 12.7, uy - 10.16, ux - 12.7, uy - 7.62))
    items.append(pwr_sym("power:GND", "GND", ux - 12.7, uy - 7.62, root_path))
    items.append(wire(ux + 12.7, uy, ux + 15.24, uy))
    items.append(sym_inst("Device:R_Small", "R9", "330", "Resistor_SMD:R_0603_1608Metric", ux + 17.78, uy, root_path, angle=90, pins=["1","2"]))
    items.append(wire(ux + 20.32, uy, ux + 27.94, uy))
    items.append(label("RGB_DIN_5V", ux + 27.94, uy, 0))

    # --- 6. Hierarchical Sheets for Switches+SR and RGB ---
    # Sheet 2: Switches & Shift Registers
    s2x, s2y = 266.7, 76.2
    items.append(wire(s2x - 10.16, s2y + 5.08, s2x, s2y + 5.08))
    items.append(label("SR_PL", s2x - 10.16, s2y + 5.08, 0))
    items.append(wire(s2x - 10.16, s2y + 10.16, s2x, s2y + 10.16))
    items.append(label("SR_CLK", s2x - 10.16, s2y + 10.16, 0))
    items.append(wire(s2x - 10.16, s2y + 15.24, s2x, s2y + 15.24))
    items.append(label("SR_DATA", s2x - 10.16, s2y + 15.24, 0))

    # Sheet 3: RGB Matrix
    s3x, s3y = 266.7, 114.3
    items.append(wire(s3x - 10.16, s3y + 7.62, s3x, s3y + 7.62))
    items.append(label("RGB_DIN_5V", s3x - 10.16, s3y + 7.62, 0))

    extra_sheets = f"""\t(sheet
\t\t(at {fmt_num(s2x)} {fmt_num(s2y)})
\t\t(size 45.72 22.86)
\t\t(exclude_from_sim no)
\t\t(in_bom yes)
\t\t(on_board yes)
\t\t(dnp no)
\t\t(fields_autoplaced yes)
\t\t(stroke (width 0.1524) (type solid))
\t\t(fill (color 0 0 0 0))
\t\t(uuid "{SW_SHEET_UUID}")
\t\t(property "Sheetname" "Key Switches & 74HC165 Array"
\t\t\t(at {fmt_num(s2x)} {fmt_num(s2y - 1.0)} 0)
\t\t\t(effects (font (size 1.27 1.27)) (justify left bottom))
\t\t)
\t\t(property "Sheetfile" "switches_sr.kicad_sch"
\t\t\t(at {fmt_num(s2x)} {fmt_num(s2y + 23.86)} 0)
\t\t\t(effects (font (size 1.27 1.27)) (justify left top))
\t\t)
\t\t(pin "SR_PL" input (at {fmt_num(s2x)} {fmt_num(s2y + 5.08)} 180) (effects (font (size 1.27 1.27)) (justify left)) (uuid "{uid('sp')}"))
\t\t(pin "SR_CLK" input (at {fmt_num(s2x)} {fmt_num(s2y + 10.16)} 180) (effects (font (size 1.27 1.27)) (justify left)) (uuid "{uid('sp')}"))
\t\t(pin "SR_DATA" output (at {fmt_num(s2x)} {fmt_num(s2y + 15.24)} 180) (effects (font (size 1.27 1.27)) (justify left)) (uuid "{uid('sp')}"))
\t\t(instances
\t\t\t(project "arisu68_sr"
\t\t\t\t(path "/{ROOT_UUID}"
\t\t\t\t\t(page "2")
\t\t\t\t)
\t\t\t)
\t\t)
\t)
\t(sheet
\t\t(at {fmt_num(s3x)} {fmt_num(s3y)})
\t\t(size 45.72 17.78)
\t\t(exclude_from_sim no)
\t\t(in_bom yes)
\t\t(on_board yes)
\t\t(dnp no)
\t\t(fields_autoplaced yes)
\t\t(stroke (width 0.1524) (type solid))
\t\t(fill (color 0 0 0 0))
\t\t(uuid "{RGB_SHEET_UUID}")
\t\t(property "Sheetname" "Per-Key RGB Matrix (68x SK6812MINI-E)"
\t\t\t(at {fmt_num(s3x)} {fmt_num(s3y - 1.0)} 0)
\t\t\t(effects (font (size 1.27 1.27)) (justify left bottom))
\t\t)
\t\t(property "Sheetfile" "rgb_matrix.kicad_sch"
\t\t\t(at {fmt_num(s3x)} {fmt_num(s3y + 18.78)} 0)
\t\t\t(effects (font (size 1.27 1.27)) (justify left top))
\t\t)
\t\t(pin "RGB_DIN_5V" input (at {fmt_num(s3x)} {fmt_num(s3y + 7.62)} 180) (effects (font (size 1.27 1.27)) (justify left)) (uuid "{uid('sp')}"))
\t\t(instances
\t\t\t(project "arisu68_sr"
\t\t\t\t(path "/{ROOT_UUID}"
\t\t\t\t\t(page "3")
\t\t\t\t)
\t\t\t)
\t\t)
\t)"""

    sch = wrap_sch(ROOT_UUID, "A3", "Arisu68-SR Main Controller", lib_syms, items, 1, extra_sheets)
    (PROJ_DIR / "arisu68_sr.kicad_sch").write_text(sch, encoding="utf-8")

def generate_switches_sheet():
    keys = build_arisu68_layout()
    sheet_path = f"/{ROOT_UUID}/{SW_SHEET_UUID}"
    lib_specs = [
        ("74xx.kicad_sym", "74xx", "74HC165"),
        ("Device.kicad_sym", "Device", "R_Pack04"),
        ("Device.kicad_sym", "Device", "C_Small"),
        ("Switch.kicad_sym", "Switch", "SW_Push"),
        ("power.kicad_sym", "power", "GND"),
        ("power.kicad_sym", "power", "+3V3"),
    ]
    lib_syms = [build_lib_symbol(*s) for s in lib_specs]
    items = []
    items.append(text_note("68-Key Non-Matrix Shift Register Array (9x 74HC165 = 72 Parallel Inputs, True NKRO)", 15, 15, 2.5))

    # Hierarchical labels on left wired to local net labels
    items.append(hlabel("SR_PL", "input", 30.48, 25.4, 180))
    items.append(wire(30.48, 25.4, 38.1, 25.4))
    items.append(label("SR_PL", 38.1, 25.4, 0))
    items.append(hlabel("SR_CLK", "input", 30.48, 30.48, 180))
    items.append(wire(30.48, 30.48, 38.1, 30.48))
    items.append(label("SR_CLK", 38.1, 30.48, 0))
    items.append(hlabel("SR_DATA", "output", 30.48, 35.56, 180))
    items.append(wire(30.48, 35.56, 38.1, 35.56))
    items.append(label("SR_DATA", 38.1, 35.56, 0))

    # Map keys to 9x 74HC165 in clean layout order:
    # 74HC165 parallel input pins in logical order D0..D7:
    # D0=11(y-12.7), D1=12(y-10.16), D2=13(y-7.62), D3=14(y-5.08), D4=3(y-2.54), D5=4(y-0), D6=5(y+2.54), D7=6(y+5.08)
    d_pins = [
        ("11", -12.70), ("12", -10.16), ("13", -7.62), ("14", -5.08),
        ("3",  -2.54),  ("4",   0.00),  ("5",   2.54), ("6",   5.08),
    ]

    # Place 9 shift registers in a 3x3 grid on A2 sheet (594 x 420 mm)
    for sr_idx in range(9):
        col = sr_idx % 3
        row = sr_idx // 3
        ux = 68.58 + col * 101.6
        uy = 76.2 + row * 106.68
        ref = f"U{11 + sr_idx}"
        items.append(sym_inst(
            "74xx:74HC165", ref, "74HC165",
            "Package_SO:TSSOP-16_4.4x5mm_P0.65mm", ux, uy, sheet_path,
            pins=[str(p) for p in range(1, 17)], ref_offset=(-10, -28), val_offset=(2, -28)
        ))
        # VCC (pin 16 at ux, uy-22.86), GND (pin 8 at ux, uy+25.4), ~CE (pin 15 at ux-12.7, uy+17.78)
        items.append(wire(ux, uy - 22.86, ux, uy - 27.94))
        items.append(pwr_sym("power:+3V3", "+3V3", ux, uy - 27.94, sheet_path))
        items.append(wire(ux, uy + 25.4, ux, uy + 30.48))
        items.append(pwr_sym("power:GND", "GND", ux, uy + 30.48, sheet_path))
        # Decoupling cap C101..C109
        items.append(sym_inst("Device:C_Small", f"C{101 + sr_idx}", "100nF", "Capacitor_SMD:C_0603_1608Metric", ux + 10.16, uy - 22.86, sheet_path, pins=["1","2"]))
        items.append(wire(ux, uy - 27.94, ux + 10.16, uy - 27.94))
        items.append(junction(ux, uy - 27.94))
        items.append(wire(ux + 10.16, uy - 27.94, ux + 10.16, uy - 25.4))
        items.append(wire(ux + 10.16, uy - 20.32, ux + 10.16, uy - 17.78))
        items.append(pwr_sym("power:GND", "GND", ux + 10.16, uy - 17.78, sheet_path))

        # ~CE (pin 15 at ux-12.7, uy+17.78) -> GND
        items.append(wire(ux - 12.7, uy + 17.78, ux - 17.78, uy + 17.78))
        items.append(pwr_sym("power:GND", "GND", ux - 17.78, uy + 17.78, sheet_path))

        # ~PL (pin 1 at ux-12.7, uy+10.16), CP (pin 2 at ux-12.7, uy+15.24)
        items.append(wire(ux - 22.86, uy + 10.16, ux - 12.7, uy + 10.16))
        items.append(label("SR_PL", ux - 22.86, uy + 10.16, 0))
        items.append(wire(ux - 22.86, uy + 15.24, ux - 12.7, uy + 15.24))
        items.append(label("SR_CLK", ux - 22.86, uy + 15.24, 0))

        # ~Q7 (pin 7 at ux+12.7, uy-12.7) -> NC
        items.append(no_connect(ux + 12.7, uy - 12.7))

        # Daisy chain: Q7 (pin 9 at ux+12.7, uy-15.24), DS (pin 10 at ux-12.7, uy-15.24)
        if sr_idx == 0:
            items.append(wire(ux + 12.7, uy - 15.24, ux + 22.86, uy - 15.24))
            items.append(label("SR_DATA", ux + 22.86, uy - 15.24, 180))
        else:
            items.append(wire(ux + 12.7, uy - 15.24, ux + 22.86, uy - 15.24))
            items.append(label(f"SR_CHAIN_{sr_idx}", ux + 22.86, uy - 15.24, 180))

        if sr_idx == 8:
            items.append(wire(ux - 17.78, uy - 15.24, ux - 12.7, uy - 15.24))
            items.append(pwr_sym("power:GND", "GND", ux - 17.78, uy - 15.24, sheet_path))
        else:
            items.append(wire(ux - 22.86, uy - 15.24, ux - 12.7, uy - 15.24))
            items.append(label(f"SR_CHAIN_{sr_idx + 1}", ux - 22.86, uy - 15.24, 0))

        # Two R_Pack04 pull-up resistor arrays for the 8 inputs D0..D7
        # Place RN_{2*sr_idx+1} (D0..D3) and RN_{2*sr_idx+2} (D4..D7) neatly above/side, wired by labels KEY_1..KEY_68
        for rn_half in range(2):
            rn_num = sr_idx * 2 + rn_half + 1
            rx = ux + 27.94 + rn_half * 22.86
            ry = uy + 15.24
            items.append(sym_inst(
                "Device:R_Pack04", f"RN{rn_num}", "10k",
                "Resistor_SMD:R_Array_Convex_4x0603", rx, ry, sheet_path,
                pins=["1","2","3","4","5","6","7","8"], ref_offset=(-5, -10), val_offset=(2, -10)
            ))
            # Top pins 8,7,6,5 are at (rx - 5.08 + i*2.54, ry - 5.08) -> tie all 4 to +3V3!
            items.append(wire(rx - 5.08, ry - 7.62, rx + 2.54, ry - 7.62))
            items.append(wire(rx, ry - 7.62, rx, ry - 10.16))
            items.append(junction(rx, ry - 7.62))
            items.append(pwr_sym("power:+3V3", "+3V3", rx, ry - 10.16, sheet_path))
            for bit in range(4):
                px = rx - 5.08 + bit * 2.54
                items.append(wire(px, ry - 5.08, px, ry - 7.62))
                if bit in (1, 2):
                    items.append(junction(px, ry - 7.62))
                # Bottom pins 1,2,3,4 (at x = rx - 5.08 + bit*2.54): reverse order so U1x left/right sides wire 1:1 with zero crossings!
                global_bit = sr_idx * 8 + rn_half * 4 + (3 - bit)
                net_name = f"KEY_{global_bit + 1}" if global_bit < len(keys) else f"SR_UNUSED_{global_bit + 1}"
                wire_len = 5.08 + bit * 2.54
                items.append(wire(px, ry + 5.08, px, ry + 5.08 + wire_len))
                items.append(label(net_name, px, ry + 5.08 + wire_len, 0))

        # Connect D0..D7 pins of 74HC165 to net labels
        for bit, (pnum, dy) in enumerate(d_pins):
            global_bit = sr_idx * 8 + bit
            net_name = f"KEY_{global_bit + 1}" if global_bit < len(keys) else f"SR_UNUSED_{global_bit + 1}"
            py = uy + dy
            items.append(wire(ux - 22.86, py, ux - 12.7, py))
            items.append(label(net_name, ux - 22.86, py, 0))

    # Place all 68 key switches neatly below the 9 shift registers in 5 logical rows!
    for k in keys:
        col = (k.idx - 1) % 15
        row = (k.idx - 1) // 15
        kx = 45.72 + col * 33.02
        ky = 342.9 + row * 12.7
        fp = switch_footprint(k.w_u)
        items.append(sym_inst(
            "Switch:SW_Push", f"SW{k.idx}", k.label, fp, kx, ky, sheet_path,
            pins=["1","2"], ref_offset=(-3, -3.5), val_offset=(-3, 4.5)
        ))
        # Pin 1 (kx-5.08, ky) -> GND; Pin 2 (kx+5.08, ky) -> KEY_{k.idx}
        items.append(wire(kx - 7.62, ky, kx - 5.08, ky))
        items.append(pwr_sym("power:GND", "GND", kx - 7.62, ky, sheet_path))
        items.append(wire(kx + 5.08, ky, kx + 10.16, ky))
        items.append(label(f"KEY_{k.idx}", kx + 10.16, ky, 180))

    sch = wrap_sch(SW_SHEET_UUID, "A2", "Key Switches & Shift Register Array", lib_syms, items, 2)
    (PROJ_DIR / "switches_sr.kicad_sch").write_text(sch, encoding="utf-8")

def generate_rgb_sheet():
    keys = build_arisu68_layout()
    sheet_path = f"/{ROOT_UUID}/{RGB_SHEET_UUID}"
    lib_specs = [
        ("LED.kicad_sym", "LED", "SK6812MINI-E"),
        ("Device.kicad_sym", "Device", "C_Small"),
        ("power.kicad_sym", "power", "GND"),
        ("power.kicad_sym", "power", "+5V"),
    ]
    lib_syms = [build_lib_symbol(*s) for s in lib_specs]
    items = []
    items.append(text_note("68x Reverse-Mount SK6812MINI-E Per-Key RGB Daisy-Chain + Decoupling Caps", 15, 15, 2.5))
    items.append(hlabel("RGB_DIN_5V", "input", 22.86, 40.64, 180))

    # Place 68 LEDs in rows of 10 cleanly on A2 sheet
    cols = 10
    for idx, k in enumerate(keys):
        c = idx % cols
        r = idx // cols
        dx = 45.72 + c * 40.64
        dy = 40.64 + r * 35.56
        ref = f"D{100 + k.idx}"
        items.append(sym_inst(
            "LED:SK6812MINI-E", ref, f"RGB_{k.name}",
            "LED_SMD:LED_SK6812MINI-E_3.2x2.8mm_P1.5mm_ReverseMount", dx, dy, sheet_path,
            pins=["1","2","3","4"], ref_offset=(4, -6), val_offset=(4, 6)
        ))
        # SK6812MINI-E pins (in sym coords):
        # 1 VSS: (0, -7.62) -> sheet (dx, dy + 7.62)
        # 2 DIN: (-7.62, 0) -> sheet (dx - 7.62, dy)
        # 3 VDD: (0, +7.62) -> sheet (dx, dy - 7.62)
        # 4 DOUT: (+7.62, 0) -> sheet (dx + 7.62, dy)
        items.append(wire(dx, dy - 10.16, dx, dy - 7.62))
        items.append(pwr_sym("power:+5V", "+5V", dx, dy - 10.16, sheet_path))
        items.append(wire(dx, dy + 7.62, dx, dy + 10.16))
        items.append(pwr_sym("power:GND", "GND", dx, dy + 10.16, sheet_path))

        # DIN
        if idx == 0:
            items.append(wire(22.86, 40.64, dx - 7.62, dy))
        else:
            items.append(wire(dx - 12.7, dy, dx - 7.62, dy))
            items.append(label(f"RGB_D_{idx}", dx - 12.7, dy, 0))

        # DOUT
        if idx == len(keys) - 1:
            items.append(no_connect(dx + 7.62, dy))
        else:
            items.append(wire(dx + 7.62, dy, dx + 12.7, dy))
            items.append(label(f"RGB_D_{idx + 1}", dx + 12.7, dy, 180))

    # 18 distributed 100nF decoupling caps
    for i in range(18):
        cx = 45.72 + (i % 9) * 35.56
        cy = 317.5 + (i // 9) * 25.4
        items.append(sym_inst("Device:C_Small", f"C{201 + i}", "100nF", "Capacitor_SMD:C_0603_1608Metric", cx, cy, sheet_path, pins=["1","2"]))
        items.append(wire(cx, cy - 5.08, cx, cy - 2.54))
        items.append(pwr_sym("power:+5V", "+5V", cx, cy - 5.08, sheet_path))
        items.append(wire(cx, cy + 2.54, cx, cy + 5.08))
        items.append(pwr_sym("power:GND", "GND", cx, cy + 5.08, sheet_path))

    sch = wrap_sch(RGB_SHEET_UUID, "A2", "Per-Key RGB Matrix (68x SK6812MINI-E)", lib_syms, items, 3)
    (PROJ_DIR / "rgb_matrix.kicad_sch").write_text(sch, encoding="utf-8")

if __name__ == "__main__":
    generate_project_files()
    generate_root_sheet()
    generate_switches_sheet()
    generate_rgb_sheet()
    print("Generated KiCad 10 project & 3-sheet schematics in", PROJ_DIR)
