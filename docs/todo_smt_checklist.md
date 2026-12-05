# Arisu68-SR 制造与后续完善清单

本文档记录 **v1.0（Espressif `ESP32-S3-WROOM-1-N16R8`）** 与 **v2.0（Waveshare `ESP32-S3-DEV-KIT-N16R8-M`）** 在交付嘉立创（JLCPCB）打样/SMT 贴片前待完善的事项，以及后续结构与固件开发计划。

---

## 1. PCB 制造工艺优化

- [x] **修改 `wroom` 版 `U1` 散热焊盘下 12 个 `0.20 mm` 钻孔为 `0.30 mm`**
  - **涉及文件**：`hardware/arisu68_sr_wroom/arisu68_sr.kicad_pcb`、`hardware/lib/Arisu68_Custom.pretty/ESP32-S3-WROOM-1_Thermal03.kicad_mod`（及 `scripts/patch_pcb_for_jlc.py`）
  - **具体位置**：`U1`（`ESP32-S3-WROOM-1`）中央散热焊盘 `pad 41` 下的 12 个散热过孔（已全部从 `0.20 mm` 改为 `0.30 mm` 钻孔、外径 `0.60 mm`）。
  - **说明**：已确认 `wroom` 与 `devkit` 两版 `.drl` 文件最小孔径均为 **`0.300 mm`**，可完全避开嘉立创双面板 `< 0.30 mm` 特殊孔径加价。

- [x] **两个版本各增加 3 个全局 Fiducial（光学定位点）**
  - **涉及文件**：`wroom` 与 `devkit` 两版 PCB 及 `hardware/lib/Arisu68_Custom.pretty/Fiducial_1mm_Mask2mm.kicad_mod`
  - **说明**：已在底层（`B.Cu`）空余区域放置 3 个不对称分布的标准全局 Fiducial（`FID1–FID3`，`1.0 mm` 裸铜焊盘 + `2.0 mm` 阻焊开窗 + `1.0 mm` 铜皮净空），单板即可直接光学定位，不强依赖拼板工艺边。

---

## 2. BOM 表完善（嘉立创 SMT 自动匹配）

- [x] **补全 `MPN` 与 `LCSC 编号` 列**
  - **涉及文件**：`hardware/arisu68_sr_wroom/fab/arisu68_sr_bom.csv`、`hardware/arisu68_sr_devkit/fab/arisu68_sr_bom.csv`
  - **已完成**：
    - 已补齐 `Comment,Designator,Footprint,Qty,MPN,LCSC Part #,DNP` 标准表头，全部贴片器件均已填入实测 MPN 与立创商城编号（`wroom` 共 `23` 组/`220` 颗，`devkit` 共 `13` 组/`203` 颗）。
    - 已明确标出不贴件（`DNP`）：`wroom` 版的 `J2` 调试排针、`devkit` 版的 `U1`（`2×22P` 排母/开发板）。

---

## 3. CPL 贴片坐标与旋转角（嘉立创 SMT 对齐）

- [x] **调整为板框左下角原点 + 全正数坐标 + 嘉立创标准表头**
  - **已完成**：两版 PCB 已设置 `(aux_axis_origin 0 145)`，重新导出 Gerber/Drill 与 `arisu68_sr_cpl.csv`，表头已转为 `Designator,Mid X,Mid Y,Layer,Rotation`，全部元件保持 `Bottom` 且 `Mid X / Mid Y` 全为正值。

- [ ] **核对底面元件旋转角（需在嘉立创下单页 3D 预览最终人工确认）**
  - **原因**：嘉立创 `bottom` 面元件旋转角定义及立创基础库/扩展库 0° 基准与 KiCad 原生 `Rot` 可能存在 90°/180° 偏差。
  - **重点核对对象**（上传下单页 3D/2D 贴片预览逐类检查）：
    1. `68× SK6812 MINI-E` 反贴灯（核对 1 脚缺角方向）
    2. `68× CPG151101S11` 凯华热插拔轴座（核对焊盘与卡扣方向）
    3. `U1` 模组、`U2` (`USBLC6-2SC6`)、`U3` (`AMS1117-3.3`)、`U4` (`74AHCT1G125`)、`U11–U19` (`74HC165`)、`J1` (`Type-C`)

---

## 4. 制造包重验证与文档清理

- [x] **重跑 KiCad ERC / DRC（含 `--schematic-parity`）并重新导出制造包**
  - 已在 KiCad `10.0.8` 中复跑校验：两版 ERC `0` 违规，DRC（`--refill-zones --save-board --schematic-parity --severity-all`）`0` 违规、`0` 未连接、`0` 原理图一致性问题，并重新导出全套 `arisu68_sr_gerbers.zip`、`BOM`、`CPL` 及 2160p 底面渲染图。

- [x] **补充嘉立创下单备注 & 修复文档路径笔误**
  - 已更新 `docs/hardware_guide_wroom.md` 与 `docs/hardware_guide_devkit.md`，补全标准下单备注：
    1. `板内含 68 个 3.5×3.1 mm 内槽，用于反贴 SK6812 MINI-E LED；`
    2. `全底面（Bottom）单面 SMT 贴片；`
    3. `板内已内置 3 个底层全局 Fiducial（FID1–FID3）。`
  - 已修复 `docs/hardware_guide_devkit.md` 中残留的 `arisu68_sr_devkit_devkit*` 路径笔误。

---

## 5. 后续配套开发（可选）

- [x] **定位板 / 外壳工程**：已基于两版按键与安装孔坐标生成完整 1.5 mm 定位板（`plate.dxf` / `plate.stl`）及 6° 人体工学上下壳（`case_bottom.stl` / `case_top.stl`），并通过零开放边流形校验，详见 [`mechanical/README.md`](../mechanical/README.md)。
- [ ] **键盘固件**：开发基于 ESP-IDF / Arduino 的 `1000 Hz` USB HID + BLE 双模固件（`74HC165` SPI 扫描 + `SK6812 MINI-E` 灯效）。
