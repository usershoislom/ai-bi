from __future__ import annotations
import logging
from typing import Any

logger = logging.getLogger(__name__)

from icd10_data import ICD10_BY_CODE as _ICD10_BY_CODE


def _icd_label(code: str, lang: str = "ru") -> str:
    """
    Resolve an ICD-10 code (e.g. "A15", "J00") to a human-readable name.
    Falls back to the raw code if not found in the dictionary.
    """
    entry = _ICD10_BY_CODE.get(code)
    if not entry:
        return code
    return entry.get(lang) or entry.get("ru") or code


class ChartBuildError(Exception):
    """Raised when a chart cannot be built from the supplied data."""


# числовой region_id (как в system prompt / hc.ssv.uz API) → код региона (как в REGION_LABELS)
REGION_ID_TO_CODE: dict[int, str] = {
    1: "UZ-QR",
    2: "UZ-AN",
    3: "UZ-BU",
    4: "UZ-JI",
    5: "UZ-QA",
    6: "UZ-NW",
    7: "UZ-NG",
    8: "UZ-SA",
    9: "UZ-SU",
    10: "UZ-SI",
    11: "UZ-TO",
    12: "UZ-FA",
    13: "UZ-XO",
    14: "UZ-TK",
}


def region_name_by_id(region_id: int, lang: str = "ru") -> str:
    """
    Resolve a numeric region_id (1-14, as used by hc.ssv.uz endpoints)
    to a human-readable name in the given language.
    """
    code = REGION_ID_TO_CODE.get(region_id)
    if not code:
        return str(region_id)
    return _region_label(code, lang=lang)


REGION_LABELS: dict[str, dict[str, str]] = {
    "ru": {
        "UZ-AN": "Андижанская область",
        "UZ-BU": "Бухарская область",
        "UZ-FA": "Ферганская область",
        "UZ-JI": "Джизакская область",
        "UZ-NG": "Наманганская область",
        "UZ-NW": "Навоийская область",
        "UZ-QA": "Кашкадарьинская область",
        "UZ-QR": "Республика Каракалпакстан",
        "UZ-SA": "Самаркандская область",
        "UZ-SI": "Сырдарьинская область",
        "UZ-SU": "Сурхандарьинская область",
        "UZ-TK": "город Ташкент",
        "UZ-TO": "Ташкентская область",
        "UZ-XO": "Хорезмская область",
    },
    "uz": {
        "UZ-AN": "Andijon",
        "UZ-BU": "Buxoro",
        "UZ-FA": "Farg'ona",
        "UZ-JI": "Jizzax",
        "UZ-NG": "Namangan",
        "UZ-NW": "Navoiy",
        "UZ-QA": "Qashqadaryo",
        "UZ-QR": "Qoraqalpog'iston",
        "UZ-SA": "Samarqand",
        "UZ-SI": "Sirdaryo",
        "UZ-SU": "Surxandaryo",
        "UZ-TK": "Toshkent shahri",
        "UZ-TO": "Toshkent viloyati",
        "UZ-XO": "Xorazm",
    },
}

# REGION_LABELS: dict[str, str] = {
#     "UZ-AN": "Andijon",
#     "UZ-BU": "Buxoro",
#     "UZ-FA": "Farg'ona",
#     "UZ-JI": "Jizzax",
#     "UZ-NG": "Namangan",
#     "UZ-NW": "Navoiy",
#     "UZ-QA": "Qashqadaryo",
#     "UZ-QR": "Qoraqalpog'iston",
#     "UZ-SA": "Samarqand",
#     "UZ-SI": "Sirdaryo",
#     "UZ-SU": "Surxandaryo",
#     "UZ-TK": "Toshkent shahri",
#     "UZ-TO": "Toshkent viloyati",
#     "UZ-XO": "Xorazm",
# }

AGE_KEYS: list[str] = [
    "age_0_3",
    "age_3_6",
    "age_6_10",
    "age_10_17",
    "age_18_25",
    "age_25_45",
    "age_45_65",
    "age_65_plus",
]

AGE_LABELS: dict[str, str] = {
    "age_0_3": "0–3",
    "age_3_6": "3–6",
    "age_6_10": "6–10",
    "age_10_17": "10–17",
    "age_18_25": "18–25",
    "age_25_45": "25–45",
    "age_45_65": "45–65",
    "age_65_plus": "65+",
}

TRANSLATIONS: dict[str, dict[str, str]] = {
    "ru": {
        "region_total_cases": "Всего случаев по регионам",
        "confirmed_vs_unconfirmed": "Подтверждённые vs Неподтверждённые",
        "confirmed": "Подтверждённые",
        "unconfirmed": "Неподтверждённые",
        "age_groups": "Распределение по возрастным группам",
        "gender_split": "Распределение по полу",
        "male": "Мужчины",
        "female": "Женщины",
        "cases": "Случаев",
        "disease_types": "Топ-{n} нозологий (МКБ-10)",
    },
    "uz": {
        "region_total_cases": "Hududlar bo'yicha jami holatlar",
        "confirmed_vs_unconfirmed": "Tasdiqlangan va tasdiqlanmagan holatlar",
        "confirmed": "Tasdiqlangan",
        "unconfirmed": "Tasdiqlanmagan",
        "age_groups": "Yosh guruhlari bo'yicha taqsimot",
        "gender_split": "Jins bo'yicha taqsimot",
        "male": "Erkaklar",
        "female": "Ayollar",
        "cases": "Holatlar",
        "disease_types": "Top-{n} nozologiyalar (ICD-10)",
    },
}


def _t(lang: str, key: str, **kwargs) -> str:
    """Get translated string, fallback to Russian."""
    translations = TRANSLATIONS.get(lang, TRANSLATIONS["ru"])
    text = translations.get(key, TRANSLATIONS["ru"].get(key, key))
    return text.format(**kwargs) if kwargs else text


def _extract_regions(raw: dict) -> list[dict]:
    if isinstance(raw, list):
        regions = raw
    else:
        regions = (
            raw.get("data", {}).get("data")
            or raw.get("data")
            or raw.get("regions")
            or []
        )
    if not regions:
        raise ChartBuildError(
            "No region data found in the monitoring report. "
            f"Keys present: {list(raw.keys()) if isinstance(raw, dict) else type(raw)}"
        )
    if not isinstance(regions, list):
        raise ChartBuildError(
            f"Expected a list of regions, got {type(regions).__name__}."
        )
    return regions


def _region_label(
    code: str,
    label_map: dict[str, str] | None = None,
    lang: str = "ru",
) -> str:
    """
    Resolve a region/district code to a human-readable name.
    Priority: label_map (districts) → REGION_LABELS[lang] → raw code.
    """
    if label_map and code in label_map:
        return label_map[code]
    labels = REGION_LABELS.get(lang, REGION_LABELS["ru"])
    return labels.get(code, code)


def _int(value: Any, fallback: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return fallback


# ── Chart builders ────────────────────────────────────────────────────────────


def build_chart_region_total_cases(
    regions: list[dict],
    label_map: dict[str, str] | None = None,
    lang: str = "ru",
) -> dict:
    logger.info(
        "build_chart_region_total_cases: regions=%s, label_map=%s, lang=%s",
        regions,
        label_map,
        lang,
    )
    logger.info(
        "------------------------------------------------------------------------------------------------"
    )
    if not regions:
        raise ChartBuildError(
            "build_chart_region_total_cases: empty region list."
        )

    sorted_r = sorted(
        regions, key=lambda r: _int(r.get("totalCases")), reverse=True
    )

    return {
        "type": "bar_horizontal",
        "title": _t(lang, "region_total_cases"),
        "xAxis": [
            _region_label(r["regionCode"], label_map, lang) for r in sorted_r
        ],
        "series": [
            {
                "name": _t(lang, "cases"),
                "data": [_int(r.get("totalCases")) for r in sorted_r],
            }
        ],
    }


# def build_chart_region_total_cases(
#     regions: list[dict],
#     label_map: dict[str, str] | None = None,
#     lang: str = "ru",
# ) -> dict:
#     if not regions:
#         raise ChartBuildError(
#             "build_chart_region_total_cases: empty region list."
#         )

#     sorted_r = sorted(
#         regions, key=lambda r: _int(r.get("totalCases")), reverse=True
#     )

#     return {
#         "type": "bar_horizontal",
#         "title": _t(lang, "region_total_cases"),
#         "xAxis": [_region_label(r["regionCode"], label_map) for r in sorted_r],
#         "series": [
#             {
#                 "name": _t(lang, "cases"),
#                 "data": [_int(r.get("totalCases")) for r in sorted_r],
#             }
#         ],
#     }


def build_chart_confirmed_vs_unconfirmed(
    regions: list[dict],
    label_map: dict[str, str] | None = None,
    lang: str = "ru",
) -> dict:
    if not regions:
        raise ChartBuildError(
            "build_chart_confirmed_vs_unconfirmed: empty region list."
        )

    sorted_r = sorted(
        regions, key=lambda r: _int(r.get("totalCases")), reverse=True
    )
    labels = [
        _region_label(r["regionCode"], label_map, lang) for r in sorted_r
    ]
    return {
        "type": "bar_horizontal",
        "title": _t(lang, "confirmed_vs_unconfirmed"),
        "xAxis": labels,
        "series": [
            {
                "name": _t(lang, "confirmed"),
                "data": [_int(r.get("confirmed")) for r in sorted_r],
            },
            {
                "name": _t(lang, "unconfirmed"),
                "data": [_int(r.get("unconfirmed")) for r in sorted_r],
            },
        ],
    }


def build_chart_age_groups(
    regions: list[dict],
    label_map: (
        dict[str, str] | None
    ) = None,  # unused, kept for uniform signature
    lang: str = "ru",
) -> dict:
    if not regions:
        raise ChartBuildError("build_chart_age_groups: empty region list.")

    totals: dict[str, int] = {k: 0 for k in AGE_KEYS}
    for r in regions:
        for key in AGE_KEYS:
            totals[key] += _int((r.get("ageGroups") or {}).get(key))

    return {
        "type": "bar",
        "title": _t(lang, "age_groups"),
        "xAxis": [AGE_LABELS[k] for k in AGE_KEYS],
        "series": [
            {"name": _t(lang, "cases"), "data": [totals[k] for k in AGE_KEYS]}
        ],
    }


def build_chart_gender_split(
    regions: list[dict],
    label_map: (
        dict[str, str] | None
    ) = None,  # unused, kept for uniform signature
    lang: str = "ru",
) -> dict:
    if not regions:
        raise ChartBuildError("build_chart_gender_split: empty region list.")

    male = sum(_int(r.get("male")) for r in regions)
    female = sum(_int(r.get("female")) for r in regions)

    if male == 0 and female == 0:
        raise ChartBuildError(
            "build_chart_gender_split: both counts are zero."
        )

    # Frontend's DonutChart reads labels from xAxis and values from
    # series[0].data (same shape as bar/line) — a {name, value} series
    # renders as an empty donut, so pie must use the xAxis/data shape too.
    return {
        "type": "pie",
        "title": _t(lang, "gender_split"),
        "xAxis": [_t(lang, "male"), _t(lang, "female")],
        "series": [{"name": _t(lang, "cases"), "data": [male, female]}],
    }


def build_chart_disease_types(
    regions: list[dict],
    top_n: int = 10,
    label_map: (
        dict[str, str] | None
    ) = None,  # unused, kept for uniform signature
    lang: str = "ru",
) -> dict:
    if not regions:
        raise ChartBuildError("build_chart_disease_types: empty region list.")
    if top_n < 1:
        raise ChartBuildError(
            f"build_chart_disease_types: top_n must be ≥ 1, got {top_n}."
        )

    totals: dict[str, int] = {}
    for r in regions:
        for code, count in (r.get("diseaseType") or {}).items():
            if code == "UNCLASSIFIED":
                continue
            totals[code] = totals.get(code, 0) + _int(count)

    if not totals:
        raise ChartBuildError(
            "build_chart_disease_types: no disease-type data found."
        )

    top = sorted(totals.items(), key=lambda x: x[1], reverse=True)[:top_n]
    codes, counts = zip(*top)

    # резолвим коды МКБ-10 в названия (с дедупликацией подписей при коллизиях)
    labels: list[str] = []
    seen: dict[str, int] = {}
    for code in codes:
        name = _icd_label(code, lang)
        if name in seen:
            seen[name] += 1
            name = f"{name} ({code})"
        else:
            seen[name] = 1
        labels.append(name)

    return {
        "type": "bar_horizontal",
        "title": _t(lang, "disease_types", n=top_n),
        "xAxis": labels,
        "series": [{"name": _t(lang, "cases"), "data": list(counts)}],
    }


# ── Summary ───────────────────────────────────────────────────────────────────


def build_summary(regions: list[dict]) -> dict:
    return {
        "total_cases": sum(_int(r.get("totalCases")) for r in regions),
        "confirmed": sum(_int(r.get("confirmed")) for r in regions),
        "unconfirmed": sum(_int(r.get("unconfirmed")) for r in regions),
        "male": sum(_int(r.get("male")) for r in regions),
        "female": sum(_int(r.get("female")) for r in regions),
        "regions_count": len(regions),
    }


# ── Registry ──────────────────────────────────────────────────────────────────

CHART_BUILDERS: dict[str, Any] = {
    "region_total_cases": build_chart_region_total_cases,
    "confirmed_vs_unconfirmed": build_chart_confirmed_vs_unconfirmed,
    "age_groups": build_chart_age_groups,
    "gender_split": build_chart_gender_split,
    "disease_types": build_chart_disease_types,
}

AVAILABLE_CHARTS = list(CHART_BUILDERS.keys())
