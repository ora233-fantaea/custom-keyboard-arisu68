import json
import pathlib
import re
import sys
import uuid

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from arisu68_layout import build_arisu68_layout

KICAD_SYM_DIR = pathlib.Path(r"e:\new keyboard\kicad\share\kicad\symbols")
KICAD_DEMO_PRO = pathlib.Path(r"e:\new keyboard\kicad\share\kicad\demos\stickhub\stickhub.kicad_pro")
PROJ_DIR = pathlib.Path(r"e:\new keyboard\hardware\arisu68_sr")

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
  (lib (name "Arisu68")(type "KiCad")(uri "${KIPRJMOD}/Arisu68.kicad_sym")(options "")(descr ""))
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

def build_devkit_symbol() -> str:
    j1_names = [
        "3V3", "3V3_2", "RST", "IO4", "IO5", "IO6", "IO7", "IO15", "IO16", "IO17", "IO18",
        "IO8", "IO3", "IO46", "IO9", "IO10", "IO11", "IO12", "IO13", "IO14", "5V", "GND"
    ]
    j3_names = [
        "GND", "TX", "RX", "IO1", "IO2", "IO42", "IO41", "IO40", "IO39", "IO38", "IO37",
        "IO36", "IO35", "IO0", "IO45", "IO48", "IO47", "IO21", "IO20", "IO19", "GND", "GND"
    ]
    lines = [
        '\t\t(symbol "Arisu68:ESP32_S3_DEVKIT_N16R8_M"',
        '\t\t\t(in_bom yes)',
        '\t\t\t(on_board yes)',
        '\t\t\t(property "Reference" "U" (at 0 32.0 0) (effects (font (size 1.27 1.27))))',
        '\t\t\t(property "Value" "ESP32-S3-DEV-KIT-N16R8-M" (at 0 -32.0 0) (effects (font (size 1.27 1.27))))',
        '\t\t\t(property "Footprint" "Arisu68_Custom:Waveshare_ESP32_S3_DEVKIT_N16R8_M" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
        '\t\t\t(property "Datasheet" "" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes)))',
        '\t\t\t(symbol "ESP32_S3_DEVKIT_N16R8_M_0_1"',
        '\t\t\t\t(rectangle (start -15.24 29.21) (end 15.24 -29.21) (stroke (width 0.254) (type default)) (fill (type background)))',
        '\t\t\t)',
        '\t\t\t(symbol "ESP32_S3_DEVKIT_N16R8_M_1_1"',
    ]
    for k in range(1, 23):
        py = round(27.94 - (k - 1) * 2.54, 2)
        n1 = j1_names[k - 1]
        t1 = "power_out" if n1 in ("3V3", "5V") else ("power_in" if n1 == "GND" else ("passive" if n1 == "3V3_2" else ("input" if n1 == "RST" else "bidirectional")))
        lines.append(
            f'\t\t\t\t(pin {t1} line (at -20.32 {py} 0) (length 5.08) (name "{n1}" (effects (font (size 1.0 1.0)))) (number "{k}" (effects (font (size 1.0 1.0)))))'
        )
        pk = 22 + k
        n3 = j3_names[k - 1]
        t3 = "power_in" if n3 == "GND" else "bidirectional"
        lines.append(
            f'\t\t\t\t(pin {t3} line (at 20.32 {py} 180) (length 5.08) (name "{n3}" (effects (font (size 1.0 1.0)))) (number "{pk}" (effects (font (size 1.0 1.0)))))'
        )
    lines.append('\t\t\t)')
    lines.append('\t\t)')
    return "\n".join(lines)


def generate_root_sheet():
    root_path = f"/{ROOT_UUID}"
    lib_specs = [
        ("74xGxx.kicad_sym", "74xGxx", "74AHCT1G125"),
        ("Device.kicad_sym", "Device", "R_Small"),
        ("Device.kicad_sym", "Device", "C_Small"),
        ("Device.kicad_sym", "Device", "C_Polarized"),
        ("Device.kicad_sym", "Device", "Polyfuse"),
        ("Device.kicad_sym", "Device", "LED"),
        ("power.kicad_sym", "power", "GND"),
        ("power.kicad_sym", "power", "+3V3"),
        ("power.kicad_sym", "power", "+5V"),
        ("power.kicad_sym", "power", "PWR_FLAG"),
    ]
    lib_syms = [build_devkit_symbol()] + [build_lib_symbol(*s) for s in lib_specs]
    # Also write Arisu68.kicad_sym locally so KiCad ERC resolves Arisu68:* with zero warnings
    (PROJ_DIR / "Arisu68.kicad_sym").write_text(
        '(kicad_symbol_lib\n\t(version 20241209)\n\t(generator "kicad_symbol_editor")\n\t(generator_version "10.0")\n'
        + lib_syms[0].replace('"Arisu68:ESP32_S3_DEVKIT_N16R8_M"', '"ESP32_S3_DEVKIT_N16R8_M"', 1)
        + '\n)\n',
        encoding="utf-8",
    )
    items = []

    items.append(text_note("Arisu68-SR: Waveshare ESP32-S3-DEV-KIT-N16R8-M + 74HC165 Shift-Register NKRO Keyboard", 20, 18, 2.5))

    # --- 1. Waveshare ESP32-S3-DEV-KIT-N16R8-M Carrier U1 ---
    mx, my = 165.1, 96.52
    all_u1_pins = [str(i) for i in range(1, 45)]
    items.append(sym_inst(
        "Arisu68:ESP32_S3_DEVKIT_N16R8_M", "U1", "ESP32-S3-DEV-KIT-N16R8-M",
        "Arisu68_Custom:Waveshare_ESP32_S3_DEVKIT_N16R8_M", mx, my, root_path,
        pins=all_u1_pins, ref_offset=(-15, -34), val_offset=(4, -34)
    ))
    # Left J1 pins are at x = mx - 20.32, y = my - 27.94 + (k-1)*2.54 for k=1..22
    # Right J3 pins are at x = mx + 20.32, y = my - 27.94 + (k-1)*2.54 for k=1..22
    def j1_xy(k): return (round(mx - 20.32, 2), round(my - 27.94 + (k - 1) * 2.54, 2))
    def j3_xy(k): return (round(mx + 20.32, 2), round(my - 27.94 + (k - 1) * 2.54, 2))

    # +3V3 rail from J1.1 & J1.2 -> +3V3 + C7 (10uF) + C8 (100nF) + PWR_FLAG
    x1, y1 = j1_xy(1)
    x2, y2 = j1_xy(2)
    items.append(wire(x1 - 15.24, y1, x1, y1))
    items.append(wire(x2 - 5.08, y2, x2, y2))
    items.append(wire(x1 - 5.08, y1, x2 - 5.08, y2))
    items.append(junction(x1 - 5.08, y1))
    items.append(pwr_sym("power:+3V3", "+3V3", x1 - 15.24, y1 - 2.54, root_path))
    items.append(wire(x1 - 15.24, y1 - 2.54, x1 - 15.24, y1))
    items.append(sym_inst("Device:C_Small", "C7", "10uF", "Capacitor_SMD:C_0805_2012Metric", x1 - 10.16, y1 - 5.08, root_path, pins=["1","2"]))
    items.append(wire(x1 - 10.16, y1, x1 - 10.16, y1 - 2.54))
    items.append(junction(x1 - 10.16, y1))
    items.append(wire(x1 - 10.16, y1 - 7.62, x1 - 10.16, y1 - 10.16))
    items.append(pwr_sym("power:GND", "GND", x1 - 10.16, y1 - 10.16, root_path))

    # 5V rail from J1.21 -> F1 (1.5A Polyfuse) -> +5V + C6 (100uF) + C1 (100nF) + C8 (+3V3 local) + PWR_FLAG
    x21, y21 = j1_xy(21)
    fx, fy = x21 - 25.4, y21
    items.append(wire(fx + 3.81, fy, x21, y21))
    items.append(sym_inst("Device:Polyfuse", "F1", "1.5A", "Fuse:Fuse_1206_3216Metric", fx, fy, root_path, angle=90, pins=["1","2"]))
    items.append(wire(fx - 15.24, fy, fx - 3.81, fy))
    items.append(pwr_sym("power:+5V", "+5V", fx - 15.24, fy - 2.54, root_path))
    items.append(wire(fx - 15.24, fy - 2.54, fx - 15.24, fy))
    items.append(pwr_sym("power:PWR_FLAG", "PWR_FLAG", fx - 15.24, fy + 5.08, root_path))
    items.append(wire(fx - 15.24, fy, fx - 15.24, fy + 5.08))
    items.append(junction(fx - 15.24, fy))
    for off_x, cref, cval, cfp in [(-7.62, "C6", "100uF", "Capacitor_SMD:CP_Elec_6.3x5.4"), (-11.43, "C1", "100nF", "Capacitor_SMD:C_0603_1608Metric")]:
        cx = fx + off_x
        sym_id = "Device:C_Polarized" if cref == "C6" else "Device:C_Small"
        tdy = -3.81 if cref == "C6" else -2.54
        bdy = 3.81 if cref == "C6" else 2.54
        items.append(sym_inst(sym_id, cref, cval, cfp, cx, fy + 7.62, root_path, pins=["1","2"]))
        items.append(wire(cx, fy, cx, fy + 7.62 + tdy))
        items.append(junction(cx, fy))
        items.append(wire(cx, fy + 7.62 + bdy, cx, fy + 15.24))
        items.append(pwr_sym("power:GND", "GND", cx, fy + 15.24, root_path))

    # C8 (100nF) extra +3V3 decoupling near U1
    items.append(sym_inst("Device:C_Small", "C8", "100nF", "Capacitor_SMD:C_0603_1608Metric", x1 - 7.62, y1 - 15.24, root_path, pins=["1","2"]))
    items.append(pwr_sym("power:+3V3", "+3V3", x1 - 7.62, y1 - 20.32, root_path))
    items.append(wire(x1 - 7.62, y1 - 20.32, x1 - 7.62, y1 - 17.78))
    items.append(wire(x1 - 7.62, y1 - 12.7, x1 - 7.62, y1 - 10.16))
    items.append(pwr_sym("power:GND", "GND", x1 - 7.62, y1 - 10.16, root_path))

    # GND pins: J1.22, J3.1, J3.21, J3.22 + PWR_FLAG
    xg1, yg1 = j1_xy(22)
    items.append(wire(xg1 - 5.08, yg1, xg1, yg1))
    items.append(pwr_sym("power:GND", "GND", xg1 - 5.08, yg1 + 2.54, root_path))
    items.append(wire(xg1 - 5.08, yg1, xg1 - 5.08, yg1 + 2.54))
    items.append(pwr_sym("power:PWR_FLAG", "PWR_FLAG", xg1 - 5.08, yg1 - 2.54, root_path))
    items.append(wire(xg1 - 5.08, yg1 - 2.54, xg1 - 5.08, yg1))
    items.append(junction(xg1 - 5.08, yg1))
    for k3 in (1, 21, 22):
        xr, yr = j3_xy(k3)
        items.append(wire(xr, yr, xr + 5.08, yr))
        items.append(pwr_sym("power:GND", "GND", xr + 5.08, yr + 2.54, root_path))
        items.append(wire(xr + 5.08, yr, xr + 5.08, yr + 2.54))

    # Status LEDs on IO4 (J1.4) and IO5 (J1.5)
    for k_pin, lref, rref, lname in [(4, "D1", "R7", "LED_CAPS"), (5, "D2", "R8", "LED_LAYER")]:
        sx, sy = j1_xy(k_pin)
        items.append(wire(sx - 5.08, sy, sx, sy))
        items.append(sym_inst("Device:R_Small", rref, "1k", "Resistor_SMD:R_0603_1608Metric", sx - 7.62, sy, root_path, angle=90, pins=["1","2"]))
        items.append(wire(sx - 10.16, sy, sx - 12.7, sy))
        items.append(sym_inst("Device:LED", lref, lname, "LED_SMD:LED_0603_1608Metric", sx - 16.51, sy, root_path, pins=["1","2"]))
        items.append(wire(sx - 20.32, sy, sx - 25.4, sy))
        items.append(pwr_sym("power:GND", "GND", sx - 25.4, sy, root_path))

    # Shift register & RGB signals on J1:
    # J1.16 (IO10) -> SR_PL, J1.18 (IO12) -> SR_CLK, J1.19 (IO13) -> SR_DATA, J1.20 (IO14) -> RGB_DIN_3V3
    for k_pin, net in [(16, "SR_PL"), (18, "SR_CLK"), (19, "SR_DATA"), (20, "RGB_DIN_3V3")]:
        px, py = j1_xy(k_pin)
        items.append(wire(px - 10.16, py, px, py))
        items.append(label(net, px - 10.16, py, 0))

    # No-connect markers on unused J1 pins and unused J3 pins
    used_j1 = {1, 2, 4, 5, 16, 18, 19, 20, 21, 22}
    for k in range(1, 23):
        if k not in used_j1:
            px, py = j1_xy(k)
            items.append(no_connect(px, py))
    used_j3 = {1, 21, 22}
    for k in range(1, 23):
        if k not in used_j3:
            px, py = j3_xy(k)
            items.append(no_connect(px, py))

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
