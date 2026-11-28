# Arisu68-SR Hardware Design & Manufacturing Guide (v1.0 — Espressif WROOM-1 SMD)

## 1. Architecture Overview

- **Layout**: **68-key Arisu** ergonomic Alice layout (`±10°` split halves, `1.65U` center V-split between `'6'` and `'7'`, split `B`, split `2.25u + 2.75u` spacebars, dedicated `Del/PgUp/PgDn` and arrow cluster).
- **Board Dimensions**: **`348.0 mm × 131.0 mm`** (`X = 0..348.0 mm`, `Y = 14.0..145.0 mm`), `1.6 mm` 2-layer FR-4, `3.0 mm` rounded corners, `6× M2` mounting holes (`H1–H6`).
- **Key Scanning (Non-Matrix NKRO)**: **9× `74HC165` (`U11–U19`, TSSOP-16)** daisy-chained 8-bit parallel-in/serial-out shift registers (72 total inputs: `68` switches + `4` pulled-up spares).
  - Every key switch (`SW1–SW68`, Kailh MX hot-swap `CPG151101S11`) ties one terminal to `GND` and the other via `10 kΩ` resistor arrays (`RN1–RN18`, `4×0603`) to `+3V3` and a dedicated `74HC165` parallel input (`D0–D7`).
  - Zero matrix diodes, zero ghosting, hardware-native **full 68-key NKRO**.
- **MCU**: On-board **`ESP32-S3-WROOM-1-N16R8`** (`U1`, LCSC **`C2913202`**, `16 MB` Flash + `8 MB` Octal PSRAM, mounted on `B.Cu` top center at `180°` with explicit copper/via antenna keepout `X = 142.0..166.0 mm, Y = 14.0..20.8 mm`).
- **Per-Key RGB & Level Shifting**: **68× `SK6812 MINI-E`** reverse-mount addressable LEDs (`D101–D168`) powered from `+5V` (`C201–C218` `100 nF` decoupling, `C6` `100 µF` bulk cap) and level-shifted from `3.3 V` GPIO14 logic to `5.0 V` through **`74AHCT1G125` (`U4`, SOT-23-5)** (`C10` `100 nF`, `R9` `330 Ω`).
- **Power, USB & Debug**: Top-center **USB Type-C (`J1`, 16-pin)** with **`5.1 kΩ`** CC pull-downs (`R1, R2`), **`1.5 A`** polyfuse (`F1`), **`USBLC6-2SC6`** ESD + `22 Ω` series resistors (`U2, R3, R4`), **`AMS1117-3.3`** LDO (`U3` with `C2, C4, C5, C7, C8`), `RESET`/`BOOT` tactile switches (`SW101`, `SW102` with `R5, R6, C9`), status LEDs (`D1`, `D2` with `R7, R8`), and `J2` 4-pin `2.54 mm` UART debug header.

---

## 2. `ESP32-S3-WROOM-1-N16R8` Pin Assignment (`U1`)

Verified directly against netlist [`arisu68_sr.net`](file:///e:/new%20keyboard/hardware/arisu68_sr_wroom/fab/arisu68_sr.net) (`41` pins):

| `U1` Pin | GPIO / Function | Schematic Net | Purpose |
|---|---|---|---|
| Pin 1, 40, 41 | `GND` | `GND` | Ground & central thermal pad |
| Pin 2 | `3V3` | `+3V3` | `3.3 V` supply from `U3` (`C7` `10 µF`, `C8` `100 nF`) |
| Pin 3 | `EN` | `Net-(U1-EN)` | `10 kΩ` pull-up (`R5`), `1 µF` (`C9`), `SW101` `RESET` button |
| Pin 4 | `IO4` | `Net-(U1-IO4)` | Status LED `D1` (`LED_CAPS`) via `1 kΩ` (`R7`) |
| Pin 5 | `IO5` | `Net-(U1-IO5)` | Status LED `D2` (`LED_LAYER`) via `1 kΩ` (`R8`) |
| Pin 13 | `IO19 (USB_D-)` | `/USB_DM` | USB-C `D-` via `U2` & `22 Ω` (`R4`) |
| Pin 14 | `IO20 (USB_D+)` | `/USB_DP` | USB-C `D+` via `U2` & `22 Ω` (`R3`) |
| Pin 18 | `IO10` | `/SR_PL` | `74HC165` `~PL` active-LOW parallel latch (`U11–U19` pin 1) |
| Pin 20 | `IO12` | `/SR_CLK` | `74HC165` `CP` shift clock (`U11–U19` pin 2) |
| Pin 21 | `IO13` | `/SR_DATA` | `74HC165` `Q7` serial output from `U11` pin 9 |
| Pin 22 | `IO14` | `/RGB_DIN_3V3` | `3.3 V` RGB data to `U4` -> `R9` (`330 Ω`) -> `D101–D168` |
| Pin 27 | `IO0` | `Net-(U1-IO0)` | `10 kΩ` pull-up (`R6`), `SW102` `BOOT` button |
| Pin 36 | `RXD0` | `/UART_RX` | `J2` `2.54 mm` UART header |
| Pin 37 | `TXD0` | `/UART_TX` | `J2` `2.54 mm` UART header |

---

## 3. Shift-Register Chain & Bit Mapping

Daisy-chain order into `GPIO13` (`/SR_DATA`):

`GPIO13 <- U11.Q7 <- U12.Q7 <- U13.Q7 <- U14.Q7 <- U15.Q7 <- U16.Q7 <- U17.Q7 <- U18.Q7 <- U19.Q7`

- **Active-LOW logic**: `1` = released (`10 kΩ` pull-up), `0` = pressed (`GND`).
- Reading `9` bytes MSB-first (`D7` first, `D0` last) immediately after pulsing `/SR_PL` LOW yields:

| Byte | IC | `D7` (bit 7) | `D6` | `D5` | `D4` | `D3` | `D2` | `D1` | `D0` (bit 0) |
|---|---|---|---|---|---|---|---|---|---|
| 0 | `U11` | `SW8` (`Tab`) | `SW7` (`6`) | `SW6` (`5`) | `SW5` (`4`) | `SW4` (`3`) | `SW3` (`2`) | `SW2` (`1`) | `SW1` (`Esc`) |
| 1 | `U12` | `SW16` (`S`) | `SW15` (`A`) | `SW14` (`Caps`) | `SW13` (`T`) | `SW12` (`R`) | `SW11` (`E`) | `SW10` (`W`) | `SW9` (`Q`) |
| 2 | `U13` | `SW24` (`V`) | `SW23` (`C`) | `SW22` (`X`) | `SW21` (`Z`) | `SW20` (`LShift`) | `SW19` (`G`) | `SW18` (`F`) | `SW17` (`D`) |
| 3 | `U14` | `SW32` (`8`) | `SW31` (`7`) | `SW30` (`Fn1`) | `SW29` (`Space_L`) | `SW28` (`LAlt`) | `SW27` (`LGui`) | `SW26` (`LCtrl`) | `SW25` (`B`) |
| 4 | `U15` | `SW40` (`I`) | `SW39` (`U`) | `SW38` (`Y`) | `SW37` (`Backsp`) | `SW36` (`=`) | `SW35` (`-`) | `SW34` (`0`) | `SW33` (`9`) |
| 5 | `U16` | `SW48` (`K`) | `SW47` (`J`) | `SW46` (`H`) | `SW45` (`\`) | `SW44` (`]`) | `SW43` (`[`) | `SW42` (`P`) | `SW41` (`O`) |
| 6 | `U17` | `SW56` (`,`) | `SW55` (`M`) | `SW54` (`N`) | `SW53` (`B_R`) | `SW52` (`Enter`) | `SW51` (`'`) | `SW50` (`;`) | `SW49` (`L`) |
| 7 | `U18` | `SW64` (`PgDn`) | `SW63` (`PgUp`) | `SW62` (`Del`) | `SW61` (`RAlt`) | `SW60` (`Space_R`) | `SW59` (`RShift`) | `SW58` (`/`) | `SW57` (`.`) |
| 8 | `U19` | Unused (`1`) | Unused (`1`) | Unused (`1`) | Unused (`1`) | `SW68` (`Right`) | `SW67` (`Down`) | `SW66` (`Left`) | `SW65` (`Up`) |

---

## 4. Verification & Manufacturing Package (JLCPCB Bottom-Only Full SMT)

All verification ran cleanly in KiCad `10.0.8`:
- **Schematic ERC** ([`erc.json`](file:///e:/new%20keyboard/hardware/arisu68_sr_wroom/fab/erc.json)): `0` violations across all 3 schematic sheets.
- **PCB DRC** ([`drc.json`](file:///e:/new%20keyboard/hardware/arisu68_sr_wroom/fab/drc.json), with `--schematic-parity --refill-zones --severity-all`): `0` violations, `0` unconnected items, `0` schematic parity issues.

Ready-to-order manufacturing files in [`hardware/arisu68_sr_wroom/fab/`](file:///e:/new%20keyboard/hardware/arisu68_sr_wroom/fab):
- **Gerbers + Excellon Drill Archive**: [`arisu68_sr_gerbers.zip`](file:///e:/new%20keyboard/hardware/arisu68_sr_wroom/fab/arisu68_sr_gerbers.zip) (`11` Gerber/Drill files, bottom-left `(0, 0)` drill/place origin, minimum drill **`0.300 mm`** via custom `ESP32-S3-WROOM-1_Thermal03` thermal vias, 2-layer board, `1.6 mm` thickness).
- **BOM (JLCPCB Ready)**: [`arisu68_sr_bom.csv`](file:///e:/new%20keyboard/hardware/arisu68_sr_wroom/fab/arisu68_sr_bom.csv) (`23` grouped lines with `MPN` and `LCSC Part #`; `U1` = `ESP32-S3-WROOM-1-N16R8` / `C2913202`, `J2` marked `DNP`).
- **Pick & Place (CPL, JLCPCB Format)**: [`arisu68_sr_cpl.csv`](file:///e:/new%20keyboard/hardware/arisu68_sr_wroom/fab/arisu68_sr_cpl.csv) (`220` `Bottom` rows, positive `Mid X / Mid Y` relative to bottom-left origin).
- **Schematic PDF**: [`arisu68_sr_schematic.pdf`](file:///e:/new%20keyboard/hardware/arisu68_sr_wroom/fab/arisu68_sr_schematic.pdf)
- **2160p High-Resolution 3D Previews** (rendered via `kicad-cli pcb render -w 3840 -h 2160 --quality high --zoom 1.62`, output `3808×2128` PNG):
  - Top view: [`render_top.png`](file:///e:/new%20keyboard/hardware/arisu68_sr_wroom/fab/render_top.png)
  - Bottom view: [`render_bottom.png`](file:///e:/new%20keyboard/hardware/arisu68_sr_wroom/fab/render_bottom.png)
- **2D Keycap Layout Preview**: [`arisu68_layout_preview_wroom.png`](file:///e:/new%20keyboard/docs/arisu68_layout_preview_wroom.png)

### JLCPCB Ordering Recommendations
1. **Board**: 2 Layers, `1.6 mm` FR-4, ENIG or Lead-Free HASL. Minimum drill diameter is `0.300 mm` (no `<0.30 mm` special-drill surcharge). Includes **3× built-in bottom global Fiducials** (`FID1–FID3`, `1.0 mm` copper / `2.0 mm` mask opening).
2. **100% Bottom-Side SMT (`B.Cu` only)**: Upload `arisu68_sr_gerbers.zip`, `arisu68_sr_bom.csv`, and `arisu68_sr_cpl.csv`. Leave `J2` (`UART_DBG`, optional 4-pin header) unpopulated (`DNP`) if not needed for UART flashing (USB Type-C supports direct native USB-JTAG/CDC flashing).
3. **3D Preview Verification**: Before paying on JLCPCB, inspect the 3D/2D SMT preview to verify `Bottom`-layer rotations—especially **`68× SK6812MINI-E`** (pin 1 chamfer orientation), **`68× CPG151101S11`** hot-swap sockets, **`U1`** (`ESP32-S3-WROOM-1-N16R8`), `U2–U4`, `U11–U19`, and `J1` (`TYPE-C-31-M-12`)—against JLCPCB's library 0° reference.
4. **Suggested Order Remarks**: `板内含 68 个 3.5×3.1 mm 内槽，用于反贴 SK6812 MINI-E LED；全底面（Bottom）单面 SMT 贴片；板内已内置 3 个底层全局 Fiducial（FID1–FID3）。`
5. **Stabilizers**: PCB-mount (`SW20`, `SW29`, `SW37`, `SW52`, `SW60` = `2u / 2.25u / 2.75u` PCB screw-in/clip-in stabilizers).
