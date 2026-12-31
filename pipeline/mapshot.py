"""Satellite pictures for a reel's map opening, one per zoom step, centred on a place.

python -m pipeline.mapshot NAME LAT LON      writes output/map_NAME/z05.jpg ... z14.jpg and map.json
The pictures are Sentinel-2 cloudless 2016 by EOX (CC BY 4.0). Whoever shows them must show CREDIT on screen or in the caption."""
import io, json, math, sys, time
import requests
from PIL import Image
from . import config

BASE = "https://tiles.maps.eox.at/wmts/1.0.0"
LAYER = "s2cloudless_3857"                          # the 2016 layer; the later years may not be used on a page that earns money
CREDIT = "Sentinel-2 cloudless by EOX (s2maps.eu), contains modified Copernicus Sentinel data 2016 & 2017"
SIZE, STEPS = (1280, 2176), range(4, 15)


def shot(z, lat, lon, get):
    """SIZE pixels around the place at zoom z, stitched from 256 pixel tiles."""
    n = 256 * 2 ** z
    px, s = (lon + 180) / 360 * n, math.sin(math.radians(lat))
    py = (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n
    left, top = int(px - SIZE[0] / 2), int(py - SIZE[1] / 2)
    out = Image.new("RGB", SIZE)
    for ty in range(top // 256, (top + SIZE[1]) // 256 + 1):
        for tx in range(left // 256, (left + SIZE[0]) // 256 + 1):
            if 0 <= ty < 2 ** z:
                raw = get(f"{BASE}/{LAYER}/default/g/{z}/{ty}/{tx % 2 ** z}.jpg")
                out.paste(Image.open(io.BytesIO(raw)).convert("RGB"), (tx * 256 - left, ty * 256 - top))
    return out


def main(name, lat, lon):
    web = requests.Session()
    web.headers["User-Agent"] = "map-opening/1.0"

    def get(url):
        for wait in (1, 4, 10):
            r = web.get(url, timeout=40)
            if r.ok:
                return r.content
            time.sleep(wait)
        raise RuntimeError(f"map picture refused ({r.status_code}): {url}")

    caps = get(f"{BASE}/WMTSCapabilities.xml").decode("utf-8", "ignore")
    at = caps.find(f"<ows:Identifier>{LAYER}</ows:Identifier>")
    print("[map]", " ".join(caps[max(0, at - 900):at + 60].split()), flush=True)
    folder = config.OUT / f"map_{name}"
    folder.mkdir(parents=True, exist_ok=True)
    for z in STEPS:
        shot(z, lat, lon, get).save(folder / f"z{z:02d}.jpg", quality=93)
        print(f"[map] zoom {z} saved", flush=True)
    (folder / "map.json").write_text(json.dumps({"lat": lat, "lon": lon, "size": SIZE, "credit": CREDIT}))


if __name__ == "__main__":
    main(sys.argv[1], float(sys.argv[2]), float(sys.argv[3]))
