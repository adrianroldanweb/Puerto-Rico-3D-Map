
from pathlib import Path
import xml.etree.ElementTree as ET
from collections import Counter


# Locate the working SVG
project_dir = Path(__file__).resolve().parent.parent
svg_file = project_dir / "data" / "puerto_rico_working.svg"

# Read the SVG structure
root = ET.parse(svg_file).getroot()

# Count each type of SVG element
elements = Counter(
    element.tag.split("}")[-1]
    for element in root.iter()
)

print("SVG elements:")
for name, count in elements.items():
    print(f"{name}: {count}")
