import json
from unittest.mock import MagicMock, patch

import httpx
import pytest
from django.test import TestCase

from api.mcp_tools import get_monitoring_report, DEFAULT_CHARTS, CHART_BUILDERS

VALID_FROM = "01.01.2026"
VALID_TO = "31.01.2026"
VALID_REGION = "UZ-TO"

MOCK_RAW_RESPONSE = {
    "regions": [
        {
            "regionCode": "UZ-TO",
            "totalCases": 120,
            "confirmedCases": 80,
            "unconfirmedCases": 40,
            "male": 55,
            "female": 65,
            "ageGroups": {"0-17": 10, "18-39": 40, "40-59": 50, "60+": 20},
            "diseaseTypes": [
                {"icdCode": "A00", "name": "Холера", "count": 5},
                {"icdCode": "B01", "name": "Ветряная оспа", "count": 15},
            ],
        }
    ]
}

MOCK_CHART = {"type": "bar", "title": "Test chart", "data": {}}


def _make_http_error(status_code: int) -> httpx.HTTPStatusError:
    mock_resp = MagicMock(spec=httpx.Response)
    mock_resp.status_code = status_code
    mock_resp.text = f"HTTP Error {status_code}"
    return httpx.HTTPStatusError(
        message=f"HTTP {status_code}",
        request=MagicMock(),
        response=mock_resp,
    )


def _dummy_builder(regions, label_map=None, lang="uz", **kwargs):
    return MOCK_CHART


def _patch_success(self):
    """Общий набор патчей для успешного сценария."""
    self._p_fetch = patch(
        "api.mcp_tools._fetch_monitoring", return_value=MOCK_RAW_RESPONSE
    )
    self._p_regions = patch(
        "api.mcp_tools._extract_regions",
        return_value=MOCK_RAW_RESPONSE["regions"],
    )
    self._p_summary = patch(
        "api.mcp_tools.build_summary", return_value={"total": 120}
    )
    self._p_builders = patch(
        "api.mcp_tools.CHART_BUILDERS",
        {k: _dummy_builder for k in CHART_BUILDERS},
    )

    self._p_fetch.start()
    self._p_regions.start()
    self._p_summary.start()
    self._p_builders.start()


def _stop_patches(self):
    for attr in ("_p_fetch", "_p_regions", "_p_summary", "_p_builders"):
        p = getattr(self, attr, None)
        if p:
            p.stop()


# ---------------------------------------------------------------------------
# 1. Корректные сценарии
# ---------------------------------------------------------------------------


class TestMonitoringReportSuccess(TestCase):

    def setUp(self):
        _patch_success(self)

    def tearDown(self):
        _stop_patches(self)

    def test_response_has_required_keys(self):
        """Ответ всегда содержит ключи summary, charts, errors."""
        result = get_monitoring_report(VALID_FROM, VALID_TO, VALID_REGION)
        self.assertIn("summary", result)
        self.assertIn("charts", result)
        self.assertIn("errors", result)

    def test_all_default_charts_are_built(self):
        """Без chart_types строятся все дефолтные чарты."""
        result = get_monitoring_report(VALID_FROM, VALID_TO, VALID_REGION)
        self.assertEqual(len(result["charts"]), len(DEFAULT_CHARTS))

    def test_subset_of_chart_types(self):
        """chart_types='gender_split,age_groups' → строятся только 2 чарта."""
        result = get_monitoring_report(
            VALID_FROM,
            VALID_TO,
            VALID_REGION,
            chart_types="gender_split,age_groups",
        )
        self.assertEqual(len(result["charts"]), 2)
        self.assertEqual(result["errors"], [])

    def test_errors_empty_on_success(self):
        """При успешном построении errors пуст."""
        result = get_monitoring_report(VALID_FROM, VALID_TO, VALID_REGION)
        self.assertEqual(result["errors"], [])

    def test_summary_is_populated(self):
        """summary не пустой при валидных данных."""
        result = get_monitoring_report(VALID_FROM, VALID_TO, VALID_REGION)
        self.assertNotEqual(result["summary"], {})

    def test_lang_ru_accepted(self):
        """lang='ru' не вызывает ошибок."""
        result = get_monitoring_report(
            VALID_FROM, VALID_TO, VALID_REGION, lang="ru"
        )
        self.assertNotIn("error", result)

    def test_lang_uz_accepted(self):
        """lang='uz' не вызывает ошибок."""
        result = get_monitoring_report(
            VALID_FROM, VALID_TO, VALID_REGION, lang="uz"
        )
        self.assertNotIn("error", result)

    def test_invalid_lang_falls_back_without_error(self):
        """Невалидный lang (например 'de') → фолбек без падения."""
        result = get_monitoring_report(
            VALID_FROM, VALID_TO, VALID_REGION, lang="de"
        )
        self.assertNotIn("error", result)

    def test_disease_types_top_n_is_passed(self):
        """disease_types_top_n передаётся в билдер disease_types."""
        captured = {}

        def disease_builder(regions, top_n=10, label_map=None, lang="uz"):
            captured["top_n"] = top_n
            return MOCK_CHART

        with patch(
            "api.mcp_tools.CHART_BUILDERS",
            {
                **{k: _dummy_builder for k in CHART_BUILDERS},
                "disease_types": disease_builder,
            },
        ):
            get_monitoring_report(
                VALID_FROM,
                VALID_TO,
                VALID_REGION,
                chart_types="disease_types",
                disease_types_top_n=5,
            )

        self.assertEqual(captured.get("top_n"), 5)


# ---------------------------------------------------------------------------
# 2. Невалидные входные данные
# ---------------------------------------------------------------------------


class TestMonitoringReportInvalidInput(TestCase):

    def setUp(self):
        _patch_success(self)

    def tearDown(self):
        _stop_patches(self)

    def test_unknown_chart_type_returns_error(self):
        """Несуществующий тип чарта → ключ 'error' в ответе."""
        result = get_monitoring_report(
            VALID_FROM,
            VALID_TO,
            VALID_REGION,
            chart_types="nonexistent_chart",
        )
        self.assertIn("error", result)
        self.assertIn("nonexistent_chart", result["error"])
        self.assertEqual(result["charts"], [])

    def test_mixed_valid_and_invalid_chart_types_returns_error(self):
        """Смесь валидных и невалидных типов → ошибка."""
        result = get_monitoring_report(
            VALID_FROM,
            VALID_TO,
            VALID_REGION,
            chart_types="gender_split,totally_bad_chart",
        )
        self.assertIn("error", result)


# ---------------------------------------------------------------------------
# 3. Сетевые ошибки
# ---------------------------------------------------------------------------


class TestMonitoringReportNetworkErrors(TestCase):

    def test_http_500_returns_error(self):
        """HTTP 500 от API → ключ 'error', charts=[]."""
        with patch(
            "api.mcp_tools._fetch_monitoring",
            side_effect=_make_http_error(500),
        ):
            result = get_monitoring_report(VALID_FROM, VALID_TO, VALID_REGION)

        self.assertIn("error", result)
        self.assertEqual(result["charts"], [])
        self.assertIn("500", result["error"])

    def test_http_404_returns_error(self):
        """HTTP 404 → ключ 'error', charts=[]."""
        with patch(
            "api.mcp_tools._fetch_monitoring",
            side_effect=_make_http_error(404),
        ):
            result = get_monitoring_report(VALID_FROM, VALID_TO, VALID_REGION)

        self.assertIn("error", result)
        self.assertEqual(result["charts"], [])

    def test_connect_error_returns_error(self):
        """Сетевой сбой (ConnectError) → ключ 'error', charts=[]."""
        with patch(
            "api.mcp_tools._fetch_monitoring",
            side_effect=httpx.ConnectError("refused"),
        ):
            result = get_monitoring_report(VALID_FROM, VALID_TO, VALID_REGION)

        self.assertIn("error", result)
        self.assertEqual(result["charts"], [])

    def test_unexpected_exception_returns_error(self):
        """Неожиданное исключение → ключ 'error', charts=[]."""
        with patch(
            "api.mcp_tools._fetch_monitoring", side_effect=RuntimeError("boom")
        ):
            result = get_monitoring_report(VALID_FROM, VALID_TO, VALID_REGION)

        self.assertIn("error", result)
        self.assertEqual(result["charts"], [])


# ---------------------------------------------------------------------------
# 4. Частичные сбои при построении чартов
# ---------------------------------------------------------------------------


class TestMonitoringReportChartErrors(TestCase):

    def setUp(self):
        self._p_fetch = patch(
            "api.mcp_tools._fetch_monitoring", return_value=MOCK_RAW_RESPONSE
        )
        self._p_regions = patch(
            "api.mcp_tools._extract_regions",
            return_value=MOCK_RAW_RESPONSE["regions"],
        )
        self._p_summary = patch("api.mcp_tools.build_summary", return_value={})
        self._p_fetch.start()
        self._p_regions.start()
        self._p_summary.start()

    def tearDown(self):
        self._p_fetch.stop()
        self._p_regions.stop()
        self._p_summary.stop()

    def test_one_failing_builder_goes_to_errors(self):
        """Один упавший билдер попадает в errors, остальные чарты строятся."""
        from api.chart_builders import ChartBuildError

        call_count = {"n": 0}

        def flaky_builder(regions, label_map=None, lang="uz", **kwargs):
            call_count["n"] += 1
            if call_count["n"] == 1:
                raise ChartBuildError("No data")
            return MOCK_CHART

        two_charts = list(CHART_BUILDERS.keys())[:2]
        fake_builders = {k: flaky_builder for k in two_charts}

        with patch("api.mcp_tools.CHART_BUILDERS", fake_builders):
            result = get_monitoring_report(
                VALID_FROM,
                VALID_TO,
                VALID_REGION,
                chart_types=",".join(two_charts),
            )

        self.assertEqual(len(result["errors"]), 1)
        self.assertEqual(len(result["charts"]), 1)

    def test_all_builders_fail_returns_empty_charts(self):
        """Все билдеры падают → charts=[], errors непустой."""
        from api.chart_builders import ChartBuildError

        def always_fail(regions, label_map=None, lang="uz", **kwargs):
            raise ChartBuildError("always fails")

        fake_builders = {k: always_fail for k in CHART_BUILDERS}

        with patch("api.mcp_tools.CHART_BUILDERS", fake_builders):
            result = get_monitoring_report(VALID_FROM, VALID_TO, VALID_REGION)

        self.assertEqual(result["charts"], [])
        self.assertTrue(len(result["errors"]) > 0)
