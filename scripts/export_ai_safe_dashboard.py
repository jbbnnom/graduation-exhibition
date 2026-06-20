"""Export an Adobe Illustrator friendly version of the results dashboard SVG.

The regular dashboard SVG is valid, but Illustrator can occasionally mishandle
CSS classes, filters, translucent objects, sub-pixel coordinates, and very thin
strokes when the artwork is imported and scaled. This exporter keeps the same
layout and visual encoding while producing a conservative SVG:

- no CSS classes or style blocks
- no filters, defs, or opacity
- inline text styling
- integer coordinates
- strokes kept at 2 px or thicker
- non-scaling strokes where Illustrator preserves them
"""

from __future__ import annotations

import re
from pathlib import Path
from xml.etree import ElementTree as ET

import plot_panel_results_redesign as dashboard


SVG_NS = "http://www.w3.org/2000/svg"
ET.register_namespace("", SVG_NS)

OUTPUT_PATH = dashboard.OUTPUT_DIR / "05_results_dashboard_redesign_ai_safe.svg"

TEXT_BASE = {
    "font-family": "Pretendard, Noto Sans KR, Malgun Gothic, Arial, sans-serif",
}

CLASS_STYLES: dict[str, dict[str, str]] = {
    "title": {"font-size": "42", "font-weight": "850", "fill": "#1F2933"},
    "subtitle": {"font-size": "20", "fill": "#56616F"},
    "panel-title": {"font-size": "25", "font-weight": "850", "fill": "#1F2933"},
    "panel-note": {"font-size": "15", "fill": "#66717F"},
    "axis-label": {"font-size": "16", "font-weight": "750", "fill": "#2F3A45"},
    "tick": {"font-size": "13", "fill": "#73808E"},
    "legend": {"font-size": "14", "fill": "#344250"},
    "heat-value": {"font-size": "24", "font-weight": "850"},
    "mini-pill": {"font-size": "11", "font-weight": "900"},
    "value-small": {"font-size": "13", "font-weight": "800", "fill": "#2F3A45"},
    "delta-text": {"font-size": "14", "font-weight": "900", "fill": "#2F6FDB"},
    "big-number": {"font-size": "38", "font-weight": "900"},
    "take-label": {"font-size": "18", "font-weight": "850", "fill": "#1F2933"},
    "take-desc": {"font-size": "16", "fill": "#4E5C6B"},
}

NUMERIC_ATTRS = {
    "x",
    "y",
    "x1",
    "y1",
    "x2",
    "y2",
    "cx",
    "cy",
    "r",
    "rx",
    "ry",
    "width",
    "height",
    "stroke-width",
}


def local_name(tag: str) -> str:
    """Return the local XML tag name without namespace."""
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def round_numeric(value: str) -> str:
    """Round numeric SVG attributes while preserving non-numeric values."""
    if re.fullmatch(r"-?\d+(\.\d+)?", value):
        return str(int(round(float(value))))
    return value


def remove_illustrator_risky_nodes(root: ET.Element) -> None:
    """Remove SVG nodes that commonly import poorly into Illustrator."""
    for child in list(root):
        if local_name(child.tag) in {"style", "defs"}:
            root.remove(child)


def inline_text_styles(element: ET.Element) -> None:
    """Replace class-based text styles with explicit SVG attributes."""
    if local_name(element.tag) != "text":
        return

    for attr, value in TEXT_BASE.items():
        element.set(attr, value)

    class_names = element.attrib.pop("class", "").split()
    for class_name in class_names:
        for attr, value in CLASS_STYLES.get(class_name, {}).items():
            if attr == "fill" and "fill" in element.attrib:
                continue
            element.set(attr, value)


def make_shapes_ai_safe(element: ET.Element) -> None:
    """Adjust shape attributes for reliable Illustrator scaling."""
    tag = local_name(element.tag)

    element.attrib.pop("opacity", None)
    element.attrib.pop("filter", None)

    for attr in list(element.attrib):
        if attr in NUMERIC_ATTRS:
            element.set(attr, round_numeric(element.attrib[attr]))

    if tag in {"line", "rect", "circle"} and element.get("stroke"):
        stroke = element.get("stroke")
        if stroke and stroke.lower() != "none":
            current_width = float(element.get("stroke-width", "1"))
            element.set("stroke-width", str(max(2, int(round(current_width)))))
            element.set("vector-effect", "non-scaling-stroke")

    if tag == "line":
        element.set("stroke-linecap", "round")


def build_ai_safe_svg() -> str:
    """Build the AI-safe SVG string."""
    root = ET.fromstring(dashboard.build_svg())
    root.set("shape-rendering", "geometricPrecision")
    root.set("text-rendering", "geometricPrecision")
    root.set("preserveAspectRatio", "xMidYMid meet")

    remove_illustrator_risky_nodes(root)

    for element in root.iter():
        inline_text_styles(element)
        make_shapes_ai_safe(element)

    body = ET.tostring(root, encoding="unicode", short_empty_elements=True)
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + body


def main() -> None:
    dashboard.OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(build_ai_safe_svg(), encoding="utf-8")
    print(f"Saved AI-safe dashboard to: {OUTPUT_PATH}")


if __name__ == "__main__":
    main()
