"""Raster image import (Phase 19/20).

Deterministic bitmap -> closed contour import for solid silhouettes and
white-background line art. Line mode extracts outer stroke boundaries; it does
NOT perform OCR or dimension recognition. Use DXF/SVG/PDF for engineering
drawings until the vision/OCR phase.
"""
from __future__ import annotations

from pathlib import Path

from .dxf_import.parser import (
    DxfAnalysis,
    DxfImportError,
    Loop,
    Segment,
    _classify_profiles,
)

_MAX_FILE_BYTES = 32 * 1024 * 1024
_IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}


def _contour_loop(contour, page_height: int, pixels_per_mm: float, layer: str = "IMAGE") -> Loop | None:
    points: list[tuple[float, float]] = []
    for point in contour:
        x, y = float(point[0][0]), float(point[0][1])
        converted = (x / pixels_per_mm, (page_height - 1 - y) / pixels_per_mm)
        if not points or converted != points[-1]:
            points.append(converted)
    if len(points) < 3:
        return None
    segments = [
        Segment("line", points[index], points[(index + 1) % len(points)], layer=layer, source="IMAGE")
        for index in range(len(points))
    ]
    return Loop(segments=segments, layer=layer)


def analyze_image(
    path: str | Path,
    *,
    pixels_per_mm: float | None = None,
    threshold: int = 200,
    min_area: float = 1.0,
    invert: bool = False,
    mode: str = "silhouette",
    gap_close: int = 1,
    include_preview: bool = True,
) -> DxfAnalysis:
    source = Path(path).expanduser().resolve()
    if not source.is_file():
        raise DxfImportError("IMAGE_NOT_FOUND", f"Image file not found: {source}")
    if source.suffix.lower() not in _IMAGE_EXTENSIONS:
        raise DxfImportError(
            "IMAGE_EXTENSION",
            f"Unsupported image extension {source.suffix!r}; expected PNG/JPG/BMP/TIFF/WEBP.",
        )
    if source.stat().st_size > _MAX_FILE_BYTES:
        raise DxfImportError("IMAGE_TOO_LARGE", f"Image exceeds {_MAX_FILE_BYTES} bytes.")
    if pixels_per_mm is None or not (0 < float(pixels_per_mm) <= 100000):
        raise DxfImportError(
            "IMAGE_PIXELS_PER_MM_INVALID",
            "pixels_per_mm is required and must be in (0, 100000].",
            hint="Measure a known dimension in pixels, then pass pixels_per_mm.",
        )
    if not (0 <= int(threshold) <= 255):
        raise DxfImportError("IMAGE_THRESHOLD_INVALID", "threshold must be in 0..255.")
    if min_area < 0:
        raise DxfImportError("IMAGE_MIN_AREA_INVALID", "min_area must be >= 0.")
    mode = str(mode).strip().lower()
    if mode not in {"silhouette", "line"}:
        raise DxfImportError(
            "IMAGE_MODE_INVALID",
            "mode must be 'silhouette' or 'line'.",
            hint="Use line for white-background black-line drawings; silhouette for filled shapes.",
        )
    if not (0 <= int(gap_close) <= 50):
        raise DxfImportError("IMAGE_GAP_CLOSE_INVALID", "gap_close must be in 0..50 pixels.")
    try:
        import cv2
        import numpy as np
    except ImportError as exc:  # pragma: no cover
        raise DxfImportError(
            "IMAGE_DEPENDENCY_MISSING",
            "Image import requires opencv-python-headless and numpy.",
            hint='Install with: .\\.venv\\Scripts\\python.exe -m pip install -e ".[image]"',
        ) from exc
    try:
        data = np.fromfile(str(source), dtype=np.uint8)
        gray = cv2.imdecode(data, cv2.IMREAD_GRAYSCALE)
    except Exception as exc:
        raise DxfImportError("IMAGE_PARSE_FAILED", f"Could not read image: {exc}") from exc
    if gray is None:
        raise DxfImportError("IMAGE_PARSE_FAILED", "OpenCV could not decode the image.")

    if invert:
        mask = ((gray >= int(threshold)).astype(np.uint8) * 255)
    else:
        mask = ((gray < int(threshold)).astype(np.uint8) * 255)
    if mode == "line":
        # Close small gaps in scanned strokes before extracting outer boundaries.
        if int(gap_close) > 0:
            size = 2 * int(gap_close) + 1
            kernel = np.ones((size, size), np.uint8)
            mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel, iterations=1)
        contours, hierarchy = cv2.findContours(mask, cv2.RETR_TREE, cv2.CHAIN_APPROX_SIMPLE)
        # In line art, the outer boundary of every ink stroke is at an even
        # nesting depth; odd depths are the inner edge of the same stroke.
        depths: list[int] = []
        if hierarchy is not None:
            parents = hierarchy[0][:, 3].tolist()
            for index in range(len(contours)):
                depth = 0
                parent = parents[index]
                while parent != -1:
                    depth += 1
                    parent = parents[parent]
                depths.append(depth)
        else:
            depths = [0] * len(contours)
        contours = [contour for index, contour in enumerate(contours) if depths[index] % 2 == 0]
        warnings: list[str] = [
            f"IMAGE_LINE_MODE: line-art contours, gap_close={gap_close}px, no OCR/dimension recognition."
        ]
    else:
        contours, _ = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
        warnings = ["IMAGE_SILHOUETTE_MODE: line-art/OCR is not supported in this phase."]
    loops: list[Loop] = []
    height = int(gray.shape[0])
    skipped = 0
    for contour in contours:
        area_mm2 = abs(float(cv2.contourArea(contour))) / (float(pixels_per_mm) ** 2)
        if area_mm2 < float(min_area):
            skipped += 1
            continue
        # Simplify pixel polygons; curves become line segments.
        perimeter = float(cv2.arcLength(contour, True))
        epsilon = max(0.5, min(2.0, perimeter * 0.002))
        approx = cv2.approxPolyDP(contour, epsilon, True)
        loop = _contour_loop(approx, height, float(pixels_per_mm))
        if loop is not None:
            loops.append(loop)
    if skipped:
        warnings.append(f"IMAGE_SMALL_CONTOURS_IGNORED: {skipped} contour(s) below min_area={min_area}")
    if not loops:
        raise DxfImportError(
            "IMAGE_NO_CONTOUR",
            "No usable closed silhouette contour was found.",
            hint="Use a high-contrast solid silhouette, adjust threshold/invert, or use DXF/SVG/PDF.",
            details={"contours": len(contours), "min_area": min_area},
        )
    profiles = _classify_profiles(loops)
    return DxfAnalysis(
        path=str(source),
        units="mm",
        unit_source="image_pixels",
        scale=1.0 / float(pixels_per_mm),
        entity_count=len(contours),
        layers=["IMAGE"],
        loops=loops,
        profiles=profiles,
        warnings=warnings,
    )
