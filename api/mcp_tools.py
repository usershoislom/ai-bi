import argparse
import asyncio
import json
import os
import httpx
from typing import Optional
from mcp.server.fastmcp import FastMCP
import logging

from organizations import get_organizations_for_region
from screening_chart_builders import (
    ChartBuildError as ScreeningChartBuildError,
    build_region_breakdown_chart,
    build_organization_breakdown_chart,
)
from icd10_data import ICD10_DATA as _ICD10_DATA
from chart_builders import (
    CHART_BUILDERS,
    AVAILABLE_CHARTS,
    REGION_LABELS,
    ChartBuildError,
    _extract_regions,
    _region_label,
    build_summary,
    region_name_by_id,
)

logger = logging.getLogger(__name__)

# Общий лимит на одновременные запросы к hc.ssv.uz по всем инструментам сразу,
# чтобы не перегружать внешний сервер при параллельных вызовах разных туллов.
EXTERNAL_API_CONCURRENCY_LIMIT = 10
_external_api_semaphore = asyncio.Semaphore(EXTERNAL_API_CONCURRENCY_LIMIT)


async def _get_with_limit(
    client: httpx.AsyncClient, url: str, headers: dict, params: dict
):
    async with _external_api_semaphore:
        return await client.get(url, headers=headers, params=params)


parser = argparse.ArgumentParser()
parser.add_argument("--x-api-key", required=True, help="API key for hc.ssv.uz")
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
    """Perform a GET request and return the parsed JSON response.

    Network/HTTP failures are returned as an {"error": ...} dict rather than
    raised, so a single flaky upstream call doesn't crash the whole agent turn.
    """
    base = BASE_URLS.get(environment, BASE_URLS["prod"])
    url = f"{base}{path}"
    headers = {
        "Accept": "*/*",
        "X-Api-Key": api_key,
    }
    params = _build_params(organization_id, region_id, start_date, end_date)

    try:
        with httpx.Client(timeout=300) as client:
            response = client.get(url, headers=headers, params=params)
            response.raise_for_status()
            return response.json()
    except httpx.HTTPStatusError as exc:
        return {
            "error": f"HTTP {exc.response.status_code}: {exc.response.text[:200]}"
        }
    except httpx.RequestError as exc:
        return {"error": f"Network error calling {path}: {exc}"}


_COMMON = """
Параметры:
    environment:     "prod" (по умолчанию) или "test".
    organization_id: Фильтр по ID организации (опционально).
    region_id:       Фильтр по ID региона (опционально).
    start_date:      Начало периода, формат YYYY-MM-DD (опционально).
    end_date:        Конец периода, формат YYYY-MM-DD (опционально).

Возвращает:
    dict с полями: count (int), label (str), description (str).
"""

# ===========================================================================
# RMJ Module — endpoints 1-8
# ===========================================================================


@mcp.tool()
def get_total_patients_count(
    environment: str = "prod",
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
    environment: str = "prod",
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
    environment: str = "prod",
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
    environment: str = "prod",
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
    environment: str = "prod",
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
    environment: str = "prod",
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
    environment: str = "prod",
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
    environment: str = "prod",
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
    environment: str = "prod",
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
    environment: str = "prod",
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
    environment: str = "prod",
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
    environment: str = "prod",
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


METRICS_MAP = {
    "total_patients": "/api/statistics/v1/general/total-users-count",
    "rmj_questionnaire": "/api/statistics/v1/rmj/rmj-questionnaire-count",
    "doctor_examination": "/api/statistics/v1/general/total-doctor-examination",
    "rmj_analysis": "/api/statistics/v1/rmj/total-analysis",
    "rmj_analysis_ai": "/api/statistics/v1/rmj/analysis-by-ai",
    "rmj_reading_1": "/api/statistics/v1/rmj/analysis-reading-1",
    "rmj_reading_2": "/api/statistics/v1/rmj/analysis-reading-2",
    "rmj_reading_3": "/api/statistics/v1/rmj/analysis-reading-3-completed",
    "rshm_questionnaire": "/api/statistics/v1/rshm/rshm-questionnaire-count",
    "rshm_vph": "/api/statistics/v1/rshm/total-vph-count",
    "rshm_cytology": "/api/statistics/v1/rshm/total-cytology-count",
    "rshm_colposcopy": "/api/statistics/v1/rshm/total-colposcopy-count",
}


@mcp.tool()
async def get_all_regions_metric(
    metric_name: str,
    environment: str = "prod",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    lang: str = "ru",
) -> dict:
    """
    Получить метрику по ВСЕМ 14 регионам параллельно и сразу готовый график
    для отображения. Используй, когда нужна разбивка по регионам или если
    в запросе не указан конкретный регион.

    metric_name должен быть одним из:
    total_patients, rmj_questionnaire, doctor_examination, rmj_analysis,
    rmj_analysis_ai, rmj_reading_1, rmj_reading_2, rmj_reading_3,
    rshm_questionnaire, rshm_vph, rshm_cytology, rshm_colposcopy

    lang: "ru" (по умолчанию) | "uz" — язык подписей графика.

    Возвращает:
        {"data": [...], "chart": {...} | null, "error": str | null}
        data  — [{region_id, name, count, error?}, ...] (сырые значения по каждому региону)
        chart — ГОТОВЫЙ ОДИН объект графика (не список), вставляй его как есть
                единственным элементом в массив "charts" финального ответа.
                null, если график не удалось построить (см. error).

    ВАЖНО: если вызываешь этот инструмент несколько раз за один ответ (для
    разных metric_name) — из КАЖДОГО вызова возьми поле "chart" (если не null)
    и добавь как отдельный элемент в итоговый массив "charts". Не выбирай
    только один график и не объединяй их вручную.
    """
    if metric_name not in METRICS_MAP:
        available = ", ".join(METRICS_MAP.keys())
        return {
            "data": [],
            "chart": None,
            "error": f"Unknown metric_name '{metric_name}'. Available: {available}",
        }

    url_path = METRICS_MAP[metric_name]
    base = BASE_URLS.get(environment, BASE_URLS["prod"])
    headers = {"Accept": "*/*", "X-Api-Key": api_key}

    async with httpx.AsyncClient(timeout=300) as client:
        tasks = []
        for region_id in range(1, 15):
            params = _build_params(None, region_id, start_date, end_date)
            tasks.append(
                _get_with_limit(client, f"{base}{url_path}", headers, params)
            )
        responses = await asyncio.gather(*tasks, return_exceptions=True)

    results = []
    for region_id, resp in enumerate(responses, start=1):
        name = region_name_by_id(region_id, lang)
        if isinstance(resp, Exception):
            results.append(
                {
                    "region_id": region_id,
                    "name": name,
                    "count": None,
                    "error": str(resp),
                }
            )
            continue
        try:
            resp.raise_for_status()
            data = resp.json()
            results.append(
                {
                    "region_id": region_id,
                    "name": name,
                    "count": data.get("count", 0),
                }
            )
        except httpx.HTTPStatusError as exc:
            results.append(
                {
                    "region_id": region_id,
                    "name": name,
                    "count": None,
                    "error": f"HTTP {exc.response.status_code}",
                }
            )

    try:
        chart = build_region_breakdown_chart(results, metric_name, lang=lang)
        chart_error = None
    except ScreeningChartBuildError as exc:
        chart = None
        chart_error = str(exc)

    return {"data": results, "chart": chart, "error": chart_error}


@mcp.tool()
async def get_region_organizations_metric(
    region_id: int,
    metric_name: str,
    environment: str = "prod",
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    lang: str = "ru",
    include_organizations: bool = False,
) -> dict:
    """
    Статистика по метрике для ВСЕХ медицинских организаций одной области (региона).
    Возвращает агрегаты и готовый график — НЕ полный список организаций (чтобы не
    перегружать контекст), если явно не запрошено include_organizations=True.

    Используй этот инструмент, когда пользователь спрашивает статистику по конкретной
    области/региону БЕЗ указания конкретной организации. Инструмент сам найдёт все
    организации региона и соберёт по ним данные параллельно.

    Args:
        region_id:    Числовой ID региона (1-14, см. справочник регионов в системном промпте).
        metric_name:  Одна из: total_patients, rmj_questionnaire, doctor_examination,
                      rmj_analysis, rmj_analysis_ai, rmj_reading_1, rmj_reading_2,
                      rmj_reading_3, rshm_questionnaire, rshm_vph, rshm_cytology,
                      rshm_colposcopy
        environment:  "prod" (default) или "test".
        start_date:   Начало периода, YYYY-MM-DD (опционально).
        end_date:     Конец периода, YYYY-MM-DD (опционально).
        lang:         "ru" (по умолчанию) | "uz" — язык подписей графика.
        include_organizations: True — вернуть полный список организаций с ненулевым
                      значением (для детального разбора). По умолчанию False —
                      используй его, если пользователь НЕ просил явно список всех
                      организаций/клиник поимённо.

    Returns:
        {
          "region_id": int,
          "metric_name": str,
          "total": int,
          "organization_count": int,       # сколько организаций всего в регионе
          "organizations_with_data": int,  # сколько из них с count > 0
          "failed_count": int,             # сколько запросов упало с ошибкой
          "chart": {...} | null,           # ГОТОВЫЙ ОДИН объект графика, вставляй as-is
          "organizations": [...] | null,   # только если include_organizations=True
                                            # (только count > 0, отсортировано по убыванию)
          "error": str | null
        }
    """
    if metric_name not in METRICS_MAP:
        available = ", ".join(METRICS_MAP.keys())
        return {
            "error": f"Unknown metric_name '{metric_name}'. Available: {available}"
        }

    orgs = get_organizations_for_region(region_id)

    if not orgs:
        return {
            "region_id": region_id,
            "metric_name": metric_name,
            "total": 0,
            "organization_count": 0,
            "organizations_with_data": 0,
            "failed_count": 0,
            "chart": None,
            "organizations": None,
            "error": f"Для региона {region_id} нет организаций в справочнике organizations.py.",
        }

    url_path = METRICS_MAP[metric_name]
    base = BASE_URLS.get(environment, BASE_URLS["prod"])
    headers = {"Accept": "*/*", "X-Api-Key": api_key}

    async with httpx.AsyncClient(timeout=300) as client:
        tasks = []
        for org in orgs:
            org_id = org.get("id") or org.get("organizationId")
            params = _build_params(org_id, None, start_date, end_date)
            tasks.append(
                _get_with_limit(client, f"{base}{url_path}", headers, params)
            )
        responses = await asyncio.gather(*tasks, return_exceptions=True)

    total = 0
    failed_count = 0
    details: list[dict] = (
        []
    )  # используется только для построения chart/summary, не возвращается целиком
    for org, resp in zip(orgs, responses):
        org_id = org.get("id") or org.get("organizationId")
        name = org.get("name") or org.get("shortName") or str(org_id)

        if isinstance(resp, Exception):
            failed_count += 1
            details.append(
                {
                    "organization_id": org_id,
                    "name": name,
                    "count": None,
                    "error": str(resp),
                }
            )
            continue
        try:
            resp.raise_for_status()
            data = resp.json()
            count = data.get("count", 0)
            total += count
            details.append(
                {"organization_id": org_id, "name": name, "count": count}
            )
        except httpx.HTTPStatusError as exc:
            failed_count += 1
            details.append(
                {
                    "organization_id": org_id,
                    "name": name,
                    "count": None,
                    "error": f"HTTP {exc.response.status_code}",
                }
            )

    try:
        chart = build_organization_breakdown_chart(
            details,
            metric_name,
            region_name=region_name_by_id(region_id, lang),
            lang=lang,
        )
        chart_error = None
    except ScreeningChartBuildError as exc:
        chart = None
        chart_error = str(exc)

    nonzero = sorted(
        (o for o in details if o.get("count")),
        key=lambda o: o["count"],
        reverse=True,
    )

    result = {
        "region_id": region_id,
        "metric_name": metric_name,
        "total": total,
        "organization_count": len(orgs),
        "organizations_with_data": len(nonzero),
        "failed_count": failed_count,
        "chart": chart,
        "organizations": None,
        "error": chart_error,
    }

    if include_organizations:
        result["organizations"] = [
            {
                "organization_id": o["organization_id"],
                "name": o["name"],
                "count": o["count"],
            }
            for o in nonzero
        ]

    return result


@mcp.tool()
def search_icd(query: str, limit: int = 10) -> list[dict]:
    """
    Поиск кодов МКБ-10 по названию (на русском или узбекском) или по фрагменту кода.
    Всегда вызывай этот инструмент первым, если пользователь упоминает болезнь по названию.
    Возвращает: [{id, code, name_ru, name_uz, level, is_last_level}]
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
    Данные эпидемиологического мониторинга с ykem.sanepid.uz,
    вместе с готовыми конфигурациями графиков для отображения.

    Args:
        from_date:          Начало периода, формат DD.MM.YYYY (например "01.05.2026")
        to_date:            Конец периода,   формат DD.MM.YYYY (например "31.05.2026")
        region_code:        UZ-AN | UZ-BU | UZ-FA | UZ-JI | UZ-NG | UZ-NW |
                            UZ-QA | UZ-QR | UZ-SA | UZ-SI | UZ-SU | UZ-TK |
                            UZ-TO | UZ-XO
        chart_types:        Через запятую типы графиков, напр. "gender_split, age_groups".
                            Доступны: region_total_cases, confirmed_vs_unconfirmed,
                            age_groups, gender_split, disease_types
                            По умолчанию: все пять графиков.
        disease_types_top_n: Топ-N групп МКБ-10 для графика disease_types (по умолчанию 10).
        lang:               Язык подписей: "uz" (по умолчанию) | "ru".
                            Передавай "ru", если пользователь пишет на русском.

    Returns:
        {"summary": {...}, "charts": [...], "errors": [...]}
        При ошибке: {"error": "...", "charts": [], "errors": []}
    """
    if chart_types:
        requested = [c.strip() for c in chart_types.split(",") if c.strip()]
    else:
        requested = list(DEFAULT_CHARTS)

    lang = lang if lang in SUPPORTED_LANGS else "ru"

    unknown = [c for c in requested if c not in CHART_BUILDERS]
    if unknown:
        return {
            "error": f"Unknown chart type(s): {unknown}. Available: {AVAILABLE_CHARTS}",
            "charts": [],
            "errors": [],
        }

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
        return {
            "error": f"Error in building charts {str(exc)}",
            "charts": [],
            "errors": [],
        }

    label_map = _build_label_map(regions, lang)

    try:
        summary = build_summary(regions)
    except Exception as exc:
        logger.warning("build_summary failed: %s", exc)
        summary = {}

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
        "summary": summary,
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

    If a code is a standard UZ-* region code → resolved via _region_label.
    If it's a district code (e.g. "TO-401") → look up in _DISTRICT_BY_CODE
    and return name_uz or name_ru depending on lang.
    Unknown codes are left as-is (empty entry → falls back to the code itself).
    """
    label_map: dict[str, str] = {}
    name_field = "name_uz" if lang == "uz" else "name_ru"
    for r in regions:
        code = r.get("regionCode", "")
        if not code or code in label_map:
            continue

        resolved = _region_label(code, lang=lang)
        if resolved != code:
            label_map[code] = resolved
        elif code in _DISTRICT_BY_CODE:
            district = _DISTRICT_BY_CODE[code]
            label_map[code] = (
                district.get(name_field) or district.get("name_ru") or code
            )
        # else: unknown code, falls back to the code itself downstream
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
    mcp.run(transport="stdio")
