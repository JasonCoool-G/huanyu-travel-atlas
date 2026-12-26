#!/usr/bin/env python3
"""
寰宇行迹 (huanyu-travel-atlas) CLI — zero-dependency Python 3 stdlib tool.

Supports searching, inspecting, budgeting, comparing, validating, customizing,
exporting Markdown/KML, and rebuilding indices across all 228 Wuhan-origin
travel plans plus non-destructive personalized variants.
"""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import math
import pathlib
import re
import shutil
import sys
from typing import Any
from xml.sax.saxutils import escape as xml_escape

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

SKILL_ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA_DIR = SKILL_ROOT / "data"
PLANS_DIR = DATA_DIR / "plans"
INDEX_PATH = PLANS_DIR / "index.json"
WORLD_PATH = DATA_DIR / "world-countries.json"
CUSTOM_DIR = DATA_DIR / "customized"
CUSTOM_INDEX_PATH = CUSTOM_DIR / "custom_index.json"
BACKUPS_DIR = CUSTOM_DIR / ".backups"
PROFILE_PATH = DATA_DIR / "user_profile.json"

CONTINENTS = {
    "Asia",
    "Europe",
    "Africa",
    "North America",
    "South America",
    "Oceania",
    "Antarctica",
}
ARCHETYPES = {
    "风景为主",
    "人文为主",
    "体验为主",
    "风景与人文兼备",
    "人文与体验兼备",
    "风景与体验兼备",
}
VISA_TYPES = {"免签", "落地签", "电子签", "贴纸签", "国内免签"}
PLAN_COLLECTIONS = {"asia_wuhan", "budget_paradise", "global_flagship"}
COLLECTION_ORDER = {"asia_wuhan": 0, "budget_paradise": 1, "global_flagship": 2}
COLLECTION_LABELS = {
    "asia_wuhan": "亚洲/武汉精选",
    "budget_paradise": "高性价比天堂",
    "global_flagship": "全球旗舰",
}
ROOM_TYPES = {"独立双人间", "独立单间", "精品胶囊", "高分青旅床位", "特色民宿"}
MEAL_TYPES = {"breakfast", "lunch", "dinner"}
MEAL_LABELS = {"breakfast": "早餐", "lunch": "午餐", "dinner": "晚餐"}
BLOCK_TYPES = {"transit", "attraction", "meal", "checkin", "walk", "drive", "free"}
BLOCK_TYPE_LABELS = {
    "transit": "交通",
    "attraction": "景点",
    "meal": "餐饮",
    "checkin": "入住",
    "walk": "漫步",
    "drive": "自驾",
    "free": "自由活动",
}
SCORE_KEYS = ["overall", "scenery", "culture", "value", "food", "transitEase"]
SEASON_KEYS = ["spring", "summer", "autumn", "winter"]
SEASON_LABELS = {"spring": "春", "summer": "夏", "autumn": "秋", "winter": "冬"}
PLATFORM_KEYS = ["trip", "ctrip", "fliggy", "agoda"]
PARTY_KEYS = ["1", "2", "3", "4"]

CONTINENT_ALIASES = {
    "asia": "Asia",
    "亚洲": "Asia",
    "europe": "Europe",
    "欧洲": "Europe",
    "africa": "Africa",
    "非洲": "Africa",
    "north america": "North America",
    "北美洲": "North America",
    "北美": "North America",
    "south america": "South America",
    "南美洲": "South America",
    "南美": "South America",
    "oceania": "Oceania",
    "大洋洲": "Oceania",
    "antarctica": "Antarctica",
    "南极": "Antarctica",
    "南极洲": "Antarctica",
    "americas": "Americas",
    "美洲": "Americas",
}

DEFAULT_PROFILE = {
    "updatedAt": None,
    "departureCity": "武汉",
    "preferredPace": "",
    "budgetLevel": "",
    "hotelBudgetRmbPerNight": None,
    "mealBudgetRmbPerPerson": None,
    "defaultTravelers": 1,
    "companions": "",
    "dietaryPreferences": [],
    "interests": [],
    "avoidances": [],
    "notes": [],
}


# ---------------------------------------------------------------------------
# Basic helpers
# ---------------------------------------------------------------------------


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def read_json(path: pathlib.Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path: pathlib.Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def is_non_empty_str(v: Any) -> bool:
    return isinstance(v, str) and len(v.strip()) > 0


def is_http_url(v: Any) -> bool:
    return isinstance(v, str) and bool(re.match(r"^https?://\S+", v.strip()))


def is_iso2(v: Any) -> bool:
    return isinstance(v, str) and bool(re.match(r"^[A-Z]{2}$", v))


def safe_slug(text: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9_-]+", "-", text.strip().lower()).strip("-_")
    if not cleaned:
        raise ValueError(f"Invalid variant/slug name: {text!r}")
    return cleaned


def load_world_map() -> dict[str, dict[str, Any]]:
    if not WORLD_PATH.exists():
        return {}
    data = read_json(WORLD_PATH)
    if not isinstance(data, list):
        return {}
    return {str(c.get("iso2", "")).upper(): c for c in data if isinstance(c, dict)}


def load_plan_index() -> dict[str, Any]:
    if not INDEX_PATH.exists():
        return {"generatedAt": None, "totalPlans": 0, "collections": {}, "plans": []}
    return read_json(INDEX_PATH)


def load_custom_index() -> dict[str, Any]:
    if not CUSTOM_INDEX_PATH.exists():
        return {"updatedAt": None, "totalCustomized": 0, "plans": []}
    return read_json(CUSTOM_INDEX_PATH)


def load_profile() -> dict[str, Any]:
    if not PROFILE_PATH.exists():
        return copy.deepcopy(DEFAULT_PROFILE)
    data = read_json(PROFILE_PATH)
    merged = copy.deepcopy(DEFAULT_PROFILE)
    if isinstance(data, dict):
        merged.update(data)
    return merged


def resolve_plan_path(slug: str, source: str = "auto") -> tuple[pathlib.Path, str]:
    custom_path = CUSTOM_DIR / f"{slug}.json"
    canonical_path = PLANS_DIR / f"{slug}.json"
    if source == "custom":
        if custom_path.exists():
            return custom_path, "custom"
        raise FileNotFoundError(f"Customized plan not found: {slug} ({custom_path})")
    if source == "canonical":
        if canonical_path.exists():
            return canonical_path, "canonical"
        raise FileNotFoundError(f"Canonical plan not found: {slug} ({canonical_path})")
    # auto
    if custom_path.exists():
        return custom_path, "custom"
    if canonical_path.exists():
        return canonical_path, "canonical"
    raise FileNotFoundError(f"Plan not found in customized/ or plans/: {slug}")


def find_variants_for_base(base_slug: str) -> list[str]:
    if not CUSTOM_DIR.exists():
        return []
    out: list[str] = []
    for p in sorted(CUSTOM_DIR.glob("*.json")):
        if p.name == "custom_index.json":
            continue
        try:
            data = read_json(p)
        except Exception:
            continue
        meta = data.get("_customization") if isinstance(data, dict) else None
        if isinstance(meta, dict) and meta.get("baseSlug") == base_slug:
            out.append(p.stem)
    return out


# ---------------------------------------------------------------------------
# Estimation helpers (matching packages/schema/build-index.mjs)
# ---------------------------------------------------------------------------


def estimate_zone_night_price(zone: dict[str, Any] | None, month: int | None = None) -> float:
    if not zone or not isinstance(zone.get("hotels"), list) or not zone["hotels"]:
        return 0.0
    hotels = zone["hotels"]
    budget_hotels = [
        h for h in hotels if not h.get("isOverBudgetFallback") and is_num(h.get("minPriceRmb")) and h["minPriceRmb"] > 0
    ]
    pool = budget_hotels if budget_hotels else [
        h for h in hotels if is_num(h.get("minPriceRmb")) and h["minPriceRmb"] > 0
    ]
    if not pool:
        return 0.0
    if month is not None and 1 <= month <= 12:
        month_avgs: list[float] = []
        for h in pool:
            pt = h.get("priceTrends12M") or {}
            vals = []
            for pk in PLATFORM_KEYS:
                series = pt.get(pk)
                if isinstance(series, list) and len(series) == 12 and is_num(series[month - 1]):
                    vals.append(float(series[month - 1]))
            if vals:
                month_avgs.append(sum(vals) / len(vals))
        if month_avgs:
            return round(min(month_avgs))
    return float(sorted(h["minPriceRmb"] for h in pool)[0])


def hotel_month_avg(hotel: dict[str, Any], month: int | None) -> tuple[float | None, dict[str, float]]:
    pt = hotel.get("priceTrends12M") or {}
    per_platform: dict[str, float] = {}
    if month is not None and 1 <= month <= 12:
        for pk in PLATFORM_KEYS:
            series = pt.get(pk)
            if isinstance(series, list) and len(series) == 12 and is_num(series[month - 1]):
                per_platform[pk] = float(series[month - 1])
        if per_platform:
            return round(sum(per_platform.values()) / len(per_platform), 1), per_platform
    return None, per_platform


def hotel_price_range_12m(hotel: dict[str, Any]) -> tuple[float | None, float | None, float | None]:
    pt = hotel.get("priceTrends12M") or {}
    all_vals: list[float] = []
    for pk in PLATFORM_KEYS:
        series = pt.get(pk)
        if isinstance(series, list) and len(series) == 12:
            all_vals.extend(float(x) for x in series if is_num(x))
    if not all_vals:
        return None, None, None
    return min(all_vals), sum(all_vals) / len(all_vals), max(all_vals)


def estimate_meal_price(restaurants: dict[str, Any], ids: list[str] | None, people: int = 1) -> float:
    if not isinstance(ids, list) or not ids:
        return 0.0
    key = str(max(1, min(4, people)))
    for rid in ids:
        rest = restaurants.get(rid)
        if not isinstance(rest, dict):
            continue
        op = (rest.get("orderingPlans") or {}).get(key) or (rest.get("orderingPlans") or {}).get("1")
        if isinstance(op, dict) and is_num(op.get("perPersonRmb")) and op["perPersonRmb"] > 0:
            return float(op["perPersonRmb"])
        if is_num(rest.get("avgPriceRmb")) and rest["avgPriceRmb"] > 0:
            return float(rest["avgPriceRmb"])
    return 0.0


def estimate_trip_total(plan: dict[str, Any], days_limit: int, month: int | None = None) -> int:
    cs = plan.get("costSummary") or {}
    fixed = (
        float(cs.get("wuhanRoundTripRmb") or 0)
        + float(cs.get("visaRmb") or 0)
        + float(cs.get("simRmb") or 0)
    )
    contingency = float(cs.get("contingencyPerDayRmb") or 0)
    stay_zones = plan.get("stayZones") or {}
    restaurants = plan.get("restaurants") or {}
    days = sorted(
        plan.get("days") or [],
        key=lambda d: d.get("dayNumber", 0) if isinstance(d, dict) else 0,
    )[:days_limit]

    variable = 0.0
    for day in days:
        variable += float(day.get("dailyBaseTransportRmb") or 0)
        variable += float(day.get("dailyTicketsRmb") or 0)
        variable += contingency
        variable += estimate_zone_night_price(stay_zones.get(day.get("stayZoneId")), month=month)
        meals = day.get("meals") or {}
        for slot in ("breakfast", "lunch", "dinner"):
            variable += estimate_meal_price(restaurants, meals.get(slot), people=1)
    return round(fixed + variable)


def build_summary_entry(plan: dict[str, Any], source: str) -> dict[str, Any]:
    days = plan.get("days") or []
    hero_photos = plan.get("heroPhotos") or []
    return {
        "slug": plan.get("slug", ""),
        "collection": plan.get("collection", ""),
        "countryIso2": str(plan.get("countryIso2") or "").upper(),
        "countryNameZh": plan.get("countryNameZh", ""),
        "regionLabel": plan.get("regionLabel", ""),
        "title": plan.get("title", ""),
        "segmentLabel": plan.get("segmentLabel", ""),
        "intro": plan.get("intro", ""),
        "score": plan.get("score") or {},
        "archetype": plan.get("archetype", ""),
        "isSelfDriveRecommended": bool(plan.get("isSelfDriveRecommended")),
        "bestSeason": (plan.get("seasons") or {}).get("bestSeason", ""),
        "heroPhoto": hero_photos[0] if hero_photos else None,
        "wuhanRoundTripRmb": float((plan.get("costSummary") or {}).get("wuhanRoundTripRmb") or 0),
        "estimated7DayTotalRmb": estimate_trip_total(plan, 7),
        "estimated15DayTotalRmb": estimate_trip_total(plan, 15),
        "daysCount": len(days),
        "stayZonesCount": len(plan.get("stayZones") or {}),
        "restaurantsCount": len(plan.get("restaurants") or {}),
        "source": source,
    }


# ---------------------------------------------------------------------------
# Validation (Python port of packages/schema/validate.mjs + relaxed custom mode)
# ---------------------------------------------------------------------------


def _check_non_empty_str(obj: dict[str, Any], key: str, loc: str, errors: list[str]) -> None:
    if not is_non_empty_str(obj.get(key)):
        errors.append(f"{loc}.{key}: must be a non-empty string")


def _check_http_url(obj: dict[str, Any], key: str, loc: str, errors: list[str]) -> None:
    if not is_http_url(obj.get(key)):
        errors.append(f"{loc}.{key}: must start with http:// or https://")


def _check_lat_lng(obj: dict[str, Any], loc: str, errors: list[str]) -> None:
    lat = obj.get("lat")
    lng = obj.get("lng")
    if not is_num(lat) or lat < -90 or lat > 90:
        errors.append(f"{loc}.lat: must be a number in [-90, 90]")
    if not is_num(lng) or lng < -180 or lng > 180:
        errors.append(f"{loc}.lng: must be a number in [-180, 180]")


def _check_score(score: Any, loc: str, errors: list[str]) -> None:
    if not isinstance(score, dict):
        errors.append(f"{loc}: must be an object")
        return
    for k in SCORE_KEYS:
        v = score.get(k)
        if not is_num(v) or v < 1 or v > 10:
            errors.append(f"{loc}.{k}: must be a number in [1.0, 10.0]")


def _check_photo_refs(arr: Any, min_count: int, loc: str, errors: list[str]) -> None:
    if not isinstance(arr, list):
        errors.append(f"{loc}: must be an array")
        return
    if len(arr) < min_count:
        errors.append(f"{loc}: must contain at least {min_count} photo(s), got {len(arr)}")
    for idx, photo in enumerate(arr):
        p_loc = f"{loc}[{idx}]"
        if not isinstance(photo, dict):
            errors.append(f"{p_loc}: must be an object")
            continue
        _check_non_empty_str(photo, "title", p_loc, errors)
        _check_non_empty_str(photo, "searchQuery", p_loc, errors)
        _check_http_url(photo, "referenceUrl", p_loc, errors)
        if "imageUrl" in photo and photo["imageUrl"] is not None:
            img = photo["imageUrl"]
            if not isinstance(img, str) or (not is_http_url(img) and not img.startswith("/")):
                errors.append(f"{p_loc}.imageUrl: if provided, must be an http(s) URL or root-relative path")


def validate_plan(
    plan: Any,
    expected_slug: str | None = None,
    relaxed_custom: bool = False,
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(plan, dict):
        return {"valid": False, "errors": ["plan: root must be a JSON object"], "warnings": [], "stats": {}}

    slug = plan.get("slug")
    loc = f"plan({slug})" if is_non_empty_str(slug) else "plan"

    _check_non_empty_str(plan, "slug", loc, errors)
    if is_non_empty_str(slug):
        if re.search(r"[\\/.]", slug):
            errors.append(f"{loc}.slug: must not contain slashes or dots")
        elif not relaxed_custom and not re.match(r"^[a-z0-9-]+$", slug):
            warnings.append(f"{loc}.slug: recommended format is lowercase kebab-case ([a-z0-9-]+)")
        if expected_slug and slug != expected_slug:
            errors.append(f'{loc}.slug: "{slug}" does not match filename slug "{expected_slug}"')

    if plan.get("collection") not in PLAN_COLLECTIONS:
        errors.append(f'{loc}.collection: invalid value "{plan.get("collection")}"')

    if not is_iso2(plan.get("countryIso2")):
        errors.append(f"{loc}.countryIso2: must be a 2-letter uppercase ISO2 code")

    for k in ("countryNameZh", "regionLabel", "title", "segmentLabel", "intro", "details"):
        _check_non_empty_str(plan, k, loc, errors)

    _check_score(plan.get("score"), f"{loc}.score", errors)

    if plan.get("archetype") not in ARCHETYPES:
        errors.append(f'{loc}.archetype: invalid value "{plan.get("archetype")}"')

    if not isinstance(plan.get("isSelfDriveRecommended"), bool):
        errors.append(f"{loc}.isSelfDriveRecommended: must be a boolean")

    cur = plan.get("currency")
    if not isinstance(cur, dict):
        errors.append(f"{loc}.currency: must be an object")
    else:
        _check_non_empty_str(cur, "code", f"{loc}.currency", errors)
        _check_non_empty_str(cur, "symbol", f"{loc}.currency", errors)
        if not is_num(cur.get("rmbRate")) or cur["rmbRate"] <= 0:
            errors.append(f"{loc}.currency.rmbRate: must be a number > 0")

    _check_photo_refs(plan.get("heroPhotos"), 1 if relaxed_custom else 3, f"{loc}.heroPhotos", errors)

    # wuhanDeparture
    wd = plan.get("wuhanDeparture")
    if not isinstance(wd, dict):
        errors.append(f"{loc}.wuhanDeparture: must be an object")
    else:
        _check_non_empty_str(wd, "intro", f"{loc}.wuhanDeparture", errors)
        _check_non_empty_str(wd, "details", f"{loc}.wuhanDeparture", errors)
        opts = wd.get("options")
        min_opts = 1 if relaxed_custom else 2
        if not isinstance(opts, list) or len(opts) < min_opts:
            errors.append(f"{loc}.wuhanDeparture.options: must be an array with at least {min_opts} items")
        else:
            for idx, opt in enumerate(opts):
                o_loc = f"{loc}.wuhanDeparture.options[{idx}]"
                if not isinstance(opt, dict):
                    errors.append(f"{o_loc}: must be an object")
                    continue
                for k in ("mode", "route", "carriers", "duration", "tips"):
                    _check_non_empty_str(opt, k, o_loc, errors)
                if not is_num(opt.get("roundTripRmb")) or opt["roundTripRmb"] < 0:
                    errors.append(f"{o_loc}.roundTripRmb: must be a number >= 0")

    # selfDriveGuide
    sd = plan.get("selfDriveGuide")
    if plan.get("isSelfDriveRecommended") is True and not isinstance(sd, dict):
        errors.append(f"{loc}.selfDriveGuide: required when isSelfDriveRecommended is true")
    if isinstance(sd, dict):
        sd_loc = f"{loc}.selfDriveGuide"
        for k in ("intro", "details", "hubCity", "recommendedVehicle", "roadConditions", "altitudeAndSafetyTips"):
            _check_non_empty_str(sd, k, sd_loc, errors)
        for k in ("dailyRentalRmb", "estimatedFuelRmb", "estimatedTollsRmb", "totalDrivingKm"):
            if not is_num(sd.get(k)) or sd[k] < 0:
                errors.append(f"{sd_loc}.{k}: must be a number >= 0")
        cmp_obj = sd.get("wuhanDirectDriveComparison")
        if not isinstance(cmp_obj, dict):
            errors.append(f"{sd_loc}.wuhanDirectDriveComparison: must be an object")
        else:
            c_loc = f"{sd_loc}.wuhanDirectDriveComparison"
            for k in ("highwayRoute", "verdict"):
                _check_non_empty_str(cmp_obj, k, c_loc, errors)
            for k in ("totalKmFromWuhan", "extraDrivingDays", "estimatedTollsRmb", "estimatedFuelRmb"):
                if not is_num(cmp_obj.get(k)) or cmp_obj[k] < 0:
                    errors.append(f"{c_loc}.{k}: must be a number >= 0")

    # foreignerRestrictions
    fr = plan.get("foreignerRestrictions")
    if not isinstance(fr, dict):
        errors.append(f"{loc}.foreignerRestrictions: must be an object")
    else:
        fr_loc = f"{loc}.foreignerRestrictions"
        for k in ("intro", "details", "visaPolicy", "drivingLicensePolicy", "paymentAndCash", "localAppBarriers"):
            _check_non_empty_str(fr, k, fr_loc, errors)
        tips = fr.get("permitsAndSafetyTips")
        if not isinstance(tips, list) or len(tips) < 1:
            errors.append(f"{fr_loc}.permitsAndSafetyTips: must be an array with at least 1 item")
        else:
            for idx, tip in enumerate(tips):
                if not is_non_empty_str(tip):
                    errors.append(f"{fr_loc}.permitsAndSafetyTips[{idx}]: must be a non-empty string")

    # simOptions
    sims = plan.get("simOptions")
    min_sims = 1 if relaxed_custom else 4
    if not isinstance(sims, list) or len(sims) < min_sims:
        errors.append(f"{loc}.simOptions: must be an array with at least {min_sims} items")
    else:
        for idx, sim in enumerate(sims):
            s_loc = f"{loc}.simOptions[{idx}]"
            if not isinstance(sim, dict):
                errors.append(f"{s_loc}: must be an object")
                continue
            for k in ("channel", "provider", "dataPlan", "intro", "details"):
                _check_non_empty_str(sim, k, s_loc, errors)
            if not is_num(sim.get("priceRmb")) or sim["priceRmb"] < 0:
                errors.append(f"{s_loc}.priceRmb: must be a number >= 0")
            if not is_num(sim.get("validityDays")) or sim["validityDays"] <= 0:
                errors.append(f"{s_loc}.validityDays: must be a number > 0")
            if not is_int(sim.get("difficulty")) or sim["difficulty"] < 1 or sim["difficulty"] > 5:
                errors.append(f"{s_loc}.difficulty: must be an integer 1..5")
            if not isinstance(sim.get("realNameRequired"), bool):
                errors.append(f"{s_loc}.realNameRequired: must be a boolean")
            _check_http_url(sim, "purchaseLink", s_loc, errors)

    # seasons
    seasons = plan.get("seasons")
    if not isinstance(seasons, dict):
        errors.append(f"{loc}.seasons: must be an object")
    else:
        _check_non_empty_str(seasons, "bestSeason", f"{loc}.seasons", errors)
        _check_non_empty_str(seasons, "intro", f"{loc}.seasons", errors)
        for sk in SEASON_KEYS:
            so = seasons.get(sk)
            s_loc = f"{loc}.seasons.{sk}"
            if not isinstance(so, dict):
                errors.append(f"{s_loc}: must be an object")
            else:
                for k in ("intro", "details", "tempRangeC", "crowdLevel", "priceIndex", "highlights"):
                    _check_non_empty_str(so, k, s_loc, errors)

    # stayZones
    stay_zone_ids: set[str] = set()
    total_hotels = 0
    stay_zones = plan.get("stayZones")
    if not isinstance(stay_zones, dict):
        errors.append(f"{loc}.stayZones: must be an object")
    else:
        z_items = list(stay_zones.items())
        if relaxed_custom:
            if len(z_items) < 1 or len(z_items) > 12:
                errors.append(f"{loc}.stayZones: custom plan must have 1..12 zones, got {len(z_items)}")
        else:
            if len(z_items) < 3 or len(z_items) > 8:
                errors.append(f"{loc}.stayZones: must have 3..8 zones, got {len(z_items)}")
        for z_key, zone in z_items:
            stay_zone_ids.add(z_key)
            z_loc = f"{loc}.stayZones.{z_key}"
            if not isinstance(zone, dict):
                errors.append(f"{z_loc}: must be an object")
                continue
            _check_non_empty_str(zone, "id", z_loc, errors)
            if is_non_empty_str(zone.get("id")) and zone["id"] != z_key:
                errors.append(f'{z_loc}.id: "{zone["id"]}" must match stayZones key "{z_key}"')
            for k in ("cityZh", "cityLocal", "areaName", "intro", "details"):
                _check_non_empty_str(zone, k, z_loc, errors)
            hotels = zone.get("hotels")
            max_h = 12 if relaxed_custom else 8
            if not isinstance(hotels, list) or len(hotels) < 1 or len(hotels) > max_h:
                errors.append(f"{z_loc}.hotels: must be an array with 1..{max_h} hotels")
            else:
                if not relaxed_custom and len(hotels) < 5:
                    warnings.append(f"{z_loc}.hotels: has {len(hotels)} hotel(s); 5..8 recommended")
                fallback_count = 0
                prev_rating = math.inf
                hotel_ids: set[str] = set()
                for h_idx, hotel in enumerate(hotels):
                    total_hotels += 1
                    h_loc = f"{z_loc}.hotels[{h_idx}]"
                    if not isinstance(hotel, dict):
                        errors.append(f"{h_loc}: must be an object")
                        continue
                    for k in ("id", "name", "localName", "intro", "details"):
                        _check_non_empty_str(hotel, k, h_loc, errors)
                    hid = hotel.get("id")
                    if is_non_empty_str(hid):
                        if hid in hotel_ids:
                            errors.append(f'{h_loc}.id: duplicate hotel id "{hid}" in zone "{z_key}"')
                        hotel_ids.add(hid)
                    if hotel.get("roomType") not in ROOM_TYPES:
                        errors.append(f'{h_loc}.roomType: invalid value "{hotel.get("roomType")}"')
                    min_p = hotel.get("minPriceRmb")
                    max_p = hotel.get("maxPriceRmb")
                    if not is_num(min_p) or min_p <= 0:
                        errors.append(f"{h_loc}.minPriceRmb: must be a number > 0")
                    if not is_num(max_p) or max_p < (min_p if is_num(min_p) else 0):
                        errors.append(f"{h_loc}.maxPriceRmb: must be a number >= minPriceRmb")
                    fb = hotel.get("isOverBudgetFallback")
                    if not isinstance(fb, bool):
                        errors.append(f"{h_loc}.isOverBudgetFallback: must be a boolean")
                    elif fb:
                        fallback_count += 1
                        if not is_non_empty_str(hotel.get("fallbackNote")):
                            warnings.append(f"{h_loc}.fallbackNote: recommended when isOverBudgetFallback is true")
                    elif is_num(min_p) and not relaxed_custom:
                        if min_p < 30:
                            errors.append(f"{h_loc}.minPriceRmb: non-fallback hotel must be >= 30 RMB, got {min_p}")
                        elif min_p > 320:
                            errors.append(f"{h_loc}.minPriceRmb: non-fallback hotel must be <= 320 RMB, got {min_p}")
                        elif min_p > 300:
                            warnings.append(f"{h_loc}.minPriceRmb: {min_p} RMB exceeds target 300 RMB (allowed <=320)")
                        elif min_p < 50:
                            warnings.append(f"{h_loc}.minPriceRmb: {min_p} RMB is below target 50 RMB (allowed >=30)")
                    rating = hotel.get("rating")
                    if not is_num(rating) or rating < 0 or rating > 5:
                        errors.append(f"{h_loc}.rating: must be a number in [0, 5.0]")
                    else:
                        if rating > prev_rating + 1e-9:
                            errors.append(
                                f'{h_loc}.rating: hotels in "{z_key}" must be sorted descending by rating ({rating} > {prev_rating})'
                            )
                        prev_rating = rating
                    if not is_int(hotel.get("reviewCount")) or hotel["reviewCount"] < 0:
                        errors.append(f"{h_loc}.reviewCount: must be a non-negative integer")
                    _check_lat_lng(hotel, h_loc, errors)
                    _check_http_url(hotel, "googleMapsUrl", h_loc, errors)
                    _check_photo_refs(hotel.get("photos"), 0 if relaxed_custom else 1, f"{h_loc}.photos", errors)
                    pt = hotel.get("priceTrends12M")
                    if not isinstance(pt, dict):
                        if not relaxed_custom:
                            errors.append(f"{h_loc}.priceTrends12M: must be an object")
                    else:
                        pt_loc = f"{h_loc}.priceTrends12M"
                        _check_non_empty_str(pt, "sourceNote", pt_loc, errors)
                        for pk in PLATFORM_KEYS:
                            series = pt.get(pk)
                            if not isinstance(series, list) or len(series) != 12:
                                errors.append(f"{pt_loc}.{pk}: must be an array of exactly 12 numbers")
                            else:
                                for m_idx, val in enumerate(series):
                                    if not is_num(val) or val <= 0:
                                        errors.append(f"{pt_loc}.{pk}[{m_idx}]: must be a number > 0")
                    bl = hotel.get("bookingLinks")
                    if not isinstance(bl, dict):
                        if not relaxed_custom:
                            errors.append(f"{h_loc}.bookingLinks: must be an object")
                    else:
                        for pk in PLATFORM_KEYS:
                            _check_http_url(bl, pk, f"{h_loc}.bookingLinks", errors)
                if not relaxed_custom and fallback_count > 2:
                    errors.append(f"{z_loc}.hotels: at most 2 hotels may have isOverBudgetFallback=true, got {fallback_count}")

    # restaurants
    restaurant_ids: set[str] = set()
    restaurants = plan.get("restaurants")
    if not isinstance(restaurants, dict):
        errors.append(f"{loc}.restaurants: must be an object")
    else:
        r_items = list(restaurants.items())
        if not relaxed_custom:
            if len(r_items) < 15:
                errors.append(f"{loc}.restaurants: must have at least 15 restaurants, got {len(r_items)}")
            elif len(r_items) < 25:
                warnings.append(f"{loc}.restaurants: has {len(r_items)} restaurants; >=25 recommended")
        for r_key, rest in r_items:
            restaurant_ids.add(r_key)
            r_loc = f"{loc}.restaurants.{r_key}"
            if not isinstance(rest, dict):
                errors.append(f"{r_loc}: must be an object")
                continue
            _check_non_empty_str(rest, "id", r_loc, errors)
            if is_non_empty_str(rest.get("id")) and rest["id"] != r_key:
                errors.append(f'{r_loc}.id: "{rest["id"]}" must match restaurants key "{r_key}"')
            for k in ("name", "localName", "cityZh", "cuisineType", "intro", "details", "googleReviewExcerpt"):
                _check_non_empty_str(rest, k, r_loc, errors)
            mtypes = rest.get("mealTypes")
            if not isinstance(mtypes, list) or len(mtypes) < 1:
                errors.append(f"{r_loc}.mealTypes: must be an array with at least 1 item")
            else:
                seen_mt: set[str] = set()
                for m_idx, mt in enumerate(mtypes):
                    if mt not in MEAL_TYPES:
                        errors.append(f'{r_loc}.mealTypes[{m_idx}]: invalid value "{mt}"')
                    elif mt in seen_mt:
                        warnings.append(f'{r_loc}.mealTypes[{m_idx}]: duplicate value "{mt}"')
                    seen_mt.add(mt)
            avg_p = rest.get("avgPriceRmb")
            if not is_num(avg_p) or avg_p <= 0 or (not relaxed_custom and avg_p > 100):
                errors.append(f"{r_loc}.avgPriceRmb: must be a number in (0, 100]")
            gr = rest.get("googleRating")
            if not is_num(gr) or gr < 0 or gr > 5:
                errors.append(f"{r_loc}.googleRating: must be a number in [0, 5.0]")
            if not is_int(rest.get("googleReviewCount")) or rest["googleReviewCount"] < 0:
                errors.append(f"{r_loc}.googleReviewCount: must be a non-negative integer")
            srcs = rest.get("reviewSources")
            if not isinstance(srcs, list) or len(srcs) < 1:
                errors.append(f"{r_loc}.reviewSources: must be an array with at least 1 item")
            else:
                for s_idx, s in enumerate(srcs):
                    if not is_non_empty_str(s):
                        errors.append(f"{r_loc}.reviewSources[{s_idx}]: must be a non-empty string")
            _check_lat_lng(rest, r_loc, errors)
            _check_http_url(rest, "googleMapsUrl", r_loc, errors)
            _check_photo_refs(rest.get("photos"), 0 if relaxed_custom else 1, f"{r_loc}.photos", errors)
            ops = rest.get("orderingPlans")
            if not isinstance(ops, dict):
                errors.append(f'{r_loc}.orderingPlans: must be an object with keys "1","2","3","4"')
            else:
                for pk in PARTY_KEYS:
                    op = ops.get(pk)
                    op_loc = f'{r_loc}.orderingPlans["{pk}"]'
                    if not isinstance(op, dict):
                        if not relaxed_custom:
                            errors.append(f"{op_loc}: must be an object")
                        continue
                    dishes = op.get("dishes")
                    if not isinstance(dishes, list) or len(dishes) < 1:
                        errors.append(f"{op_loc}.dishes: must be an array with at least 1 dish")
                    else:
                        for d_idx, dish in enumerate(dishes):
                            d_loc = f"{op_loc}.dishes[{d_idx}]"
                            if not isinstance(dish, dict):
                                errors.append(f"{d_loc}: must be an object")
                                continue
                            for k in ("nameZh", "localName", "portion"):
                                _check_non_empty_str(dish, k, d_loc, errors)
                            if not is_num(dish.get("priceRmb")) or dish["priceRmb"] <= 0:
                                errors.append(f"{d_loc}.priceRmb: must be a number > 0")
                    if not is_num(op.get("totalRmb")) or op["totalRmb"] <= 0:
                        errors.append(f"{op_loc}.totalRmb: must be a number > 0")
                    pp = op.get("perPersonRmb")
                    if not is_num(pp) or pp <= 0 or (not relaxed_custom and pp > 100):
                        errors.append(f"{op_loc}.perPersonRmb: must be a number in (0, 100]")
                    _check_non_empty_str(op, "orderingTip", op_loc, errors)

    # days
    total_blocks = 0
    days = plan.get("days")
    if not isinstance(days, list):
        errors.append(f"{loc}.days: must be an array")
    else:
        if relaxed_custom:
            if not (1 <= len(days) <= 30):
                errors.append(f"{loc}.days: custom plan must contain 1..30 DayPlan items, got {len(days)}")
        else:
            if len(days) != 15:
                errors.append(f"{loc}.days: must contain exactly 15 DayPlan items, got {len(days)}")
        for idx, day in enumerate(days):
            expected_num = idx + 1
            d_loc = f"{loc}.days[{idx}]"
            if not isinstance(day, dict):
                errors.append(f"{d_loc}: must be an object")
                continue
            if day.get("dayNumber") != expected_num:
                errors.append(f"{d_loc}.dayNumber: expected {expected_num}, got {day.get('dayNumber')}")
            if not relaxed_custom:
                expected_tier = "core" if expected_num <= 7 else "extension"
                if day.get("tier") != expected_tier:
                    errors.append(f'{d_loc}.tier: day {expected_num} must have tier "{expected_tier}", got "{day.get("tier")}"')
            elif day.get("tier") not in ("core", "extension"):
                errors.append(f'{d_loc}.tier: must be "core" or "extension", got "{day.get("tier")}"')
            for k in ("title", "cityZh", "intro", "details", "stayZoneId", "nightStayIntro"):
                _check_non_empty_str(day, k, d_loc, errors)
            szid = day.get("stayZoneId")
            if is_non_empty_str(szid) and szid not in stay_zone_ids:
                errors.append(f'{d_loc}.stayZoneId: "{szid}" does not exist in stayZones')
            meals = day.get("meals")
            if not isinstance(meals, dict):
                errors.append(f"{d_loc}.meals: must be an object")
            else:
                min_m = 1 if relaxed_custom else 5
                for slot in ("breakfast", "lunch", "dinner"):
                    mlist = meals.get(slot)
                    m_loc = f"{d_loc}.meals.{slot}"
                    if not isinstance(mlist, list) or len(mlist) < min_m:
                        errors.append(f"{m_loc}: must be an array of at least {min_m} restaurant IDs")
                    else:
                        uniq: set[str] = set()
                        for r_idx, rid in enumerate(mlist):
                            if not is_non_empty_str(rid):
                                errors.append(f"{m_loc}[{r_idx}]: must be a non-empty string")
                            else:
                                if rid in uniq:
                                    errors.append(f'{m_loc}[{r_idx}]: duplicate restaurant ID "{rid}"')
                                uniq.add(rid)
                                if rid not in restaurant_ids:
                                    errors.append(f'{m_loc}[{r_idx}]: restaurant ID "{rid}" not found in restaurants')
            for k in ("dailyBaseTransportRmb", "dailyTicketsRmb"):
                if not is_num(day.get(k)) or day[k] < 0:
                    errors.append(f"{d_loc}.{k}: must be a number >= 0")
            blocks = day.get("hourlyBlocks")
            min_b = 1 if relaxed_custom else 7
            if not isinstance(blocks, list) or len(blocks) < min_b:
                errors.append(f"{d_loc}.hourlyBlocks: must be an array with at least {min_b} items")
            else:
                for b_idx, block in enumerate(blocks):
                    total_blocks += 1
                    b_loc = f"{d_loc}.hourlyBlocks[{b_idx}]"
                    if not isinstance(block, dict):
                        errors.append(f"{b_loc}: must be an object")
                        continue
                    for k in ("timeRange", "title", "localName", "intro", "details", "costNote"):
                        _check_non_empty_str(block, k, b_loc, errors)
                    if block.get("type") not in BLOCK_TYPES:
                        errors.append(f'{b_loc}.type: invalid value "{block.get("type")}"')
                    _check_lat_lng(block, b_loc, errors)
                    if not is_num(block.get("estimatedCostRmb")) or block["estimatedCostRmb"] < 0:
                        errors.append(f"{b_loc}.estimatedCostRmb: must be a number >= 0")
                    _check_http_url(block, "googleMapsPlaceUrl", b_loc, errors)
                    _check_http_url(block, "googleMapsDirUrl", b_loc, errors)
                    _check_photo_refs(block.get("photos"), 0 if relaxed_custom else 1, f"{b_loc}.photos", errors)
                    if block.get("type") == "transit":
                        tg = block.get("transitGuide")
                        if not isinstance(tg, dict):
                            errors.append(f'{b_loc}.transitGuide: required when block type is "transit"')
                        else:
                            tg_loc = f"{b_loc}.transitGuide"
                            for k in (
                                "intro",
                                "details",
                                "mode",
                                "lineName",
                                "ticketingMethod",
                                "timetable",
                                "fareLocal",
                                "boardingSpotFinder",
                            ):
                                _check_non_empty_str(tg, k, tg_loc, errors)
                            if not is_num(tg.get("fareRmb")) or tg["fareRmb"] < 0:
                                errors.append(f"{tg_loc}.fareRmb: must be a number >= 0")
                            _check_http_url(tg, "referenceUrl", tg_loc, errors)

    # costSummary
    cs = plan.get("costSummary")
    if not isinstance(cs, dict):
        errors.append(f"{loc}.costSummary: must be an object")
    else:
        cs_loc = f"{loc}.costSummary"
        for k in ("wuhanRoundTripRmb", "visaRmb", "simRmb", "contingencyPerDayRmb"):
            if not is_num(cs.get(k)) or cs[k] < 0:
                errors.append(f"{cs_loc}.{k}: must be a number >= 0")
        _check_non_empty_str(cs, "note", cs_loc, errors)

    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "stats": {
            "stayZones": len(stay_zone_ids),
            "hotels": total_hotels,
            "restaurants": len(restaurant_ids),
            "days": len(days) if isinstance(days, list) else 0,
            "hourlyBlocks": total_blocks,
        },
    }


# ---------------------------------------------------------------------------
# Index rebuild helpers
# ---------------------------------------------------------------------------


def rebuild_custom_index() -> dict[str, Any]:
    CUSTOM_DIR.mkdir(parents=True, exist_ok=True)
    entries: list[dict[str, Any]] = []
    for p in sorted(CUSTOM_DIR.glob("*.json")):
        if p.name == "custom_index.json":
            continue
        plan = read_json(p)
        if not isinstance(plan, dict):
            continue
        summary = build_summary_entry(plan, "custom")
        meta = plan.get("_customization") if isinstance(plan.get("_customization"), dict) else {}
        summary["baseSlug"] = meta.get("baseSlug", "")
        summary["variant"] = meta.get("variant", "")
        summary["createdAt"] = meta.get("createdAt")
        summary["updatedAt"] = meta.get("updatedAt")
        summary["feedbackCount"] = len(meta.get("feedbackHistory") or [])
        entries.append(summary)
    payload = {
        "updatedAt": now_iso(),
        "totalCustomized": len(entries),
        "plans": entries,
    }
    write_json(CUSTOM_INDEX_PATH, payload)
    return payload


def rebuild_canonical_index() -> dict[str, Any]:
    summaries: list[dict[str, Any]] = []
    collections = {"asia_wuhan": 0, "budget_paradise": 0, "global_flagship": 0}
    for p in sorted(PLANS_DIR.glob("*.json")):
        if p.name == "index.json":
            continue
        plan = read_json(p)
        if not isinstance(plan, dict) or not is_non_empty_str(plan.get("slug")):
            continue
        col = plan.get("collection", "")
        if col in collections:
            collections[col] += 1
        summaries.append(build_summary_entry(plan, "curated"))

    summaries.sort(
        key=lambda a: (
            COLLECTION_ORDER.get(a["collection"], 99),
            -(a.get("score", {}).get("overall") or 0),
            a["slug"],
        )
    )
    payload = {
        "generatedAt": now_iso(),
        "totalPlans": len(summaries),
        "collections": collections,
        "plans": summaries,
    }
    write_json(INDEX_PATH, payload)

    linked_countries = 0
    updated_countries = 0
    if WORLD_PATH.exists():
        slugs_by_iso: dict[str, list[str]] = {}
        for s in summaries:
            iso = s["countryIso2"]
            if iso:
                slugs_by_iso.setdefault(iso, []).append(s["slug"])
        countries = read_json(WORLD_PATH)
        if isinstance(countries, list):
            updated = []
            for c in countries:
                iso = str(c.get("iso2") or "").upper()
                next_slugs = slugs_by_iso.get(iso, [])
                if next_slugs:
                    linked_countries += 1
                if c.get("planSlugs") != next_slugs:
                    updated_countries += 1
                nc = dict(c)
                nc["planSlugs"] = next_slugs
                updated.append(nc)
            write_json(WORLD_PATH, updated)

    return {
        "totalPlans": len(summaries),
        "collections": collections,
        "linkedCountries": linked_countries,
        "updatedCountries": updated_countries,
    }


# ---------------------------------------------------------------------------
# KML 2.2 exporter (exact Python port of packages/schema/kml-export.mjs)
# ---------------------------------------------------------------------------


def _valid_coord(lat: Any, lng: Any) -> bool:
    return is_num(lat) and is_num(lng) and -90 <= lat <= 90 and -180 <= lng <= 180


def _style_for_block(btype: str) -> str:
    if btype == "transit":
        return "style-transit"
    if btype == "checkin":
        return "style-hotel"
    if btype == "meal":
        return "style-meal"
    return "style-attraction"


def _kml_placemark(name: str, description: str, style_id: str, lat: float, lng: float) -> str:
    return "\n".join(
        [
            "      <Placemark>",
            f"        <name>{xml_escape(name)}</name>",
            f"        <description>{xml_escape(description)}</description>",
            f"        <styleUrl>#{style_id}</styleUrl>",
            "        <Point>",
            f"          <coordinates>{lng},{lat},0</coordinates>",
            "        </Point>",
            "      </Placemark>",
        ]
    )


def _kml_styles() -> str:
    return "\n".join(
        [
            '    <Style id="style-attraction">',
            "      <IconStyle>",
            "        <color>ff4285f4</color>",
            "        <scale>1.1</scale>",
            "        <Icon><href>https://maps.google.com/mapfiles/kml/paddle/blu-circle.png</href></Icon>",
            "      </IconStyle>",
            "    </Style>",
            '    <Style id="style-transit">',
            "      <IconStyle>",
            "        <color>ff0098ff</color>",
            "        <scale>1.0</scale>",
            "        <Icon><href>https://maps.google.com/mapfiles/kml/paddle/orange-circle.png</href></Icon>",
            "      </IconStyle>",
            "    </Style>",
            '    <Style id="style-hotel">',
            "      <IconStyle>",
            "        <color>ff7b43b8</color>",
            "        <scale>1.1</scale>",
            "        <Icon><href>https://maps.google.com/mapfiles/kml/paddle/purple-stars.png</href></Icon>",
            "      </IconStyle>",
            "    </Style>",
            '    <Style id="style-meal">',
            "      <IconStyle>",
            "        <color>ff2e9b3a</color>",
            "        <scale>1.0</scale>",
            "        <Icon><href>https://maps.google.com/mapfiles/kml/paddle/grn-circle.png</href></Icon>",
            "      </IconStyle>",
            "    </Style>",
            '    <Style id="style-route">',
            "      <LineStyle>",
            "        <color>ccff6d2e</color>",
            "        <width>3.5</width>",
            "      </LineStyle>",
            "    </Style>",
        ]
    )


def export_plan_to_kml(plan: dict[str, Any], days_count: int = 7) -> str:
    all_days = sorted(plan.get("days") or [], key=lambda d: d.get("dayNumber", 0))
    clamped = max(1, min(len(all_days) or 1, days_count))
    selected = all_days[:clamped]
    stay_zones = plan.get("stayZones") or {}
    restaurants = plan.get("restaurants") or {}

    doc_name = f'{plan.get("title") or plan.get("slug") or "Travel Plan"} ({len(selected)}日行程)'
    doc_desc = "\n".join(
        [
            p
            for p in [
                f'区域：{plan["regionLabel"]}' if plan.get("regionLabel") else "",
                f'线路：{plan["segmentLabel"]}' if plan.get("segmentLabel") else "",
                plan.get("intro") or "",
                "由寰宇行迹（huanyu-travel-atlas）导出，可直接导入 Google My Maps / Google Earth。",
            ]
            if p
        ]
    )

    folders: list[str] = []
    for day in selected:
        items: list[str] = []
        route_coords: list[str] = []
        for block in day.get("hourlyBlocks") or []:
            lat, lng = block.get("lat"), block.get("lng")
            if not _valid_coord(lat, lng):
                continue
            route_coords.append(f"{lng},{lat},0")
            desc_parts = [
                f'[{BLOCK_TYPE_LABELS.get(block.get("type", ""), "行程")}] {block.get("timeRange", "")}'.strip(),
                f'当地名：{block["localName"]}' if block.get("localName") else "",
                block.get("intro") or "",
                block.get("details") or "",
                f'预算：¥{block.get("estimatedCostRmb", 0)}（{block.get("costNote", "")}）'
                if block.get("costNote")
                else f'预算：¥{block.get("estimatedCostRmb", 0)}',
            ]
            tg = block.get("transitGuide")
            if isinstance(tg, dict):
                desc_parts.append(
                    f'公交：{tg.get("mode", "")} {tg.get("lineName", "")} | 票价：{tg.get("fareLocal", "")} (约¥{tg.get("fareRmb", 0)}) | 时刻：{tg.get("timetable", "")}'.strip()
                )
            if block.get("googleMapsPlaceUrl"):
                desc_parts.append(f'地图：{block["googleMapsPlaceUrl"]}')
            tr = f'{block["timeRange"]} ' if block.get("timeRange") else ""
            items.append(
                _kml_placemark(
                    f'{tr}{block.get("title") or "未命名点位"}',
                    "\n".join(x for x in desc_parts if x),
                    _style_for_block(block.get("type", "")),
                    float(lat),
                    float(lng),
                )
            )

        if len(route_coords) >= 2:
            items.append(
                "\n".join(
                    [
                        "      <Placemark>",
                        f'        <name>{xml_escape(f"Day {day.get("dayNumber")} 动线轨迹")}</name>',
                        f'        <description>{xml_escape(f"{day.get("cityZh", "")} 第{day.get("dayNumber")}日行程连线")}</description>',
                        "        <styleUrl>#style-route</styleUrl>",
                        "        <LineString>",
                        "          <tessellate>1</tessellate>",
                        f'          <coordinates>{" ".join(route_coords)}</coordinates>',
                        "        </LineString>",
                        "      </Placemark>",
                    ]
                )
            )

        zone = stay_zones.get(day.get("stayZoneId"))
        if isinstance(zone, dict) and isinstance(zone.get("hotels"), list):
            top_hotels = sorted(zone["hotels"], key=lambda h: -(h.get("rating") or 0))[:3]
            for h in top_hotels:
                if not _valid_coord(h.get("lat"), h.get("lng")):
                    continue
                price_label = f'¥{h.get("minPriceRmb", "?")}-{h.get("maxPriceRmb", "?")}/晚'
                desc = "\n".join(
                    x
                    for x in [
                        f'[推荐住宿 · {zone.get("areaName") or zone.get("cityZh") or ""}]',
                        f'当地名：{h["localName"]}' if h.get("localName") else "",
                        f'房型：{h.get("roomType", "")} | 评分：{h.get("rating", "-")} ({h.get("reviewCount", 0)}评) | 参考价：{price_label}',
                        f'超预算备注：{h["fallbackNote"]}' if h.get("isOverBudgetFallback") and h.get("fallbackNote") else "",
                        h.get("intro") or "",
                        f'地图：{h["googleMapsUrl"]}' if h.get("googleMapsUrl") else "",
                    ]
                    if x
                )
                items.append(
                    _kml_placemark(
                        f'住宿推荐：{h.get("name") or "推荐酒店"}',
                        desc,
                        "style-hotel",
                        float(h["lat"]),
                        float(h["lng"]),
                    )
                )

        meals = day.get("meals") or {}
        seen_rest: dict[str, list[str]] = {}
        for slot in ("breakfast", "lunch", "dinner"):
            for rid in meals.get(slot) or []:
                seen_rest.setdefault(rid, []).append(MEAL_LABELS[slot])
        for rid, slots in seen_rest.items():
            rest = restaurants.get(rid)
            if not isinstance(rest, dict) or not _valid_coord(rest.get("lat"), rest.get("lng")):
                continue
            slot_txt = "/".join(slots)
            desc = "\n".join(
                x
                for x in [
                    f'[美食推荐 · {slot_txt}] {rest.get("cuisineType", "")}',
                    f'当地名：{rest["localName"]}' if rest.get("localName") else "",
                    f'人均：¥{rest.get("avgPriceRmb", "?")} | Google评分：{rest.get("googleRating", "-")} ({rest.get("googleReviewCount", 0)}评)',
                    rest.get("intro") or "",
                    f'精选评价：{rest["googleReviewExcerpt"]}' if rest.get("googleReviewExcerpt") else "",
                    f'地图：{rest["googleMapsUrl"]}' if rest.get("googleMapsUrl") else "",
                ]
                if x
            )
            items.append(
                _kml_placemark(
                    f'餐饮({slot_txt})：{rest.get("name") or rid}',
                    desc,
                    "style-meal",
                    float(rest["lat"]),
                    float(rest["lng"]),
                )
            )

        folders.append(
            "\n".join(
                [
                    "    <Folder>",
                    f'      <name>{xml_escape(f"Day {day.get("dayNumber")} · {day.get("title") or day.get("cityZh") or ""}")}</name>',
                    f'      <description>{xml_escape((f"{day["cityZh"]} | " if day.get("cityZh") else "") + (day.get("intro") or ""))}</description>',
                    "\n".join(items),
                    "    </Folder>",
                ]
            )
        )

    return "\n".join(
        [
            '<?xml version="1.0" encoding="UTF-8"?>',
            '<kml xmlns="http://www.opengis.net/kml/2.2">',
            "  <Document>",
            f"    <name>{xml_escape(doc_name)}</name>",
            f"    <description>{xml_escape(doc_desc)}</description>",
            _kml_styles(),
            "\n".join(folders),
            "  </Document>",
            "</kml>",
            "",
        ]
    )


# ---------------------------------------------------------------------------
# Subcommand handlers
# ---------------------------------------------------------------------------


def cmd_search(args: argparse.Namespace) -> int:
    world = load_world_map()
    canonical_plans = load_plan_index().get("plans") or []
    custom_plans = load_custom_index().get("plans") or []
    custom_by_base: dict[str, list[str]] = {}
    for cp in custom_plans:
        if cp.get("baseSlug"):
            custom_by_base.setdefault(cp["baseSlug"], []).append(cp["slug"])

    rows: list[dict[str, Any]] = []
    if args.custom_only:
        rows = list(custom_plans)
    else:
        rows = list(custom_plans) + list(canonical_plans)

    # Normalize continent filter
    target_continent: str | None = None
    if args.continent:
        key = args.continent.strip().lower()
        target_continent = CONTINENT_ALIASES.get(key, args.continent.strip())

    q = (args.query or "").strip().lower()
    season_q = (args.season or "").strip().lower()
    country_q = (args.country or "").strip().lower()

    filtered: list[dict[str, Any]] = []
    for item in rows:
        iso = str(item.get("countryIso2") or "").upper()
        wc = world.get(iso, {})
        continent = wc.get("continent", "")

        if target_continent:
            if target_continent == "Americas":
                if continent not in ("North America", "South America"):
                    continue
            elif continent.lower() != target_continent.lower():
                continue

        if args.collection and item.get("collection") != args.collection:
            continue

        if country_q:
            hay_c = " ".join(
                [iso, str(item.get("countryNameZh", "")), str(wc.get("nameEn", "")), str(wc.get("capitalZh", "")), str(wc.get("capitalEn", ""))]
            ).lower()
            if country_q not in hay_c:
                continue

        if args.self_drive and not item.get("isSelfDriveRecommended"):
            continue
        if args.no_self_drive and item.get("isSelfDriveRecommended"):
            continue

        if args.max_7d is not None and (item.get("estimated7DayTotalRmb") or 0) > args.max_7d:
            continue
        if args.max_15d is not None and (item.get("estimated15DayTotalRmb") or 0) > args.max_15d:
            continue

        overall = (item.get("score") or {}).get("overall") or 0
        if args.min_score is not None and overall < args.min_score:
            continue

        if season_q and season_q not in str(item.get("bestSeason", "")).lower():
            continue

        if q:
            hay = " ".join(
                [
                    str(item.get("slug", "")),
                    str(item.get("baseSlug", "")),
                    iso,
                    str(item.get("countryNameZh", "")),
                    str(wc.get("nameEn", "")),
                    str(wc.get("capitalZh", "")),
                    str(wc.get("capitalEn", "")),
                    str(item.get("regionLabel", "")),
                    str(item.get("title", "")),
                    str(item.get("segmentLabel", "")),
                    str(item.get("intro", "")),
                    str(item.get("archetype", "")),
                    str(item.get("bestSeason", "")),
                    continent,
                ]
            ).lower()
            tokens = [t for t in q.split() if t]
            if not all(tok in hay for tok in tokens):
                continue

        enriched = dict(item)
        enriched["continent"] = continent
        enriched["customVariants"] = custom_by_base.get(item.get("slug", ""), []) if item.get("source") != "custom" else []
        filtered.append(enriched)

    sort_key = args.sort or "overall"
    if sort_key == "budget7":
        filtered.sort(key=lambda x: (x.get("estimated7DayTotalRmb") or 999999, x.get("slug", "")))
    elif sort_key == "budget15":
        filtered.sort(key=lambda x: (x.get("estimated15DayTotalRmb") or 999999, x.get("slug", "")))
    else:
        filtered.sort(
            key=lambda x: (
                -((x.get("score") or {}).get(sort_key) or 0),
                x.get("slug", ""),
            )
        )

    total_matched = len(filtered)
    shown = filtered[: max(1, args.limit)]

    if args.json:
        print(json.dumps({"total": total_matched, "shown": len(shown), "results": shown}, ensure_ascii=False, indent=2))
        return 0

    if not shown:
        print("未找到匹配的旅行线路。可尝试放宽关键词、预算或大洲筛选条件。")
        return 0

    print(f"找到 **{total_matched}** 条匹配线路（显示前 **{len(shown)}** 条，按 `{sort_key}` 排序）：\n")
    print("| slug | 国家/区域 | 标题 | 评分 | 7日/15日估算 | 自驾 | 最佳季节 | 状态 |")
    print("| --- | --- | --- | ---: | ---: | :---: | --- | --- |")
    for r in shown:
        sc = (r.get("score") or {}).get("overall", "-")
        b7 = f"¥{int(r.get('estimated7DayTotalRmb', 0)):,}"
        b15 = f"¥{int(r.get('estimated15DayTotalRmb', 0)):,}"
        sd = "是" if r.get("isSelfDriveRecommended") else "否"
        bs = str(r.get("bestSeason", "")).replace("|", "/")
        if len(bs) > 26:
            bs = bs[:25] + "…"
        if r.get("source") == "custom":
            st = f"定制(基于 `{r.get('baseSlug')}`)"
        elif r.get("customVariants"):
            st = f"原版(已有{len(r['customVariants'])}个定制)"
        else:
            st = "原版"
        region = f"{r.get('countryNameZh', '')} · {r.get('regionLabel', '')}".replace("|", "/")
        title = str(r.get("title", "")).replace("|", "/")
        print(f"| `{r.get('slug')}` | {region} | {title} | {sc} | {b7} / {b15} | {sd} | {bs} | {st} |")
    return 0


def _fmt_scores(score: dict[str, Any]) -> str:
    return (
        f"综合 {score.get('overall', '-')} | 风景 {score.get('scenery', '-')} | "
        f"人文 {score.get('culture', '-')} | 性价比 {score.get('value', '-')} | "
        f"美食 {score.get('food', '-')} | 交通 {score.get('transitEase', '-')}"
    )


def _print_overview(plan: dict[str, Any]) -> None:
    print(f"## 方案总览：{plan.get('title')}")
    print(f"- **slug**: `{plan.get('slug')}` | **国家**: {plan.get('countryNameZh')} ({plan.get('countryIso2')}) | **区域**: {plan.get('regionLabel')}")
    print(f"- **合集**: {COLLECTION_LABELS.get(plan.get('collection', ''), plan.get('collection'))} | **类型**: {plan.get('archetype')} | **自驾推荐**: {'是' if plan.get('isSelfDriveRecommended') else '否'}")
    print(f"- **分段**: {plan.get('segmentLabel')} | **天数**: {len(plan.get('days') or [])} 天")
    cur = plan.get("currency") or {}
    print(f"- **货币**: {cur.get('code')} ({cur.get('symbol')})，参考汇率 `1 {cur.get('code')} ≈ {cur.get('rmbRate')} RMB`")
    print(f"- **评分**: {_fmt_scores(plan.get('score') or {})}")
    print(f"- **最佳季节**: {(plan.get('seasons') or {}).get('bestSeason', '-')}")
    print(f"- **估算总预算**: 7日 ¥{estimate_trip_total(plan, 7):,} / 15日 ¥{estimate_trip_total(plan, 15):,}（武汉往返大交通 ¥{int((plan.get('costSummary') or {}).get('wuhanRoundTripRmb', 0)):,}）")
    print(f"\n> {plan.get('intro', '')}\n")
    print(plan.get("details", ""))


def _print_departure(plan: dict[str, Any]) -> None:
    wd = plan.get("wuhanDeparture") or {}
    print("## 武汉出发大交通")
    print(f"> {wd.get('intro', '')}\n")
    if wd.get("details"):
        print(wd["details"] + "\n")
    for idx, opt in enumerate(wd.get("options") or [], 1):
        print(f"### 方案 {idx}：{opt.get('mode')}（往返约 ¥{opt.get('roundTripRmb', 0):,}）")
        print(f"- 路线：{opt.get('route')}")
        print(f"- 航司/车次：{opt.get('carriers')} | 耗时：{opt.get('duration')}")
        print(f"- 贴士：{opt.get('tips')}\n")


def _print_selfdrive(plan: dict[str, Any]) -> None:
    sd = plan.get("selfDriveGuide")
    if not isinstance(sd, dict):
        print("## 自驾指南\n该线路无专门自驾方案（建议以公共交通/包车为主）。")
        return
    print("## 自驾指南（含武汉直驾对比）")
    print(f"> {sd.get('intro', '')}\n")
    print(sd.get("details", "") + "\n")
    print(f"- 枢纽取车城：{sd.get('hubCity')} | 推荐车型：{sd.get('recommendedVehicle')}")
    print(f"- 总里程：{sd.get('totalDrivingKm')} km | 日租参考：¥{sd.get('dailyRentalRmb')}/天 | 油费估算：¥{sd.get('estimatedFuelRmb')} | 过路费估算：¥{sd.get('estimatedTollsRmb')}")
    print(f"- 路况：{sd.get('roadConditions')}")
    print(f"- 海拔与安全：{sd.get('altitudeAndSafetyTips')}")
    cmp_obj = sd.get("wuhanDirectDriveComparison") or {}
    if cmp_obj:
        print("\n### 武汉直接自驾出发 vs 飞/高铁至枢纽租车")
        print(f"- 高速路线：{cmp_obj.get('highwayRoute')}")
        print(f"- 武汉出发总里程：{cmp_obj.get('totalKmFromWuhan')} km | 额外天数：+{cmp_obj.get('extraDrivingDays')} 天")
        print(f"- 估算过路费：¥{cmp_obj.get('estimatedTollsRmb')} | 估算油费：¥{cmp_obj.get('estimatedFuelRmb')}")
        print(f"- **结论**：{cmp_obj.get('verdict')}")


def _print_restrictions(plan: dict[str, Any]) -> None:
    fr = plan.get("foreignerRestrictions") or {}
    print("## 签证、驾照、支付与外国人限制")
    print(f"> {fr.get('intro', '')}\n")
    if fr.get("details"):
        print(fr["details"] + "\n")
    print(f"- **签证政策**：{fr.get('visaPolicy')}")
    print(f"- **驾照政策**：{fr.get('drivingLicensePolicy')}")
    print(f"- **支付与现金**：{fr.get('paymentAndCash')}")
    print(f"- **本地App门槛**：{fr.get('localAppBarriers')}")
    tips = fr.get("permitsAndSafetyTips") or []
    if tips:
        print("- **许可与安全提醒**：")
        for t in tips:
            print(f"  - {t}")


def _print_sim(plan: dict[str, Any]) -> None:
    print("## 电话卡 / eSIM 多渠道对比")
    print("| 渠道 | 运营商 | 套餐 | 天数 | 价格 | 难度(1-5) | 实名 |")
    print("| --- | --- | --- | ---: | ---: | :---: | :---: |")
    for s in plan.get("simOptions") or []:
        rn = "是" if s.get("realNameRequired") else "否"
        print(f"| {s.get('channel')} | {s.get('provider')} | {s.get('dataPlan')} | {s.get('validityDays')}天 | ¥{s.get('priceRmb')} | {s.get('difficulty')} | {rn} |")
    print()
    for s in plan.get("simOptions") or []:
        print(f"- **{s.get('channel')}**：{s.get('intro')} {s.get('details')} 链接：{s.get('purchaseLink')}")


def _print_seasons(plan: dict[str, Any]) -> None:
    se = plan.get("seasons") or {}
    print("## 四季旅行建议")
    print(f"- **最佳季节**：{se.get('bestSeason')}")
    print(f"> {se.get('intro', '')}\n")
    for sk in SEASON_KEYS:
        so = se.get(sk) or {}
        print(f"### {SEASON_LABELS[sk]}季（{so.get('tempRangeC', '-')} | 人流：{so.get('crowdLevel', '-')} | 价格指数：{so.get('priceIndex', '-')}）")
        print(f"- 速览：{so.get('intro', '')}")
        print(f"- 亮点：{so.get('highlights', '')}")
        print(f"- 详述：{so.get('details', '')}\n")


def _print_stays(plan: dict[str, Any], zone_filter: str | None = None, month: int | None = None, verbose: bool = False) -> None:
    print("## 住宿片区与高性价比酒店推荐")
    zones = plan.get("stayZones") or {}
    for zid, z in zones.items():
        if zone_filter and zid != zone_filter:
            continue
        print(f"\n### {z.get('cityZh')} · {z.get('areaName')} (`{zid}`)")
        print(f"> {z.get('intro', '')}\n")
        if verbose and z.get("details"):
            print(z["details"] + "\n")
        m_header = f"{month}月四平台均价" if month else "12个月均价(低/均/高)"
        print(f"| 酒店 | 房型 | 评分(评数) | 基础价带 | {m_header} | 备选 | 地图 |")
        print("| --- | --- | :---: | --- | --- | :---: | --- |")
        for h in z.get("hotels") or []:
            fb = "超预算" if h.get("isOverBudgetFallback") else "达标"
            if month:
                m_avg, pp = hotel_month_avg(h, month)
                if m_avg is not None:
                    p_str = " / ".join(f"{k}:¥{int(v)}" for k, v in pp.items())
                    trend_col = f"¥{m_avg:.0f} ({p_str})"
                else:
                    trend_col = "-"
            else:
                lo, av, hi = hotel_price_range_12m(h)
                trend_col = f"¥{int(lo)}/¥{int(av)}/¥{int(hi)}" if lo is not None else "-"
            name_disp = f"{h.get('name')} ({h.get('localName')})" if h.get("localName") else h.get("name")
            print(
                f"| {name_disp} | {h.get('roomType')} | {h.get('rating')} ({h.get('reviewCount')}) | "
                f"¥{h.get('minPriceRmb')}-{h.get('maxPriceRmb')} | {trend_col} | {fb} | [地图]({h.get('googleMapsUrl')}) |"
            )
        if verbose:
            for h in z.get("hotels") or []:
                print(f"\n- **{h.get('name')}** (`{h.get('id')}`)：{h.get('intro')} {h.get('details')}")
                if h.get("fallbackNote"):
                    print(f"  - 超预算说明：{h['fallbackNote']}")
                bl = h.get("bookingLinks") or {}
                if bl:
                    links = " | ".join(f"[{k}]({v})" for k, v in bl.items())
                    print(f"  - 比价链接：{links}")


def _print_restaurants(
    plan: dict[str, Any],
    people: int = 2,
    meal_filter: str | None = None,
    day_filter: int | None = None,
    verbose: bool = False,
) -> None:
    rests = plan.get("restaurants") or {}
    pk = str(max(1, min(4, people)))
    title = f"## 餐馆推荐与 {pk} 人点菜方案"
    if day_filter is not None:
        days = plan.get("days") or []
        target = next((d for d in days if d.get("dayNumber") == day_filter), None)
        if not target:
            print(f"未找到 Day {day_filter}。")
            return
        print(f"{title}（Day {day_filter} · {target.get('cityZh')}）")
        meals = target.get("meals") or {}
        slots = [meal_filter] if meal_filter else ["breakfast", "lunch", "dinner"]
        for slot in slots:
            print(f"\n### {MEAL_LABELS.get(slot, slot)}")
            for rid in meals.get(slot) or []:
                r = rests.get(rid)
                if not r:
                    continue
                _print_one_restaurant(r, pk, verbose=verbose)
        return

    print(title)
    for rid, r in rests.items():
        if meal_filter and meal_filter not in (r.get("mealTypes") or []):
            continue
        _print_one_restaurant(r, pk, verbose=verbose)


def _print_one_restaurant(r: dict[str, Any], pk: str, verbose: bool = False) -> None:
    op = (r.get("orderingPlans") or {}).get(pk) or {}
    dishes = "、".join(f"{d.get('nameZh')}({d.get('portion')}, ¥{d.get('priceRmb')})" for d in op.get("dishes") or [])
    mtypes = "/".join(MEAL_LABELS.get(m, m) for m in r.get("mealTypes") or [])
    print(
        f"- **{r.get('name')}** (`{r.get('id')}` | {r.get('cityZh')} | {r.get('cuisineType')} | {mtypes}) "
        f"— 人均 ¥{r.get('avgPriceRmb')} | 评分 {r.get('googleRating')} ({r.get('googleReviewCount')}评)"
    )
    print(f"  - 速览：{r.get('intro')}")
    if verbose:
        print(f"  - 详述：{r.get('details')}")
        print(f"  - 评价摘录（{', '.join(r.get('reviewSources') or [])}）：{r.get('googleReviewExcerpt')}")
        print(f"  - 地图：{r.get('googleMapsUrl')}")
    if op:
        print(f"  - {pk}人点菜（总 ¥{op.get('totalRmb')} / 人均 ¥{op.get('perPersonRmb')}）：{dishes}。*{op.get('orderingTip')}*")


def _print_day_detail(plan: dict[str, Any], day: dict[str, Any], people: int = 2, show_meals: bool = True) -> None:
    tier_lbl = "核心段 Core" if day.get("tier") == "core" else "延长段 Extension"
    print(f"\n### Day {day.get('dayNumber')} [{tier_lbl}] · {day.get('title')}（{day.get('cityZh')}）")
    print(f"- **住宿片区**: `{day.get('stayZoneId')}` — {day.get('nightStayIntro')}")
    print(f"- **基础交通**: ¥{day.get('dailyBaseTransportRmb', 0)} | **门票**: ¥{day.get('dailyTicketsRmb', 0)}")
    print(f"- **速览**: {day.get('intro')}")
    print(f"- **详述**: {day.get('details')}\n")
    print("| 时间 | 类型 | 环节 | 费用 | 速览 / 关键交通指引 |")
    print("| --- | :---: | --- | ---: | --- |")
    for b in day.get("hourlyBlocks") or []:
        t_lbl = BLOCK_TYPE_LABELS.get(b.get("type", ""), b.get("type", ""))
        cost = f"¥{b.get('estimatedCostRmb', 0)}"
        note = str(b.get("intro", "")).replace("|", "/")
        tg = b.get("transitGuide")
        if isinstance(tg, dict):
            note += f" 〔{tg.get('mode','')} {tg.get('lineName','')}，{tg.get('fareLocal','')}；上车：{tg.get('boardingSpotFinder','')}〕"
        print(f"| {b.get('timeRange')} | {t_lbl} | {b.get('title')} | {cost} | {note} |")
    if show_meals:
        rests = plan.get("restaurants") or {}
        pk = str(max(1, min(4, people)))
        meals = day.get("meals") or {}
        print("\n**当日餐饮候选（每餐展示前 3 家，完整清单可用 `--section meals --day N`）：**")
        for slot in ("breakfast", "lunch", "dinner"):
            rlist = meals.get(slot) or []
            snippets = []
            for rid in rlist[:3]:
                r = rests.get(rid)
                if not r:
                    continue
                op = (r.get("orderingPlans") or {}).get(pk) or {}
                snippets.append(f"{r.get('name')}(¥{r.get('avgPriceRmb')}, {r.get('googleRating')}★, {op.get('orderingTip','')})")
            print(f"- {MEAL_LABELS[slot]}（共{len(rlist)}家）：" + "；".join(snippets))


def _print_days_outline(plan: dict[str, Any], day_range: tuple[int, int] | None = None) -> None:
    print("## 每日行程总览")
    print("| 天 | 分段 | 城市 | 主题 | 住宿片区 | 交通/门票 | 时段数 |")
    print("| :---: | :---: | --- | --- | --- | ---: | :---: |")
    for d in sorted(plan.get("days") or [], key=lambda x: x.get("dayNumber", 0)):
        dn = d.get("dayNumber", 0)
        if day_range and not (day_range[0] <= dn <= day_range[1]):
            continue
        tier = "Core" if d.get("tier") == "core" else "Ext"
        bt = f"¥{d.get('dailyBaseTransportRmb', 0)}/¥{d.get('dailyTicketsRmb', 0)}"
        print(f"| Day {dn} | {tier} | {d.get('cityZh')} | {d.get('title')} | `{d.get('stayZoneId')}` | {bt} | {len(d.get('hourlyBlocks') or [])} |")


def _print_transit(plan: dict[str, Any], day_range: tuple[int, int] | None = None) -> None:
    print("## 公共交通与上车点精确指南")
    found = 0
    for d in sorted(plan.get("days") or [], key=lambda x: x.get("dayNumber", 0)):
        dn = d.get("dayNumber", 0)
        if day_range and not (day_range[0] <= dn <= day_range[1]):
            continue
        tblocks = [b for b in (d.get("hourlyBlocks") or []) if b.get("type") == "transit" and isinstance(b.get("transitGuide"), dict)]
        if not tblocks:
            continue
        print(f"\n### Day {dn} · {d.get('cityZh')}")
        for b in tblocks:
            found += 1
            tg = b["transitGuide"]
            print(f"- **{b.get('timeRange')} {b.get('title')}** — {tg.get('mode')} `{tg.get('lineName')}`")
            print(f"  - 票价：{tg.get('fareLocal')}（约 ¥{tg.get('fareRmb', 0)}）| 购票：{tg.get('ticketingMethod')}")
            print(f"  - 时刻：{tg.get('timetable')}")
            print(f"  - 上车点指引：{tg.get('boardingSpotFinder')}")
            print(f"  - 贴士：{tg.get('intro')} {tg.get('details')}")
    if found == 0:
        print("所选范围内无公共交通时段。")


def _print_cost(plan: dict[str, Any]) -> None:
    cs = plan.get("costSummary") or {}
    days_len = len(plan.get("days") or [])
    print("## 预算汇总口径")
    print(f"- 武汉往返大交通：¥{cs.get('wuhanRoundTripRmb', 0):,}")
    print(f"- 签证费：¥{cs.get('visaRmb', 0):,}")
    print(f"- 电话卡/eSIM：¥{cs.get('simRmb', 0):,}")
    print(f"- 每日机动预备金：¥{cs.get('contingencyPerDayRmb', 0):,}/天")
    print(f"- 7日标准估算：¥{estimate_trip_total(plan, min(7, days_len)):,} | {days_len}日标准估算：¥{estimate_trip_total(plan, days_len):,}")
    print(f"- **说明**：{cs.get('note', '')}")


def _print_custom_meta(plan: dict[str, Any]) -> None:
    meta = plan.get("_customization")
    if not isinstance(meta, dict):
        print("（此方案为原版策划方案，无定制历史。）")
        return
    print("## 定制化元数据与反馈历史")
    print(f"- 基础原版：`{meta.get('baseSlug')}` | 变体名：`{meta.get('variant')}`")
    print(f"- 创建时间：{meta.get('createdAt')} | 最近更新：{meta.get('updatedAt')}")
    prof = meta.get("appliedProfile")
    if isinstance(prof, dict):
        non_empty = {k: v for k, v in prof.items() if v not in (None, "", [], {}) and k != "updatedAt"}
        if non_empty:
            print(f"- 创建时偏好快照：`{json.dumps(non_empty, ensure_ascii=False)}`")
    fb = meta.get("feedbackHistory") or []
    if fb:
        print("\n### 反馈记录")
        for idx, item in enumerate(fb, 1):
            print(f"{idx}. [{item.get('timestamp', '')}] {item.get('feedback', '')}")
    cl = meta.get("changeLog") or []
    if cl:
        print("\n### 变更日志")
        for idx, item in enumerate(cl, 1):
            print(f"{idx}. [{item.get('timestamp', '')}] {item.get('summary', '')}")


def _parse_day_range(raw: str | None) -> tuple[int, int] | None:
    if not raw:
        return None
    m = re.match(r"^\s*(\d+)\s*(?:-\s*(\d+))?\s*$", raw)
    if not m:
        raise ValueError(f"Invalid --days range: {raw!r} (expected e.g. '1-7' or '3')")
    a = int(m.group(1))
    b = int(m.group(2)) if m.group(2) else a
    if a > b:
        a, b = b, a
    return a, b


def cmd_show(args: argparse.Namespace) -> int:
    path, src = resolve_plan_path(args.slug, args.source)
    plan = read_json(path)
    variants = find_variants_for_base(args.slug) if src == "canonical" else []

    if args.json:
        out = dict(plan)
        if args.section not in ("all", "all-compact"):
            sec_map = {
                "departure": "wuhanDeparture",
                "selfdrive": "selfDriveGuide",
                "restrictions": "foreignerRestrictions",
                "sim": "simOptions",
                "seasons": "seasons",
                "stays": "stayZones",
                "restaurants": "restaurants",
                "days": "days",
                "cost": "costSummary",
                "custom-meta": "_customization",
            }
            if args.section == "day" and args.day:
                out = next((d for d in plan.get("days") or [] if d.get("dayNumber") == args.day), {})
            elif args.section in sec_map:
                out = plan.get(sec_map[args.section])
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    src_badge = "定制版" if src == "custom" else "原版"
    print(f"# [{src_badge}] {plan.get('title')} (`{plan.get('slug')}`)\n")
    if variants:
        print(f"> 提示：该原版方案已有定制变体：{', '.join(f'`{v}`' for v in variants)}\n")

    day_range = _parse_day_range(args.days)
    sec = args.section

    if sec == "summary":
        _print_overview(plan)
        print()
        _print_days_outline(plan, day_range)
        print()
        _print_cost(plan)
        if src == "custom":
            print()
            _print_custom_meta(plan)
    elif sec == "overview":
        _print_overview(plan)
    elif sec == "departure":
        _print_departure(plan)
    elif sec == "selfdrive":
        _print_selfdrive(plan)
    elif sec == "restrictions":
        _print_restrictions(plan)
    elif sec == "sim":
        _print_sim(plan)
    elif sec == "seasons":
        _print_seasons(plan)
    elif sec == "stays":
        _print_stays(plan, zone_filter=args.zone, month=args.month, verbose=args.verbose)
    elif sec == "restaurants":
        _print_restaurants(plan, people=args.people, meal_filter=args.meal, day_filter=args.day, verbose=args.verbose)
    elif sec == "meals":
        _print_restaurants(plan, people=args.people, meal_filter=args.meal, day_filter=args.day, verbose=True)
    elif sec == "days":
        if day_range and args.verbose:
            for d in sorted(plan.get("days") or [], key=lambda x: x.get("dayNumber", 0)):
                if day_range[0] <= d.get("dayNumber", 0) <= day_range[1]:
                    _print_day_detail(plan, d, people=args.people)
        else:
            _print_days_outline(plan, day_range)
    elif sec == "day":
        if args.day is None:
            print("错误：`--section day` 需要配合 `--day <N>`。", file=sys.stderr)
            return 1
        target = next((d for d in plan.get("days") or [] if d.get("dayNumber") == args.day), None)
        if not target:
            print(f"错误：未找到 Day {args.day}（共 {len(plan.get('days') or [])} 天）。", file=sys.stderr)
            return 1
        _print_day_detail(plan, target, people=args.people, show_meals=True)
    elif sec == "transit":
        _print_transit(plan, day_range=day_range)
    elif sec == "cost":
        _print_cost(plan)
    elif sec == "custom-meta":
        _print_custom_meta(plan)
    elif sec == "all-compact":
        _print_overview(plan)
        print()
        _print_departure(plan)
        if isinstance(plan.get("selfDriveGuide"), dict):
            print()
            _print_selfdrive(plan)
        print()
        _print_restrictions(plan)
        print()
        _print_sim(plan)
        print()
        _print_seasons(plan)
        print()
        _print_stays(plan, month=args.month, verbose=False)
        print()
        _print_days_outline(plan, day_range)
        print()
        _print_cost(plan)
    else:
        print(f"错误：不支持的 section `{sec}`。", file=sys.stderr)
        return 1
    return 0


def cmd_budget(args: argparse.Namespace) -> int:
    path, src = resolve_plan_path(args.slug, args.source)
    plan = read_json(path)
    all_days = sorted(plan.get("days") or [], key=lambda d: d.get("dayNumber", 0))
    days_count = max(1, min(len(all_days), args.days))
    selected_days = all_days[:days_count]
    people = max(1, args.people)
    if args.per_bed:
        rooms = people
        room_mode = f"按床位/单人计（{rooms} 份）"
    elif args.rooms is not None:
        rooms = max(1, args.rooms)
        room_mode = f"指定 {rooms} 间"
    else:
        rooms = math.ceil(people / 2) if people >= 2 else 1
        room_mode = f"默认 {rooms} 间（双人拼房）" if people >= 2 else "1 间/床"

    cs = plan.get("costSummary") or {}
    dep_rmb = float(args.departure_rmb) if args.departure_rmb is not None else float(cs.get("wuhanRoundTripRmb") or 0)
    visa_rmb = float(cs.get("visaRmb") or 0)
    sim_rmb = float(cs.get("simRmb") or 0)
    contingency_day = float(cs.get("contingencyPerDayRmb") or 0)
    stay_zones = plan.get("stayZones") or {}
    restaurants = plan.get("restaurants") or {}

    daily_rows: list[dict[str, Any]] = []
    tot_hotel_group = 0.0
    tot_meals_pp = 0.0
    tot_trans_pp = 0.0
    tot_tickets_pp = 0.0
    tot_cont_pp = 0.0

    for d in selected_days:
        zid = d.get("stayZoneId")
        if args.hotel_price is not None:
            night_unit = float(args.hotel_price)
        else:
            night_unit = estimate_zone_night_price(stay_zones.get(zid), month=args.month)
        hotel_day_group = night_unit * rooms
        hotel_day_pp = hotel_day_group / people

        meals = d.get("meals") or {}
        b_p = estimate_meal_price(restaurants, meals.get("breakfast"), people=people) * args.meal_scale
        l_p = estimate_meal_price(restaurants, meals.get("lunch"), people=people) * args.meal_scale
        d_p = estimate_meal_price(restaurants, meals.get("dinner"), people=people) * args.meal_scale
        meals_pp = b_p + l_p + d_p

        trans_pp = float(d.get("dailyBaseTransportRmb") or 0)
        tickets_pp = float(d.get("dailyTicketsRmb") or 0)
        cont_pp = contingency_day

        tot_hotel_group += hotel_day_group
        tot_meals_pp += meals_pp
        tot_trans_pp += trans_pp
        tot_tickets_pp += tickets_pp
        tot_cont_pp += cont_pp

        daily_rows.append(
            {
                "dayNumber": d.get("dayNumber"),
                "cityZh": d.get("cityZh"),
                "stayZoneId": zid,
                "nightUnitRmb": round(night_unit),
                "hotelPerPersonRmb": round(hotel_day_pp),
                "mealsPerPersonRmb": round(meals_pp),
                "transportPerPersonRmb": round(trans_pp),
                "ticketsPerPersonRmb": round(tickets_pp),
                "contingencyPerPersonRmb": round(cont_pp),
                "dayTotalPerPersonRmb": round(hotel_day_pp + meals_pp + trans_pp + tickets_pp + cont_pp),
            }
        )

    selfdrive_group = 0.0
    selfdrive_detail = None
    if args.include_selfdrive and isinstance(plan.get("selfDriveGuide"), dict):
        sd = plan["selfDriveGuide"]
        scale = days_count / max(1, len(all_days))
        rental = float(sd.get("dailyRentalRmb") or 0) * days_count
        fuel = float(sd.get("estimatedFuelRmb") or 0) * scale
        tolls = float(sd.get("estimatedTollsRmb") or 0) * scale
        selfdrive_group = rental + fuel + tolls
        selfdrive_detail = {
            "rentalRmb": round(rental),
            "fuelRmb": round(fuel),
            "tollsRmb": round(tolls),
            "groupTotalRmb": round(selfdrive_group),
            "perPersonRmb": round(selfdrive_group / people),
        }

    fixed_pp = dep_rmb + visa_rmb + sim_rmb
    hotel_pp = tot_hotel_group / people
    selfdrive_pp = selfdrive_group / people
    total_pp = fixed_pp + hotel_pp + tot_meals_pp + tot_trans_pp + tot_tickets_pp + tot_cont_pp + selfdrive_pp
    total_group = total_pp * people

    result = {
        "slug": plan.get("slug"),
        "source": src,
        "days": days_count,
        "people": people,
        "rooms": rooms,
        "roomMode": room_mode,
        "month": args.month,
        "hotelOverrideRmb": args.hotel_price,
        "mealScale": args.meal_scale,
        "items": {
            "departureRoundTrip": {"perPerson": round(dep_rmb), "group": round(dep_rmb * people)},
            "visa": {"perPerson": round(visa_rmb), "group": round(visa_rmb * people)},
            "sim": {"perPerson": round(sim_rmb), "group": round(sim_rmb * people)},
            "accommodation": {"perPerson": round(hotel_pp), "group": round(tot_hotel_group)},
            "meals": {"perPerson": round(tot_meals_pp), "group": round(tot_meals_pp * people)},
            "dailyTransport": {"perPerson": round(tot_trans_pp), "group": round(tot_trans_pp * people)},
            "tickets": {"perPerson": round(tot_tickets_pp), "group": round(tot_tickets_pp * people)},
            "contingency": {"perPerson": round(tot_cont_pp), "group": round(tot_cont_pp * people)},
            "selfDrive": selfdrive_detail,
        },
        "totalPerPersonRmb": round(total_pp),
        "totalGroupRmb": round(total_group),
        "daily": daily_rows,
    }

    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0

    month_txt = f"{args.month}月（使用四平台12个月趋势均值）" if args.month else "基准最低达标价"
    if args.hotel_price is not None:
        month_txt = f"自定义 ¥{args.hotel_price}/晚"
    print(f"# 预算明细：{plan.get('title')} (`{plan.get('slug')}`)\n")
    print(f"- 天数：**{days_count} 天** | 人数：**{people} 人** | 房间：{room_mode} | 住宿口径：{month_txt} | 餐饮系数：`{args.meal_scale}`\n")
    print("| 项目 | 人均 (RMB) | 团队总计 (RMB) |")
    print("| --- | ---: | ---: |")
    print(f"| 武汉往返大交通 | ¥{round(dep_rmb):,} | ¥{round(dep_rmb * people):,} |")
    print(f"| 签证费 | ¥{round(visa_rmb):,} | ¥{round(visa_rmb * people):,} |")
    print(f"| 电话卡/eSIM | ¥{round(sim_rmb):,} | ¥{round(sim_rmb * people):,} |")
    print(f"| 住宿（{days_count}晚） | ¥{round(hotel_pp):,} | ¥{round(tot_hotel_group):,} |")
    print(f"| 餐饮（早中晚） | ¥{round(tot_meals_pp):,} | ¥{round(tot_meals_pp * people):,} |")
    print(f"| 当地基础交通 | ¥{round(tot_trans_pp):,} | ¥{round(tot_trans_pp * people):,} |")
    print(f"| 景点门票 | ¥{round(tot_tickets_pp):,} | ¥{round(tot_tickets_pp * people):,} |")
    print(f"| 机动预备金 | ¥{round(tot_cont_pp):,} | ¥{round(tot_cont_pp * people):,} |")
    if selfdrive_detail:
        print(
            f"| 自驾分摊（租车¥{selfdrive_detail['rentalRmb']:,}+油¥{selfdrive_detail['fuelRmb']:,}+过路¥{selfdrive_detail['tollsRmb']:,}） "
            f"| ¥{selfdrive_detail['perPersonRmb']:,} | ¥{selfdrive_detail['groupTotalRmb']:,} |"
        )
    print(f"| **合计** | **¥{round(total_pp):,}** | **¥{round(total_group):,}** |")

    print("\n## 逐日可变开销（人均）")
    print("| 天 | 城市 | 片区 | 房价/间 | 住宿/人 | 餐饮/人 | 交通/人 | 门票/人 | 预备金 | 当日小计 |")
    print("| :---: | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |")
    for r in daily_rows:
        print(
            f"| Day {r['dayNumber']} | {r['cityZh']} | `{r['stayZoneId']}` | ¥{r['nightUnitRmb']} | "
            f"¥{r['hotelPerPersonRmb']} | ¥{r['mealsPerPersonRmb']} | ¥{r['transportPerPersonRmb']} | "
            f"¥{r['ticketsPerPersonRmb']} | ¥{r['contingencyPerPersonRmb']} | ¥{r['dayTotalPerPersonRmb']} |"
        )
    if args.include_selfdrive and not selfdrive_detail:
        print("\n> 注：该方案无 `selfDriveGuide`，未计入租车/油费/过路费。")
    return 0


def cmd_compare(args: argparse.Namespace) -> int:
    plans: list[tuple[str, dict[str, Any]]] = []
    world = load_world_map()
    for slug in args.slugs:
        p, src = resolve_plan_path(slug, "auto")
        plans.append((src, read_json(p)))

    if args.json:
        out = []
        for src, pl in plans:
            out.append(
                {
                    "slug": pl.get("slug"),
                    "source": src,
                    "title": pl.get("title"),
                    "country": pl.get("countryNameZh"),
                    "region": pl.get("regionLabel"),
                    "score": pl.get("score"),
                    "archetype": pl.get("archetype"),
                    "bestSeason": (pl.get("seasons") or {}).get("bestSeason"),
                    "isSelfDriveRecommended": pl.get("isSelfDriveRecommended"),
                    "wuhanRoundTripRmb": (pl.get("costSummary") or {}).get("wuhanRoundTripRmb"),
                    "est7d": estimate_trip_total(pl, 7, month=args.month),
                    "est15d": estimate_trip_total(pl, 15, month=args.month),
                    "visa": (pl.get("foreignerRestrictions") or {}).get("visaPolicy"),
                    "intro": pl.get("intro"),
                }
            )
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0

    headers = ["维度"] + [f"`{pl.get('slug')}`" for _, pl in plans]
    print("| " + " | ".join(headers) + " |")
    print("| " + " | ".join(["---"] * len(headers)) + " |")

    def row(label: str, fn: Any) -> None:
        vals = [str(fn(src, pl)).replace("|", "/").replace("\n", " ") for src, pl in plans]
        print("| **" + label + "** | " + " | ".join(vals) + " |")

    row("标题", lambda s, p: p.get("title"))
    row("版本", lambda s, p: "定制版" if s == "custom" else "原版")
    row("国家 / 大洲", lambda s, p: f"{p.get('countryNameZh')} ({world.get(str(p.get('countryIso2','')).upper(), {}).get('continent','')})")
    row("区域", lambda s, p: p.get("regionLabel"))
    row("类型", lambda s, p: p.get("archetype"))
    row("综合评分", lambda s, p: f"{(p.get('score') or {}).get('overall','-')}（风景{(p.get('score') or {}).get('scenery','-')} / 人文{(p.get('score') or {}).get('culture','-')} / 性价比{(p.get('score') or {}).get('value','-')} / 美食{(p.get('score') or {}).get('food','-')} / 交通{(p.get('score') or {}).get('transitEase','-')}）")
    row("最佳季节", lambda s, p: (p.get("seasons") or {}).get("bestSeason", ""))
    row("武汉往返交通", lambda s, p: f"¥{int((p.get('costSummary') or {}).get('wuhanRoundTripRmb', 0)):,}")
    m_lbl = f"（{args.month}月）" if args.month else ""
    row(f"7日预算{m_lbl}", lambda s, p: f"¥{estimate_trip_total(p, 7, month=args.month):,}")
    row(f"15日预算{m_lbl}", lambda s, p: f"¥{estimate_trip_total(p, 15, month=args.month):,}")
    row("自驾推荐", lambda s, p: "是" if p.get("isSelfDriveRecommended") else "否")
    row("签证摘要", lambda s, p: ((p.get("foreignerRestrictions") or {}).get("visaPolicy", ""))[:80])
    row("亮点简介", lambda s, p: p.get("intro", ""))
    return 0


def cmd_profile(args: argparse.Namespace) -> int:
    sub = args.profile_cmd
    if sub == "show":
        prof = load_profile()
        if args.json:
            print(json.dumps(prof, ensure_ascii=False, indent=2))
            return 0
        print("## 用户旅行偏好档案")
        print(f"- **更新时间**: {prof.get('updatedAt') or '尚未设置'}")
        print(f"- **出发城市**: {prof.get('departureCity') or '武汉'}")
        print(f"- **默认人数**: {prof.get('defaultTravelers', 1)} | **同行人**: {prof.get('companions') or '-'}")
        print(f"- **节奏偏好**: {prof.get('preferredPace') or '-'} | **预算档位**: {prof.get('budgetLevel') or '-'}")
        hb = prof.get("hotelBudgetRmbPerNight")
        mb = prof.get("mealBudgetRmbPerPerson")
        hb_str = f"¥{hb}/晚" if hb else "-"
        mb_str = f"¥{mb}/人" if mb else "-"
        print(f"- **住宿上限**: {hb_str} | **餐饮上限**: {mb_str}")
        print(f"- **饮食偏好**: {', '.join(prof.get('dietaryPreferences') or []) or '-'}")
        print(f"- **兴趣重点**: {', '.join(prof.get('interests') or []) or '-'}")
        print(f"- **避雷/忌口**: {', '.join(prof.get('avoidances') or []) or '-'}")
        notes = prof.get("notes") or []
        if notes:
            print("- **长期备注**:")
            for n in notes:
                print(f"  - {n}")
        return 0

    if sub == "reset":
        prof = copy.deepcopy(DEFAULT_PROFILE)
        write_json(PROFILE_PATH, prof)
        print("已重置用户偏好档案 `data/user_profile.json`。")
        return 0

    if sub == "set":
        prof = load_profile()
        if args.json_file:
            incoming = read_json(pathlib.Path(args.json_file))
            if not isinstance(incoming, dict):
                print("错误：--json-file 必须是 JSON 对象。", file=sys.stderr)
                return 1
            prof.update(incoming)
        if args.departure_city is not None:
            prof["departureCity"] = args.departure_city
        if args.pace is not None:
            prof["preferredPace"] = args.pace
        if args.budget_level is not None:
            prof["budgetLevel"] = args.budget_level
        if args.hotel_budget is not None:
            prof["hotelBudgetRmbPerNight"] = args.hotel_budget
        if args.meal_budget is not None:
            prof["mealBudgetRmbPerPerson"] = args.meal_budget
        if args.travelers is not None:
            prof["defaultTravelers"] = args.travelers
        if args.companions is not None:
            prof["companions"] = args.companions

        def _update_list(field: str, adds: list[str] | None, removes: list[str] | None) -> None:
            cur_list = list(prof.get(field) or [])
            for x in adds or []:
                if x and x not in cur_list:
                    cur_list.append(x)
            for x in removes or []:
                cur_list = [i for i in cur_list if i != x]
            prof[field] = cur_list

        _update_list("dietaryPreferences", args.add_dietary, args.remove_dietary)
        _update_list("interests", args.add_interest, args.remove_interest)
        _update_list("avoidances", args.add_avoid, args.remove_avoid)
        _update_list("notes", args.add_note, None)
        prof["updatedAt"] = now_iso()
        write_json(PROFILE_PATH, prof)
        print("已更新用户偏好档案：")
        print(json.dumps(prof, ensure_ascii=False, indent=2))
        return 0
    return 1


def _set_dotted(obj: dict[str, Any], path_expr: str, value: Any) -> None:
    parts = path_expr.split(".")
    cur: Any = obj
    for part in parts[:-1]:
        if part not in cur or not isinstance(cur[part], dict):
            cur[part] = {}
        cur = cur[part]
    cur[parts[-1]] = value


def _backup_file(path: pathlib.Path, label: str) -> pathlib.Path:
    BACKUPS_DIR.mkdir(parents=True, exist_ok=True)
    ts = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:19]
    dst = BACKUPS_DIR / f"{label}_{ts}.json"
    shutil.copy2(path, dst)
    return dst


def _read_feedback_text(args: argparse.Namespace) -> str:
    if getattr(args, "feedback_file", None):
        return pathlib.Path(args.feedback_file).read_text(encoding="utf-8-sig").strip()
    return (getattr(args, "feedback", None) or "").strip()


def _create_variant_from_base(base_slug: str, variant: str, title: str | None = None, feedback: str = "") -> tuple[pathlib.Path, dict[str, Any]]:
    base_path = PLANS_DIR / f"{base_slug}.json"
    if not base_path.exists():
        raise FileNotFoundError(f"Canonical base plan not found: {base_slug}")
    var_clean = safe_slug(variant)
    new_slug = f"{base_slug}__{var_clean}"
    out_path = CUSTOM_DIR / f"{new_slug}.json"
    plan = read_json(base_path)
    plan["slug"] = new_slug
    if title:
        plan["title"] = title
    ts = now_iso()
    meta: dict[str, Any] = {
        "baseSlug": base_slug,
        "variant": var_clean,
        "createdAt": ts,
        "updatedAt": ts,
        "appliedProfile": load_profile(),
        "feedbackHistory": [],
        "changeLog": [],
    }
    if feedback:
        meta["feedbackHistory"].append({"timestamp": ts, "feedback": feedback})
        meta["changeLog"].append({"timestamp": ts, "summary": f"从原版 {base_slug} 创建定制版 {new_slug}"})
    plan["_customization"] = meta
    write_json(out_path, plan)
    rebuild_custom_index()
    return out_path, plan


def _apply_patch(plan: dict[str, Any], patch: dict[str, Any]) -> list[str]:
    notes: list[str] = []

    if isinstance(patch.get("set"), dict):
        for k, v in patch["set"].items():
            if k == "slug":
                continue
            _set_dotted(plan, k, v)
            notes.append(f"set `{k}`")

    if isinstance(patch.get("upsert_hotels"), list):
        zones = plan.setdefault("stayZones", {})
        for item in patch["upsert_hotels"]:
            zid = item.get("stayZoneId")
            hotel = item.get("hotel")
            if not zid or not isinstance(hotel, dict) or not hotel.get("id"):
                continue
            zone = zones.get(zid)
            if not isinstance(zone, dict):
                raise ValueError(f"stayZoneId not found: {zid}")
            hotels = zone.setdefault("hotels", [])
            replaced = False
            for idx, existing in enumerate(hotels):
                if existing.get("id") == hotel["id"]:
                    merged = copy.deepcopy(existing)
                    merged.update(hotel)
                    hotels[idx] = merged
                    replaced = True
                    notes.append(f"update hotel `{hotel['id']}` in `{zid}`")
                    break
            if not replaced:
                hotels.append(hotel)
                notes.append(f"add hotel `{hotel['id']}` in `{zid}`")
            hotels.sort(key=lambda h: -(h.get("rating") or 0))

    if isinstance(patch.get("remove_hotels"), list):
        zones = plan.get("stayZones") or {}
        for item in patch["remove_hotels"]:
            zid = item.get("stayZoneId")
            hid = item.get("hotelId")
            zone = zones.get(zid)
            if isinstance(zone, dict) and isinstance(zone.get("hotels"), list):
                before = len(zone["hotels"])
                zone["hotels"] = [h for h in zone["hotels"] if h.get("id") != hid]
                if len(zone["hotels"]) < before:
                    notes.append(f"remove hotel `{hid}` from `{zid}`")

    if isinstance(patch.get("upsert_restaurants"), list):
        rests = plan.setdefault("restaurants", {})
        for rest in patch["upsert_restaurants"]:
            if not isinstance(rest, dict) or not rest.get("id"):
                continue
            rid = rest["id"]
            if rid in rests and isinstance(rests[rid], dict):
                merged = copy.deepcopy(rests[rid])
                merged.update(rest)
                rests[rid] = merged
                notes.append(f"update restaurant `{rid}`")
            else:
                rests[rid] = rest
                notes.append(f"add restaurant `{rid}`")

    if isinstance(patch.get("update_days"), list):
        days = plan.get("days") or []
        for item in patch["update_days"]:
            dn = item.get("dayNumber")
            dp = item.get("patch")
            if not isinstance(dp, dict):
                continue
            target = next((d for d in days if d.get("dayNumber") == dn), None)
            if not target:
                raise ValueError(f"Day {dn} not found")
            for k, v in dp.items():
                target[k] = v
            notes.append(f"update Day {dn} ({', '.join(dp.keys())})")

    if isinstance(patch.get("update_blocks"), list):
        days = plan.get("days") or []
        for item in patch["update_blocks"]:
            dn = item.get("dayNumber")
            action = item.get("action", "update")
            idx = item.get("index")
            block = item.get("block")
            target = next((d for d in days if d.get("dayNumber") == dn), None)
            if not target:
                raise ValueError(f"Day {dn} not found")
            blocks = target.setdefault("hourlyBlocks", [])
            if action == "update":
                if not is_int(idx) or not (0 <= idx < len(blocks)):
                    raise ValueError(f"Invalid block index {idx} for Day {dn}")
                if not isinstance(block, dict):
                    raise ValueError("update requires block dict")
                merged = copy.deepcopy(blocks[idx])
                merged.update(block)
                blocks[idx] = merged
                notes.append(f"update Day {dn} block[{idx}]")
            elif action == "insert":
                if not isinstance(block, dict):
                    raise ValueError("insert requires block dict")
                pos = len(blocks) if idx is None else max(0, min(len(blocks), int(idx)))
                blocks.insert(pos, block)
                notes.append(f"insert Day {dn} block[{pos}]")
            elif action == "delete":
                if not is_int(idx) or not (0 <= idx < len(blocks)):
                    raise ValueError(f"Invalid block index {idx} for Day {dn}")
                removed = blocks.pop(idx)
                notes.append(f"delete Day {dn} block[{idx}] ({removed.get('title','')})")
            else:
                raise ValueError(f"Unknown block action: {action}")

    if isinstance(patch.get("swap_meals"), list):
        days = plan.get("days") or []
        for item in patch["swap_meals"]:
            dn = item.get("dayNumber")
            slot = item.get("slot")
            rids = item.get("restaurantIds")
            if slot not in MEAL_TYPES or not isinstance(rids, list):
                continue
            target = next((d for d in days if d.get("dayNumber") == dn), None)
            if not target:
                raise ValueError(f"Day {dn} not found")
            target.setdefault("meals", {})[slot] = rids
            notes.append(f"swap Day {dn} {slot} meals")

    if isinstance(patch.get("reorder_days"), list):
        order = patch["reorder_days"]
        days = plan.get("days") or []
        by_num = {d.get("dayNumber"): d for d in days}
        reordered = []
        for new_idx, old_num in enumerate(order, 1):
            if old_num not in by_num:
                raise ValueError(f"reorder_days references missing day {old_num}")
            d = copy.deepcopy(by_num[old_num])
            d["dayNumber"] = new_idx
            d["tier"] = "core" if new_idx <= 7 else "extension"
            reordered.append(d)
        plan["days"] = reordered
        notes.append(f"reorder_days -> {order}")

    if patch.get("trim_days") is not None:
        n = int(patch["trim_days"])
        days = plan.get("days") or []
        if not (1 <= n <= len(days)):
            raise ValueError(f"trim_days={n} out of range (1..{len(days)})")
        plan["days"] = days[:n]
        for idx, d in enumerate(plan["days"], 1):
            d["dayNumber"] = idx
        notes.append(f"trim_days -> {n}")

    return notes


def cmd_customize(args: argparse.Namespace) -> int:
    sub = args.customize_cmd

    if sub == "list":
        idx = rebuild_custom_index()
        plans = idx.get("plans") or []
        if args.json:
            print(json.dumps(idx, ensure_ascii=False, indent=2))
            return 0
        if not plans:
            print("目前没有已保存的定制化线路。可用 `customize create` 或 `customize patch` 创建。")
            return 0
        print(f"## 已保存的定制化线路（共 {len(plans)} 条）\n")
        print("| 定制 slug | 基础原版 | 标题 | 天数 | 7日/全长预算 | 反馈次数 | 最近更新 |")
        print("| --- | --- | --- | :---: | ---: | :---: | --- |")
        for p in plans:
            b7 = f"¥{int(p.get('estimated7DayTotalRmb', 0)):,}"
            b15 = f"¥{int(p.get('estimated15DayTotalRmb', 0)):,}"
            print(
                f"| `{p.get('slug')}` | `{p.get('baseSlug')}` | {p.get('title')} | {p.get('daysCount')} | "
                f"{b7} / {b15} | {p.get('feedbackCount', 0)} | {p.get('updatedAt') or '-'} |"
            )
        return 0

    if sub == "create":
        fb = _read_feedback_text(args)
        out_path, plan = _create_variant_from_base(args.base_slug, args.variant, title=args.title, feedback=fb)
        print(f"已创建定制版：`{plan['slug']}`")
        print(f"- 文件：{out_path}")
        print(f"- 标题：{plan['title']}")
        return 0

    if sub == "patch":
        patch_data = read_json(pathlib.Path(args.patch_file))
        if not isinstance(patch_data, dict):
            print("错误：--patch-file 必须是 JSON 对象。", file=sys.stderr)
            return 1
        fb = _read_feedback_text(args)
        summary = (args.summary or "").strip()

        custom_candidate = CUSTOM_DIR / f"{args.slug}.json"
        canonical_candidate = PLANS_DIR / f"{args.slug}.json"
        is_canonical_target = False

        if custom_candidate.exists():
            target_path = custom_candidate
        elif canonical_candidate.exists() and args.in_place_canonical:
            target_path = canonical_candidate
            is_canonical_target = True
        elif canonical_candidate.exists():
            var_name = safe_slug(args.variant or "custom")
            new_slug = f"{args.slug}__{var_name}"
            target_path = CUSTOM_DIR / f"{new_slug}.json"
            if not target_path.exists():
                _create_variant_from_base(args.slug, var_name, feedback="")
        else:
            print(f"错误：找不到方案 `{args.slug}`。", file=sys.stderr)
            return 1

        backup_path = _backup_file(target_path, target_path.stem)
        plan = read_json(target_path)
        change_notes = _apply_patch(plan, patch_data)

        res = validate_plan(plan, expected_slug=target_path.stem, relaxed_custom=not is_canonical_target)
        if not res["valid"]:
            print("校验未通过，未写入更改。错误如下：", file=sys.stderr)
            for e in res["errors"][:30]:
                print(f"  ERROR: {e}", file=sys.stderr)
            return 1

        ts = now_iso()
        if not is_canonical_target:
            meta = plan.setdefault(
                "_customization",
                {
                    "baseSlug": target_path.stem.split("__")[0],
                    "variant": target_path.stem.split("__", 1)[1] if "__" in target_path.stem else "custom",
                    "createdAt": ts,
                    "updatedAt": ts,
                    "appliedProfile": load_profile(),
                    "feedbackHistory": [],
                    "changeLog": [],
                },
            )
            meta["updatedAt"] = ts
            if fb:
                meta.setdefault("feedbackHistory", []).append({"timestamp": ts, "feedback": fb})
            log_text = summary or "; ".join(change_notes) or "updated plan"
            meta.setdefault("changeLog", []).append({"timestamp": ts, "summary": log_text})

        write_json(target_path, plan)
        if is_canonical_target:
            rebuild_canonical_index()
        else:
            rebuild_custom_index()

        print(f"已更新并校验通过：`{plan['slug']}`")
        print(f"- 目标文件：{target_path}")
        print(f"- 备份文件：{backup_path}")
        print(f"- 变更项：{'; '.join(change_notes) if change_notes else '(无)'}")
        if res["warnings"]:
            print(f"- 提示警告数：{len(res['warnings'])}")
        return 0

    if sub == "diff":
        custom_path = CUSTOM_DIR / f"{args.custom_slug}.json"
        if not custom_path.exists():
            print(f"错误：找不到定制方案 `{args.custom_slug}`。", file=sys.stderr)
            return 1
        cplan = read_json(custom_path)
        meta = cplan.get("_customization") if isinstance(cplan.get("_customization"), dict) else {}
        base_slug = meta.get("baseSlug") or args.custom_slug.split("__")[0]
        base_path = PLANS_DIR / f"{base_slug}.json"
        if not base_path.exists():
            print(f"错误：找不到基础原版 `{base_slug}`。", file=sys.stderr)
            return 1
        bplan = read_json(base_path)

        print(f"# 定制差异对比：`{args.custom_slug}` vs `{base_slug}`\n")
        for k in ("title", "segmentLabel", "intro", "details", "archetype"):
            if cplan.get(k) != bplan.get(k):
                print(f"- **`{k}` 变更**:\n  - 原版：{bplan.get(k)}\n  - 定制：{cplan.get(k)}")

        bcs, ccs = bplan.get("costSummary") or {}, cplan.get("costSummary") or {}
        for k in ("wuhanRoundTripRmb", "visaRmb", "simRmb", "contingencyPerDayRmb", "note"):
            if bcs.get(k) != ccs.get(k):
                print(f"- **`costSummary.{k}`**: {bcs.get(k)} → {ccs.get(k)}")

        # Stay zones & hotels
        for zid, czone in (cplan.get("stayZones") or {}).items():
            bzone = (bplan.get("stayZones") or {}).get(zid)
            if not bzone:
                print(f"- **新增住宿片区**: `{zid}` ({czone.get('areaName')})")
                continue
            bh = {h["id"]: h for h in bzone.get("hotels") or [] if h.get("id")}
            ch = {h["id"]: h for h in czone.get("hotels") or [] if h.get("id")}
            added = set(ch) - set(bh)
            removed = set(bh) - set(ch)
            changed = [hid for hid in set(bh) & set(ch) if bh[hid] != ch[hid]]
            if added or removed or changed:
                print(f"- **片区 `{zid}` 酒店变更**: 新增 {sorted(added) or '-'} | 移除 {sorted(removed) or '-'} | 修改 {sorted(changed) or '-'}")

        # Restaurants
        br, cr = bplan.get("restaurants") or {}, cplan.get("restaurants") or {}
        r_add = sorted(set(cr) - set(br))
        r_mod = sorted(rid for rid in set(br) & set(cr) if br[rid] != cr[rid])
        if r_add or r_mod:
            print(f"- **餐馆库变更**: 新增 {r_add or '-'} | 修改 {r_mod or '-'}")

        # Days
        bdays = {d.get("dayNumber"): d for d in bplan.get("days") or []}
        cdays = {d.get("dayNumber"): d for d in cplan.get("days") or []}
        if len(bdays) != len(cdays):
            print(f"- **天数变更**: {len(bdays)} 天 → {len(cdays)} 天")
        for dn in sorted(set(bdays) | set(cdays)):
            bd, cd = bdays.get(dn), cdays.get(dn)
            if not bd:
                print(f"- **Day {dn}**: 新增（{cd.get('title')}）")
            elif not cd:
                print(f"- **Day {dn}**: 已移除（原：{bd.get('title')}）")
            elif bd != cd:
                diffs = []
                if bd.get("title") != cd.get("title"):
                    diffs.append(f"标题 `{bd.get('title')}` → `{cd.get('title')}`")
                if bd.get("stayZoneId") != cd.get("stayZoneId"):
                    diffs.append(f"住宿片区 `{bd.get('stayZoneId')}` → `{cd.get('stayZoneId')}`")
                if bd.get("meals") != cd.get("meals"):
                    diffs.append("餐馆候选已调整")
                bb, cb = bd.get("hourlyBlocks") or [], cd.get("hourlyBlocks") or []
                if bb != cb:
                    diffs.append(f"时段安排已调整（{len(bb)} → {len(cb)} 段）")
                for k in ("dailyBaseTransportRmb", "dailyTicketsRmb", "intro", "details"):
                    if bd.get(k) != cd.get(k):
                        diffs.append(f"`{k}` 已更新")
                print(f"- **Day {dn}**: " + "；".join(diffs or ["字段已变更"]))

        print()
        _print_custom_meta(cplan)
        return 0

    if sub == "delete":
        custom_path = CUSTOM_DIR / f"{args.custom_slug}.json"
        if not custom_path.exists():
            print(f"错误：找不到定制方案 `{args.custom_slug}`。", file=sys.stderr)
            return 1
        backup_path = _backup_file(custom_path, f"deleted_{args.custom_slug}")
        custom_path.unlink()
        rebuild_custom_index()
        print(f"已删除定制方案：`{args.custom_slug}`（安全备份：`{backup_path}`）。")
        return 0
    return 1


def cmd_validate(args: argparse.Namespace) -> int:
    has_failure = False
    if args.all:
        files = sorted(p for p in PLANS_DIR.glob("*.json") if p.name != "index.json")
        passed = 0
        seen: set[str] = set()
        for p in files:
            plan = read_json(p)
            res = validate_plan(plan, expected_slug=p.stem, relaxed_custom=False)
            slug = plan.get("slug") if isinstance(plan, dict) else None
            if slug in seen:
                res["valid"] = False
                res["errors"].append(f'Duplicate slug across plans: "{slug}"')
            elif slug:
                seen.add(slug)
            if res["valid"]:
                passed += 1
            else:
                has_failure = True
                print(f"[FAIL] plans/{p.name} ({len(res['errors'])} error(s))")
                for e in res["errors"][:15]:
                    print(f"  ERROR: {e}")
        print(f"[CANONICAL] {passed}/{len(files)} plan(s) valid.")

        cfiles = sorted(p for p in CUSTOM_DIR.glob("*.json") if p.name != "custom_index.json") if CUSTOM_DIR.exists() else []
        if cfiles:
            cpassed = 0
            for p in cfiles:
                plan = read_json(p)
                res = validate_plan(plan, expected_slug=p.stem, relaxed_custom=True)
                if res["valid"]:
                    cpassed += 1
                else:
                    has_failure = True
                    print(f"[FAIL] customized/{p.name} ({len(res['errors'])} error(s))")
                    for e in res["errors"][:15]:
                        print(f"  ERROR: {e}")
            print(f"[CUSTOM] {cpassed}/{len(cfiles)} plan(s) valid.")
        return 1 if has_failure else 0

    if not args.target:
        print("错误：请指定 slug/文件路径 或使用 `--all`。", file=sys.stderr)
        return 1
    tp = pathlib.Path(args.target)
    if tp.exists():
        path = tp
        relaxed = args.relaxed_custom or (CUSTOM_DIR in tp.resolve().parents)
    else:
        path, src = resolve_plan_path(args.target, "auto")
        relaxed = args.relaxed_custom or (src == "custom")
    plan = read_json(path)
    res = validate_plan(plan, expected_slug=path.stem, relaxed_custom=relaxed)
    status = "PASS" if res["valid"] else "FAIL"
    print(f"[{status}] {path.name} ({len(res['errors'])} error(s), {len(res['warnings'])} warning(s)) stats={res['stats']}")
    for e in res["errors"][:40]:
        print(f"  ERROR: {e}")
    for w in res["warnings"][:20]:
        print(f"  WARN:  {w}")
    return 0 if res["valid"] else 1


def cmd_export_md(args: argparse.Namespace) -> int:
    path, src = resolve_plan_path(args.slug, args.source)
    plan = read_json(path)
    days_len = len(plan.get("days") or [])
    days_count = max(1, min(days_len, args.days if args.days else days_len))
    buf_path = pathlib.Path(args.out) if args.out else None

    orig_stdout = sys.stdout
    from io import StringIO

    buf = StringIO()
    sys.stdout = buf
    try:
        print(f"# {plan.get('title')}（{days_count}日攻略）\n")
        _print_overview(plan)
        print()
        _print_departure(plan)
        if isinstance(plan.get("selfDriveGuide"), dict):
            print()
            _print_selfdrive(plan)
        print()
        _print_restrictions(plan)
        print()
        _print_sim(plan)
        print()
        _print_seasons(plan)
        print()
        _print_cost(plan)
        print()
        _print_stays(plan, month=args.month, verbose=True)
        print("\n## 每日详细行程")
        for d in sorted(plan.get("days") or [], key=lambda x: x.get("dayNumber", 0))[:days_count]:
            _print_day_detail(plan, d, people=args.people, show_meals=True)
        if src == "custom":
            print()
            _print_custom_meta(plan)
    finally:
        sys.stdout = orig_stdout

    content = buf.getvalue()
    if buf_path:
        buf_path.parent.mkdir(parents=True, exist_ok=True)
        buf_path.write_text(content, encoding="utf-8")
        print(f"已导出 Markdown：{buf_path}（{len(content):,} 字符，{days_count} 天）")
    else:
        print(content)
    return 0


def cmd_export_kml(args: argparse.Namespace) -> int:
    path, _ = resolve_plan_path(args.slug, args.source)
    plan = read_json(path)
    kml = export_plan_to_kml(plan, days_count=args.days)
    if args.out:
        out_path = pathlib.Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(kml, encoding="utf-8")
        print(f"已导出 KML 2.2：{out_path}（{len(kml.encode('utf-8')):,} 字节，{min(args.days, len(plan.get('days') or []))} 天）")
    else:
        print(kml, end="")
    return 0


def cmd_rebuild_index(_: argparse.Namespace) -> int:
    c_res = rebuild_canonical_index()
    u_res = rebuild_custom_index()
    print(
        f"重建完成：\n"
        f"  原版线路：{c_res['totalPlans']} 条（asia_wuhan={c_res['collections']['asia_wuhan']}, "
        f"budget_paradise={c_res['collections']['budget_paradise']}, "
        f"global_flagship={c_res['collections']['global_flagship']}）\n"
        f"  国家关联：{c_res['linkedCountries']} 个国家（更新 {c_res['updatedCountries']} 个）\n"
        f"  定制线路：{u_res['totalCustomized']} 条"
    )
    return 0


# ---------------------------------------------------------------------------
# CLI wiring
# ---------------------------------------------------------------------------


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="atlas_cli.py",
        description="寰宇行迹 (huanyu-travel-atlas) 228条全球旅行线路查询、预算与个性化定制工具",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # search
    p = sub.add_parser("search", help="搜索与筛选旅行线路")
    p.add_argument("--query", "-q", help="关键词（支持中英文国家/首都/区域/标题/亮点）")
    p.add_argument("--continent", help="大洲筛选（Asia/Europe/Africa/North America/South America/Oceania/Antarctica/美洲 或中文）")
    p.add_argument("--collection", choices=sorted(PLAN_COLLECTIONS), help="合集筛选")
    p.add_argument("--country", help="国家代码或名称筛选")
    p.add_argument("--self-drive", action="store_true", help="仅自驾推荐")
    p.add_argument("--no-self-drive", action="store_true", help="排除自驾推荐")
    p.add_argument("--max-7d", type=float, help="7日总预算上限 (RMB)")
    p.add_argument("--max-15d", type=float, help="15日总预算上限 (RMB)")
    p.add_argument("--min-score", type=float, help="最低综合评分")
    p.add_argument("--season", help="最佳季节关键词（如 10月、春、秋）")
    p.add_argument("--sort", choices=SCORE_KEYS + ["budget7", "budget15"], default="overall")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--custom-only", action="store_true", help="仅显示定制版线路")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_search)

    # show
    p = sub.add_parser("show", help="按模块读取单条线路详尽信息")
    p.add_argument("slug")
    p.add_argument("--source", choices=["auto", "custom", "canonical"], default="auto")
    p.add_argument(
        "--section",
        choices=[
            "summary",
            "overview",
            "departure",
            "selfdrive",
            "restrictions",
            "sim",
            "seasons",
            "stays",
            "restaurants",
            "days",
            "day",
            "meals",
            "transit",
            "cost",
            "custom-meta",
            "all-compact",
        ],
        default="summary",
    )
    p.add_argument("--day", type=int, help="指定天数（1..N）")
    p.add_argument("--days", help="天数范围，如 1-7")
    p.add_argument("--zone", help="住宿片区 stayZoneId 筛选")
    p.add_argument("--month", type=int, choices=range(1, 13), help="按月份显示四平台趋势价")
    p.add_argument("--meal", choices=sorted(MEAL_TYPES), help="餐次筛选")
    p.add_argument("--people", type=int, default=2, choices=[1, 2, 3, 4], help="点菜方案人数（1..4）")
    p.add_argument("--verbose", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_show)

    # budget
    p = sub.add_parser("budget", help="按天数/人数/月份/自驾动态重算预算")
    p.add_argument("slug")
    p.add_argument("--source", choices=["auto", "custom", "canonical"], default="auto")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--people", type=int, default=1)
    p.add_argument("--rooms", type=int)
    p.add_argument("--per-bed", action="store_true")
    p.add_argument("--month", type=int, choices=range(1, 13))
    p.add_argument("--hotel-price", type=float)
    p.add_argument("--meal-scale", type=float, default=1.0)
    p.add_argument("--departure-rmb", type=float)
    p.add_argument("--include-selfdrive", action="store_true")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_budget)

    # compare
    p = sub.add_parser("compare", help="并排对比多条旅行线路")
    p.add_argument("slugs", nargs="+")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--month", type=int, choices=range(1, 13))
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_compare)

    # profile
    p = sub.add_parser("profile", help="管理长期用户旅行偏好档案")
    psub = p.add_subparsers(dest="profile_cmd", required=True)
    ps = psub.add_parser("show", help="查看当前偏好档案")
    ps.add_argument("--json", action="store_true")
    ps.set_defaults(func=cmd_profile)

    pr = psub.add_parser("reset", help="重置偏好档案")
    pr.set_defaults(func=cmd_profile)

    pset = psub.add_parser("set", help="更新偏好档案")
    pset.add_argument("--departure-city")
    pset.add_argument("--pace")
    pset.add_argument("--budget-level")
    pset.add_argument("--hotel-budget", type=float)
    pset.add_argument("--meal-budget", type=float)
    pset.add_argument("--travelers", type=int)
    pset.add_argument("--companions")
    pset.add_argument("--add-dietary", action="append")
    pset.add_argument("--remove-dietary", action="append")
    pset.add_argument("--add-interest", action="append")
    pset.add_argument("--remove-interest", action="append")
    pset.add_argument("--add-avoid", action="append")
    pset.add_argument("--remove-avoid", action="append")
    pset.add_argument("--add-note", action="append")
    pset.add_argument("--json-file")
    pset.set_defaults(func=cmd_profile)

    # customize
    p = sub.add_parser("customize", help="创建、修改、对比与管理个性化定制攻略")
    csub = p.add_subparsers(dest="customize_cmd", required=True)

    cl = csub.add_parser("list", help="列出所有定制线路")
    cl.add_argument("--json", action="store_true")
    cl.set_defaults(func=cmd_customize)

    cc = csub.add_parser("create", help="基于原版创建定制变体")
    cc.add_argument("base_slug")
    cc.add_argument("--variant", required=True)
    cc.add_argument("--title")
    cc.add_argument("--feedback")
    cc.add_argument("--feedback-file")
    cc.set_defaults(func=cmd_customize)

    cp = csub.add_parser("patch", help="使用 UTF-8 JSON 补丁安全更新定制线路")
    cp.add_argument("slug")
    cp.add_argument("--patch-file", required=True)
    cp.add_argument("--feedback")
    cp.add_argument("--feedback-file")
    cp.add_argument("--summary")
    cp.add_argument("--variant")
    cp.add_argument("--in-place-canonical", action="store_true")
    cp.set_defaults(func=cmd_customize)

    cd = csub.add_parser("diff", help="对比定制版与基础原版的差异")
    cd.add_argument("custom_slug")
    cd.set_defaults(func=cmd_customize)

    cdel = csub.add_parser("delete", help="删除定制变体（自动留备份）")
    cdel.add_argument("custom_slug")
    cdel.set_defaults(func=cmd_customize)

    # validate
    p = sub.add_parser("validate", help="校验旅行线路 JSON 结构与引用完整性")
    p.add_argument("target", nargs="?")
    p.add_argument("--all", action="store_true")
    p.add_argument("--relaxed-custom", action="store_true")
    p.set_defaults(func=cmd_validate)

    # export-md
    p = sub.add_parser("export-md", help="导出可读的完整 Markdown 攻略")
    p.add_argument("slug")
    p.add_argument("--source", choices=["auto", "custom", "canonical"], default="auto")
    p.add_argument("--days", type=int)
    p.add_argument("--people", type=int, default=2, choices=[1, 2, 3, 4])
    p.add_argument("--month", type=int, choices=range(1, 13))
    p.add_argument("--out")
    p.set_defaults(func=cmd_export_md)

    # export-kml
    p = sub.add_parser("export-kml", help="导出 KML 2.2 地图文件")
    p.add_argument("slug")
    p.add_argument("--source", choices=["auto", "custom", "canonical"], default="auto")
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--out")
    p.set_defaults(func=cmd_export_kml)

    # rebuild-index
    p = sub.add_parser("rebuild-index", help="重建原版与定制版索引并同步国家关联")
    p.set_defaults(func=cmd_rebuild_index)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return int(args.func(args) or 0)
    except FileNotFoundError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"执行失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
