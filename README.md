# Arisu68-SR Custom Mechanical Keyboard

68-key Arisu ergonomic mechanical keyboard with **9× `74HC165`** shift-register non-matrix true NKRO, **`68× SK6812 MINI-E`** per-key RGB, and Kailh MX hot-swap sockets (`CPG151101S11`).

Two complete, ERC/DRC-verified (`0` violations) KiCad 10 hardware variants are included:

1. **v1.0 — Espressif `ESP32-S3-WROOM-1-N16R8` SMD** ([`hardware/arisu68_sr_wroom/`](hardware/arisu68_sr_wroom)) — `348.0 × 131.0 mm`, 100% bottom-side SMT capable (`C2913202`), onboard USB-C, ESD protection (`USBLC6-2SC6`), `AMS1117-3.3` LDO, `RESET`/`BOOT` buttons.
   - Guide: [`docs/hardware_guide_wroom.md`](docs/hardware_guide_wroom.md)
2. **v2.0 — Waveshare `ESP32-S3-DEV-KIT-N16R8-M` Carrier** ([`hardware/arisu68_sr_devkit/`](hardware/arisu68_sr_devkit)) — `370.0 × 131.0 mm`, widened `2.75U` center split, bottom-mounted `2×22P` DevKit carrier.
   - Guide: [`docs/hardware_guide_devkit.md`](docs/hardware_guide_devkit.md)

See [`docs/hardware_guide.md`](docs/hardware_guide.md) for the side-by-side overview, pinouts, shift-register bit mapping, and fabrication packages (`Gerbers`, `BOM`, `CPL`, `2160p` 3D renders).
