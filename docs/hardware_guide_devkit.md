# Arisu68-SR Hardware Design & Manufacturing Guide (v2.0 — Waveshare DevKit Carrier)

## 1. Architecture Overview

- **Layout**: **68-key Arisu** ergonomic Alice layout (`±10°` split halves, widened **`2.75U`** center V-split between `'6'` and `'7'`, split `B`, split `2.25u + 2.75u` spacebars, dedicated `Del/PgUp/PgDn` and arrow cluster).
- **Board Dimensions**: **`370.0 mm × 131.0 mm`** (`X = 0..370.0 mm`, `Y = 14.0..145.0 mm`), `1.6 mm` 2-layer FR-4, `3.0 mm` rounded corners, `6× M2` mounting holes (`H1–H6`).
- **Controller Architecture (Carrier Board)**: Socketed/soldered **Waveshare `ESP32-S3-DEV-KIT-N16R8-M`** (`U1`, `2×22P` `2.54 mm` headers with `22.86 mm` row spacing), mounted on **`B.Cu`** at top-center (`X = 163.5, Y = 46.5`) with its onboard USB Type-C port flush at the top PCB edge (`Y = 14.0 mm`).
  - Reuses the DevKit's onboard USB Type-C, `CH334F` USB hub, `CH343` USB-UART, `3.3 V` LDO, and `RESET`/`BOOT` buttons—no redundant on-carrier Type-C receptacle, USB ESD array, or LDO is required.
  - Explicit copper/via antenna keepout under the DevKit antenna window (`X = 152.0..177.0 mm, Y = 70.0..78.8 mm`).
- **Key Scanning (Non-Matrix NKRO)**: **9× `74HC165` (`U11–U19`, TSSOP-16)** daisy-chained 8-bit parallel-in/serial-out shift registers (72 total inputs: `68` switches + `4` pulled-up spares).
  - Every key switch (`SW1–SW68`, Kailh MX hot-swap `CPG151101S11`) ties one contact to `GND` and the other via `10 kΩ` resistor arrays (`RN1–RN18`, `4×0603`) to `+3V3` and a dedicated `74HC165` parallel input (`D0–D7`).
  - Zero matrix diodes, zero ghosting, hardware-native **full 68-key NKRO**.
- **Per-Key RGB & Level Shifting**: **68× `SK6812 MINI-E`** reverse-mount addressable LEDs (`D101–D168`) powered from `+5V` (`C201–C218` `100 nF` decoupling, `C1` `100 nF`, `C6` `100 µF` bulk cap) with **`74AHCT1G125` (`U4`, SOT-23-5)** shifting `3.3 V` GPIO14 logic to `5.0 V` (`C10` `100 nF`, `R9` `330 Ω`).
- **Power Protection & Indicator LEDs**: `1.5 A` resettable polyfuse (`F1`, `1206`) in series between DevKit pin `21` (`5V`) and `+5V` LED rail; `+3V3` rail fed from DevKit pins `1–2` (`3V3`) with `C7` (`10 µF`) and `C8` (`100 nF`) decoupling; status LEDs `D1` (`LED_CAPS`, `IO4` + `R7` `1 kΩ`) and `D2` (`LED_LAYER`, `IO5` + `R8` `1 kΩ`).

> [!WARNING]
> **5V RGB Current Budget Note**: On the Waveshare `ESP32-S3-DEV-KIT-N16R8-M`, the `5V` header pin sits downstream of an onboard `B5819WS` Schottky diode (`~1 A` continuous rating). Cap software global RGB brightness (e.g., `<= 25%–35%` for static full-white across all 68 `SK6812 MINI-E` LEDs, or `<= 800 mA` total LED draw) so the DevKit's `B5819WS` diode and host USB port stay comfortably within thermal limits.

---

## 2. Waveshare `ESP32-S3-DEV-KIT-N16R8-M` Carrier Pinout (`U1`)

Verified directly against netlist [`arisu68_sr.net`](file:///e:/new%20keyboard/hardware/arisu68_sr_devkit/fab/arisu68_sr.net) (`44` total pins: `J1` pins `1–22` and `J3` pins `1–22` mapped as `23–44`):

| Carrier Pin (`U1`) | DevKit Header Label | Schematic Net | Function |
|---|---|---|---|
| Pin 1, 2 | `3V3` (`J1.1`, `J1.2`) | `+3V3` | `3.3 V` logic output from DevKit LDO (`C7` `10 µF`, `C8` `100 nF`) -> `U11–U19` & pull-ups |
| Pin 4 | `IO4` (`J1.4`) | `Net-(U1-IO4)` | Status LED `D1` (`LED_CAPS`) via `1 kΩ` (`R7`) to `GND` |
| Pin 5 | `IO5` (`J1.5`) | `Net-(U1-IO5)` | Status LED `D2` (`LED_LAYER`) via `1 kΩ` (`R8`) to `GND` |
| Pin 16 | `IO10` (`J1.16`) | `/SR_PL` | `74HC165` `~PL` active-LOW parallel latch (shared `U11–U19` pin 1) |
| Pin 18 | `IO12` (`J1.18`) | `/SR_CLK` | `74HC165` `CP` shift clock (shared `U11–U19` pin 2) |
| Pin 19 | `IO13` (`J1.19`) | `/SR_DATA` | `74HC165` `Q7` serial output from `U11` pin 9 |
| Pin 20 | `IO14` (`J1.20`) | `/RGB_DIN_3V3` | `3.3 V` RGB data input to `U4` (`74AHCT1G125`) -> `R9` (`330 Ω`) -> `D101–D168` |
| Pin 21 | `5V` (`J1.21`) | `Net-(U1-5V)` | DevKit `5 V` bus input via `F1` (`1.5 A` polyfuse) -> `+5V` LED rail |
| Pin 22, 23, 43, 44 | `GND` (`J1.22`, `J3.1`, `J3.21`, `J3.22`) | `GND` | Common carrier ground plane |
| Remaining pins | `RST`, `TX`, `RX`, unused GPIOs | No-connect | Left unconnected (`GPIO19/20` reserved for onboard `CH334F`; `GPIO43/44` for `CH343`) |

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

### Minimal ESP-IDF / Arduino Scanning Snippet

```cpp
// SPI Mode 0/2: MISO=GPIO13, SCK=GPIO12, LATCH=GPIO10
digitalWrite(10, LOW);
delayMicroseconds(1);
digitalWrite(10, HIGH); // Latches all 68 keys simultaneously

uint8_t buf[9];
spi.transferBytes(nullptr, buf, 9); // e.g. 4-10 MHz SPI -> ~10 us total scan
for (int ic = 0; ic < 9; ic++) {
    uint8_t pressed = ~buf[ic]; // active-low -> bit=1 means key pressed
    for (int bit = 0; bit < 8; bit++) {
        int keyIdx = ic * 8 + bit; // 0..67 -> SW1..SW68
        if (keyIdx < 68 && (pressed & (1 << bit))) {
            // Key SW{keyIdx+1} is pressed
        }
    }
}
```

> [!NOTE]
> `74HC165` presents `D7` (`SW8`, `SW16`, ...) immediately on `Q7` right after `~PL` transitions HIGH—so capture `D7` **before** the first rising clock edge (or use SPI Mode 0 / Mode 2). Verify bit alignment on hardware by testing `SW1` (`Esc`) and `SW8` (`Tab`).

---

## 4. Verification & Manufacturing Package

All verification ran cleanly in KiCad `10.0.8`:
All verification ran cleanly in KiCad `10.0.8`:
- **Schematic ERC** ([`erc.json`](file:///e:/new%20keyboard/hardware/arisu68_sr_devkit/fab/erc.json)): `0` violations across all 3 schematic sheets.
- **PCB DRC** ([`drc.json`](file:///e:/new%20keyboard/hardware/arisu68_sr_devkit/fab/drc.json), with `--schematic-parity --refill-zones --severity-all`): `0` violations, `0` unconnected items, `0` schematic parity issues.

Ready-to-order manufacturing files in [`hardware/arisu68_sr_devkit/fab/`](file:///e:/new%20keyboard/hardware/arisu68_sr_devkit/fab):
- **Gerbers + Excellon Drill Archive**: [`arisu68_sr_gerbers.zip`](file:///e:/new%20keyboard/hardware/arisu68_sr_devkit/fab/arisu68_sr_gerbers.zip) (`11` Gerber/Drill files, bottom-left `(0, 0)` drill/place origin, minimum drill `0.300 mm`, 2-layer board, `1.6 mm` thickness).
- **BOM (JLCPCB Ready)**: [`arisu68_sr_bom.csv`](file:///e:/new%20keyboard/hardware/arisu68_sr_devkit/fab/arisu68_sr_bom.csv) (`13` grouped lines with `MPN` and `LCSC Part #`; `U1` marked `DNP` for manual header/module soldering).
- **Pick & Place (CPL, JLCPCB Format)**: [`arisu68_sr_cpl.csv`](file:///e:/new%20keyboard/hardware/arisu68_sr_devkit/fab/arisu68_sr_cpl.csv) (`203` `Bottom` rows, positive `Mid X / Mid Y` relative to bottom-left origin).
- **Schematic PDF**: [`arisu68_sr_schematic.pdf`](file:///e:/new%20keyboard/hardware/arisu68_sr_devkit/fab/arisu68_sr_schematic.pdf)
- **2160p High-Resolution 3D Previews** (rendered via `kicad-cli pcb render -w 3840 -h 2160 --quality high --zoom 1.62`, output `3808×2128` PNG):
  - Top view: [`render_top.png`](file:///e:/new%20keyboard/hardware/arisu68_sr_devkit/fab/render_top.png)
  - Bottom view: [`render_bottom.png`](file:///e:/new%20keyboard/hardware/arisu68_sr_devkit/fab/render_bottom.png)
- **2D Keycap Layout Preview**: [`arisu68_layout_preview_devkit.png`](file:///e:/new%20keyboard/docs/arisu68_layout_preview_devkit.png)

### Assembly & Ordering Notes
1. **Board**: 2 Layers, `1.6 mm` FR-4, ENIG or Lead-Free HASL. Minimum drill diameter is `0.300 mm` (standard free JLCPCB drill tier). Includes **3× built-in bottom global Fiducials** (`FID1–FID3`, `1.0 mm` copper / `2.0 mm` mask opening).
2. **SMT Assembly**: **Bottom side (`B.Cu`) only** (`202` SMD points excluding `U1`). Upload `arisu68_sr_gerbers.zip`, `arisu68_sr_bom.csv`, and `arisu68_sr_cpl.csv`. Keep `U1` unpopulated during SMT (`DNP`) for hand-soldering `2×22P` `2.54 mm` female pin sockets or the `ESP32-S3-DEV-KIT-N16R8-M` module on `B.Cu`.
3. **3D Preview Verification**: Before paying on JLCPCB, inspect the 3D/2D SMT preview to verify `Bottom`-layer rotations—especially **`68× SK6812MINI-E`** (pin 1 chamfer orientation) and **`68× CPG151101S11`** hot-swap sockets—against JLCPCB's library 0° reference.
4. **Suggested Order Remarks**: `板内含 68 个 3.5×3.1 mm 内槽，用于反贴 SK6812 MINI-E LED；全底面（Bottom）单面 SMT 贴片；板内已内置 3 个底层全局 Fiducial（FID1–FID3）。`
5. **Stabilizers**: PCB-mount (`SW20`, `SW29`, `SW37`, `SW52`, `SW60` = `2u / 2.25u / 2.75u` PCB screw-in/clip-in stabilizers).
