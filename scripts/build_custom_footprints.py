import pathlib, re, uuid

marbast = pathlib.Path(r'e:\new keyboard\hardware\lib\marbastlib\footprints\marbastlib-mx.pretty')
out_dir = pathlib.Path(r'e:\new keyboard\hardware\lib\Arisu68_Custom.pretty')
out_dir.mkdir(parents=True, exist_ok=True)

base_1u = (marbast / 'SW_MX_HS_CPG151101S11_1u.kicad_mod').read_text(encoding='utf-8')

for size in ['2u', '2.25u', '2.75u']:
    stab_txt = (marbast / f'STAB_MX_{size}.kicad_mod').read_text(encoding='utf-8')
    # Extract np_thru_hole pads from STAB_MX_<size>
    stab_pads = re.findall(r'\(pad\s+""\s+np_thru_hole\s+circle[^\n]+\)', stab_txt)
    if len(stab_pads) != 4:
        raise RuntimeError(f'Expected 4 stab holes in STAB_MX_{size}, got {len(stab_pads)}')

    # Build combined footprint with updated name & keycap Dwgs.User box
    u_val = float(size.rstrip('u'))
    hw = round(u_val * 19.05 / 2.0, 4)
    hh = 9.525
    txt = base_1u
    txt = txt.replace('(footprint "SW_MX_HS_CPG151101S11_1u"', f'(footprint "SW_MX_HS_CPG151101S11_{size}"', 1)
    # Replace the 1u Dwgs.User fp_rect (-9.525 -9.525) (9.525 9.525) with exact keycap width
    txt = txt.replace('(start -9.525 -9.525)\n\t\t(end 9.525 9.525)', f'(start {-hw} {-hh})\n\t\t(end {hw} {hh})')
    txt = txt.replace('(start -9.525 -9.525)\r\n\t\t(end 9.525 9.525)', f'(start {-hw} {-hh})\r\n\t\t(end {hw} {hh})')

    # Inject stabilizer NPTH pads right before (embedded_fonts
    stab_block = '\n'.join(f'\t{p}' for p in stab_pads) + '\n'
    txt = txt.replace('\t(embedded_fonts', stab_block + '\t(embedded_fonts', 1)
    (out_dir / f'SW_MX_HS_CPG151101S11_{size}.kicad_mod').write_text(txt, encoding='utf-8')
    print(f'Generated SW_MX_HS_CPG151101S11_{size}.kicad_mod ({len(stab_pads)} stab holes)')


def build_waveshare_devkit_footprint():
    """
    Waveshare ESP32-S3-DEV-KIT-N16R8-M (63.30 x 25.40 mm, 44-pin dual 2.54mm headers, 22.86mm row spacing).
    Standard KiCad top-facing (F.Cu) orientation (matches Espressif ESP32-S3-DevKitC-1 reference diagram):
      - Antenna end at TOP (-Y = -31.65mm), USB-C end at BOTTOM (+Y = +31.65mm)
      - J1 (pins 1..22) on LEFT (x = -11.43mm): pin 1 (3V3) at -25.19mm ... pin 22 (GND) at +28.15mm
      - J3 (pins 23..44 = J3.1..22) on RIGHT (x = +11.43mm): pin 23 (GND) at -25.19mm ... pin 44 (GND) at +28.15mm
    When placed on B.Cu at 0 deg via transform_fp_for_pcb(), flip_y_in_block maps USB-C to -Y (top board edge)
    and Antenna to +Y (center V-gap) while preserving J1 on the left (-X) and J3 on the right (+X).
    """
    def u(tag):
        return str(uuid.uuid5(uuid.NAMESPACE_DNS, f"ws_s3_devkit.{tag}"))

    j1_names = [
        "3V3", "3V3", "RST", "IO4", "IO5", "IO6", "IO7", "IO15", "IO16", "IO17", "IO18",
        "IO8", "IO3", "IO46", "IO9", "IO10", "IO11", "IO12", "IO13", "IO14", "5V", "GND"
    ]
    j3_names = [
        "GND", "TX", "RX", "IO1", "IO2", "IO42", "IO41", "IO40", "IO39", "IO38", "IO37",
        "IO36", "IO35", "IO0", "IO45", "IO48", "IO47", "IO21", "IO20", "IO19", "GND", "GND"
    ]

    lines = [
        '(footprint "Waveshare_ESP32_S3_DEVKIT_N16R8_M"',
        '\t(version 20260206)',
        '\t(generator "pcbnew")',
        '\t(generator_version "10.0")',
        '\t(layer "F.Cu")',
        '\t(descr "Waveshare ESP32-S3-DEV-KIT-N16R8-M carrier footprint (63.3x25.4mm, 2x22P 2.54mm pitch, 22.86mm row spacing)")',
        '\t(tags "esp32-s3 waveshare devkit n16r8")',
        f'\t(property "Reference" "U1" (at 0 33.4 0) (layer "F.SilkS") (uuid "{u("ref")}") (effects (font (size 1.0 1.0) (thickness 0.15))))',
        f'\t(property "Value" "ESP32-S3-DEV-KIT-N16R8-M" (at 0 -33.4 0) (layer "F.Fab") (uuid "{u("val")}") (effects (font (size 1.0 1.0) (thickness 0.15))))',
        f'\t(property "Datasheet" "" (at 0 0 0) (layer "F.Fab") (hide yes) (uuid "{u("ds")}") (effects (font (size 1.27 1.27) (thickness 0.15))))',
        f'\t(property "Description" "" (at 0 0 0) (layer "F.Fab") (hide yes) (uuid "{u("desc")}") (effects (font (size 1.27 1.27) (thickness 0.15))))',
        '\t(attr through_hole)',
    ]

    hw, hh = 12.70, 31.65
    lines.append(
        f'\t(fp_rect (start {-hw} {-hh}) (end {hw} {hh}) (stroke (width 0.10) (type solid)) (layer "F.Fab") (uuid "{u("rect.F.Fab")}"))'
    )
    for lay, sw in [("F.SilkS", 0.15), ("B.SilkS", 0.12)]:
        lines.append(
            f'\t(fp_rect (start {-hw} {-hh}) (end {hw} 30.8) (stroke (width {sw}) (type solid)) (layer "{lay}") (uuid "{u("rect."+lay)}"))'
        )
    lines.append(
        f'\t(fp_rect (start -13.2 -32.2) (end 13.2 32.2) (stroke (width 0.05) (type solid)) (layer "F.CrtYd") (uuid "{u("crtyd")}"))'
    )
    # USB-C indicator at BOTTOM (+Y = +30.8) and Antenna keepout at TOP (-Y = -31.65..-26.5) in standard F.Cu frame
    lines.append(
        f'\t(fp_rect (start -4.5 26.8) (end 4.5 30.8) (stroke (width 0.12) (type solid)) (layer "F.SilkS") (uuid "{u("usb_f")}"))'
    )
    lines.append(
        f'\t(fp_text user "USB-C" (at 0 28.8 0) (layer "F.SilkS") (uuid "{u("usb_txt")}") (effects (font (size 0.8 0.8) (thickness 0.15))))'
    )
    lines.append(
        f'\t(fp_text user "ANTENNA" (at 0 -29.2 0) (layer "F.SilkS") (uuid "{u("ant_txt")}") (effects (font (size 0.8 0.8) (thickness 0.15))))'
    )
    # Copper/via keepout strictly inside PCB antenna tip (-Y = -32.0 .. -26.5, X = -10.0 .. +10.0) away from pins 1 & 23
    for klay in ("F.Cu", "B.Cu"):
        lines.append(
            f'\t(zone (net 0) (net_name "") (layer "{klay}") (uuid "{u("ko."+klay)}") (hatch full 0.508) '
            f'(connect_pads (clearance 0)) (min_thickness 0.254) '
            f'(keepout (tracks not_allowed) (vias not_allowed) (pads not_allowed) (copperpour not_allowed) (footprints allowed)) '
            f'(placement (enabled no) (sheetname "")) '
            f'(polygon (pts (xy -10.0 -32.0) (xy 10.0 -32.0) (xy 10.0 -26.5) (xy -10.0 -26.5))))'
        )

    # 44 Through-hole pads (J1 pins 1..22 on left X=-11.43: y=-25.19..+28.15; J3 pins 23..44 on right X=+11.43)
    for k in range(1, 23):
        py = round(-25.19 + (k - 1) * 2.54, 4)
        shape = "rect" if k == 1 else "circle"
        lines.append(
            f'\t(pad "{k}" thru_hole {shape} (at -11.43 {py}) (size 1.75 1.75) (drill 1.0) '
            f'(layers "*.Cu" "*.Mask") (remove_unused_layers no) (uuid "{u(f"p{k}")}"))'
        )
        lines.append(
            f'\t(fp_text user "{j1_names[k-1]}" (at -9.1 {py} 0) (layer "F.SilkS") (uuid "{u(f"t{k}")}") '
            f'(effects (font (size 0.8 0.8) (thickness 0.15)) (justify left)))'
        )
        pk = 22 + k
        lines.append(
            f'\t(pad "{pk}" thru_hole circle (at 11.43 {py}) (size 1.75 1.75) (drill 1.0) '
            f'(layers "*.Cu" "*.Mask") (remove_unused_layers no) (uuid "{u(f"p{pk}")}"))'
        )
        lines.append(
            f'\t(fp_text user "{j3_names[k-1]}" (at 9.1 {py} 0) (layer "F.SilkS") (uuid "{u(f"t{pk}")}") '
            f'(effects (font (size 0.8 0.8) (thickness 0.15)) (justify right)))'
        )

    lines.append('\t(embedded_fonts no)')
    lines.append(')')
    (out_dir / 'Waveshare_ESP32_S3_DEVKIT_N16R8_M.kicad_mod').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('Generated Waveshare_ESP32_S3_DEVKIT_N16R8_M.kicad_mod (44 pins)')


build_waveshare_devkit_footprint()
