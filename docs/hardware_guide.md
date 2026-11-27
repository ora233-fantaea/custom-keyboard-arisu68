# Arisu68-SR Hardware Variants Index

This workspace preserves **two complete, DRC/ERC-verified Arisu68-SR variants** (68-key Arisu ergonomic layout, 9× `74HC165` non-matrix NKRO, 68× `SK6812 MINI-E` RGB, Kailh MX hot-swap sockets):

| Variant | Controller | Board Size | Key Characteristics | Guide & Project |
|---|---|---|---|---|
| **v1.0 — Espressif WROOM-1 SMD** (`arisu68_sr_wroom`) | Onboard `ESP32-S3-WROOM-1-N16R8` (`C2913202`) | `348.0 × 131.0 mm` (`1.65U` split) | **100% bottom-side JLCPCB SMT capable**, onboard `USB-C`, `USBLC6-2SC6`, `AMS1117-3.3`, `RESET`/`BOOT` | [`hardware_guide_wroom.md`](file:///e:/new%20keyboard/docs/hardware_guide_wroom.md) / [`arisu68_sr_wroom/`](file:///e:/new%20keyboard/hardware/arisu68_sr_wroom) |
| **v2.0 — Waveshare DevKit Carrier** (`arisu68_sr_devkit`) | Plug-in/soldered `Waveshare ESP32-S3-DEV-KIT-N16R8-M` (`2×22P`) | `370.0 × 131.0 mm` (`2.75U` split) | Reuses DevKit USB-C, UART, LDO & buttons; solder `U1` headers (`2.54 mm`) manually after SMT | [`hardware_guide_devkit.md`](file:///e:/new%20keyboard/docs/hardware_guide_devkit.md) / [`arisu68_sr_devkit/`](file:///e:/new%20keyboard/hardware/arisu68_sr_devkit) |

Both versions share the identical **9× `74HC165`** shift-register bit mapping (`SW1–SW68`), **GPIO10/12/13** SPI scan pins, **GPIO14** (`74AHCT1G125`) RGB pin, and **GPIO4/GPIO5** status LEDs, so a single firmware target works across both PCBs.

### Quick File Links
- **WROOM-1 v1.0**: [KiCad PCB](file:///e:/new%20keyboard/hardware/arisu68_sr_wroom/arisu68_sr.kicad_pcb) | [Gerbers ZIP](file:///e:/new%20keyboard/hardware/arisu68_sr_wroom/fab/arisu68_sr_gerbers.zip) | [BOM](file:///e:/new%20keyboard/hardware/arisu68_sr_wroom/fab/arisu68_sr_bom.csv) | [CPL](file:///e:/new%20keyboard/hardware/arisu68_sr_wroom/fab/arisu68_sr_cpl.csv) | [Top 2160p](file:///e:/new%20keyboard/hardware/arisu68_sr_wroom/fab/render_top.png) | [Bottom 2160p](file:///e:/new%20keyboard/hardware/arisu68_sr_wroom/fab/render_bottom.png)
- **DevKit v2.0**: [KiCad PCB](file:///e:/new%20keyboard/hardware/arisu68_sr_devkit/arisu68_sr.kicad_pcb) | [Gerbers ZIP](file:///e:/new%20keyboard/hardware/arisu68_sr_devkit/fab/arisu68_sr_gerbers.zip) | [BOM](file:///e:/new%20keyboard/hardware/arisu68_sr_devkit/fab/arisu68_sr_bom.csv) | [CPL](file:///e:/new%20keyboard/hardware/arisu68_sr_devkit/fab/arisu68_sr_cpl.csv) | [Top 2160p](file:///e:/new%20keyboard/hardware/arisu68_sr_devkit/fab/render_top.png) | [Bottom 2160p](file:///e:/new%20keyboard/hardware/arisu68_sr_devkit/fab/render_bottom.png)
- **Generator Scripts**: [`scripts/wroom/`](file:///e:/new%20keyboard/scripts/wroom) | [`scripts/devkit/`](file:///e:/new%20keyboard/scripts/devkit)
