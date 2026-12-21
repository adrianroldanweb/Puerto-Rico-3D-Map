from pathlib import Path
import xml.etree.ElementTree as ET
import re
import colorsys

from svgpathtools import parse_path
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union, polygonize, snap

project_dir = Path(__file__).resolve().parent.parent
source = project_dir / "data" / "puerto_rico_working.svg"
output = project_dir / "data" / "municipalities_preview.svg"

root = ET.parse(source).getroot()
lines = []
land = []

# Extract boundary and coastline coordinates
for element in root:
    tag = element.tag.split("}")[-1]

    if tag in ("polygon", "polyline"):
        values = [
            float(n) for n in re.findall(
                r"[-+]?(?:\d*\.\d+|\d+\.?\d*)",
                element.get("points", "")
            )
        ]

        coordinates = [
            (values[i], values[i + 1] - 147.84409)
            for i in range(0, len(values), 2)
        ]

        if tag == "polygon":
            land.append(Polygon(coordinates))
            coordinates.append(coordinates[0])

        lines.append(LineString(coordinates))

    elif tag == "path" and "fill:#fefee9" in element.get("style", ""):
        path = parse_path(element.get("d"))

        for subpath in path.continuous_subpaths():
            points = [
                segment.point(i / 8)
                for segment in subpath
                for i in range(8)
            ] + [subpath[-1].end]

            coordinates = [(p.real, p.imag) for p in points]

            land.append(Polygon(coordinates))
            lines.append(LineString(coordinates + [coordinates[0]]))

# Connect small gaps between boundaries
network = unary_union(lines)
network = unary_union([
    snap(line, network, 0.2)
    for line in lines
])

# Reconstruct enclosed land regions
land_mask = unary_union([p.buffer(0) for p in land])

regions = [
    polygon for polygon in polygonize(network)
    if land_mask.covers(polygon.representative_point())
]

regions.sort(key=lambda p: p.area, reverse=True)

# Create a colored SVG preview
svg = ET.Element("svg", {
    "xmlns": "http://www.w3.org/2000/svg",
    "width": root.get("width"),
    "height": root.get("height")
})

for i, polygon in enumerate(regions):
    rings = [polygon.exterior, *polygon.interiors]
    d = ""

    for ring in rings:
        points = " L ".join(
            f"{x:.4f},{y:.4f}" for x, y in ring.coords
        )
        d += f"M {points} Z "

    rgb = colorsys.hsv_to_rgb((i * 0.618034) % 1, 0.5, 0.9)
    color = "#{:02x}{:02x}{:02x}".format(
        *(int(c * 255) for c in rgb)
    )

    ET.SubElement(svg, "path", {
        "id": f"region_{i + 1}",
        "d": d,
        "fill": color,
        "fill-rule": "evenodd",
        "stroke": "#333333",
        "stroke-width": "0.5"
    })

ET.ElementTree(svg).write(output, encoding="utf-8")

print(f"Reconstructed regions: {len(regions)}")
print(f"Preview saved to: {output}")
