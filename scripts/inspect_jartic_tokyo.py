#!/usr/bin/env python3
"""Download and inspect the official JARTIC Tokyo (R13) regulation ZIP."""
from __future__ import annotations

import csv
import io
import json
import sys
import urllib.request
import zipfile
from pathlib import Path

CATALOG_URL = "https://www.jartic.or.jp/d/opendata/opendata.json"
BASE_URL = "https://www.jartic.or.jp/d/opendata"
UA = {"User-Agent": "machimania-white-parking-map/1.0"}
TARGET_CODE = "72"
PREF_CODE = "13"

csv.field_size_limit(sys.maxsize)


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=180) as response:
        return response.read()


def parse_geometry(raw: str):
    """Convert JARTIC's lon lat;lon lat/segment format to GeoJSON geometry."""
    segments = []
    for segment_text in (raw or "").split("/"):
        coords = []
        for pair in segment_text.split(";"):
            values = pair.strip().split()
            if len(values) < 2:
                continue
            try:
                lon, lat = float(values[0]), float(values[1])
            except ValueError:
                continue
            if not (-180 <= lon <= 180 and -90 <= lat <= 90):
                continue
            coords.append([lon, lat])
        if coords:
            segments.append(coords)
    if not segments:
        return None
    if len(segments) > 1:
        return {"type": "MultiLineString", "coordinates": segments}
    if len(segments[0]) == 1:
        return {"type": "Point", "coordinates": segments[0][0]}
    return {"type": "LineString", "coordinates": segments[0]}


def main():
    out = Path("out")
    out.mkdir(exist_ok=True)
    catalog = json.loads(fetch(CATALOG_URL).decode("utf-8"))
    entry = next(item for item in catalog if item.get("type") == "typeD")
    targets = entry.get("targetList", [])
    tokyo = next(item for item in targets if item.get("id") == "R13")
    url = BASE_URL + tokyo["link"]
    source_zip = fetch(url)
    (out / "jartic_tokyo_source.zip").write_bytes(source_zip)

    features = []
    pref_codes = set()
    code72_count = 0
    name_match_count = 0
    valid_geometry_count = 0
    invalid_geometry_count = 0
    row_count = 0
    code_counts = {}

    with zipfile.ZipFile(io.BytesIO(source_zip)) as archive:
        csv_names = [name for name in archive.namelist() if name.lower().endswith(".csv")]
        if not csv_names:
            raise RuntimeError("東京都ZIP内にCSVファイルがありません。")
        for name in csv_names:
            with archive.open(name) as raw_file:
                text_file = io.TextIOWrapper(raw_file, encoding="cp932", newline="")
                reader = csv.DictReader(text_file)
                required = {"都道府県コード", "共通規制種別コード", "県別規制種別名称", "規制場所の経度緯度"}
                missing = required - set(reader.fieldnames or [])
                if missing:
                    raise RuntimeError("必須列が見つかりません: " + ", ".join(sorted(missing)))
                for row in reader:
                    row_count += 1
                    pref = (row.get("都道府県コード") or "").strip()
                    code = (row.get("共通規制種別コード") or "").strip()
                    kind = (row.get("県別規制種別名称") or "").strip()
                    if pref:
                        pref_codes.add(pref)
                    if code:
                        code_counts[code] = code_counts.get(code, 0) + 1
                    if "時間制限駐車" in kind:
                        name_match_count += 1
                    if code != TARGET_CODE:
                        continue
                    code72_count += 1
                    if pref != PREF_CODE:
                        continue
                    geom = parse_geometry(row.get("規制場所の経度緯度", ""))
                    if geom is None:
                        invalid_geometry_count += 1
                        continue
                    valid_geometry_count += 1
                    hours = []
                    for n in range(1, 9):
                        start = (row.get(f"規制時間{n}_開始") or "").strip()
                        end = (row.get(f"規制時間{n}_終了") or "").strip()
                        if start or end:
                            hours.append({"start": start, "end": end})
                    props = {
                        "name": kind or "時間制限駐車区間",
                        "restriction_type": kind or "時間制限駐車区間",
                        "common_regulation_code": code,
                        "source_record_prefecture_code": pref,
                        "police_station_code": (row.get("警察署コード") or "").strip(),
                        "decision_number": (row.get("意思決定番号") or "").strip(),
                        "hours": hours,
                        "data_updated": (row.get("データ更新日") or "").strip(),
                    }
                    features.append({"type": "Feature", "geometry": geom, "properties": props})

    metadata = {
        "source": "JARTIC 交通規制情報（公式カタログ・東京都 R13 ZIP）",
        "target_month": entry.get("targetMonth"),
        "published": entry.get("releaseDay"),
        "download_url": url,
        "verified_prefecture_code": PREF_CODE,
        "common_regulation_code": TARGET_CODE,
        "source_record_count_code72": code72_count,
        "valid_feature_count": len(features),
        "name_match_count": name_match_count,
        "source_prefecture_codes": sorted(pref_codes),
        "note": "元ZIPを直接確認。駐車可否・空き状況は現地標識等が優先。",
    }
    report = {
        "metadata": metadata,
        "rows_total": row_count,
        "code_counts": code_counts,
        "valid_geometry_count": valid_geometry_count,
        "invalid_geometry_count": invalid_geometry_count,
        "csv_members": csv_names,
    }
    (out / "jartic_tokyo_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out / "tokyo_white_parking.geojson").write_text(
        json.dumps({"type": "FeatureCollection", "metadata": metadata, "features": features},
                   ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
