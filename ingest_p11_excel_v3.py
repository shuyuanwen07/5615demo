# ingest_p11_excel_v3.py

import argparse
import os
import json
from datetime import datetime, timezone as dt_timezone
from zoneinfo import ZoneInfo

import pandas as pd
from dotenv import load_dotenv

load_dotenv()

# -------------------------------
# 基础配置/常量
# -------------------------------

FIELDS = [
    "role", "name", "email", "country", "region",
    "track", "year_level", "timezone", "tz_name", "interests"
]

# 只这几个是“区域 Track”，其他一律进 GLOBAL（在 Flask 端再按 track 分桶）
AUS_TRACK_STATES = {"NSW": "AUS-NSW", "QLD": "AUS-QLD", "VIC": "AUS-VIC", "WA": "AUS-WA"}

# 列名匹配工具：无论大小写/空格
def pick_column(df, *cands):
    cols = {str(c).strip(): c for c in df.columns}
    for want in cands:
        w = want.lower()
        for k, v in cols.items():
            if k.lower().startswith(w):
                return v
    return None

# 规范化（消除大小写和别称）
REGION_NORMALIZE = {
    # AU states and territories
    "new south wales": "NSW", "nsw": "NSW",
    "queensland": "QLD", "qld": "QLD",
    "victoria": "VIC", "vic": "VIC",
    "western australia": "WA", "wa": "WA",
    "south australia": "SA", "sa": "SA",
    "tasmania": "TAS", "tas": "TAS",
    "australian capital territory": "ACT", "act": "ACT",
    "northern territory": "NT", "nt": "NT",
}

COUNTRY_NORMALIZE = {
    "australia": "Australia", "aus": "Australia", "au": "Australia",
    "brazil": "Brazil", "bra": "Brazil", "br": "Brazil", "brasil": "Brazil",
    "china": "China", "cn": "China",
    "hong kong": "Hong Kong", "hk": "Hong Kong",
    "taiwan": "Taiwan",
    "japan": "Japan",
    "south korea": "South Korea", "korea": "South Korea", "kr": "South Korea",
    "singapore": "Singapore",
    "malaysia": "Malaysia",
    "indonesia": "Indonesia",
    "india": "India",
    "vietnam": "Vietnam",
    "thailand": "Thailand",
    "philippines": "Philippines",
    "new zealand": "New Zealand", "nz": "New Zealand",
    "united kingdom": "United Kingdom", "uk": "United Kingdom",
    "ireland": "Ireland",
    "france": "France",
    "germany": "Germany",
    "spain": "Spain",
    "italy": "Italy",
    "netherlands": "Netherlands",
    "sweden": "Sweden",
    "norway": "Norway",
    "denmark": "Denmark",
    "finland": "Finland",
    "poland": "Poland",
    "portugal": "Portugal",
    "greece": "Greece",
    "united states": "United States", "usa": "United States", "us": "United States",
    "canada": "Canada",
    "mexico": "Mexico",
    "argentina": "Argentina",
    "chile": "Chile",
    "peru": "Peru",
    "colombia": "Colombia",
}

def norm_text(x: str) -> str:
    return str(x or "").strip().lower()

def normalize_region(region: str) -> str:
    return REGION_NORMALIZE.get(norm_text(region), str(region or "").strip())

def normalize_country(country: str) -> str:
    return COUNTRY_NORMALIZE.get(norm_text(country), str(country or "").strip())

# IANA 时区映射（国家/地区 → 默认 tz）
# AU 用州细分；其他国家给一个合理的默认
DEFAULT_TZ_BY_COUNTRY = {
    "Australia": "Australia/Sydney",     # 具体州会覆盖
    "Brazil": "America/Sao_Paulo",
    "China": "Asia/Shanghai",
    "Hong Kong": "Asia/Hong_Kong",
    "Taiwan": "Asia/Taipei",
    "Japan": "Asia/Tokyo",
    "South Korea": "Asia/Seoul",
    "Singapore": "Asia/Singapore",
    "Malaysia": "Asia/Kuala_Lumpur",
    "Indonesia": "Asia/Jakarta",         # 可细分到 Surabaya/Bali
    "India": "Asia/Kolkata",
    "Vietnam": "Asia/Ho_Chi_Minh",
    "Thailand": "Asia/Bangkok",
    "Philippines": "Asia/Manila",
    "New Zealand": "Pacific/Auckland",
    "United Kingdom": "Europe/London",
    "Ireland": "Europe/Dublin",
    "France": "Europe/Paris",
    "Germany": "Europe/Berlin",
    "Spain": "Europe/Madrid",
    "Italy": "Europe/Rome",
    "Netherlands": "Europe/Amsterdam",
    "Sweden": "Europe/Stockholm",
    "Norway": "Europe/Oslo",
    "Denmark": "Europe/Copenhagen",
    "Finland": "Europe/Helsinki",
    "Poland": "Europe/Warsaw",
    "Portugal": "Europe/Lisbon",
    "Greece": "Europe/Athens",
    "United States": "America/New_York",  # 如需分州可扩展
    "Canada": "America/Toronto",
    "Mexico": "America/Mexico_City",
    "Argentina": "America/Argentina/Buenos_Aires",
    "Chile": "America/Santiago",
    "Peru": "America/Lima",
    "Colombia": "America/Bogota",
}

# Australia 各州/领地 → IANA 时区
AU_TZ_BY_STATE = {
    "NSW": "Australia/Sydney",
    "VIC": "Australia/Melbourne",
    "QLD": "Australia/Brisbane",  # 无 DST
    "WA":  "Australia/Perth",
    "SA":  "Australia/Adelaide",
    "NT":  "Australia/Darwin",
    "TAS": "Australia/Hobart",
    "ACT": "Australia/Sydney",
}
##test
def current_utc_offset_hours(tz_name: str) -> float | None:
    """返回当前日期在指定 IANA 时区的 UTC 偏移（小时，可为 9.5/10/11 等）。"""
    try:
        now = datetime.now(ZoneInfo(tz_name))
        offset = now.utcoffset()
        if offset is None:
            return None
        return round(offset.total_seconds() / 3600, 2)
    except Exception:
        return None

from world_timezone_index import country_default_timezone

def derive_timezone(country: str | None, region: str | None):
    if not country:
        return None, None
    info = country_default_timezone(country, region)
    return info.default_offset_hours, info.default_zone

def to_track(country: str | None, region: str | None) -> str | None:
    """将国家/州映射到 Track 名称（仅 AUS 四州 + BRA），其余留空（前端会归 GLOBAL）。"""
    c = (country or "").strip().lower()
    r = (region or "").strip().upper()
    if c in ("australia", "aus", "au"):
        if r in AUS_TRACK_STATES:
            return AUS_TRACK_STATES[r]
        return None  # 其他州（SA/NT/TAS/ACT）不在 Track 列表里 → 交给前端 GLOBAL
    if c in ("brazil", "bra", "br", "brasil"):
        return "BRA"
    return None

def split_interests(val):
    if val is None or str(val).strip() == "":
        return []
    s = str(val).replace("；", ";")
    parts = []
    for piece in s.split(","):
        parts.extend([x.strip() for x in piece.split(";")])
    # 去重（不区分大小写），保持顺序
    seen = set()
    out = []
    for p in parts:
        if p and p.lower() not in seen:
            seen.add(p.lower()); out.append(p)
    return out

def to_int_or_none(v):
    if v is None or str(v).strip() == "":
        return None
    try:
        return int(v)
    except Exception:
        try:
            return int(float(v))
        except Exception:
            return None

# -------------------------------
# 具体加载函数
# -------------------------------

def load_students(df: pd.DataFrame):
    col_fn   = pick_column(df, "First Name")
    col_ln   = pick_column(df, "Last Name")
    col_mail = pick_column(df, "Email")
    col_year = pick_column(df, "Year Level")
    col_country = pick_column(df, "Country")
    col_region  = pick_column(df, "Region") or pick_column(df, "State")
    col_interest_new = pick_column(df, "Area(s) of Interest")
    col_interest_old = pick_column(df, "Area(s) of interest (old)")

    records = []
    for _, row in df.iterrows():
        first = str(row.get(col_fn) or "").strip()
        last  = str(row.get(col_ln) or "").strip()
        name  = (" ".join([first, last])).strip()
        email = str(row.get(col_mail) or "").strip()

        country = normalize_country(str(row.get(col_country) or "").strip())
        region  = normalize_region(str(row.get(col_region) or "").strip())

        year = to_int_or_none(row.get(col_year))
        interests = split_interests(row.get(col_interest_new) or row.get(col_interest_old))

        tz_hours, tz_name = derive_timezone(country, region)

        rec = {
            "role": "student",
            "name": name or (email.split("@")[0] if email else None),
            "email": email or None,
            "country": country or None,
            "region": region or None,
            "track": to_track(country, region),  # 只有 AUS 四州和 BRA 会返回非空
            "year_level": year,
            "timezone": tz_hours,
            "tz_name": tz_name,
            "interests": interests,
        }
        records.append(rec)
    return records

def load_mentors(df: pd.DataFrame):
    col_fn   = pick_column(df, "First Name")
    col_ln   = pick_column(df, "Last Name")
    col_mail = pick_column(df, "Email")
    col_country = pick_column(df, "Country")
    col_region  = pick_column(df, "Region") or pick_column(df, "State")
    # 兼容多种写法（含 *）
    col_interest = (
        pick_column(df, "Area of Interest *") or
        pick_column(df, "Area of Interest") or
        pick_column(df, "Area of Interests") or
        pick_column(df, "Area(s) of Interest") or
        pick_column(df, "Area(s) of interest") or
        pick_column(df, "Interests")
    )

    records = []
    for _, row in df.iterrows():
        first = str(row.get(col_fn) or "").strip()
        last  = str(row.get(col_ln) or "").strip()
        name  = (" ".join([first, last])).strip()
        email = str(row.get(col_mail) or "").strip()

        country = normalize_country(str(row.get(col_country) or "").strip())
        region  = normalize_region(str(row.get(col_region) or "").strip())
        interests = split_interests(row.get(col_interest))

        tz_hours, tz_name = derive_timezone(country, region)

        rec = {
            "role": "mentor",
            "name": name or (email.split("@")[0] if email else None),
            "email": email or None,
            "country": country or None,
            "region": region or None,
            "track": to_track(country, region),
            "year_level": None,
            "timezone": tz_hours,
            "tz_name": tz_name,
            "interests": interests,
        }
        records.append(rec)
    return records

# -------------------------------
# 主程序
# -------------------------------

def main():
    parser = argparse.ArgumentParser(description="Ingest P11 Excel (Students & Mentors) into MongoDB with timezone/DST.")
    parser.add_argument("--excel", required=True, help="Path to 'P11 Test User Data.xlsx'")
    parser.add_argument("--mongodb_uri", default=os.environ.get("MONGODB_URI", "mongodb://localhost:27017"))
    parser.add_argument("--db", default=os.environ.get("MONGODB_DB", "unihub_demo"))
    parser.add_argument("--students_collection", default="students")
    parser.add_argument("--mentors_collection", default="mentors")
    parser.add_argument("--dry_run", action="store_true", help="Parse only; do not write to MongoDB.")
    args = parser.parse_args()

    # 读取 Excel
    students_df = pd.read_excel(args.excel, sheet_name="Students")
    mentors_df  = pd.read_excel(args.excel, sheet_name="Mentors")

    students = load_students(students_df)
    mentors  = load_mentors(mentors_df)

    print(f"Students parsed: {len(students)}")
    print(f"Mentors parsed:  {len(mentors)}")

    print("\nSample student:", json.dumps(students[:1], ensure_ascii=False, indent=2))
    print("Sample mentor:", json.dumps(mentors[:1], ensure_ascii=False, indent=2))

    if args.dry_run:
        return

    # 懒加载 pymongo（只有需要写库时才导入）
    from pymongo import MongoClient

    client = MongoClient(args.mongodb_uri)
    db = client[args.db]

    if students:
        db[args.students_collection].delete_many({})
        db[args.students_collection].insert_many(students)
    if mentors:
        db[args.mentors_collection].delete_many({})
        db[args.mentors_collection].insert_many(mentors)

    print(f"\nInserted into {args.mongodb_uri}, db={args.db}")
    print(f"Collections: {args.students_collection}={len(students)} docs, {args.mentors_collection}={len(mentors)} docs")

if __name__ == "__main__":
    main()
