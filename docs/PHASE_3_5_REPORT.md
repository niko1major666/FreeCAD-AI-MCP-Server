# Phase 3.5 Report — 原生 Assembly joint（fixed / plane offset=0）

## 1. 结论

Phase 3.5 完成：原生 Assembly joint 在 headless FreeCAD 1.0 下**真实移动**零件，而不是只建对象。
关键修复是使用完整 selection-path + face reference 调用
`joint.Proxy.setJointConnectors(joint, refs)`，触发 `preSolve`；此前直接赋 `Reference1=[part,["Face6",""]]`
只得到 identity placement，`solve()` 虽然返回 0 但零件不动。

- 单元测试：`python -m pytest` → **214 passed**
- Phase 3.5 验收：`scripts/acceptance_phase3_native.py` → `PHASE_3_5_ACCEPTANCE_OK`
- Phase 3 placement 验收保持 `PHASE_3_ACCEPTANCE_OK`
- movement assertion：riser 从 `[0,0,0]` → `[0,0,10]`（板顶），`assembly.solve()` 返回 0

## 2. 原生调用配方

```python
asm = doc.addObject("Assembly::AssemblyObject", "native_rig")
asm.Type = "Assembly"
asm.addObject(plate); asm.addObject(riser)
joint_group = [c for c in asm.Group if c.TypeId == "Assembly::JointGroup"][0]  # or newObject

ground = joint_group.newObject("App::FeaturePython", "Ground_plate")
JointObject.GroundedJoint(ground, plate)

joint = joint_group.newObject("App::FeaturePython", "seat")
JointObject.Joint(joint, JointObject.JointTypes.index("Fixed"))
refs = [
    [asm, ["plate.Face6", "plate.Face6"]],
    [asm, ["riser.Face5", "riser.Face5"]],
]
joint.Proxy.setJointConnectors(joint, refs)   # preSolve + solveIfAllowed
status = asm.solve()                           # 0
```

- `Reference` 的 `sub[0]` 必须是完整路径（`Plate.Face6`），不能只有 `Face6`。
- `sub[1]` 使用同一 face 路径（`vtx_type == Face`）时，`UtilsAssembly.findPlacement` 取
  `face.CenterOfGravity`，得到居中的贴合；使用具体 `VertexN` 会按顶点定位，可能产生 x/y 偏移。
- `setJointConnectors` 对 Fixed 会执行 `preSolve` 并直接移动未连接零件；这是 movement assertion 的来源。
- 需要 `GroundedJoint`；至少一个 `grounded:true` 零件。

## 3. 编译/工具契约

| 层 | 行为 |
|---|---|
| `backend="native"` | 编译期要求 fixed/plane_coincident、offset=0、reverse=false、至少一个 grounded；geometry 必须为两边提供 `subelement`（`FaceN`） |
| `backend="placement"` / `auto` | 保持 placement-first；auto 仍附 `ASSEMBLY_BACKEND_PLACEMENT`，不隐式切 native |
| bridge `assembly.create` | 创建 AssemblyObject、GroundedJoint、Fixed joint；`setJointConnectors` + `solve()`；返回 `native{grounded,moved,solver_code}` |
| bridge `assembly.add_joint` | native 创建新 Fixed joint 并 solve；placement 重放 placement |
| bridge `assembly.solve` | native 调用 `AssemblyObject.solve()`，不重放 placement |
| `assembly.inspect` | 返回 metadata parts/joints、backend=native、solver native |

native 编译期错误：

- `ASSEMBLY_NATIVE_GROUND_REQUIRED`
- `ASSEMBLY_NATIVE_UNSUPPORTED_MATE`（axial/distance、offset≠0、reverse=true）
- `ASSEMBLY_NATIVE_GEOMETRY_REQUIRED`（端口没有 FaceN subelement）

## 4. 验收证据

`acceptance_phase3_native.py` 使用真实 MCP stdio + `freecadcmd`：

| 检查 | 结果 |
|---|---|
| `model_create` plate 60×40×10 / riser 20×20×30 | riser bbox z [0,30] |
| `assembly_create(backend=native, fixed)` | `objects_created=[native_rig, Ground_plate, seat]`；`native.moved.riser` 存在 |
| movement | riser `[0,0,0]` → `[0,0,10]`；`solver={status:"solved",backend:"native"}` |
| `assembly_inspect` | 2 parts / 1 joint，backend native，solver native |
| `assembly_solve(store_prev)` | `native.solver_code=0`，previous 与 current 一致 |
| `offset=5` | `ASSEMBLY_NATIVE_UNSUPPORTED_MATE` |
| 无 grounded | `ASSEMBLY_NATIVE_GROUND_REQUIRED` |
| `axial` | `ASSEMBLY_NATIVE_UNSUPPORTED_MATE` |

## 5. 已知限制

- Native 只支持 `fixed` / `plane_coincident` 且 `offset=0`、`reverse=false`；axial/distance 原生未实现。
- `auto` 仍解析为 placement，未自动尝试 native；需要显式 `backend="native"`。
- Native 依赖完整 selection-path 与当前 face 编号；拓扑变化后必须重新 `assembly_geometry`/`assembly_create`。
- Native joint 对象保存在标准 JointGroup 中；`assembly_inspect` 的 joints 来自 MCP metadata（语义端口），
  不暴露 `Reference1/2` 的原始路径。
- 原生路径在 headless 已通过 movement assertion；GUI 下未单独验收（同一 API）。

## 6. 下一步

1. Native axial/distance（`Cylindrical` / `Distance`）与 offset 支持。
2. `auto` 的 native pre-check + movement assertion + placement fallback 策略。
3. 更丰富的装配诊断（over-constrained、stale reference、solve status 映射）。
