"""Record a real FreeCAD GUI window and build docs/assets/quickstart-gui.gif.

Prerequisites
-------------
Start the dev GUI bridge in an interactive Windows session:

    D:\\freecad\\bin\\freecad.exe scripts\\dev\\gui_demo_bridge.py

Then run this recorder with the repository virtualenv:

    .\\.venv\\Scripts\\python.exe scripts\\dev\\record_freecad_gui_demo.py

The recorder:
- closes existing documents through the dev-only ``demo.reset`` endpoint;
- captures the real maximized FreeCAD window with Pillow's Windows GDI grab;
- creates the plate, changes views, scrolls the mouse wheel over the 3D view,
  and applies ``model.modify`` while the GUI updates;
- writes a salted GIF with short captions and a poster PNG.

No synthetic screenshots are used: every frame comes from the actual FreeCAD
window. The only post-processing is crop/scale, captions and GIF quantization.
"""
from __future__ import annotations

import ctypes
import json
import shutil
import sys
import tempfile
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageGrab

ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "docs" / "assets"
OUT_GIF = ASSETS / "quickstart-gui.gif"
OUT_PNG = ASSETS / "quickstart-gui.png"
SPEC_PATH = ROOT / "examples" / "specs" / "plate.json"

# The FreeCAD main window is maximized on the 2560x1600 demo desktop. Crop out
# the taskbar and unused side margins, then scale to a README-friendly size.
CAPTURE_BOX = (0, 0, 2280, 1425)
W, H = 1200, 750
FPS = 6
TOTAL_SECONDS = 16.0

BG = (13, 17, 23)
PANEL = (22, 27, 34)
TEXT = (230, 237, 243)
MUTED = (139, 148, 158)
BLUE = (88, 166, 255)
GREEN = (63, 185, 80)
FONT_CN = r"C:\Windows\Fonts\msyh.ttc"
FONT_MONO = r"C:\Windows\Fonts\consola.ttf"

CAPTIONS = [
    (0.0, "01", "真实 FreeCAD GUI", "MCP 在 FreeCAD 进程内创建 100×60×12 带孔板"),
    (3.0, "02", "实际窗口操作", "鼠标滚轮缩放；画面来自真实 FreeCAD 窗口"),
    (5.0, "03", "俯视：Ø8.5 通孔", "标准视图切换 + 自动居中"),
    (7.0, "04", "前视：12 mm 板厚", "同一个 PartDesign Body，真实 B-Rep"),
    (9.0, "05", "回到等轴测", "下一步：自然语言增量修改"),
    (11.0, "06", "增量修改", "厚度 12→20 mm，孔径 Ø8.5→Ø12 mm"),
    (14.3, "07", "修改完成", "Body 复用；完整装配/出图见上方终端 GIF"),
]


def _font(path: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(path, size)
    except Exception:
        return ImageFont.truetype(r"C:\Windows\Fonts\arial.ttf", size)


def _font_for(value: str, size: int) -> ImageFont.FreeTypeFont:
    return _font(FONT_CN if any(ord(ch) > 127 for ch in value) else FONT_MONO, size)


def _caption_at(t: float) -> tuple[str, str, str]:
    selected = CAPTIONS[0]
    for item in CAPTIONS:
        if t >= item[0]:
            selected = item
        else:
            break
    return selected[1], selected[2], selected[3]


def _decorate(image: Image.Image, t: float) -> Image.Image:
    frame = image.convert("RGBA")
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # Bottom caption band. Keep the model area clear; the band covers only the
    # lower edge of the window.
    band_top = H - 88
    draw.rectangle((0, band_top, W, H), fill=(*BG, 238))
    draw.rectangle((0, band_top, W, band_top + 2), fill=(*BLUE, 210))

    step, title, subtitle = _caption_at(t)
    draw.rounded_rectangle((28, band_top + 18, 80, band_top + 58), radius=9, fill=(*BLUE, 235))
    draw.text((54, band_top + 38), step, font=_font_for(step, 18), fill=(*BG, 255), anchor="mm")
    draw.text((98, band_top + 15), title, font=_font_for(title, 23), fill=(*TEXT, 255))
    draw.text((98, band_top + 46), subtitle, font=_font_for(subtitle, 14), fill=(*MUTED, 255))

    # Small provenance badge, top right.
    badge_text = "REAL GUI · FreeCAD 1.0 · WINDOWS"
    badge_font = _font_for(badge_text, 12)
    badge_width = int(draw.textlength(badge_text, font=badge_font)) + 32
    draw.rounded_rectangle((W - badge_width - 26, 18, W - 26, 48), radius=8, fill=(*PANEL, 220))
    draw.ellipse((W - badge_width - 14, 28, W - badge_width - 6, 36), fill=(*GREEN, 255))
    draw.text((W - badge_width - 2, 33), badge_text, font=badge_font, fill=(*MUTED, 255), anchor="lm")

    # Progress line.
    progress = min(max(t / TOTAL_SECONDS, 0.0), 1.0)
    draw.rectangle((0, H - 3, int(W * progress), H), fill=(*GREEN, 210))
    return Image.alpha_composite(frame, overlay).convert("RGB")


@dataclass
class Frame:
    at: float
    path: Path


class WindowRecorder(threading.Thread):
    def __init__(self, temp_dir: Path) -> None:
        super().__init__(name="FreeCADGuiRecorder", daemon=True)
        self.temp_dir = temp_dir
        self.frames: list[Frame] = []
        self._stop = threading.Event()
        self.start_time = 0.0
        self.error: BaseException | None = None

    def stop(self) -> None:
        self._stop.set()

    def run(self) -> None:
        self.start_time = time.perf_counter()
        interval = 1.0 / FPS
        next_at = self.start_time
        index = 0
        try:
            while not self._stop.is_set():
                now = time.perf_counter()
                if now < next_at:
                    time.sleep(min(next_at - now, 0.004))
                    continue
                shot = ImageGrab.grab(bbox=CAPTURE_BOX, all_screens=False)
                shot = shot.resize((W, H), Image.Resampling.LANCZOS)
                path = self.temp_dir / f"frame_{index:05d}.jpg"
                shot.save(path, "JPEG", quality=90)
                self.frames.append(Frame(now - self.start_time, path))
                index += 1
                next_at += interval
        except BaseException as exc:  # pragma: no cover - Windows/GDI failure
            self.error = exc


def _find_freecad_window() -> int:
    user32 = ctypes.windll.user32
    found: list[int] = []
    EnumWindowsProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def callback(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length:
            buffer = ctypes.create_unicode_buffer(length + 1)
            user32.GetWindowTextW(hwnd, buffer, length + 1)
            if "FreeCAD" in buffer.value:
                found.append(hwnd)
        return True

    user32.EnumWindows(EnumWindowsProc(callback), 0)
    if not found:
        raise RuntimeError("No visible FreeCAD window found; start scripts/dev/gui_demo_bridge.py first")
    return found[0]


def _focus_freecad(hwnd: int) -> None:
    user32 = ctypes.windll.user32
    user32.ShowWindow(hwnd, 3)  # SW_MAXIMIZE
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.8)


def _wheel(hwnd: int, clicks: int, *, direction: int) -> None:
    """Scroll over the 3D view. direction=-1 zooms out, +1 zooms in."""
    user32 = ctypes.windll.user32
    user32.SetForegroundWindow(hwnd)
    user32.SetCursorPos(1480, 800)
    delta = 120 * direction
    for _ in range(clicks):
        user32.mouse_event(0x0800, 0, 0, delta & 0xFFFFFFFF, 0)
        time.sleep(0.09)


def _wait_until(start: float, seconds: float) -> None:
    remaining = (start + seconds) - time.perf_counter()
    if remaining > 0:
        time.sleep(remaining)


def _quantize(image: Image.Image, colors: int) -> Image.Image:
    return image.convert("RGB").quantize(
        colors=colors,
        method=Image.Quantize.MEDIANCUT,
        dither=Image.Dither.FLOYDSTEINBERG,
    )


def _write_gif(frames: list[Frame], temp_dir: Path) -> tuple[int, int]:
    images: list[Image.Image] = []
    for frame in frames:
        with Image.open(frame.path) as source:
            images.append(_decorate(source, frame.at))

    poster_index = min(range(len(frames)), key=lambda i: abs(frames[i].at - 13.7))
    images[poster_index].save(OUT_PNG, "PNG", optimize=True)

    duration_ms = round(1000 / FPS)
    for colors in (256, 192, 128):
        palette = [_quantize(image, colors) for image in images]
        palette[0].save(
            OUT_GIF,
            save_all=True,
            append_images=palette[1:],
            duration=duration_ms,
            loop=0,
            optimize=True,
            disposal=1,
        )
        if OUT_GIF.stat().st_size <= 8 * 1024 * 1024:
            return colors, OUT_GIF.stat().st_size
    return colors, OUT_GIF.stat().st_size


def main() -> None:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

    try:
        from freecad_ai_mcp.bridge.client import FreeCADBridge
        from freecad_ai_mcp.compiler.feature_patch import apply_feature_patch
        from freecad_ai_mcp.compiler.plan import compile_spec
    except ImportError as exc:
        raise SystemExit("Install the project with `pip install -e .[dev]` first.") from exc

    bridge = FreeCADBridge()
    hwnd = _find_freecad_window()
    _focus_freecad(hwnd)
    print("Resetting FreeCAD document ...")
    bridge.call("demo.reset", {})
    time.sleep(0.8)
    _focus_freecad(hwnd)

    temp_dir = Path(tempfile.mkdtemp(prefix="freecad_gui_demo_"))
    recorder = WindowRecorder(temp_dir)
    try:
        recorder.start()
        start = recorder.start_time
        print(f"Recording {TOTAL_SECONDS:.1f}s from the real FreeCAD window ...")

        # 0.6s: create the plate while the start page is still visible.
        _wait_until(start, 0.6)
        spec = json.loads(SPEC_PATH.read_text(encoding="utf-8"))
        payload = compile_spec(spec).payload(None)
        created = bridge.call("model.create", {"payload": payload})
        bridge.call("demo.maximize", {})
        hidden = bridge.call("demo.hide_tasks", {})
        bridge.call("demo.view", {"action": "isometric"})
        bridge.call("demo.frame", {})
        print(f"  created {created['object']['name']}; hidden docks={hidden.get('hidden')}")

        # 3.0-5.0s: actual mouse-wheel zoom on the real 3D view.
        _wait_until(start, 3.0)
        _wheel(hwnd, 3, direction=-1)
        _wheel(hwnd, 3, direction=1)

        # 5.0s: top view.
        _wait_until(start, 5.0)
        bridge.call("demo.view", {"action": "top"})
        bridge.call("demo.frame", {})

        # 7.0s: front view.
        _wait_until(start, 7.0)
        bridge.call("demo.view", {"action": "front"})
        bridge.call("demo.frame", {})

        # 9.0s: back to isometric.
        _wait_until(start, 9.0)
        bridge.call("demo.view", {"action": "isometric"})
        bridge.call("demo.frame", {})

        # 11.0s: real incremental modification against the stored FeatureSpec.
        _wait_until(start, 11.0)
        current = bridge.call("model.spec", {"object": "plate"})
        current_spec = current.get("spec")
        if not current_spec:
            raise RuntimeError("Stored FeatureSpec is missing; rebuild the model first")
        patched, patch_warnings = apply_feature_patch(
            current_spec,
            {"parameters": {"height": 20, "hole_diameter": 12}},
        )
        modified = bridge.call(
            "model.modify",
            {
                "object": "plate",
                "payload": compile_spec(patched).payload("plate"),
                "next_actions": [],
            },
        )
        bridge.call("demo.frame", {})
        print(
            "  modified height=20 diameter=12 "
            f"valid={modified.get('valid')} warnings={patch_warnings}"
        )

        # 14.3-16.0s: hold the modified result; the caption switches to the summary.
        _wait_until(start, 14.3)
        bridge.call("demo.frame", {})
        _wait_until(start, TOTAL_SECONDS)
        recorder.stop()
        recorder.join(timeout=10)
        if recorder.error:
            raise RuntimeError(f"Capture failed: {recorder.error}")
        if len(recorder.frames) < 40:
            raise RuntimeError(f"Captured only {len(recorder.frames)} frames")

        ASSETS.mkdir(parents=True, exist_ok=True)
        colors, size = _write_gif(recorder.frames, temp_dir)
        print(f"GUI_GIF_OK {OUT_GIF} frames={len(recorder.frames)} colors={colors} bytes={size}")
        print(f"GUI_POSTER_OK {OUT_PNG} bytes={OUT_PNG.stat().st_size}")
    finally:
        recorder.stop()
        shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"GUI_DEMO_FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise
