from pathlib import Path
from xml.etree import ElementTree as ET
import json
import unicodedata
from svgpathtools import parse_path
from shapely.geometry import Polygon, Point
from scipy.optimize import linear_sum_assignment
import colorsys
import re

DATA = Path(__file__).resolve().parents[1] / 'data'
source = ET.parse(DATA / 'puerto_rico_working.svg').getroot()
preview = ET.parse(DATA / 'municipalities_preview.svg').getroot()

regions = []
for element in preview.iter():
    if element.tag.split('}')[-1] != 'path':
        continue
    d = element.get('d')
    rings = []
    for subpath in parse_path(d).continuous_subpaths():
        points = [(s.start.real, s.start.imag) for s in subpath]
        points.append((subpath[-1].end.real, subpath[-1].end.imag))
        if len(set(points)) >= 3:
            rings.append(points)
    if not rings:
        continue
    geometry = Polygon(rings[0], rings[1:])
    if not geometry.is_valid:
        geometry = geometry.buffer(0)
    if geometry.area >= 0.01:
        regions.append((geometry, d))

labels = {}
for element in source.iter():
    if element.tag.split('}')[-1] != 'text':
        continue
    spans = list(element)
    words = [''.join(s.itertext()).strip() for s in spans]
    name = ' '.join(words).replace('Barran- quitas', 'Barranquitas').replace('Rio Grande', 'Río Grande')
    if name.startswith('Isla') or name in labels:
        continue
    style = element.get('style', '')
    size = float(re.search(r'font-size:([0-9.]+)', style).group(1))
    x = float(element.get('x'))
    y = sum(float(s.get('y', element.get('y'))) for s in spans)/len(spans) - size * 0.35
    if 'text-align:start' in style:
        x += max(map(len, words)) * size * 0.25
    transform = element.get('transform', '')
    if transform.startswith('matrix'):
        a,b,c,d,e,f = map(float, transform[7:-1].split(','))
        x,y = a*x+c*y+e,b*x+d*y+f
    labels[name] = Point(x,y)

for name, xy in {
    'Culebra': (1025,120), 'Vieques': (969,198),
    'Hormigueros': (336,193), 'Quebradillas': (407,72),
    'Barceloneta': (545,70), 'Dorado': (651,74),
    'Cataño': (702,73), 'Arroyo': (735,247),
}.items():
    labels[name] = Point(*xy)

main = [i for i,(g,_) in enumerate(regions) if g.area > 50 and g.centroid.x > 200]
names = list(labels)
print('Municipality names:', len(names))
print('Main shapes:', len(main))
if len(names) != 78 or len(main) != 78:
    raise ValueError('Expected 78 names and 78 main shapes.')

cost = [[10*regions[i][0].distance(labels[name]) + 0.15*regions[i][0].centroid.distance(labels[name])
         for i in main] for name in names]
rows, cols = linear_sum_assignment(cost)
assigned = {main[j]: names[k] for k,j in zip(rows,cols)}

def slug(name):
    return unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower().replace(" ", "_")

colors = {}
for n, name in enumerate(sorted(names)):
    rgb = colorsys.hsv_to_rgb((n * 0.618034) % 1, 0.45, 0.9)
    colors[name] = "#%02x%02x%02x" % tuple(round(c * 255) for c in rgb)

attrs = {k: preview.attrib[k] for k in ("width", "height", "viewBox") if k in preview.attrib}
root = ET.Element("svg", {"xmlns": "http://www.w3.org/2000/svg", **attrs})
objects = {}
for i, (g, d) in enumerate(regions):
    x, y = g.centroid.x, g.centroid.y
    if i in assigned:
        name = assigned[i]
        group = name
        object_id = "mun_" + slug(name)
    else:
        nearest = min(main, key=lambda j: g.distance(regions[j][0]))
        candidate = assigned[nearest]
        
        if candidate in ("Culebra", "Ceiba"):
            name, group = candidate, candidate
            object_id = f"mun_{slug(candidate)}_cay_{i+1}"
        else:
            group = None
            if x < 100:
                name = "Mona" if g.area > 100 else "Monito"
                candidate = "Mayagüez"
            elif x < 250:
                name, candidate = "Desecheo", "Mayagüez"
            elif 500 < x < 600 and y > 280:
                name, candidate = "Caja de Muertos", "Ponce"
            else:
                name = f"Cay {i+1}"
            object_id = "decor_" + slug(name)
    if object_id in objects:
        raise ValueError(f"Duplicate object: {object_id}")
    objects[object_id] = {"name": name, "game_group": group,
                          "selectable": group is not None,
                          "municipality": group if group is not None else candidate}
    ET.SubElement(root, "path", {
        "id": object_id, "d": d,
        "fill": colors[group] if group else "#ffffff",
        "fill-rule": "evenodd", "stroke": "#444",
        "stroke-width": "0.3",
        "data-selectable": str(group is not None).lower(),
        "data-game-group": group or ""
    })

ET.ElementTree(root).write(DATA / "municipalities_grouped.svg",
                           encoding="utf-8", xml_declaration=True)
for i, name in assigned.items():
    point = regions[i][0].representative_point()
    ET.SubElement(root, "text", {
        "x": str(point.x), "y": str(point.y), "font-size": "6",
        "text-anchor": "middle", "dominant-baseline": "middle",
        "fill": "#111"
    }).text = name
ET.ElementTree(root).write(DATA / "municipalities_labeled.svg",
                           encoding="utf-8", xml_declaration=True)

(DATA / "municipality_objects.json").write_text(
    json.dumps(objects, ensure_ascii=False, indent=2),
    encoding="utf-8"
)
print("Playable municipalities:", len({v["game_group"] for v in objects.values() if v["selectable"]}))
print("Playable objects:", sum(v["selectable"] for v in objects.values()))
print("Decorative objects:", sum(not v["selectable"] for v in objects.values()))
print("Total map objects:", len(objects))
