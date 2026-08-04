from __future__ import annotations
from typing import Any


class ChartBuildError(Exception):
    """Raised when a chart cannot be built from the supplied data."""


METRIC_LABELS: dict[str, dict[str, str]] = {
    "total_patients": {
        "ru": "Зарегистрированные пациенты",
        "uz": "Ro'yxatdan o'tgan bemorlar",
    },
    "rmj_questionnaire": {"ru": "Опросники РМЖ", "uz": "RMJ so'rovnomalari"},
    "doctor_examination": {"ru": "Осмотры врача", "uz": "Shifokor ko'riklari"},
    "rmj_analysis": {
        "ru": "Маммографические исследования",
        "uz": "Mammografik tekshiruvlar",
    },
    "rmj_analysis_ai": {
        "ru": "Анализ ИИ (маммография)",
        "uz": "AI tahlili (mammografiya)",
    },
    "rmj_reading_1": {
        "ru": "Первое чтение маммографии",
        "uz": "Mammografiyaning birinchi o'qilishi",
    },
    "rmj_reading_2": {
        "ru": "Второе чтение маммографии",
        "uz": "Mammografiyaning ikkinchi o'qilishi",
    },
    "rmj_reading_3": {
        "ru": "Третье чтение маммографии",
        "uz": "Mammografiyaning uchinchi o'qilishi",
    },
    "rshm_questionnaire": {"ru": "Опросники РШМ", "uz": "RShM so'rovnomalari"},
    "rshm_vph": {"ru": "Тесты на ВПЧ", "uz": "VPCH testlari"},
    "rshm_cytology": {
        "ru": "Цитологические исследования",
        "uz": "Sitologik tekshiruvlar",
    },
    "rshm_colposcopy": {
        "ru": "Кольпоскопические исследования",
        "uz": "Kolposkopik tekshiruvlar",
    },
}

_LABELS = {
    "ru": {
        "by_region": "{metric} по регионам",
        "by_org": "{metric} по организациям{region}",
        "others": "Остальные",
    },
    "uz": {
        "by_region": "Hududlar bo'yicha {metric}",
        "by_org": "{metric} tashkilotlar bo'yicha{region}",
        "others": "Boshqalar",
    },
}


def _t(lang: str, key: str) -> str:
    return _LABELS.get(lang, _LABELS["uz"]).get(key, key)


def _metric_label(metric_name: str, lang: str = "uz") -> str:
    entry = METRIC_LABELS.get(metric_name)
    if not entry:
        return metric_name
    return entry.get(lang) or entry.get("uz") or metric_name


def build_region_breakdown_chart(
    results: list[dict],
    metric_name: str,
    lang: str = "uz",
) -> dict:
    """
    results: вывод get_all_regions_metric, т.е. [{region_id, name, count, error?}, ...]
    Строит bar_horizontal, сортировку по убыванию count. Регионы с ошибкой (count=None)
    отображаются с count=0, но не участвуют в сортировке наверх.
    """
    if not results:
        raise ChartBuildError(
            "build_region_breakdown_chart: пустой список регионов."
        )

    clean = [r for r in results if r.get("count") is not None]
    if not clean:
        raise ChartBuildError(
            "build_region_breakdown_chart: нет ни одного успешного значения."
        )

    sorted_r = sorted(clean, key=lambda r: r["count"], reverse=True)
    metric_label = _metric_label(metric_name, lang)

    return {
        "type": "bar_horizontal",
        "title": _t(lang, "by_region").format(metric=metric_label),
        "xAxis": [r["name"] for r in sorted_r],
        "series": [
            {"name": metric_label, "data": [r["count"] for r in sorted_r]}
        ],
    }


def build_organization_breakdown_chart(
    results: list[dict],
    metric_name: str,
    region_name: str | None = None,
    lang: str = "uz",
    top_n: int | None = 15,
) -> dict:
    """
    results: поле "organizations" из get_region_organizations_metric,
    т.е. [{organization_id, name, count, error?}, ...]
    Сортирует по убыванию count. Если организаций больше top_n, остальные
    сворачиваются в одну категорию "Остальные" (сумма их значений).
    top_n=None — без сворачивания, вернуть все.
    """
    if not results:
        raise ChartBuildError(
            "build_organization_breakdown_chart: пустой список организаций."
        )

    clean = [o for o in results if o.get("count") is not None]
    if not clean:
        raise ChartBuildError(
            "build_organization_breakdown_chart: нет ни одного успешного значения."
        )

    sorted_o = sorted(clean, key=lambda o: o["count"], reverse=True)

    if top_n is not None and len(sorted_o) > top_n:
        head = sorted_o[:top_n]
        tail = sorted_o[top_n:]
        others_sum = sum(o["count"] for o in tail)
        labels = [o["name"] for o in head] + [_t(lang, "others")]
        data = [o["count"] for o in head] + [others_sum]
    else:
        labels = [o["name"] for o in sorted_o]
        data = [o["count"] for o in sorted_o]

    metric_label = _metric_label(metric_name, lang)
    region_suffix = f" — {region_name}" if region_name else ""

    return {
        "type": "bar_horizontal",
        "title": _t(lang, "by_org").format(
            metric=metric_label, region=region_suffix
        ),
        "xAxis": labels,
        "series": [{"name": metric_label, "data": data}],
    }


CHART_BUILDERS: dict[str, Any] = {
    "region_breakdown": build_region_breakdown_chart,
    "organization_breakdown": build_organization_breakdown_chart,
}
