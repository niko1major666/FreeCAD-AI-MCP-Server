"""PDF vector drawing import (Phase 16).

Only vector PDFs are supported. PyMuPDF drawing primitives (lines, rectangles,
cubic Beziers, quads) are converted to the same line/arc Segment/Loop model as
DXF/SVG. Open decoration paths are ignored; Bezier curves are tessellated.
"""
from __future__ import annotations

import math
from pathlib import Path

from .dxf_import.parser import (
    DxfAnalysis,
    DxfImportError,
    Loop,
    Segment,
    _chain_segments,
    _classify_profiles,
)

_MAX_FILE_BYTES = 64 * 1024 * 1024
_PDF_POINT_TO_MM = 25.4 / 72.0


def _point(value, page_height: float, factor: float):
    if hasattr(value, "x"):
        x, y = float(value.x), float(value.y)
    else:
        x, y = float(value[0]), float(value[1])
    return (x * factor, (page_height - y) * factor)


def _line(start, end, page_height: float, factor: float) -> Segment:
    return Segment("line", _point(start, page_height, factor), _point(end, page_height, factor), source="PDF")


def _rect_segments(rect, page_height: float, factor: float) -> list[Segment]:
    corners = [
        (rect.x0, rect.y0),
        (rect.x1, rect.y0),
        (rect.x1, rect.y1),
        (rect.x0, rect.y1),
    ]
    return [
        Segment(
            "line",
            _point(corners[index], page_height, factor),
            _point(corners[(index + 1) % 4], page_height, factor),
            source="PDF",
        )
        for index in range(4)
    ]


def _cubic_points(points, page_height: float, factor: float, steps: int = 12) -> list[tuple[float, float]]:
    p0, p1, p2, p3 = points
    result = []
    for index in range(steps + 1):
        t = index / steps
        mt = 1.0 - t
        x = mt**3 * p0.x + 3 * mt**2 * t * p1.x + 3 * mt * t**2 * p2.x + t**3 * p3.x
        y = mt**3 * p0.y + 3 * mt**2 * t * p1.y + 3 * mt * t**2 * p2.y + t**3 * p3.y
        result.append((x, y))
    return result


def _drawing_segments(drawing, page_height: float, factor: float, warnings: list[str]) -> list[Segment]:
    segments: list[Segment] = []
    curve_warned = False
    first_start = None
    last_end = None
    for item in drawing.get("items") or []:
        kind = item[0]
        if kind == "l":
            segment = _line(item[1], item[2], page_height, factor)
            segments.append(segment)
        elif kind == "re":
            parts = _rect_segments(item[1], page_height, factor)
            segments.extend(parts)
        elif kind == "c":
            if not curve_warned:
                warnings.append("PDF_CURVES_TESSELLATED: cubic Beziers are approximated with line segments.")
                curve_warned = True
            points = _cubic_points(item[1:5], page_height, factor)
            points = [_point(point, page_height, factor) for point in points]
            for index in range(len(points) - 1):
                segments.append(Segment("line", points[index], points[index + 1], source="PDF"))
        elif kind == "qu":
            quad = item[1]
            corners = [quad.ul, quad.ur, quad.lr, quad.ll]
            for index in range(4):
                segments.append(
                    Segment(
                        "line",
                        _point(corners[index], page_height, factor),
                        _point(corners[(index + 1) % 4], page_height, factor),
                        source="PDF",
                    )
                )
        else:
            warnings.append(f"PDF_UNSUPPORTED_ITEM_IGNORED: {kind}")
            continue
        if segments:
            first_start = first_start or segments[0].start
            last_end = segments[-1].end
    if drawing.get("closePath") and first_start is not None and last_end is not None:
        if math.hypot(last_end[0] - first_start[0], last_end[1] - first_start[1]) > 1e-9:
            segments.append(Segment("line", last_end, first_start, source="PDF"))
    return segments



def _rgb_tuple(value) -> tuple[int, int, int] | None:
    if value is None:
        return None
    try:
        values = list(value)
        if len(values) < 3:
            return None
        if max(float(item) for item in values[:3]) <= 1.0:
            return tuple(int(round(float(item) * 255)) for item in values[:3])  # type: ignore[return-value]
        return tuple(int(round(float(item))) for item in values[:3])  # type: ignore[return-value]
    except Exception:
        return None


def _hex_rgb(value: str) -> tuple[int, int, int]:
    text = value.strip().lstrip("#")
    if len(text) != 6:
        raise DxfImportError("PDF_COLOR_INVALID", "PDF color must be a 6-digit hex string, e.g. '000000'.")
    try:
        return tuple(int(text[index : index + 2], 16) for index in (0, 2, 4))  # type: ignore[return-value]
    except ValueError as exc:
        raise DxfImportError("PDF_COLOR_INVALID", f"Invalid PDF color {value!r}.") from exc


def _drawing_matches(drawing, color, min_width, max_width) -> bool:
    if color is not None:
        actual = _rgb_tuple(drawing.get("color")) or _rgb_tuple(drawing.get("fill"))
        if actual is None or actual != color:
            return False
    width = drawing.get("width")
    try:
        numeric = float(width) if width is not None else 0.0
    except (TypeError, ValueError):
        numeric = 0.0
    if min_width > 0 and numeric < float(min_width):
        return False
    if max_width is not None and numeric > float(max_width):
        return False
    return True


def analyze_pdf(
    path: str | Path,
    *,
    page: int = 1,
    scale: float = 1.0,
    tolerance: float = 0.01,
    min_area: float = 0.0,
    color: str | None = None,
    min_width: float = 0.0,
    max_width: float | None = None,
    clip: list[float] | None = None,
    include_preview: bool = True,
) -> DxfAnalysis:
    source = Path(path).expanduser().resolve()
    if not source.is_file():
        raise DxfImportError("PDF_NOT_FOUND", f"PDF file not found: {source}")
    if source.suffix.lower() != ".pdf":
        raise DxfImportError("PDF_EXTENSION", "Only .pdf files are supported by the PDF importer.")
    if source.stat().st_size > _MAX_FILE_BYTES:
        raise DxfImportError("PDF_TOO_LARGE", f"PDF file exceeds {_MAX_FILE_BYTES} bytes.")
    if not (0 < float(scale) <= 1000):
        raise DxfImportError("PDF_SCALE_INVALID", "scale must be in (0, 1000].")
    if int(page) < 1:
        raise DxfImportError("PDF_PAGE_INVALID", "page is 1-based and must be >= 1.")
    clip_values = None
    if clip is not None:
        if len(clip) != 4:
            raise DxfImportError("PDF_CLIP_INVALID", "clip must be [xmin, ymin, xmax, ymax] in mm.")
        try:
            clip_values = tuple(float(value) for value in clip)
        except (TypeError, ValueError) as exc:
            raise DxfImportError("PDF_CLIP_INVALID", "clip values must be numbers.") from exc
        if clip_values[0] >= clip_values[2] or clip_values[1] >= clip_values[3]:
            raise DxfImportError("PDF_CLIP_INVALID", "clip requires xmin < xmax and ymin < ymax.")
    try:
        import pymupdf
    except ImportError as exc:  # pragma: no cover
        raise DxfImportError(
            "PDF_DEPENDENCY_MISSING",
            "PDF support requires the optional 'pymupdf' dependency.",
            hint='Install with: .\\.venv\\Scripts\\python.exe -m pip install -e ".[vector]"',
        ) from exc

    try:
        doc = pymupdf.open(str(source))
    except Exception as exc:
        raise DxfImportError("PDF_PARSE_FAILED", f"Could not parse PDF: {exc}") from exc
    try:
        if page > len(doc):
            raise DxfImportError(
                "PDF_PAGE_NOT_FOUND",
                f"Page {page} is outside the document (1..{len(doc)}).",
            )
        pdf_page = doc[page - 1]
        page_height = float(pdf_page.rect.height)
        factor = _PDF_POINT_TO_MM * float(scale)
        clip_rect = None
        if clip_values is not None:
            xmin, ymin, xmax, ymax = clip_values
            clip_rect = pymupdf.Rect(
                xmin / factor,
                page_height - ymax / factor,
                xmax / factor,
                page_height - ymin / factor,
            )
        drawings = pdf_page.get_drawings()
        if not drawings:
            raise DxfImportError(
                "PDF_NO_VECTOR_GEOMETRY",
                "Page has no vector drawings; scanned/raster PDFs need OCR/vision (not implemented).",
                hint="Export a vector PDF from CAD, or use DXF/SVG.",
            )
        color_rgb = _hex_rgb(color) if color else None
        warnings: list[str] = []
        if clip_rect is not None:
            contained = []
            for drawing in drawings:
                rect = drawing.get("rect")
                if (
                    rect is not None
                    and rect.x0 >= clip_rect.x0 - 1e-6
                    and rect.y0 >= clip_rect.y0 - 1e-6
                    and rect.x1 <= clip_rect.x1 + 1e-6
                    and rect.y1 <= clip_rect.y1 + 1e-6
                ):
                    contained.append(drawing)
            if len(contained) != len(drawings):
                warnings.append(
                    f"PDF_CLIP_FILTERED: {len(drawings) - len(contained)} of {len(drawings)} drawing(s) outside clip"
                )
            warnings.append(f"PDF_CLIPPED: clip={list(clip_values)} mm")
            drawings = contained
            if not drawings:
                raise DxfImportError(
                    "PDF_NO_CLIP_GEOMETRY",
                    "No complete vector drawing lies inside the requested clip.",
                    hint="Expand clip; only drawings fully contained in the clip are imported.",
                )
        filtered = [
            drawing
            for drawing in drawings
            if _drawing_matches(drawing, color_rgb, min_width, max_width)
        ]
        if len(filtered) != len(drawings):
            warnings.append(f"PDF_DRAWINGS_FILTERED: {len(drawings) - len(filtered)} of {len(drawings)} drawing(s) ignored")
        if not filtered:
            raise DxfImportError(
                "PDF_NO_MATCHING_GEOMETRY",
                "No PDF vector drawing matched the color/width filters.",
                details={"drawings": len(drawings), "color": color, "min_width": min_width, "max_width": max_width},
            )
        drawings = filtered
        segments: list[Segment] = []
        for drawing in drawings:
            segments.extend(_drawing_segments(drawing, page_height, factor, warnings))
        if not segments:
            raise DxfImportError("PDF_NO_CLOSED_PROFILE", "PDF vector paths produced no usable segments.")
        loops = _chain_segments(segments, max(float(tolerance), 1e-6), warnings, ignore_open=True)
        if min_area > 0:
            filtered = [loop for loop in loops if loop.area >= float(min_area)]
            if len(filtered) != len(loops):
                warnings.append(f"PDF_SMALL_LOOPS_IGNORED: {len(loops) - len(filtered)} loop(s) below min_area={min_area}")
            loops = filtered
        if not loops:
            raise DxfImportError(
                "PDF_NO_CLOSED_PROFILE",
                "No closed vector contour remained after filtering open/small paths.",
                hint="Check the page, min_area, or export a cleaner vector PDF.",
                details={"drawings": len(drawings), "warnings": warnings},
            )
        profiles = _classify_profiles(loops)
        return DxfAnalysis(
            path=str(source),
            units="mm",
            unit_source="pdf_72dpi_points",
            scale=factor,
            entity_count=len(drawings),
            layers=["PDF"],
            loops=loops,
            profiles=profiles,
            warnings=warnings,
        )
    finally:
        doc.close()
