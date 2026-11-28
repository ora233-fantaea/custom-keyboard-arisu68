#!/usr/bin/env python3
"""Verify ERC/DRC and export full JLCPCB manufacturing packages for wroom & devkit:
- Gerbers + Excellon Drills (origin = bottom-left (0,0), positive coordinates, min drill >= 0.30mm)
- JLCPCB-formatted Positive-Y CPL (Designator,Mid X,Mid Y,Layer,Rotation)
- JLCPCB-ready BOM with MPN and LCSC Part #
- 2160p bottom-side 3D renders
"""

from __future__ import annotations

import csv
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import zipfile


ROOT = pathlib.Path(r"e:\new keyboard")
KICAD_CLI = ROOT / "kicad" / "bin" / "kicad-cli.exe"

KICAD_ENV = os.environ.copy()
KICAD_ENV.update({
    "KICAD_CONFIG_HOME": str(ROOT / "kicad" / "portable_data" / "config"),
    "KICAD10_SYMBOL_DIR": str(ROOT / "kicad" / "share" / "kicad" / "symbols"),
    "KICAD10_FOOTPRINT_DIR": str(ROOT / "kicad" / "share" / "kicad" / "footprints"),
    "KICAD10_3DMODEL_DIR": str(ROOT / "kicad" / "share" / "kicad" / "3dmodels"),
})

VARIANTS = {
    "wroom": {
        "dir": ROOT / "hardware" / "arisu68_sr_wroom",
        "board_w": 348.0,
        "board_h": 131.0,
        "expected_cpl_count": 220,
    },
    "devkit": {
        "dir": ROOT / "hardware" / "arisu68_sr_devkit",
        "board_w": 370.0,
        "board_h": 131.0,
        "expected_cpl_count": 203,
    },
}


def run_cli(args: list[str]) -> subprocess.CompletedProcess:
    cmd = [str(KICAD_CLI)] + args
    res = subprocess.run(cmd, env=KICAD_ENV, capture_output=True, text=True)
    if res.returncode != 0:
        print("FAILED:", " ".join(cmd))
        print(res.stdout)
        print(res.stderr)
        sys.exit(res.returncode)
    return res


def run_checks(name: str, vdir: pathlib.Path) -> None:
    fab = vdir / "fab"
    fab.mkdir(exist_ok=True)
    pcb = vdir / "arisu68_sr.kicad_pcb"
    sch = vdir / "arisu68_sr.kicad_sch"
    drc_json = fab / "drc.json"
    erc_json = fab / "erc.json"

    run_cli([
        "pcb", "drc",
        "--refill-zones",
        "--save-board",
        "--schematic-parity",
        "--severity-all",
        "--format", "json",
        "-o", str(drc_json),
        str(pcb),
    ])
    run_cli([
        "sch", "erc",
        "--severity-all",
        "--format", "json",
        "-o", str(erc_json),
        str(sch),
    ])

    drc = json.loads(drc_json.read_text(encoding="utf-8"))
    erc = json.loads(erc_json.read_text(encoding="utf-8"))

    drc_v = len(drc.get("violations", []))
    drc_u = len(drc.get("unconnected_items", []))
    drc_p = len(drc.get("schematic_parity", []))
    erc_v = sum(len(s.get("violations", [])) for s in erc.get("sheets", []))

    print(f"[{name}] ERC violations={erc_v} | DRC violations={drc_v}, unconnected={drc_u}, parity={drc_p}")
    assert erc_v == 0, f"[{name}] ERC failed: {erc}"
    assert drc_v == 0 and drc_u == 0 and drc_p == 0, f"[{name}] DRC failed: {drc_json}"


def export_gerbers_and_verify(name: str, vdir: pathlib.Path, bw: float, bh: float) -> None:
    fab = vdir / "fab"
    pcb = vdir / "arisu68_sr.kicad_pcb"
    tmp = fab / "_gerber_tmp"
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)

    run_cli([
        "pcb", "export", "gerbers",
        "-o", str(tmp) + os.sep,
        "-l", "F.Cu,B.Cu,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts",
        "--use-drill-file-origin",
        "--subtract-soldermask",
        "--check-zones",
        str(pcb),
    ])
    run_cli([
        "pcb", "export", "drill",
        "-o", str(tmp) + os.sep,
        "--format", "excellon",
        "--drill-origin", "plot",
        "--excellon-units", "mm",
        "--excellon-zeros-format", "decimal",
        "--excellon-oval-format", "alternate",
        str(pcb),
    ])

    zip_path = fab / "arisu68_sr_gerbers.zip"
    files = sorted(p for p in tmp.iterdir() if p.is_file())
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, arcname=p.name)
    shutil.rmtree(tmp)

    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        # Verify drill diameters >= 0.300mm
        drl = z.read("arisu68_sr.drl").decode("utf-8")
        tools = [float(m.group(1)) for m in re.finditer(r"^T\d+C([\d.]+)", drl, re.M)]
        assert tools, f"[{name}] No drill tools found"
        min_drill = min(tools)
        assert min_drill >= 0.300, f"[{name}] Drill < 0.300mm found: {tools}"

        # Verify Edge_Cuts coordinates strictly non-negative and within [0, bw] x [0, bh]
        gm1 = z.read("arisu68_sr-Edge_Cuts.gm1").decode("utf-8")
        coords = [(int(m.group(1)) / 1e6, int(m.group(2)) / 1e6)
                  for m in re.finditer(r"X(-?\d+)Y(-?\d+)(?:I|D)", gm1)]
        xs = [c[0] for c in coords]
        ys = [c[1] for c in coords]
        assert min(xs) >= -0.001 and max(xs) <= bw + 0.001, f"[{name}] Edge_Cuts X out of bounds: {min(xs)}..{max(xs)}"
        assert min(ys) >= -0.001 and max(ys) <= bh + 0.001, f"[{name}] Edge_Cuts Y out of bounds: {min(ys)}..{max(ys)}"

        gbrjob = json.loads(z.read("arisu68_sr-job.gbrjob").decode("utf-8"))
        size = gbrjob["GeneralSpecs"]["Size"]
        print(
            f"[{name}] Gerbers ({len(names)} files, {zip_path.stat().st_size:,} B): "
            f"min_drill={min_drill:.3f}mm, Edge_Cuts X=[{min(xs):.2f},{max(xs):.2f}] "
            f"Y=[{min(ys):.2f},{max(ys):.2f}], gbrjob Size={size}"
        )


def export_cpl_jlc(name: str, vdir: pathlib.Path, bw: float, bh: float, expected_count: int) -> set[str]:
    fab = vdir / "fab"
    pcb = vdir / "arisu68_sr.kicad_pcb"
    tmp_pos = fab / "_tmp_pos.csv"
    out_cpl = fab / "arisu68_sr_cpl.csv"

    run_cli([
        "pcb", "export", "pos",
        "--side", "back",
        "--format", "csv",
        "--units", "mm",
        "--use-drill-file-origin",
        "--exclude-dnp",
        "-o", str(tmp_pos),
        str(pcb),
    ])

    refs: set[str] = set()
    rows_out: list[list[str]] = []
    with tmp_pos.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            ref = r["Ref"].strip()
            x = float(r["PosX"])
            y = float(r["PosY"])
            rot = float(r["Rot"]) % 360.0
            side = r["Side"].strip().lower()
            assert 0.0 < x < bw, f"[{name}] CPL {ref} PosX out of bounds: {x}"
            assert 0.0 < y < bh, f"[{name}] CPL {ref} PosY not strictly positive/in-bounds: {y}"
            assert side == "bottom", f"[{name}] CPL {ref} unexpected side: {side}"
            refs.add(ref)
            # Clean rotation formatting
            rot_str = f"{rot:.4f}".rstrip("0").rstrip(".") if abs(rot - round(rot)) > 1e-4 else str(int(round(rot)) % 360)
            rows_out.append([ref, f"{x:.4f}mm", f"{y:.4f}mm", "Bottom", rot_str])

    tmp_pos.unlink()
    assert len(rows_out) == expected_count, f"[{name}] Expected {expected_count} CPL rows, got {len(rows_out)}"

    with out_cpl.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
        w.writerows(rows_out)

    print(f"[{name}] Exported JLC CPL: {len(rows_out)} Bottom rows, Y range positive")
    return refs


def lookup_part(val: str, fp: str) -> tuple[str, str, str, str]:
    """Return (Comment, MPN, LCSC Part #, DNP) for each schematic part."""
    if fp in ("RF_Module:ESP32-S3-WROOM-1", "Arisu68_Custom:ESP32-S3-WROOM-1_Thermal03") and val == "ESP32-S3-WROOM-1-N16R8":
        return ("ESP32-S3-WROOM-1-N16R8", "ESP32-S3-WROOM-1-N16R8", "C2913202", "")
    if fp == "Arisu68_Custom:Waveshare_ESP32_S3_DEVKIT_N16R8_M":
        return ("ESP32-S3-DEV-KIT-N16R8-M", "ESP32-S3-DEV-KIT-N16R8-M", "", "DNP (Manual 2x22P Header)")
    if val == "USBLC6-2SC6" and "SOT-23-6" in fp:
        return ("USBLC6-2SC6", "USBLC6-2SC6", "C7519", "")
    if val == "AMS1117-3.3" and "SOT-223-3_TabPin2" in fp:
        return ("AMS1117-3.3", "AMS1117-3.3", "C6186", "")
    if val == "74AHCT1G125" and "SOT-23-5" in fp:
        return ("74AHCT1G125", "SN74AHCT1G125DBVR", "C7484", "")
    if val == "74HC165" and "TSSOP-16_4.4x5mm_P0.65mm" in fp:
        return ("74HC165", "SN74HC165PWR", "C43420", "")
    if val == "USB_C_16P" and "TYPE-C-31-M-12" in fp:
        return ("TYPE-C-31-M-12", "TYPE-C-31-M-12", "C165948", "")
    if val == "UART_DBG" and "PinHeader_1x04_P2.54mm_Vertical" in fp:
        return ("UART_DBG 1x4P 2.54mm", "PinHeader-1x4P-2.54mm", "", "DNP (Optional Debug)")
    if val == "1.5A" and "Fuse_1206" in fp:
        return ("1.5A 1206 Polyfuse", "1206L150/24NR", "C20627120", "")
    if "CPG151101S11" in fp:
        return ("CPG151101S11", "CPG151101S11", "C5184526", "")
    if "SK6812MINI-E" in fp:
        return ("SK6812MINI-E", "SK6812MINI-E", "C5149201", "")
    if val in ("LED_CAPS", "LED_LAYER") and "LED_0603" in fp:
        return ("LED 0603 Green", "19-217/GHC-YR1S2/3T", "C72043", "")
    if val in ("RESET", "BOOT") and "SW_SPST_SKQG" in fp:
        return ("SKQG Tactile Switch", "SKQGADE010", "C116647", "")
    if val == "10k" and "R_Array_Convex_4x0603" in fp:
        return ("10k 4x0603 Array", "4D03WGJ0103T5E", "C29718", "")
    if val == "100nF" and "C_0603" in fp:
        return ("100nF", "CC0603KRX7R9BB104", "C14663", "")
    if val == "1uF" and "C_0603" in fp:
        return ("1uF", "CL10A105KB8NNNC", "C15849", "")
    if val == "10uF" and "C_0805" in fp:
        return ("10uF", "CL21A106KAYNNNE", "C15850", "")
    if val == "22uF" and "C_0805" in fp:
        return ("22uF", "CL21A226MAQNNNE", "C45783", "")
    if val == "100uF" and "CP_Elec_6.3x5.4" in fp:
        return ("100uF 16V", "RVT1C101M0605", "C72475", "")
    if val == "5.1k" and "R_0603" in fp:
        return ("5.1k", "0603WAF5101T5E", "C23186", "")
    if val == "22" and "R_0603" in fp:
        return ("22R", "0603WAF220JT5E", "C23345", "")
    if val == "10k" and "R_0603" in fp:
        return ("10k", "0603WAF1002T5E", "C25804", "")
    if val == "1k" and "R_0603" in fp:
        return ("1k", "0603WAF1001T5E", "C21190", "")
    if val == "330" and "R_0603" in fp:
        return ("330R", "0603WAF3300T5E", "C23138", "")
    raise KeyError(f"Unmapped BOM part: val={val!r}, fp={fp!r}")


def natural_ref_key(ref: str) -> tuple[str, int, str]:
    m = re.match(r"^([A-Za-z_]+)(\d+)(.*)$", ref)
    if m:
        return (m.group(1), int(m.group(2)), m.group(3))
    return (ref, 0, "")


def export_bom_jlc(name: str, vdir: pathlib.Path, cpl_refs: set[str]) -> None:
    fab = vdir / "fab"
    sch = vdir / "arisu68_sr.kicad_sch"
    tmp_bom = fab / "_tmp_bom.csv"
    out_bom = fab / "arisu68_sr_bom.csv"

    # Export ungrouped (every individual ref) to match 1:1 with CPL & group cleanly
    run_cli([
        "sch", "export", "bom",
        "--fields", "Reference,Value,Footprint,DNP",
        "--labels", "Ref,Value,Footprint,DNP",
        "-o", str(tmp_bom),
        str(sch),
    ])

    groups: dict[tuple[str, str, str, str, str], list[str]] = {}
    bom_refs: set[str] = set()
    with tmp_bom.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            ref = r["Ref"].strip()
            val = r["Value"].strip()
            fp = r["Footprint"].strip()
            comment, mpn, lcsc, dnp = lookup_part(val, fp)
            # Exclude purely board_only MountingHoles if any appear (none in sch)
            bom_refs.add(ref)
            fp_short = "SW_MX_HS_CPG151101S11" if "CPG151101S11" in fp else fp.split(":")[-1]
            key = (comment, mpn, lcsc, fp_short, dnp)
            groups.setdefault(key, []).append(ref)

    tmp_bom.unlink()

    assert bom_refs == cpl_refs, (
        f"[{name}] BOM vs CPL mismatch! only_in_bom={bom_refs - cpl_refs}, only_in_cpl={cpl_refs - bom_refs}"
    )

    rows_out = []
    for (comment, mpn, lcsc, fp_short, dnp), refs in groups.items():
        refs_sorted = sorted(refs, key=natural_ref_key)
        if not dnp:
            assert mpn and lcsc, f"[{name}] Missing MPN or LCSC for non-DNP {refs_sorted}"
        rows_out.append((refs_sorted[0], [
            comment,
            ",".join(refs_sorted),
            fp_short,
            str(len(refs_sorted)),
            mpn,
            lcsc,
            dnp,
        ]))

    rows_out.sort(key=lambda item: natural_ref_key(item[0]))

    with out_bom.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["Comment", "Designator", "Footprint", "Qty", "MPN", "LCSC Part #", "DNP"])
        for _, row in rows_out:
            w.writerow(row)

    print(f"[{name}] Exported JLC BOM: {len(rows_out)} grouped lines, {len(bom_refs)} total components")


def render_bottom(name: str, vdir: pathlib.Path) -> None:
    pcb = vdir / "arisu68_sr.kicad_pcb"
    out_png = vdir / "fab" / "render_bottom.png"
    run_cli([
        "pcb", "render",
        "-w", "3840", "-h", "2160",
        "--side", "bottom",
        "--quality", "high",
        "--zoom", "1.62",
        "-o", str(out_png),
        str(pcb),
    ])
    print(f"[{name}] Rendered 2160p bottom PNG: {out_png.stat().st_size:,} bytes")


def main() -> None:
    for name, cfg in VARIANTS.items():
        vdir = cfg["dir"]
        run_checks(name, vdir)
        export_gerbers_and_verify(name, vdir, cfg["board_w"], cfg["board_h"])
        cpl_refs = export_cpl_jlc(name, vdir, cfg["board_w"], cfg["board_h"], cfg["expected_cpl_count"])
        export_bom_jlc(name, vdir, cpl_refs)
        render_bottom(name, vdir)


if __name__ == "__main__":
    main()
