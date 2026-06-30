import argparse
import asyncio
import json
import os
import httpx
from typing import Optional
from mcp.server.fastmcp import FastMCP

from icd10_data import ICD10_DATA as _ICD10_DATA

parser = argparse.ArgumentParser()
parser.add_argument(
    "--x-api-key", required=True, help="API key for test-hc.ssv.uz"
)
args, unknown = parser.parse_known_args()

api_key = args.x_api_key

mcp = FastMCP(
    name="Screening Statistics",
    instructions=("Есть инструменты для предоставления статистических данных"),
)

BASE_URLS = {
    "test": "https://test-hc.ssv.uz",
    "prod": "https://hc.ssv.uz",
}


def _build_params(
    organization_id: Optional[int],
    region_id: Optional[int],
    start_date: Optional[str],
    end_date: Optional[str],
) -> dict:
    """Build query-parameter dict, omitting None values."""
    params = {}
    if organization_id is not None:
        params["organizationId"] = organization_id
    if region_id is not None:
        params["regionId"] = region_id
    if start_date:
        params["startDate"] = start_date
    if end_date:
        params["endDate"] = end_date
    return params


def _request(
    path: str,
    environment: str,
    organization_id: Optional[int],
    region_id: Optional[int],
    start_date: Optional[str],
    end_date: Optional[str],
) -> dict:
    """Perform a GET request and return the parsed JSON response."""
    base = BASE_URLS.get(environment, BASE_URLS["test"])
    url = f"{base}{path}"
    headers = {
        "Accept": "*/*",
        "X-Api-Key": api_key,
    }
    params = _build_params(organization_id, region_id, start_date, end_date)

    with httpx.Client(timeout=300) as client:
        response = client.get(url, headers=headers, params=params)
        response.raise_for_status()
        return response.json()


_COMMON = """
Args:
    environment:     "test" (default).
    organization_id: Filter by organisation ID (optional).
    region_id:       Filter by region ID (optional).
    start_date:      Start of date range, format YYYY-MM-DD (optional).
    end_date:        End of date range, format YYYY-MM-DD (optional).

Returns:
    dict with keys: count (int), label (str), description (str).
"""

# ===========================================================================
# RMJ Module — endpoints 1-8
# ===========================================================================


@mcp.tool()
def get_total_patients_count(
    environment: str = "test",
    organization_id: Optional[int] = None,
    region_id: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> dict:
    """
    Количество пациентов, зарегистрированных в системе.
    """ + _COMMON
    return _request(
        "/api/statistics/v1/general/total-users-count",
        environment,
        organization_id,
        region_id,
        start_date,
        end_date,
    )


@mcp.tool()
def get_rmj_questionnaire_count(
    environment: str = "test",
    organization_id: Optional[int] = None,
    region_id: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> dict:
    """
    Количество анкет РМЖ (рак молочной железы).
    """ + _COMMON
    return _request(
        "/api/statistics/v1/rmj/rmj-questionnaire-count",
        environment,
        organization_id,
        region_id,
        start_date,
        end_date,
    )


@mcp.tool()
def get_total_doctor_examination(
    environment: str = "test",
    organization_id: Optional[int] = None,
    region_id: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> dict:
    """
    Количество осмотров врача.
    """ + _COMMON
    return _request(
        "/api/statistics/v1/general/total-doctor-examination",
        environment,
        organization_id,
        region_id,
        start_date,
        end_date,
    )


@mcp.tool()
def get_rmj_total_analysis(
    environment: str = "test",
    organization_id: Optional[int] = None,
    region_id: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> dict:
    """
    Общее количество маммографических исследований
    """ + _COMMON
    return _request(
        "/api/statistics/v1/rmj/total-analysis",
        environment,
        organization_id,
        region_id,
        start_date,
        end_date,
    )


@mcp.tool()
def get_rmj_analysis_by_ai(
    environment: str = "test",
    organization_id: Optional[int] = None,
    region_id: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> dict:
    """
    Количество визитов, проанализированных ИИ
    """ + _COMMON
    return _request(
        "/api/statistics/v1/rmj/analysis-by-ai",
        environment,
        organization_id,
        region_id,
        start_date,
        end_date,
    )


@mcp.tool()
def get_rmj_analysis_reading_1(
    environment: str = "test",
    organization_id: Optional[int] = None,
    region_id: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> dict:
    """
    Число анализов первого чтения
    """ + _COMMON
    return _request(
        "/api/statistics/v1/rmj/analysis-reading-1",
        environment,
        organization_id,
        region_id,
        start_date,
        end_date,
    )


@mcp.tool()
def get_rmj_analysis_reading_2(
    environment: str = "test",
    organization_id: Optional[int] = None,
    region_id: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> dict:
    """
    Число анализов второго чтения
    """ + _COMMON
    return _request(
        "/api/statistics/v1/rmj/analysis-reading-2",
        environment,
        organization_id,
        region_id,
        start_date,
        end_date,
    )


@mcp.tool()
def get_rmj_analysis_reading_3(
    environment: str = "test",
    organization_id: Optional[int] = None,
    region_id: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> dict:
    """
    Число анализов третьего чтения
    """ + _COMMON
    return _request(
        "/api/statistics/v1/rmj/analysis-reading-3-completed",
        environment,
        organization_id,
        region_id,
        start_date,
        end_date,
    )


# ===========================================================================
# RSHM Module — endpoints 9-11
# ===========================================================================


@mcp.tool()
def get_rshm_questionnaire_count(
    environment: str = "test",
    organization_id: Optional[int] = None,
    region_id: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> dict:
    """
    Количество заполненных анкет РШМ (рак шейки матки)
    """ + _COMMON
    return _request(
        "/api/statistics/v1/rshm/rshm-questionnaire-count",
        environment,
        organization_id,
        region_id,
        start_date,
        end_date,
    )


@mcp.tool()
def get_rshm_total_vph_count(
    environment: str = "test",
    organization_id: Optional[int] = None,
    region_id: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> dict:
    """
    Общее количество анализов на ВПЧ
    """ + _COMMON
    return _request(
        "/api/statistics/v1/rshm/total-vph-count",
        environment,
        organization_id,
        region_id,
        start_date,
        end_date,
    )


@mcp.tool()
def get_rshm_total_cytology_count(
    environment: str = "test",
    organization_id: Optional[int] = None,
    region_id: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> dict:
    """
    Общее количество цитологических исследований
    """ + _COMMON
    return _request(
        "/api/statistics/v1/rshm/total-cytology-count",
        environment,
        organization_id,
        region_id,
        start_date,
        end_date,
    )


@mcp.tool()
def get_rshm_total_colposcopy_count(
    environment: str = "test",
    organization_id: Optional[int] = None,
    region_id: Optional[int] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> dict:
    """
    Общее количество кольпоскопических исследований
    """ + _COMMON
    return _request(
        "/api/statistics/v1/rshm/total-colposcopy-count",
        environment,
        organization_id,
        region_id,
        start_date,
        end_date,
    )


REGION_NAMES = {
    1: "Qoraqalpog'iston Respublikasi",
    2: "Andijon viloyati",
    3: "Buxoro viloyati",
    4: "Jizzax viloyati",
    5: "Qashqadaryo viloyati",
    6: "Navoiy viloyati",
    7: "Namangan viloyati",
    8: "Samarqand viloyati",
    9: "Surxandaryo viloyati",
    10: "Sirdaryo viloyati",
    11: "Toshkent viloyati",
    12: "Farg'ona viloyati",
    13: "Xorazm viloyati",
    14: "Toshkent shahri",
}

METRICS_MAP = {
    "total_patients": "/api/statistics/v1/general/total-users-count",
    "rmj_questionnaire": "/api/statistics/v1/rmj/rmj-questionnaire-count",
    "doctor_examination": "/api/statistics/v1/general/total-doctor-examination",
    "rmj_analysis": "/api/statistics/v1/rmj/total-analysis",
    "rmj_analysis_ai": "/api/statistics/v1/rmj/analysis-by-ai",
    "rmj_reading_1": "/api/statistics/v1/rmj/analysis-reading-1",
    "rmj_reading_2": "/api/statistics/v1/rmj/analysis-reading-2",
    "rmj_reading_3": "/api/statistics/v1/rmj/analysis-reading-3",
    "rshm_questionnaire": "/api/statistics/v1/rshm/rshm-questionnaire-count",
    "rshm_vph": "/api/statistics/v1/rshm/total-vph-count",
    "rshm_cytology": "/api/statistics/v1/rshm/total-cytology-count",
    "rshm_colposcopy": "/api/statistics/v1/rshm/total-colposcopy-count",
}


@mcp.tool()
async def get_all_regions_metric(
    metric_name: str,
    environment: str = "test",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> list[dict]:
    """
    Fetch a metric for ALL 14 regions in parallel. Use when you need a per-region breakdown.

    metric_name must be one of:
    total_patients, rmj_questionnaire, doctor_examination, rmj_analysis,
    rmj_analysis_ai, rmj_reading_1, rmj_reading_2, rmj_reading_3,
    rshm_questionnaire, rshm_vph, rshm_cytology, rshm_colposcopy

    Returns a list of dicts: {region_id, name, count}.
    """
    if metric_name not in METRICS_MAP:
        available = ", ".join(METRICS_MAP.keys())
        raise ValueError(
            f"Unknown metric_name '{metric_name}'. Available: {available}"
        )

    url_path = METRICS_MAP[metric_name]
    base = BASE_URLS.get(environment, BASE_URLS["test"])
    headers = {"Accept": "*/*", "X-Api-Key": api_key}

    async with httpx.AsyncClient(timeout=300) as client:
        tasks = []
        for region_id in range(1, 15):
            params = _build_params(None, region_id, start_date, end_date)
            tasks.append(
                client.get(f"{base}{url_path}", headers=headers, params=params)
            )
        responses = await asyncio.gather(*tasks)

    results = []
    for region_id, resp in enumerate(responses, start=1):
        resp.raise_for_status()
        data = resp.json()
        results.append(
            {
                "region_id": region_id,
                "name": REGION_NAMES.get(region_id, str(region_id)),
                "count": data.get("count", 0),
            }
        )
    return results

# _ICD10_PATH = os.path.join(
#     os.path.dirname(os.path.abspath(__file__)), "data", "rb_icd10_fixed.json"
# )
# with open(_ICD10_PATH, encoding="utf-8") as _f:
#     _ICD10_DATA = json.load(_f)

@mcp.tool()
def search_icd(query: str, limit: int = 10) -> list[dict]:
    """
    Search ICD-10 disease codes by name (Russian or Uzbek) or by code fragment.
    Always call this first when user mentions a disease by name.
    Returns: [{id, code, name_ru, name_uz, level, is_last_level}]
    """
    q = query.lower()
    results = []
    for item in _ICD10_DATA:
        if (
            q in item.get("name_ru", "").lower()
            or q in item.get("name_uz", "").lower()
            or q in item.get("code", "").lower()
        ):
            results.append(
                {
                    "code": item["code"],
                    "name_ru": item["name_ru"],
                    "name_uz": item["name_uz"],
                    "level": item["level"],
                    "is_last_level": item["is_last_level"],
                }
            )
        if len(results) >= limit:
            break
    return results


import logging

from chart_builders import (
    CHART_BUILDERS,
    AVAILABLE_CHARTS,
    REGION_LABELS,
    ChartBuildError,
    _extract_regions,
    build_summary,
)

logger = logging.getLogger(__name__)

DEFAULT_CHARTS = [
    "region_total_cases",
    "gender_split",
    "age_groups",
    "confirmed_vs_unconfirmed",
    "disease_types",
]

_DISTRICTS_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "data", "districts.json"
)
with open(_DISTRICTS_PATH, encoding="utf-8") as _f:
    _DISTRICTS_DATA = json.load(_f)

_DISTRICTS_BY_PARENT = {}
for d in _DISTRICTS_DATA:
    parent = d.get("parent_code")
    if parent:
        if parent not in _DISTRICTS_BY_PARENT:
            _DISTRICTS_BY_PARENT[parent] = []
        _DISTRICTS_BY_PARENT[parent].append(d)

_DISTRICT_BY_CODE = {d["code"]: d for d in _DISTRICTS_DATA}
SUPPORTED_LANGS = {"ru", "uz"}

@mcp.tool()
def get_monitoring_report(
    from_date: str,
    to_date: str,
    region_code: Optional[str] = None,
    chart_types: Optional[str] = None,
    disease_types_top_n: int = 10,
    lang: str = "uz",
) -> dict:
    """
    Epidemiological monitoring data from ykem.sanepid.uz,
    combined with ready-to-render chart configurations.

    Args:
        from_date:          Start date, format DD.MM.YYYY  (e.g. "01.05.2026")
        to_date:            End date,   format DD.MM.YYYY  (e.g. "31.05.2026")
        region_code:        UZ-AN | UZ-BU | UZ-FA | UZ-JI | UZ-NG | UZ-NW |
                            UZ-QA | UZ-QR | UZ-SA | UZ-SI | UZ-SU | UZ-TK |
                            UZ-TO | UZ-XO
        chart_types:        Comma-separated chart types to build, e.g. "gender_split, age_groups".
                            Available: region_total_cases, confirmed_vs_unconfirmed,
                            age_groups, gender_split, disease_types
                            Default: all five charts.

        disease_types_top_n: Top-N ICD-10 groups for disease_types chart (default 10).
        lang:               Response language for chart labels: "uz" (default) | "ru".
                            Pass "ru" when the user writes in Russian.

    Returns:
        {"summary": {...}, "charts": [...], "errors": [...]}
        On failure: {"error": "...", "charts": [], "errors": []}
    """
    if chart_types:
        requested = [c.strip() for c in chart_types.split(",") if c.strip()]
    else:
        requested = list(DEFAULT_CHARTS)

    lang = lang if lang in SUPPORTED_LANGS else "ru"
    # 1. Validate chart names
    unknown = [c for c in requested if c not in CHART_BUILDERS]
    if unknown:
        return {
            "error": f"Unknown chart type(s): {unknown}. Available: {AVAILABLE_CHARTS}",
            "charts": [],
            "errors": [],
        }

    # 2. Fetch raw data
    try:
        raw = _fetch_monitoring(from_date, to_date, region_code)
    except httpx.HTTPStatusError as exc:
        msg = f"HTTP {exc.response.status_code}: {exc.response.text[:200]}"
        logger.error(msg)
        return {"error": msg, "charts": [], "errors": []}
    except httpx.RequestError as exc:
        msg = f"Network error: {exc}"
        logger.error(msg)
        return {"error": msg, "charts": [], "errors": []}
    except Exception as exc:
        msg = f"Unexpected error: {exc}"
        logger.exception(msg)
        return {"error": msg, "charts": [], "errors": []}

    try:
        regions = _extract_regions(raw)
    except ChartBuildError as exc:
        return {"error": f"Error in building charts {str(exc)}", "charts": [], "errors": []}

    label_map = _build_label_map(regions, lang)
    # 5. Build summary
    try:
        summary = build_summary(regions)
    except Exception as exc:
        logger.warning("build_summary failed: %s", exc)
        summary = {}

    # 6. Build charts
    built_charts: list[dict] = []
    chart_errors: list[str] = []

    for chart_type in requested:
        builder = CHART_BUILDERS[chart_type]
        try:
            if chart_type == "disease_types":
                chart = builder(
                    regions,
                    top_n=disease_types_top_n,
                    label_map=label_map,
                    lang=lang,
                )
            else:
                chart = builder(regions, label_map=label_map, lang=lang)
            built_charts.append(chart)
        except ChartBuildError as exc:
            msg = f"[{chart_type}] {exc}"
            logger.warning(msg)
            chart_errors.append(msg)
        except Exception as exc:
            msg = f"[{chart_type}] Unexpected error: {exc}"
            logger.exception(msg)
            chart_errors.append(msg)

    return {
        "text": summary,
        "charts": built_charts,
        "errors": chart_errors,
    }


def _fetch_monitoring(from_date: str, to_date: str, region_code: str) -> dict:
    params = {
        "fromDate": from_date,
        "toDate": to_date,
        "regionCode": region_code,
    }
    with httpx.Client(timeout=30) as client:
        resp = client.get(
            "https://ykem.sanepid.uz/api/v1/report/monitoring",
            params=params,
        )
        resp.raise_for_status()
        return resp.json()


def _build_label_map(regions: list[dict], lang: str) -> dict[str, str]:
    """
    Build a code → name dict for all regionCode values in the data.

    If a code is a standard UZ-* region code → use REGION_LABELS.
    If it's a district code (e.g. "TO-401") → look up in _DISTRICT_BY_CODE
    and return name_uz or name_ru depending on lang.
    Unknown codes are left as-is (empty entry → _region_label falls back to code).
    """
    label_map: dict[str, str] = {}
    name_field = "name_uz" if lang == "uz" else "name_ru"
    for r in regions:
        code = r.get("regionCode", "")
        if not code or code in label_map:
            continue

        if code in REGION_LABELS:
            label_map[code] = REGION_LABELS[code]
        elif code in _DISTRICT_BY_CODE:
            district = _DISTRICT_BY_CODE[code]
            label_map[code] = (
                district.get(name_field) or district.get("name_ru") or code
            )
        # else: unknown code, _region_label will return it as-is
    return label_map


@mcp.tool()
def get_districts_by_region(code: str) -> dict:
    """
    Получить список всех районов и городов по коду области.
    Например: code = "UZ-FA" вернёт все районы и города Ферганской области.
    Возвращает dict с ключами:
        - region_code: переданный код
        - count: количество записей
        - districts: список объектов с полями code, parent_code, name_uz, name_uz_cyril, name_ru, name_kaa
    Если код области не найден, возвращает {"error": "..."}
    """
    districts = _DISTRICTS_BY_PARENT.get(code)
    if not districts:
        return {
            "error": f"Код области {code} не найден или не является областью"
        }

    return {
        "region_code": code,
        "count": len(districts),
        "districts": districts,
    }


if __name__ == "__main__":
    mcp.run(transport='stdio')
