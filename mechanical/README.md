# Arisu68-SR 机械结构工程（定位板与 6° 人体工学上下壳）

本目录包含 **Arisu68-SR v1.0 (`wroom`)** 与 **v2.0 (`devkit`)** 两套独立版本的完整结构制造文件（由 [`scripts/gen_case_and_plate.py`](../scripts/gen_case_and_plate.py) 参数化生成并通过 `0` 开放边 / `0` 非流形边检验）。

---

## 1. 卫星轴（Stabilizers）规格确认

两版 PCB 均**已内置标准 Cherry PCB-Mount（PCB 卫星轴）开孔**（`2× Ø3.048 mm` 卡扣孔 + `2× Ø3.9878 mm` 螺丝/定位柱孔，中心距 `±11.90625 mm`），覆盖全部 5 颗 `>= 2u` 大键：

| 按键 | 位号 | 键帽宽度 | 旋转角 | 所需卫星轴 | PCB 封装 |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **LShift** | `SW20` | `2.25u` | `-10°` | `2u` PCB 卫星轴 ×1 | `SW_MX_HS_CPG151101S11_2.25u` |
| **Space_L** | `SW29` | `2.25u` | `-10°` | `2u` PCB 卫星轴 ×1 | `SW_MX_HS_CPG151101S11_2.25u` |
| **Backsp** | `SW37` | `2.00u` | `+10°` | `2u` PCB 卫星轴 ×1 | `SW_MX_HS_CPG151101S11_2u` |
| **Enter** | `SW52` | `2.25u` | `+10°` | `2u` PCB 卫星轴 ×1 | `SW_MX_HS_CPG151101S11_2.25u` |
| **Space_R** | `SW60` | `2.75u` | `+10°` | `2u` PCB 卫星轴 ×1 | `SW_MX_HS_CPG151101S11_2.75u` |

> **采购清单**：只需购买 **5 组 `2u` PCB 卫星轴**（螺丝固定或卡扣式均可，**无需** 6.25u 长钢丝）。定位板对应这 5 颗大键已预留 `7.1 × 15.2 mm` 卫星轴假轴/钢丝避让槽（与 `14 × 14 mm` 轴孔之间保留 `1.356 mm` 加强筋）。

---

## 2. 两版文件与尺寸总览

| 项目 | `arisu68_sr_wroom` (v1.0) | `arisu68_sr_devkit` (v2.0) |
| :--- | :--- | :--- |
| **PCB 尺寸** | `348.0 × 131.0 mm` (`R=3.0`) | `370.0 × 131.0 mm` (`R=3.0`) |
| **外壳外廓尺寸** | `362.2 × 145.2 mm` (`R=7.0`) | `384.2 × 145.2 mm` (`R=7.0`) |
| **输入倾角** | `6°` 一体斜坡底壳 | `6°` 一体斜坡底壳 |
| **底壳内腔净深** | `6.5 mm`（适配贴片 WROOM 模组） | `11.0 mm`（兼容 2×22P 排母与开发板） |
| **后置 USB-C 开口** | `X=120.0 mm`，宽 `14.0 mm` | `X=163.5 mm`，宽 `26.0 mm`（兼容双口） |
| **定位板（1.5 mm）** | [`plate.dxf`](arisu68_sr_wroom/plate.dxf) / [`plate.stl`](arisu68_sr_wroom/plate.stl) | [`plate.dxf`](arisu68_sr_devkit/plate.dxf) / [`plate.stl`](arisu68_sr_devkit/plate.stl) |
| **下壳（6° 底壳）** | [`case_bottom.stl`](arisu68_sr_wroom/case_bottom.stl) / [`case_bottom.scad`](arisu68_sr_wroom/case_bottom.scad) | [`case_bottom.stl`](arisu68_sr_devkit/case_bottom.stl) / [`case_bottom.scad`](arisu68_sr_devkit/case_bottom.scad) |
| **上盖（高包边边框）** | [`case_top.stl`](arisu68_sr_wroom/case_top.stl) / [`case_top.scad`](arisu68_sr_wroom/case_top.scad) | [`case_top.stl`](arisu68_sr_devkit/case_top.stl) / [`case_top.scad`](arisu68_sr_devkit/case_top.scad) |
| **多视图预览** | [`preview_cad.png`](arisu68_sr_wroom/preview_cad.png) | [`preview_cad.png`](arisu68_sr_devkit/preview_cad.png) |

---

## 3. 结构紧固件 BOM（单把键盘）

- **5 组** `2u` PCB-Mount 卫星轴（Screw-in 推荐）
- **12 颗** `M2 × Ø3.2 mm × L4 mm` 滚花铜热熔螺母（6 颗压入底壳 `H1–H6` 铜柱，6 颗压入上盖底面盲孔）
- **6 颗** `M2 × 4 mm` 盘头/圆头螺丝（将 PCB 固定到底壳 `H1–H6` 支撑柱）
- **6 颗** `M2 × 10–12 mm` 内六角圆柱头螺丝（从底壳沉孔穿过锁紧上盖）
- **4 颗** `Ø10 × 2 mm` 3M 硅胶防滑脚垫
- **全套声音包（已提供激光切割 DXF，详见第 5 节）**：`3.5 mm` PORON 夹心棉 + `0.5 mm` IXPE 轴下垫（+ 可选 `0.125 mm` PET 声优垫）+ `2.0/3.0 mm` PORON 底棉

---

## 4. 加工与打印建议

1. **定位板 (`plate.dxf` / `plate.stl`)**
   - 推荐厚度 **`1.5 mm`**，DXF 已分层：`OUTLINE`（外框）、`SWITCH_CUTOUTS`（68 个 `14×14 mm` 轴孔）、`STAB_CUTOUTS`（10 个卫星轴避让槽）、`MOUNTING_HOLES`（6 个 `Ø4.6 mm` 螺丝过孔）。
   - 推荐材质：**FR4 玻纤板**（性价比高、声音干净）、**PC / POM**（软弹）、或 **铝合金阳极氧化**（刚性强）。
2. **上下壳 (`case_bottom.stl` / `case_top.stl`)**
   - 所有 STL 均已**平放至 `Z = 0` 打印面**（底壳已做 `-6°` 旋转使桌面底面水平贴合热床，上盖平放于 `Z = 0..8.0 mm`），可直接拖入 Bambu Studio / PrusaSlicer / Cura 切片打印。
   - **3D 打印推荐参数**：PLA+ / PETG / ABS，`0.2 mm` 层高，`4` 圈壁厚，`20–25%` 网格/陀螺仪填充；底壳内腔立柱与 USB-C 悬空顶部需开启少量局部支撑（Tree Support）。
   - 也可直接将 STL 交付嘉立创 3D 打印（SLA 树脂 / MJF 尼龙）或 CNC 铝合金加工。

---

## 5. 声音包（PORON 夹心棉 / IXPE 轴下垫 / PET 声优垫 / PORON 底棉）

两版均已生成精准匹配 PCB 元器件与轴座避让的激光切割 DXF（比例 `1:1`，单位 `mm`）：

| 层位（从上到下） | 推荐材质与厚度 | `wroom` (v1.0) | `devkit` (v2.0) | 设计要点 |
| :--- | :--- | :--- | :--- | :--- |
| **夹心棉** | **PORON LE-20 / 井上棉 `3.5 mm`** | [`foam_plate_poron_3.5mm.dxf`](arisu68_sr_wroom/foam_plate_poron_3.5mm.dxf) | [`foam_plate_poron_3.5mm.dxf`](arisu68_sr_devkit/foam_plate_poron_3.5mm.dxf) | 精确填充 PCB 顶面（`Z=1.6`）到定位板底面（`Z=5.1`）的 `3.5 mm` 间隙；5 颗大键合并开出 `31×15.6 mm` 避让槽，不压卫星轴钢丝 |
| **轴下垫 / 声优垫** | **IXPE `0.5 mm`**（可选加叠 **PET `0.125 mm`**） | [`pad_ixpe_0.5mm.dxf`](arisu68_sr_wroom/pad_ixpe_0.5mm.dxf) | [`pad_ixpe_0.5mm.dxf`](arisu68_sr_devkit/pad_ixpe_0.5mm.dxf) | 按凯华热插拔实际焊盘脚位开 5 脚孔（含中柱与金属弹片脚）+ 下灯位 `SK6812` `4.0×3.5 mm` 透光窗 + 大键假轴/钢丝避让槽；**同一张 DXF 可同时用于切 IXPE 与 PET** |
| **底棉** | **PORON `2.0 mm`** (`wroom`) / **`3.0 mm`** (`devkit`) | [`foam_case_poron.dxf`](arisu68_sr_wroom/foam_case_poron.dxf) | [`foam_case_poron.dxf`](arisu68_sr_devkit/foam_case_poron.dxf) | 避让 `H1–H6` 支撑柱；`wroom` 预留 `U1` 射频/散热镂空，`devkit` 预留 `U1` 开发板与 `2×22P` 排母贯穿窗口 |
| **声音包预览图** | — | [`preview_foams.png`](arisu68_sr_wroom/preview_foams.png) | [`preview_foams.png`](arisu68_sr_devkit/preview_foams.png) | 三层开孔叠加核对预览 |
