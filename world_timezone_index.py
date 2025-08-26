# world_timezone_index.py
from __future__ import annotations
import os, re
from dataclasses import dataclass
from datetime import datetime
from typing import Dict, List, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Optional deps (兜底映射、国家名解析)
try:
    import pycountry  # pip install pycountry
except Exception:
    pycountry = None
try:
    import pytz  # pip install pytz
except Exception:
    pytz = None

# -------------------- 解析 IANA zone*.tab --------------------

def _iter_zone_tab_paths() -> List[str]:
    """返回可能存在的 zone1970.tab / zone.tab 路径（按优先顺序）"""
    paths: List[str] = []
    # 1) tzdata 包内资源
    try:
        from importlib.resources import files
        import tzdata  # type: ignore
        base = files("tzdata")
        paths += [str(base.joinpath("zone1970.tab")), str(base.joinpath("zone.tab"))]
    except Exception:
        pass
    # 2) 操作系统常见目录
    for base in filter(None, [
        os.environ.get("TZDIR"),
        "/usr/share/zoneinfo",
        "/usr/lib/zoneinfo",
        "/usr/share/lib/zoneinfo",
        "/etc/zoneinfo",
    ]):
        paths += [os.path.join(base, "zone1970.tab"), os.path.join(base, "zone.tab")]
    # 去重并仅保留存在的
    seen, out = set(), []
    for p in paths:
        if p and p not in seen and os.path.exists(p):
            seen.add(p); out.append(p)
    return out

def _parse_zone_tab(path: str) -> Dict[str, List[str]]:
    """
    解析 zone1970.tab / zone.tab:
    行格式： CC[,CC...] <coords> <TZ> [comments...]
    返回： alpha2 -> [tz, ...]
    """
    mapping: Dict[str, List[str]] = {}
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = re.split(r"\s+", line, maxsplit=3)
            if len(parts) < 3:
                continue
            cc_csv, _coords, tz = parts[0], parts[1], parts[2]
            for cc in cc_csv.split(","):
                cc = cc.strip().upper()
                if not cc:
                    continue
                mapping.setdefault(cc, []).append(tz)
    return mapping

def _load_country_zones() -> Dict[str, List[str]]:
    # 优先尝试读取 zone*.tab
    for p in _iter_zone_tab_paths():
        try:
            return _parse_zone_tab(p)
        except Exception:
            continue
    # 兜底：pytz
    mapping: Dict[str, List[str]] = {}
    if pytz is not None:
        try:
            for cc, zones in pytz.country_timezones.items():  # type: ignore[attr-defined]
                mapping[cc.upper()] = list(zones)
        except Exception:
            pass
    return mapping

_COUNTRY_ZONES: Dict[str, List[str]] = _load_country_zones()

# -------------------- 国家名/别名 -> alpha2 --------------------

_ALIAS_TO_ALPHA2 = {
    "uk": "GB", "u.k.": "GB", "great britain": "GB",
    "england": "GB", "scotland": "GB", "wales": "GB", "northern ireland": "GB",
    "usa": "US", "u.s.a.": "US", "united states": "US", "united states of america": "US",
    "russia": "RU", "russian federation": "RU",
    "south korea": "KR", "north korea": "KP",
    "uae": "AE", "united arab emirates": "AE",
    "ivory coast": "CI", "côte d’ivoire": "CI", "cote d'ivoire": "CI",
    "czech republic": "CZ", "czechia": "CZ",
    "hong kong": "HK", "macau": "MO", "macao": "MO",
    "palestine": "PS", "state of palestine": "PS",
    "myanmar": "MM", "burma": "MM",
    "cape verde": "CV", "cabo verde": "CV",
    "eswatini": "SZ", "swaziland": "SZ",
    "north macedonia": "MK", "macedonia": "MK",
    "sao tome and principe": "ST", "são tomé and príncipe": "ST",
    "east timor": "TL", "timor-leste": "TL",
}

def country_to_alpha2(country_name: str) -> Optional[str]:
    if not country_name:
        return None
    key = country_name.strip().lower()
    if key in _ALIAS_TO_ALPHA2:
        return _ALIAS_TO_ALPHA2[key]
    # pycountry 解析更全面（名称、别名、alpha2/alpha3、数值码等）
    if pycountry is not None:
        try:
            c = pycountry.countries.lookup(country_name)  # type: ignore[attr-defined]
            return c.alpha_2
        except Exception:
            pass
    # 直接匹配 2 位/3 位代码
    if re.fullmatch(r"[a-zA-Z]{2,3}", country_name.strip()):
        code = country_name.strip().upper()
        # 如果是 alpha3，尝试通过 pycountry 转成 alpha2
        if len(code) == 3 and pycountry is not None:
            try:
                c = pycountry.countries.get(alpha_3=code)  # type: ignore[attr-defined]
                if c:
                    return c.alpha_2
            except Exception:
                pass
        if len(code) == 2:
            return code
    return None

# -------------------- 澳大利亚州 -> IANA 时区 --------------------

_AU_STATE_TZ = {
    "NSW": "Australia/Sydney",
    "VIC": "Australia/Melbourne",
    "QLD": "Australia/Brisbane",  # no DST
    "WA":  "Australia/Perth",
    "SA":  "Australia/Adelaide",
    "NT":  "Australia/Darwin",
    "TAS": "Australia/Hobart",
    "ACT": "Australia/Sydney",
}

def _current_offset_hours(tz_name: str) -> float:
    now = datetime.now(ZoneInfo(tz_name))
    off = now.utcoffset()
    return round(off.total_seconds() / 3600, 2) if off else 0.0

# -------------------- 公共 API --------------------

@dataclass(frozen=True)
class CountryTimezones:
    alpha2: str
    zones: List[str]               # 该国家/属地的全部 IANA 时区
    default_zone: str              # 我们选取的默认时区
    default_offset_hours: float    # 当前 UTC 偏移（小时），自动包含 DST

def list_timezones_for_country(country_name: str) -> List[str]:
    alpha2 = country_to_alpha2(country_name)
    if not alpha2:
        return []
    return _COUNTRY_ZONES.get(alpha2, [])

def country_default_timezone(country_name: str, region: Optional[str] = None) -> CountryTimezones:
    """
    返回：该国家的全部 IANA 时区列表、默认 IANA 时区，以及当前 UTC 偏移（小时）。
    - Australia: 若提供 region（NSW/QLD/VIC/WA/SA/NT/TAS/ACT），使用对应州的时区。
    - 其余国家：使用 zone 表中的第一项作为默认；若 zone 表不可用则使用 pytz 兜底。
    - 无法解析国家名/无可用时区：回退到 Etc/UTC。
    """
    alpha2 = country_to_alpha2(country_name)
    if not alpha2:
        return CountryTimezones(alpha2="ZZ", zones=[], default_zone="Etc/UTC", default_offset_hours=0.0)

    # Australia：按州细化
    if alpha2 == "AU" and region:
        tz = _AU_STATE_TZ.get(region.strip().upper())
        if tz:
            try:
                return CountryTimezones(alpha2="AU",
                                        zones=_COUNTRY_ZONES.get("AU", []),
                                        default_zone=tz,
                                        default_offset_hours=_current_offset_hours(tz))
            except ZoneInfoNotFoundError:
                pass

    zones = _COUNTRY_ZONES.get(alpha2, [])
    if not zones and pytz is not None:
        zones = pytz.country_timezones.get(alpha2, [])  # type: ignore[attr-defined]

    if zones:
        # 选第一项作为默认（zone1970.tab 已经按人口/地理做过整理）
        tz = zones[0]
        try:
            return CountryTimezones(alpha2=alpha2,
                                    zones=zones,
                                    default_zone=tz,
                                    default_offset_hours=_current_offset_hours(tz))
        except ZoneInfoNotFoundError:
            # 极少见：系统缺少该 zoneinfo 文件
            return CountryTimezones(alpha2=alpha2, zones=zones, default_zone="Etc/UTC", default_offset_hours=0.0)

    # 仍然没有 → 兜底：
    return CountryTimezones(alpha2=alpha2, zones=[], default_zone="Etc/UTC", default_offset_hours=0.0)
