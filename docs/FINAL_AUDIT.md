# Final Acceptance Audit — v0.2.0

日期：2026-11-28
版本：`0.2.0`（Phase 11）
发布提交：`b86fb57`；发布 CI run `46161591262`
审计提交：`f4c9d00`；审计 CI run `46161812610`（build + 3.11/3.12/3.13 全部 success）

## 1. 结论

最终全链路审计通过：

- `python -m pytest` → **232 passed**
- `scripts/acceptance_all.ps1` → **ALL_ACCEPTANCE_OK**
- `scripts/build_release.ps1 -Verify` → **RELEASE_VERIFY_OK 0.2.0**
- CI `b86fb57`：build + test (3.11/3.12/3.13) 四个 job 全部 success。
- 工作树在提交后保持干净；`dist/`、bridge state/token、`*.FCStd` 未提交。

## 2. Acceptance 结果

| Phase | 脚本 | Exit | 关键结果 |
|---|---|---|---|
| 1 | `acceptance_phase1.py` | 0 | bridge/read-only + resources |
| 2 | `acceptance_phase2.py` | 0 | prismatic plate + Ø8.5 through hole |
| 3 | `acceptance_phase3.py` | 0 | placement fixed/plane + native offset 负路径 |
| 3.5 | `acceptance_phase3_native.py` | 0 | native Fixed，riser [0,0,0]→[0,0,10]，solve=0 |
| 4 | `acceptance_phase4.py` | 0 | TechDraw 三视图 + PDF/SVG/DXF（headless + GUI） |
| 6 | `acceptance_phase6.py` | 0 | model_modify height=20/Ø12、Body 复用、双 Body |
| 7 | `acceptance_phase7.py` | 0 | revolved 5026.55 mm³；fuse/common/cut 8000/1000/7000 |
| 8 | `acceptance_phase8.py` | 0 | 5 个 Prompts + 错误/示例 Resources |
| 9 | `acceptance_phase9.py` | 0 | loft 18666.67；双孔 modify；fuse→cut 7875 |
| 10 | `acceptance_phase10.py` | 0 | explicit 100/12/8.5 mm；PDF 259125 B；第二页 DXF |

`acceptance_all.ps1` 汇总：

```text
phase1   0  True
phase2   0  True
phase3   0  True
phase3.5 0  True
phase4   0  True
phase6   0  True
phase7   0  True
phase8   0  True
phase9   0  True
phase10  0  True
ALL_ACCEPTANCE_OK
```

## 3. 发布检查

| 项 | 结果 |
|---|---|
| wheel | `dist/freecad_ai_mcp-0.2.0-py3-none-any.whl` 108124 B |
| sdist | `dist/freecad_ai_mcp-0.2.0.tar.gz` 109998 B |
| wheel 内资源 | feature/assembly/drawing JSON、bridge contract、error codes、examples specs |
| 干净 venv 安装 | `RELEASE_VERIFY_OK 0.2.0` |
| CI | build + 3.11/3.12/3.13 全部 success |

## 4. 复现命令

```powershell
cd D:\cline桌面端\FreeCAD-AI-MCP-Server
.\scripts\setup.ps1
.\scripts\acceptance_all.ps1
.\scripts\build_release.ps1 -Verify
```

## 5. 审计边界

- FreeCAD 验收依赖本机 `D:\freecad\bin\freecadcmd.exe` / `freecad.exe`（GUI 用
  `QT_QPA_PLATFORM=offscreen`）；CI 不安装 FreeCAD，因此 CI 只跑 pytest/build。
- PDF/SVG 仍需要 GUI backend；headless 仅 DXF。
- 未做 PyPI 上传、代码签名、Linux/macOS 实机验收。
