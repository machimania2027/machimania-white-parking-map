#!/usr/bin/env python3
"""Download, validate, and convert the official JARTIC Tokyo R13 source ZIP.

The October 2026 Tokyo archive contains 744 records of common regulation code 72:
740 ordinary time-limited parking zones and 4 elderly-driver-only zones.
The row-level prefecture-code field is anomalously "8" in all 744 records.
This script preserves that value and documents the anomaly rather than rewriting it.
Tokyo provenance is established from the official catalogue target R13 and its
Tokyo-specific source ZIP; all selected geometries are checked against the
observed Tokyo-area coordinate bounds.
"""
from __future__ import annotations

import csv
import io
import json
import sys
import urllib.request
import zipfile
from collections import Counter
from pathlib import Path

CATALOG_URL = "https://www.jartic.or.jp/d/opendata/opendata.json"
BASE_URL = "https://www.jartic.or.jp/d/opendata"
UA = {"User-Agent": "machimania-white-parking-map/1.0"}
PREF_ID = "R13"
PREF_NAME = "東京都"
CODE = "72"
GENERAL_NAME = "時間制限駐車区分（パーキング設置）"
SPECIAL_NAME = "高齢運転者等専用時間制限駐車区間"
# Bounds measured from all code-72 geometries in the official R13 archive.
TOKYO_BOUNDS = (139.30, 139.92, 35.50, 35.82)

csv.field_size_limit(sys.maxsize)


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=180) as response:
        return response.read()


def clean(row: dict, key: str) -> str:
    return (row.get(key) or "").strip()


def format_time(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return ""
    digits = "".join(ch for ch in value if ch.isdigit())
    if not digits:
        return value
    digits = digits.zfill(4)
    if len(digits) > 4:
        return value
    return digits[-4:-2] + ":" + digits[-2:]


def parse_coordinates(raw: str) -> list[list[float]]:
    coords = []
    for pair in (raw or "").split(";"):
        values = pair.strip().split()
        if len(values) < 2:
            continue
        lon, lat = float(values[0]), float(values[1])
        west, east, south, north = TOKYO_BOUNDS
        if not (west <= lon <= east and south <= lat <= north):
            raise ValueError(f"東京データ想定範囲外の座標: {lon}, {lat}")
        coords.append([lon, lat])
    return coords


def optional_int(value: str):
    value = (value or "").strip()
    if not value:
        return None
    try:
        return int(value)
    except ValueError:
        return value


def main():
    out = Path("out")
    out.mkdir(exist_ok=True)

    catalog = json.loads(fetch(CATALOG_URL).decode("utf-8"))
    entry = next(item for item in catalog if item.get("type") == "typeD")
    target = next(item for item in entry.get("targetList", []) if item.get("id") == PREF_ID)
    url = BASE_URL + target["link"]
    source_zip = fetch(url)
    (out / "jartic_tokyo_source.zip").write_bytes(source_zip)

    all_code72 = []
    names = Counter()
    pref_codes = Counter()
    selected = []
    with zipfile.ZipFile(io.BytesIO(source_zip)) as archive:
        csv_names = [n for n in archive.namelist() if n.lower().endswith(".csv")]
        if len(csv_names) != 1:
            raise RuntimeError(f"想定外のCSV数です: {csv_names}")
        with archive.open(csv_names[0]) as raw:
            stream = io.TextIOWrapper(raw, encoding="cp932", newline="")
            reader = csv.DictReader(stream)
            required = {
                "都道府県コード", "共通規制種別コード", "県別規制種別名称",
                "規制場所の経度緯度", "点・線・面コード",
            }
            missing = required - set(reader.fieldnames or [])
            if missing:
                raise RuntimeError("必須列がありません: " + ", ".join(sorted(missing)))
            for row in reader:
                if clean(row, "共通規制種別コード") != CODE:
                    continue
                all_code72.append(row)
                kind = clean(row, "県別規制種別名称")
                names[kind] += 1
                pref_codes[clean(row, "都道府県コード")] += 1
                if kind == GENERAL_NAME:
                    selected.append(row)

    if len(all_code72) != 744:
        raise RuntimeError(f"code72 件数が想定と異なります: {len(all_code72)} (expected 744)")
    if len(selected) != 740:
        raise RuntimeError(f"通常のパーキング設置区間が740件ではありません: {len(selected)}")
    if names != Counter({GENERAL_NAME: 740, SPECIAL_NAME: 4}):
        raise RuntimeError(f"code72 の区分構成が想定と異なります: {dict(names)}")
    if pref_codes != Counter({"8": 744}):
        raise RuntimeError(f"元データの都道府県コード異常値が変化しています: {dict(pref_codes)}")

    features = []
    all_lons, all_lats = [], []
    for index, row in enumerate(selected, start=1):
        coords = parse_coordinates(clean(row, "規制場所の経度緯度"))
        if len(coords) != 2:
            raise RuntimeError(f"区間 {index} の座標点数が2点ではありません: {len(coords)}")
        for lon, lat in coords:
            all_lons.append(lon)
            all_lats.append(lat)

        hours = []
        for slot in range(1, 6):
            start = format_time(clean(row, f"規制時間{slot}_開始"))
            end = format_time(clean(row, f"規制時間{slot}_終了"))
            if start or end:
                hours.append({"start": start, "end": end})
        route = clean(row, "路線名(代表)")
        crossing = clean(row, "交差点名称(踏切名含む)")
        via = clean(row, "経由地点または規制区域")
        name = crossing or route or via or f"時間制限駐車区間 {index}"
        props = {
            "id": index,
            "name": name,
            "restriction_type": GENERAL_NAME,
            "road_name": route,
            "crossing": crossing,
            "area": via,
            "start_point": clean(row, "規制場所始点"),
            "end_point": clean(row, "規制場所終点"),
            "hours": hours,
            "has_hours": bool(hours),
            "weekday_code": clean(row, "規制曜日コード1"),
            "target_period_start": clean(row, "対象期間1_開始"),
            "target_period_end": clean(row, "対象期間1_終了"),
            "parking_spaces": optional_int(clean(row, "駐車可台数")),
            "parking_method_code": clean(row, "駐車方法コード"),
            "parking_meter_count": optional_int(clean(row, "パーキングメーター基数")),
            "parking_ticket_machine_count": optional_int(clean(row, "パーキングチケット発給設備基数")),
            "source_common_regulation_code": CODE,
            "source_record_prefecture_code": "8",
            "source_catalog_target_id": PREF_ID,
            "source_catalog_target_name": PREF_NAME,
            "source_data_updated": clean(row, "データ更新日"),
            "source_decision_number": clean(row, "意思決定番号"),
        }
        features.append({
            "type": "Feature",
            "geometry": {"type": "LineString", "coordinates": coords},
            "properties": props,
        })

    metadata = {
        "source": "JARTIC 交通規制情報（公式カタログ typeD・東京都 R13 ZIP）",
        "target_month": entry.get("targetMonth"),
        "published": entry.get("releaseDay"),
        "download_url": url,
        "verified_prefecture_code": "13",
        "source_catalog_target_id": PREF_ID,
        "source_catalog_target_name": PREF_NAME,
        "common_regulation_code": CODE,
        "source_record_count_code72": len(all_code72),
        "selected_general_zone_count": len(features),
        "excluded_special_zone_count": names[SPECIAL_NAME],
        "source_record_prefecture_code_anomaly": "8",
        "source_record_prefecture_code_note": (
            "公式の東京都 R13 ZIP内のcode72全744行で、都道府県コード欄が8。"
            "原値を改変せず保持。東京都の特定は公式カタログのR13 ZIPに基づく。"
        ),
        "coordinate_bounds": {
            "west": min(all_lons), "east": max(all_lons),
            "south": min(all_lats), "north": max(all_lats),
        },
        "note": (
            "通常の時間制限駐車区分のみを収録。高齢運転者等専用4区間は一般利用者向け表示から除外。"
            "現地標識・機器表示が優先。満空情報ではありません。"
        ),
    }
    report = {
        "metadata": metadata,
        "code72_type_counts": dict(names),
        "code72_prefecture_field_counts": dict(pref_codes),
        "selected_feature_count": len(features),
        "geometry_type_counts": {"LineString": len(features)},
        "coordinate_point_count": sum(len(f["geometry"]["coordinates"]) for f in features),
        "csv_member": csv_names[0],
    }
    (out / "jartic_tokyo_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (out / "tokyo_white_parking.geojson").write_text(
        json.dumps(
            {"type": "FeatureCollection", "metadata": metadata, "features": features},
            ensure_ascii=False, separators=(",", ":")
        ),
        encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
