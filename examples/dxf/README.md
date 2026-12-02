# DXF 图纸示例

`plate_with_holes.dxf`：100×60 mm 外轮廓 + 两个 Ø10 圆孔，单位 mm，图层 `OUTLINE` / `HOLES`。

```powershell
# 只分析，不创建对象
drawing_analyze(path="D:\\...\\examples\\dxf\\plate_with_holes.dxf")

# 干跑：返回 FeatureSpec / payload
drawing_import(path="D:\\...\\examples\\dxf\\plate_with_holes.dxf", height=10, dry_run=true)

# 正式导入（默认创建 10 mm 厚的可参数化 Body）
drawing_import(path="D:\\...\\examples\\dxf\\plate_with_holes.dxf", height=10)
```

预期：外轮廓 100×60、2 个孔；`model_inspect` 返回 `valid=true`，体积
`100×60×10 - 2×π×5²×10 = 58429.203673 mm³`。

## 重新生成示例

```powershell
.\.venv\Scripts\python.exe -c "import ezdxf; from pathlib import Path; p=Path('examples/dxf/plate_with_holes.dxf'); d=ezdxf.new('R2010'); d.header['$INSUNITS']=4; m=d.modelspace(); m.add_lwpolyline([(0,0),(100,0),(100,60),(0,60)], close=True, dxfattribs={'layer':'OUTLINE'}); m.add_circle((30,30),5,dxfattribs={'layer':'HOLES'}); m.add_circle((70,30),5,dxfattribs={'layer':'HOLES'}); d.saveas(p)"
```
