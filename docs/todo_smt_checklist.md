# Arisu68-SR 制造与后续完善清单

本文档记录 **v1.0（Espressif `ESP32-S3-WROOM-1-N16R8`）** 与 **v2.0（Waveshare `ESP32-S3-DEV-KIT-N16R8-M`）** 在交付嘉立创（JLCPCB）打样/SMT 贴片前待完善的事项，以及后续结构与固件开发计划。

---

## 1. PCB 制造工艺优化

- [ ] **修改 `wroom` 版 `U1` 散热焊盘下 12 个 `0.20 mm` 钻孔为 `0.30 mm`**
  - **涉及文件**：`hardware/arisu68_sr_wroom/arisu68_sr.kicad_pcb`（及对应生成脚本 `scripts/wroom/gen_pcb.py`）
  - **具体位置**：`U1`（`ESP32-S3-WROOM-1`）中央散热焊盘 `pad 41` 下的 12 个散热过孔（当前 `T1C0.200`，外径 `0.60 mm`）。
  - **说明**：改为 `0.30 mm` 钻孔（外径 `0.50 mm` 或 `0.60 mm`）可避免嘉立创双面板 `< 0.30 mm` 特殊孔径加价（约 400 元）；回流焊时仅轻微吸锡，对电气与散热功能无影响。`devkit` 版最小孔径已为 `0.30 mm`，无需调整。

- [ ] **两个版本各增加 3 个全局 Fiducial（光学定位点）**
  - **涉及文件**：`wroom` 与 `devkit` 两版 PCB 及生成脚本
  - **说明**：在底层（`B.Cu`）空余区域放置 3 个不对称分布的标准全局 Fiducial（`1.0 mm` 裸铜焊盘 + `2.0 mm` 阻焊开窗），避免单板 SMT 时被要求强制拼板加工艺边。

---

## 2. BOM 表完善（嘉立创 SMT 自动匹配）

- [ ] **补全 `MPN` 与 `LCSC 编号` 列**
  - **涉及文件**：`hardware/arisu68_sr_wroom/fab/arisu68_sr_bom.csv`、`hardware/arisu68_sr_devkit/fab/arisu68_sr_bom.csv`（或单独输出 `*_bom_jlc.csv`）
  - **现状**：当前仅导出 KiCad 默认字段 `Refs,Value,Footprint,Qty,DNP`，上传嘉立创无法自动匹配料号。
  - **待办**：
    - 补全所有器件的 MPN 与立创商城编号（如 `ESP32-S3-WROOM-1-N16R8` `C2913202`、`SK6812 MINI-E`、`CPG151101S11`、`74HC165`、`74AHCT1G125`、`USBLC6-2SC6`、`AMS1117-3.3`、`TYPE-C-31-M-12` 及阻容/保护器件）。
    - 明确标出不贴件（DNP / 手工焊）：`wroom` 版的 `J2` 4-pin 调试排针、`devkit` 版的 `2×22P` 排母等。

---

## 3. CPL 贴片坐标与旋转角（嘉立创 SMT 对齐）

- [ ] **调整为板框左下角原点 + 全正数坐标 + 嘉立创标准表头**
  - **现状**：当前 `arisu68_sr_cpl.csv` 使用 KiCad 默认导出格式，`PosY` 全为负值（`-14 ~ -145 mm`）。
  - **待办**：将两版 PCB 的 Drill/Place Origin 设为板框左下角 `(0, 145)`，重新导出为全正数坐标及嘉立创标准表头 `Designator, Mid X, Mid Y, Layer, Rotation`（保持全部元件 `Side/Layer = bottom`）。

- [ ] **核对底面元件旋转角（需结合嘉立创 3D 预览最终确认）**
  - **原因**：嘉立创 `bottom` 面元件旋转角定义及立创基础库/扩展库 0° 基准与 KiCad 原生 `Rot` 存在差异。
  - **重点核对对象**（上传下单页 3D/2D 贴片预览逐类检查）：
    1. `68× SK6812 MINI-E` 反贴灯（核对 1 脚缺角方向）
    2. `68× CPG151101S11` 凯华热插拔轴座（核对焊盘与卡扣方向）
    3. `U1` 模组、`U2` (`USBLC6-2SC6`)、`U3` (`AMS1117-3.3`)、`U4` (`74AHCT1G125`)、`U11–U19` (`74HC165`)、`J1` (`Type-C`)

---

## 4. 制造包重验证与文档清理

- [ ] **重跑 KiCad ERC / DRC（含 `--schematic-parity`）并重新导出制造包**
  - 确认 0 报错后重新生成两套 `arisu68_sr_gerbers.zip`、`BOM`、`CPL` 及 2160p 3D 渲染图。

- [ ] **补充嘉立创下单备注 & 修复文档路径笔误**
  - 下单备注参考：
    1. `板内含 68 个 3.5×3.1 mm 内槽，用于反贴 SK6812 MINI-E LED；`
    2. `全底面（Bottom）单面 SMT 贴片；`
    3. `板内已内置 3 个全局 Fiducial（若未内置则注明：无全局 Fiducial，请按拼板加边条 Fiducial）。`
  - 修复 `docs/hardware_guide_devkit.md` 中残留的 `arisu68_sr_devkit_devkit` 路径笔误。

---

## 5. 后续配套开发（可选）

- [ ] **定位板 / 外壳工程**：基于两版按键坐标导出 1.5 mm 定位板 DXF/STEP 文件。
- [ ] **键盘固件**：开发基于 ESP-IDF / Arduino 的 `1000 Hz` USB HID + BLE 双模固件（`74HC165` SPI 扫描 + `SK6812 MINI-E` 灯效）。
