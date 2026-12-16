"""
Builds the example file with Collections for the demo, as proposed in
https://github.com/radiantearth/stac-geoparquet-spec/pull/52 (state of 2026-12-16).

The Collections are the original ones with two changes: an asset with the role
`collection-mirror` that points to the stac-geoparquet file with Items of the demo,
and no `items` links (they lead to the APIs of the providers).

python demo/build_collections.py public/examples/collections.parquet
"""
import json
import struct
import sys
import urllib.request
from datetime import datetime

import pyarrow as pa
import pyarrow.parquet as pq

SOURCES = [
    (
        "https://stac.digitalearthpacific.org/collections/dep_s2_agc",
        "https://dep-public-data.s3.us-west-2.amazonaws.com/dep_s2_agc/0-1-5/dep_s2_agc_0-1-5_items.parquet",
    ),
    (
        "https://planetarycomputer.microsoft.com/api/stac/v1/collections/naip",
        "https://raw.githubusercontent.com/developmentseed/labs-375-stac-geoparquet-backend/refs/heads/main/data/naip.parquet",
    ),
    (
        "https://cmr.earthdata.nasa.gov/stac/LPCLOUD/collections/HLSL30_2.0",
        "https://nasa-maap-data-store.s3.us-west-2.amazonaws.com/file-staging/nasa-map/hls-stac-geoparquet-archive/v2/HLSL30_2.0/year=2025/month=5/HLSL30_2.0-2025-5.parquet",
    ),
    (
        "https://planetarycomputer.microsoft.com/api/stac/v1/collections/sentinel-2-l2a",
        "https://data.source.coop/developmentseed/stac-geoparquet/sentinel-2-layout-benchmark-2023-2024-dd27913/H/year=2024/month=01/sentinel-2-l2a-2024-01.parquet",
    ),
    (
        "https://planetarycomputer.microsoft.com/api/stac/v1/collections/landsat-c2-l2",
        "https://data.source.coop/cholmes/stac-geoparquet-public/slim/landsat-stac.parquet",
    ),
]

# Columns of Collections in the proposal, all other fields go into "content"
PROMOTED = {
    "type", "stac_version", "stac_extensions", "id", "title", "description", "links", "keywords",
    "license", "providers", "summaries", "assets", "item_assets",
}

LINK = pa.struct([("href", pa.string()), ("rel", pa.string()), ("type", pa.string()), ("title", pa.string())])
PROVIDER = pa.struct([("name", pa.string()), ("description", pa.string()), ("roles", pa.list_(pa.string())), ("url", pa.string())])
ASSET_FIELDS = [("href", pa.string()), ("title", pa.string()), ("description", pa.string()), ("type", pa.string()), ("roles", pa.list_(pa.string()))]
ITEM_ASSET = pa.struct(ASSET_FIELDS[1:])


def fetch(url):
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as res:
        return json.load(res)


def polygon(minx, miny, maxx, maxy):
    ring = [(minx, miny), (maxx, miny), (maxx, maxy), (minx, maxy), (minx, miny)]
    return struct.pack("<BII", 1, 3, 1) + struct.pack("<I", len(ring)) + b"".join(struct.pack("<dd", x, y) for x, y in ring)


def bbox_wkb(bbox):
    minx, miny, maxx, maxy = bbox[0], bbox[1], bbox[-3 if len(bbox) == 6 else 2], bbox[-2 if len(bbox) == 6 else 3]
    if minx <= maxx:
        return polygon(minx, miny, maxx, maxy)
    # Crosses the antimeridian (RFC 7946, 5.2): cut into two parts
    return struct.pack("<BII", 1, 6, 2) + polygon(minx, miny, 180, maxy) + polygon(-180, miny, maxx, maxy)


def timestamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")) if value else None


def pick(obj, fields):
    names = [f.name for f in fields] if isinstance(fields, pa.StructType) else [name for name, _ in fields]
    return {name: obj.get(name) for name in names} if isinstance(obj, dict) else None


def main(target):
    rows = []
    for url, items_href in SOURCES:
        c = fetch(url)
        if not any(link.get("rel") == "self" for link in c.get("links", [])):
            c.setdefault("links", []).append({"rel": "self", "href": url, "type": "application/json"})
        # The items links lead to the APIs of the providers, the demo shows the items from stac-geoparquet instead
        c["links"] = [link for link in c.get("links", []) if link.get("rel") != "items"]
        c.setdefault("assets", {})["stac-geoparquet-items"] = {
            "href": items_href,
            "title": "Items (stac-geoparquet)",
            "type": "application/vnd.apache.parquet",
            "roles": ["collection-mirror"],
        }
        rows.append(c)

    asset_keys = sorted({key for c in rows for key in c.get("assets", {})})
    asset_type = pa.struct([(key, pa.struct(ASSET_FIELDS)) for key in asset_keys])
    schema = pa.schema([
        ("type", pa.string()),
        ("stac_version", pa.string()),
        ("stac_extensions", pa.list_(pa.string())),
        ("id", pa.string()),
        ("title", pa.string()),
        ("description", pa.string()),
        ("links", pa.list_(LINK)),
        ("keywords", pa.list_(pa.string())),
        ("license", pa.string()),
        ("providers", pa.list_(PROVIDER)),
        ("geometry", pa.binary()),
        ("bbox", pa.struct([("xmin", pa.float64()), ("ymin", pa.float64()), ("xmax", pa.float64()), ("ymax", pa.float64())])),
        ("start_datetime", pa.timestamp("ms", tz="UTC")),
        ("end_datetime", pa.timestamp("ms", tz="UTC")),
        ("summaries", pa.map_(pa.string(), pa.json_(pa.string()))),
        ("assets", asset_type),
        ("item_assets", pa.map_(pa.string(), ITEM_ASSET)),
        ("content", pa.json_(pa.string())),
    ])

    data = {name: [] for name in schema.names}
    for c in rows:
        bbox = c["extent"]["spatial"]["bbox"][0]
        interval = c["extent"]["temporal"]["interval"][0]
        data["type"].append(c.get("type"))
        data["stac_version"].append(c.get("stac_version"))
        data["stac_extensions"].append(c.get("stac_extensions", []))
        data["id"].append(c["id"])
        data["title"].append(c.get("title"))
        data["description"].append(c.get("description"))
        data["links"].append([pick(link, LINK) for link in c.get("links", [])])
        data["keywords"].append(c.get("keywords"))
        data["license"].append(c.get("license"))
        data["providers"].append([pick(p, PROVIDER) for p in c.get("providers", [])] or None)
        data["geometry"].append(bbox_wkb(bbox))
        data["bbox"].append({"xmin": bbox[0], "ymin": bbox[1], "xmax": bbox[2], "ymax": bbox[3]})
        data["start_datetime"].append(timestamp(interval[0]))
        data["end_datetime"].append(timestamp(interval[1]))
        summaries = c.get("summaries")
        data["summaries"].append([(k, json.dumps(v)) for k, v in summaries.items()] if summaries else None)
        assets = c.get("assets", {})
        data["assets"].append({key: pick(assets.get(key), ASSET_FIELDS) for key in asset_keys})
        item_assets = c.get("item_assets")
        data["item_assets"].append([(k, pick(v, ASSET_FIELDS[1:])) for k, v in item_assets.items()] if item_assets else None)
        data["content"].append(json.dumps({k: v for k, v in c.items() if k not in PROMOTED}))

    # JSON (arrow.json extension type) can't be built from Python values directly, only from strings
    json_type = pa.json_(pa.string())
    plain = pa.schema([
        pa.field(f.name, pa.map_(pa.string(), pa.string()) if f.name == "summaries" else (pa.string() if f.name == "content" else f.type))
        for f in schema
    ])
    table = pa.table(data, schema=plain)
    content = pa.ExtensionArray.from_storage(json_type, table.column("content").combine_chunks())
    s = table.column("summaries").combine_chunks()
    summaries = pa.MapArray.from_arrays(s.offsets, s.keys, pa.ExtensionArray.from_storage(json_type, s.items), mask=s.is_null())
    table = table.set_column(table.schema.get_field_index("content"), schema.field("content"), content)
    table = table.set_column(table.schema.get_field_index("summaries"), schema.field("summaries"), summaries)
    geo = {
        "version": "1.1.0",
        "primary_column": "geometry",
        "columns": {"geometry": {
            "encoding": "WKB",
            "geometry_types": ["Polygon"],
            "covering": {"bbox": {"xmin": ["bbox", "xmin"], "ymin": ["bbox", "ymin"], "xmax": ["bbox", "xmax"], "ymax": ["bbox", "ymax"]}},
        }},
    }
    table = table.replace_schema_metadata({"geo": json.dumps(geo), "stac-geoparquet": json.dumps({"version": "1.1.0"})})
    pq.write_table(table, target, compression="zstd")
    print(f"{target}: {len(rows)} collections, {len(asset_keys)} asset keys")


if __name__ == "__main__":
    main(sys.argv[1])
