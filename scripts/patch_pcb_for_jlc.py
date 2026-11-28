#!/usr/bin/env python3
"""Patch both Arisu68-SR KiCad 10 PCBs for JLCPCB SMT fabrication:
1. Enlarge U1 thermal pad drills on wroom from 0.20mm to 0.30mm (avoids special-drill fee).
2. Set aux_axis_origin to bottom-left corner (0, 145) for positive Gerber/Drill/CPL Y.
3. Add 3 asymmetric bottom-side global Fiducials (FID1, FID2, FID3) on B.Cu.
"""

from __future__ import annotations

import pathlib
import re
import uuid


ROOT = pathlib.Path(r"e:\new keyboard")

VARIANTS = {
    "wroom": {
        "pcb": ROOT / "hardware" / "arisu68_sr_wroom" / "arisu68_sr.kicad_pcb",
        "fix_drill_02": True,
        "fiducials": [
            ("FID1", 6.0, 44.0),
            ("FID2", 32.0, 140.0),
            ("FID3", 342.0, 140.0),
        ],
    },
    "devkit": {
        "pcb": ROOT / "hardware" / "arisu68_sr_devkit" / "arisu68_sr.kicad_pcb",
        "fix_drill_02": False,
        "fiducials": [
            ("FID1", 6.0, 44.0),
            ("FID2", 32.0, 140.0),
            ("FID3", 364.0, 140.0),
        ],
    },
}


def uid(seed: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_DNS, seed))


def make_fiducial_sexpr(variant: str, ref: str, x: float, y: float) -> str:
    u_fp = uid(f"arisu68-{variant}-{ref}-fp")
    u_ref = uid(f"arisu68-{variant}-{ref}-ref")
    u_val = uid(f"arisu68-{variant}-{ref}-val")
    u_crtyd = uid(f"arisu68-{variant}-{ref}-crtyd")
    u_fab = uid(f"arisu68-{variant}-{ref}-fab")
    u_pad = uid(f"arisu68-{variant}-{ref}-pad")
    return f"""\t(footprint "Arisu68_Custom:Fiducial_1mm_Mask2mm"
\t\t(layer "B.Cu")
\t\t(uuid "{u_fp}")
\t\t(at {x:g} {y:g})
\t\t(descr "Fiducial, circular marking, 1mm bare copper, 2mm soldermask opening")
\t\t(tags "fiducial")
\t\t(property "Reference" "{ref}"
\t\t\t(at 0 -1.95 0)
\t\t\t(layer "B.Fab")
\t\t\t(hide yes)
\t\t\t(uuid "{u_ref}")
\t\t\t(effects
\t\t\t\t(font
\t\t\t\t\t(size 1 1)
\t\t\t\t\t(thickness 0.15)
\t\t\t\t)
\t\t\t)
\t\t)
\t\t(property "Value" "Fiducial_1mm_Mask2mm"
\t\t\t(at 0 1.95 0)
\t\t\t(layer "B.Fab")
\t\t\t(hide yes)
\t\t\t(uuid "{u_val}")
\t\t\t(effects
\t\t\t\t(font
\t\t\t\t\t(size 1 1)
\t\t\t\t\t(thickness 0.15)
\t\t\t\t)
\t\t\t)
\t\t)
\t\t(attr board_only exclude_from_pos_files exclude_from_bom)
\t\t(fp_circle
\t\t\t(center 0 0)
\t\t\t(end 1.5 0)
\t\t\t(stroke
\t\t\t\t(width 0.05)
\t\t\t\t(type solid)
\t\t\t)
\t\t\t(fill no)
\t\t\t(layer "B.CrtYd")
\t\t\t(uuid "{u_crtyd}")
\t\t)
\t\t(fp_circle
\t\t\t(center 0 0)
\t\t\t(end 1 0)
\t\t\t(stroke
\t\t\t\t(width 0.1)
\t\t\t\t(type solid)
\t\t\t)
\t\t\t(fill no)
\t\t\t(layer "B.Fab")
\t\t\t(uuid "{u_fab}")
\t\t)
\t\t(pad "" smd circle
\t\t\t(at 0 0)
\t\t\t(size 1 1)
\t\t\t(property pad_prop_fiducial_glob)
\t\t\t(layers "B.Cu" "B.Mask")
\t\t\t(solder_mask_margin 0.5)
\t\t\t(clearance 1.0)
\t\t\t(uuid "{u_pad}")
\t\t)
\t)
"""


def patch_variant(name: str, cfg: dict) -> None:
    pcb_path: pathlib.Path = cfg["pcb"]
    txt = pcb_path.read_text(encoding="utf-8")

    # 1. Enlarge 0.20mm drills to 0.30mm (wroom U1 pad 41)
    if cfg["fix_drill_02"]:
        c02 = txt.count("(drill 0.2)")
        if c02 == 12:
            txt = txt.replace("(drill 0.2)", "(drill 0.3)")
            print(f"[{name}] Replaced {c02} occurrences of '(drill 0.2)' -> '(drill 0.3)'")
        elif c02 == 0:
            print(f"[{name}] '(drill 0.2)' already 0 (previously patched)")
        else:
            raise AssertionError(f"[{name}] Unexpected count of '(drill 0.2)': {c02}")
        assert "(drill 0.2)" not in txt, f"[{name}] '(drill 0.2)' still present!"

    # 2. Set aux_axis_origin to bottom-left (0, 145)
    if "(aux_axis_origin 0 145)" in txt:
        print(f"[{name}] aux_axis_origin (0 145) already set")
    elif re.search(r"\(aux_axis_origin\s+[^\)]+\)", txt):
        txt = re.sub(r"\(aux_axis_origin\s+[^\)]+\)", "(aux_axis_origin 0 145)", txt, count=1)
        print(f"[{name}] Updated aux_axis_origin -> (0 145)")
    else:
        assert "\t(setup\n" in txt or "\t(setup\r\n" in txt, f"[{name}] Could not locate (setup ...) block"
        txt = re.sub(r"(\t\(setup\r?\n)", r"\1\t\t(aux_axis_origin 0 145)\n", txt, count=1)
        print(f"[{name}] Inserted (aux_axis_origin 0 145) in (setup ...)")

    # 3. Append FID1, FID2, FID3 if missing
    if '"FID1"' in txt:
        print(f"[{name}] Fiducials FID1-FID3 already present")
    else:
        fid_blocks = "".join(make_fiducial_sexpr(name, ref, x, y) for ref, x, y in cfg["fiducials"])
        idx = txt.rfind(")")
        assert idx != -1, f"[{name}] Missing final closing paren"
        txt = txt[:idx] + fid_blocks + txt[idx:]
        print(f"[{name}] Appended 3 bottom-side Fiducials: {cfg['fiducials']}")

    pcb_path.write_text(txt, encoding="utf-8")


def main() -> None:
    for name, cfg in VARIANTS.items():
        patch_variant(name, cfg)


if __name__ == "__main__":
    main()
