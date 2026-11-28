"""Generate docs/assets/quickstart.gif from actual acceptance summaries.

Docs-only asset generator; it does not touch FreeCAD.

    .\\.venv\\Scripts\\python.exe scripts\\dev\\make_quickstart_gif.py
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "docs" / "assets"
ASSETS.mkdir(parents=True, exist_ok=True)
OUT_GIF = ASSETS / "quickstart.gif"
OUT_PNG = ASSETS / "quickstart.png"

W, H = 1000, 600
BG = (13, 17, 23)
PANEL = (22, 27, 34)
PANEL_2 = (28, 33, 40)
BORDER = (48, 54, 61)
TEXT = (230, 237, 243)
MUTED = (139, 148, 158)
BLUE = (88, 166, 255)
GREEN = (63, 185, 80)
ORANGE = (210, 153, 34)
RED = (248, 81, 73)

FONT_CN = r"C:\Windows\Fonts\msyh.ttc"
FONT_MONO = r"C:\Windows\Fonts\consola.ttf"


def _font(path: str, size: int):
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.truetype("C:\\Windows\\Fonts\\arial.ttf", size)


def font_for(text: str, size: int):
    return _font(FONT_CN if any(ord(char) > 127 for char in text) else FONT_MONO, size)


def text(draw: ImageDraw.ImageDraw, xy, value: str, fill=TEXT, size=20, anchor=None):
    draw.text(xy, value, fill=fill, font=font_for(value, size), anchor=anchor)


def wrap(draw: ImageDraw.ImageDraw, value: str, size: int, max_width: int) -> list[str]:
    font = font_for(value, size)
    words = value.split(" ")
    lines: list[str] = []
    current = ""
    for word in words:
        trial = f"{current} {word}".strip()
        if draw.textlength(trial, font=font) <= max_width or not current:
            current = trial
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines


def panel(draw, box, fill=PANEL, outline=BORDER, radius=14):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=1)


def header(draw, step: str, title: str):
    draw.ellipse((48, 42, 60, 54), fill=GREEN)
    text(draw, (72, 34), "FreeCAD AI MCP", TEXT, 22)
    text(draw, (W - 48, 38), f"{step}  {title}", MUTED, 17, anchor="ra")
    draw.line((48, 72, W - 48, 72), fill=BORDER, width=1)


def footer(draw):
    text(draw, (48, H - 30), "实际验收输出摘要 · v0.2.0 · docs/FINAL_AUDIT.md", MUTED, 14)
    text(draw, (W - 48, H - 30), "FreeCAD 1.0 · Windows", MUTED, 14, anchor="ra")


def terminal(draw, lines: list[tuple[str, tuple[int, int, int]]], top=104, height=420):
    panel(draw, (48, top, W - 48, top + height))
    draw.ellipse((70, top + 18, 82, top + 30), fill=RED)
    draw.ellipse((90, top + 18, 102, top + 30), fill=ORANGE)
    draw.ellipse((110, top + 18, 122, top + 30), fill=GREEN)
    text(draw, (700, top + 14), "PowerShell", MUTED, 14)
    y = top + 58
    for line, color in lines:
        text(draw, (72, y), line, color, 19)
        y += 30


def chat_bubble(draw, prompt: str, top=104):
    panel(draw, (48, top, W - 48, top + 86), PANEL_2)
    text(draw, (72, top + 14), "YOU", BLUE, 14)
    y = top + 38
    for line in wrap(draw, prompt, 21, W - 150)[:2]:
        text(draw, (72, y), line, TEXT, 21)
        y += 28


def tool_card(draw, name: str, lines: list[tuple[str, tuple[int, int, int]]], top=214, height=300):
    panel(draw, (48, top, W - 48, top + height))
    text(draw, (72, top + 18), "tool", MUTED, 14)
    text(draw, (126, top + 12), name, GREEN, 21)
    y = top + 58
    for line, color in lines:
        text(draw, (72, y), line, color, 18)
        y += 30


def frame_setup() -> Image.Image:
    image = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(image)
    header(draw, "01", "安装")
    text(draw, (48, 80), "一条命令完成 Python 包 + 测试 + GUI bridge。", MUTED, 17)
    terminal(
        draw,
        [
            ("PS> .\\scripts\\setup.ps1 -InstallBridge", GREEN),
            ("Creating .venv ...", TEXT),
            ("Installing freecad-ai-mcp (editable, dev extras) ...", TEXT),
            ("232 passed in 2.66s", GREEN),
            ("Installed FreeCADMCPBridge -> %APPDATA%\\FreeCAD\\Mod", TEXT),
            ("Setup complete.", BLUE),
            ("  Headless bridge: .\\scripts\\start.ps1", MUTED),
            ("  GUI bridge:      .\\scripts\\start_gui.ps1", MUTED),
        ],
        top=108,
        height=390,
    )
    footer(draw)
    return image


def frame_bridge() -> Image.Image:
    image = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(image)
    header(draw, "02", "启动 bridge")
    text(draw, (48, 80), "MCP server 是瘦客户端；bridge 在 FreeCAD 进程内执行。", MUTED, 17)
    terminal(
        draw,
        [
            ("PS> .\\scripts\\start.ps1", GREEN),
            ("FreeCAD MCP bridge (headless) listening on 127.0.0.1:3384", TEXT),
            ("STATE_FILE ...\\FreeCADMCPBridge\\bridge.json", MUTED),
            ("", TEXT),
            ("bridge_ping ->", BLUE),
            ("  backend=headless  gui=false  freecad=1.0.0", TEXT),
            ("  assembly_available=true  protocol=1", TEXT),
            ("", TEXT),
            ("# PDF/SVG 出图改用 .\\scripts\\start_gui.ps1", ORANGE),
        ],
        top=108,
        height=390,
    )
    footer(draw)
    return image


def frame_model() -> Image.Image:
    image = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(image)
    header(draw, "03", "建模")
    chat_bubble(draw, "创建一块 100×60×12 的板，中心一个 Ø8.5 通孔。")
    tool_card(
        draw,
        "model_create  →  model_inspect",
        [
            ("FeatureSpec · prismatic · 2 sketches · pad + through pocket", TEXT),
            ("valid=true   faces=7   edges=15   vertices=10", GREEN),
            ("volume=71319.059792 mm³   bbox=[-50,50]×[-30,30]×[0,12]", TEXT),
            ("selectors: sketch:base_profile", MUTED),
            ("           hole:center_hole:inner_cylindrical", MUTED),
            ("", TEXT),
            ("自然语言 → Schema → 编译器 → FreeCAD API", BLUE),
        ],
    )
    footer(draw)
    return image


def frame_modify() -> Image.Image:
    image = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(image)
    header(draw, "04", "增量修改")
    chat_bubble(draw, "把板厚改成 20，孔直径改成 Ø12。")
    tool_card(
        draw,
        "model_modify",
        [
            ("patch: {height: 20, hole_diameter: 12}", TEXT),
            ("Body Name/Placement 保持稳定（reused=true）", GREEN),
            ("valid=true   bbox z=[0,20]   volume=117738.053289", TEXT),
            ("feature_spec.height=20   center_hole radius=6.0", TEXT),
            ("", TEXT),
            ("无需重建文档；装配/出图引用继续有效", BLUE),
        ],
    )
    footer(draw)
    return image


def frame_assembly() -> Image.Image:
    image = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(image)
    header(draw, "05", "原生装配")
    chat_bubble(draw, "把 20×20×30 的立板固定到板顶面。")
    tool_card(
        draw,
        'assembly_create(backend="native")',
        [
            ("GroundedJoint(plate) + Fixed(seat) → setJointConnectors", TEXT),
            ("riser: [0,0,0] → [0,0,10]   movement assertion OK", GREEN),
            ("solver: {status: solved, backend: native, iterations: 0}", TEXT),
            ("assembly_solve → solver_code=0", TEXT),
            ("", TEXT),
            ("native 失败不静默回退；placement 仍是默认后端", BLUE),
        ],
    )
    footer(draw)
    return image


def frame_drawing() -> Image.Image:
    image = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(image)
    header(draw, "06", "出图")
    chat_bubble(draw, "出 A4 横向三视图，标总长/总宽和两个孔的直径。")
    tool_card(
        draw,
        "drawing_create  →  drawing_export",
        [
            ("A4 landscape · front/top/right · scale=1:1", TEXT),
            ("dimensioning=partial", ORANGE),
            ("  front_length=100.0 mm   front_width=12.0 mm", TEXT),
            ("  top_diameter=Ø8.5 mm × 2", TEXT),
            ("output: plate.pdf  259125 bytes", GREEN),
            ("", TEXT),
            ("PDF/SVG 需 GUI backend；headless 输出 DXF", BLUE),
        ],
    )
    footer(draw)
    return image


def frame_end() -> Image.Image:
    image = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(image)
    header(draw, "07", "开始使用")
    panel(draw, (48, 104, W - 48, 470))
    text(draw, (78, 132), "Ready.", GREEN, 32)
    text(draw, (78, 180), "一条命令安装；Prompts 直接进入自然语言工作流。", TEXT, 20)
    rows = [
        (".\\scripts\\setup.ps1 -InstallBridge", "安装 + 测试 + GUI addon"),
        (".\\scripts\\start.ps1", "headless：建模/装配/DXF"),
        (".\\scripts\\start_gui.ps1", "GUI：PDF/SVG 出图"),
    ]
    y = 236
    for command, note in rows:
        text(draw, (78, y), command, BLUE, 20)
        text(draw, (520, y), note, MUTED, 17)
        y += 42
    text(draw, (78, 380), "Prompts", ORANGE, 18)
    text(draw, (180, 380), "model_plate · modify_part · assembly_bracket · drawing_part", TEXT, 18)
    text(draw, (78, 416), "Docs", ORANGE, 18)
    text(draw, (180, 416), "examples/README.md · docs/ERRORS.md · docs/FINAL_AUDIT.md", TEXT, 18)
    footer(draw)
    return image


def frame_title() -> Image.Image:
    image = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(image)
    draw.ellipse((48, 42, 60, 54), fill=GREEN)
    text(draw, (72, 34), "FreeCAD AI MCP", TEXT, 22)
    text(draw, (W - 48, 38), "v0.2.0", MUTED, 17, anchor="ra")
    text(draw, (48, 150), "自然语言 → FreeCAD", TEXT, 46)
    text(draw, (48, 220), "Model · Modify · Assemble · Draw", BLUE, 26)
    text(draw, (48, 270), "声明式 Schema → 编译器 → FreeCAD API；不让 LLM 猜 Face/Edge。", MUTED, 19)
    chips = [
        ("prismatic / revolved / lofted / boolean", GREEN),
        ("placement + native assembly", BLUE),
        ("TechDraw PDF/SVG/DXF + dimensions", ORANGE),
    ]
    y = 330
    for label, color in chips:
        width = int(draw.textlength(label, font=font_for(label, 18))) + 28
        draw.rounded_rectangle((48, y, 48 + width, y + 36), radius=10, fill=PANEL_2, outline=BORDER)
        text(draw, (62, y + 8), label, color, 18)
        y += 48
    text(draw, (48, 500), "3 分钟快速开始  →", GREEN, 22)
    footer(draw)
    return image


def main() -> None:
    frames = [
        frame_title(),
        frame_setup(),
        frame_bridge(),
        frame_model(),
        frame_modify(),
        frame_assembly(),
        frame_drawing(),
        frame_end(),
    ]
    frames[0].save(OUT_PNG)
    durations = [1800, 1500, 1500, 1800, 1600, 1800, 1800, 2200]
    frames[0].save(
        OUT_GIF,
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=0,
        optimize=True,
        disposal=2,
    )
    print(f"WROTE {OUT_GIF} ({OUT_GIF.stat().st_size} bytes)")
    print(f"WROTE {OUT_PNG} ({OUT_PNG.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
