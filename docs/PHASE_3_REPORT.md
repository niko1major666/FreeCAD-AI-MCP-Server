# Phase 3 Report — placement-first 声明式装配

> **Phase 3.5 更新（后续）**：`backend=native` 已启用 fixed/plane_coincident（offset=0），
> 使用完整 selection-path + `setJointConnectors` 真实移动零件；本文保留 Phase 3 placement-first 的
> 历史验收记录，native 详见 `docs/PHASE_3_5_REPORT.md`。

## 1. 结论

Phase 3 完成（placement-first）：LLM 给出 `AssemblySpec`，MCP 编译器完成 Schema 校验、语义端口解析、
bridge 几何回填与确定性 placement 求解；bridge 用 `Assembly::AssemblyObject` 组织既有零件并应用显式
placement。原生 Assembly joint 在 Phase 3.5 启用（fixed/plane offset=0）；`backend="native"` 不再是
编译期拒绝路径。

- 单元测试：`python -m pytest` → **153 passed**
- Phase 2 回归：`scripts/acceptance_phase2.py` → `PHASE_2_ACCEPTANCE_OK`
- Phase 3 验收：`scripts/acceptance_phase3.py` → `PHASE_3_ACCEPTANCE_OK`
- Phase 3A：`9642e6b`（AssemblySpec + placement 编译器）
- Phase 3B：`0b07166`，CI `46155739963` success
  （https://github.com/niko1major666/FreeCAD-AI-MCP-Server/actions/runs/46155739963）

## 2. 已实现工具

| MCP 工具 | bridge 方法 | 输入 | 返回（信封 `data`） |
|---|---|---|---|
| `assembly_create` | `assembly.create` | compiled payload（`AssemblySpec` + geometry + placements） | assembly、parts、joints、backend、placements、solver |
| `assembly_add_joint` | `assembly.add_joint` | `spec`、`assembly?`、`joint?`、`document?` | joint、parts、placements、solver |
| `assembly_solve` | `assembly.solve` | `assembly`、`document?`、`store_prev?` | placements、solver、previous? |
| `assembly_inspect` | `assembly.inspect` | `assembly`、`document?` | parts、joints、solver |
| `assembly_list` | `assembly.list` | `document?` | assemblies[] |

内部 bridge 方法 `assembly.geometry` 只由 MCP 编译器调用：输入语义端口名，返回 3A 编译器所需的
`{ref: {port: {origin, z, x, subelement}}}` 注入契约。公开 MCP 输入/输出不包含裸 `FaceN`/`EdgeN`。

## 3. 关键实现

### 3.1 编译器（Phase 3A，未改语义）

- Schema：`docs/schemas/assembly_spec.{md,json}`，`backend=placement|auto|native`。
- 语义端口：`topmost_planar_face`、`bottommost_planar_face`、`mount_face:<name>`、`hole_axis`、
  `cylindrical_face`、`pin_axis`；裸拓扑在 Schema 边界拒绝。
- 求解：`child.Placement = target_frame * child_frame.inverse()`，`fixed` / `plane_coincident` 刚性；
  `axial` / `distance` 记录但返回 `ASSEMBLY_MATE_NOT_SOLVED` 警告。

### 3.2 桥接几何（Phase 3B）

- `assembly.geometry` 从 `Shape.Faces` 提取平面/圆柱面：面积、质心、法向、轴、半径、长度。
- **局部坐标**：FreeCAD `Shape` 已包含对象的 `Placement`；bridge 用 placement 逆变换输出零件局部端口
  frame，避免编译器再次叠加 placement。
- 圆柱轴做符号规范化，保证同一几何的轴方向确定。
- `mount_face:<name>` / `pin_axis` 以命名特征中心/轴线评分；歧义时附
  `MOUNT_FACE_AMBIGUOUS` / `PIN_AXIS_AMBIGUOUS`，仍选择确定性赢家。
- 0 命中返回 `GEOMETRY_PORT_MISSING:<ref>:<port>`，编译器转为
  `ASSEMBLY_GEOMETRY_UNAVAILABLE` / `solver.status="partial"`，不静默成功。

### 3.3 bridge 执行

- `assembly.create`：创建/复用 `Assembly::AssemblyObject`，把 `parts[].source` 加入 Group，按编译后的
  `placements` 设置 `obj.Placement`，`recompute()` 后逐件校验。
- `assembly.add_joint`：记录编译后的 mate（同名替换），可同步新增 `parts[]` 并重新应用 placements。
- `assembly.solve`：重新应用已存 placement 解、校验；`PLACEMENT_MISMATCH:<ref>` 表示零件在 bridge 外被移动。
- `assembly.inspect/list`：返回语义 parts/joints、live placement 与 solver；不返回裸拓扑。
- 元数据存储在装配对象的 `MCPParts` / `MCPJoints` / `MCPBackend` / `MCPWarnings` 字符串属性；
  **不创建原生 JointGroup 约束**（标准 `Joints` 容器可能存在但为空）。

## 4. 验收命令与结果

```powershell
cd D:\cline桌面端\FreeCAD-AI-MCP-Server
.\.venv\Scripts\python.exe -m pytest
.\.venv\Scripts\python.exe scripts\acceptance_phase3.py
```

`acceptance_phase3.py` 流程：临时状态目录启动 `freecadcmd bridge/headless_bridge.py` → MCP stdio
`initialize` → 断言 12 个工具 → `model_create` 生成 60×40×10 的 `Plate` 与 20×20×30 的 `Riser` →
`assembly_create`（`backend=auto`，fixed mate）→ `assembly_inspect` → `assembly_solve` →
`assembly_add_joint`（`plane_coincident` offset 5）→ `assembly_list` → 负路径 → `PHASE_3_ACCEPTANCE_OK`。

实测断言：

| 检查 | 结果 |
|---|---|
| fixed mate，`backend=auto` | `solver={status:"solved", backend:"placement", iterations:0}`，`warnings` 含 `ASSEMBLY_BACKEND_PLACEMENT` |
| riser placement | `[0, 0, 10]`，`model_inspect` bbox z `[10, 40]` |
| assembly_inspect | 2 parts / 1 joint，joint a/b 为语义端口，无 `subelement` |
| assembly_solve（store_prev） | status solved；previous riser z=10 |
| plane_coincident offset=5 | riser placement `[0, 0, 15]`，bbox z `[15, 45]` |
| assembly_list | `parts=["plate","riser"]`、`joints=["seat"]`、`backend="placement"` |
| 非法端口 `plate:sideways_face` | `ASSEMBLY_SELECTOR_UNKNOWN_PORT`，`retryable=false`，列出可用选择器 |
| `backend="native"` | Phase 3.5 启用：fixed/plane_coincident offset=0 + grounded + face subelement；详见 3.5 报告 |
| 公开结果 | `assembly_create`/`inspect` data 中无 `FaceN` |

## 5. 已知限制

- **原生 joint 已在 Phase 3.5 启用**（fixed / plane_coincident，offset=0）；axial/distance 原生未实现。
  `auto` 仍解析为 placement；需要显式 `backend="native"`。
- `assembly.solve` 是 placement 重放 + 校验，不重新解析拓扑；拓扑变化后应重新调用
  `assembly_create`/`assembly_add_joint`（携带 `AssemblySpec`）。
- `mount_face` / `pin_axis` 是启发式命名特征匹配，尚未纳入真实 FreeCAD 验收。
- Phase 3 只装配既有对象（`parts[].source`），不在 `assembly_create` 内创建几何。
- assembly 容器按 identity 处理；若复用非 identity 的既有容器，placement 是相对容器的局部值。
- 元数据在 FreeCAD GUI 中会显示为 `MCP*` 自定义属性；原生 Joints 组为空是预期行为。

## 6. 下一步

1. **Phase 4（推荐）**：`DrawingSpec` + TechDraw + ISO 比例 + PDF，把“建模 → 装配 → 出图”闭环。
2. **Phase 3.5（已完成）**：原生 fixed/plane joint 已启用；后续可扩展 axial/distance。
3. Phase 5：打包、示例、一条命令启动与自然语言 demo prompts。
