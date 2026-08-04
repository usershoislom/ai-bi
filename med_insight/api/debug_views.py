import os
import socket
import httpx
from django.http import JsonResponse
from django.views import View


class NetworkDiagnosticsView(View):
    """
    GET /api/v1/debug/network/ — диагностика сетевого доступа к LLM-эндпоинту.
    ВРЕМЕННЫЙ debug-эндпоинт, убрать после решения проблемы.
    """

    def get(self, request):
        result = {}

        # 1. Прокси-переменные окружения
        result["proxy_env"] = {
            var: os.environ.get(var)
            for var in (
                "HTTP_PROXY",
                "HTTPS_PROXY",
                "http_proxy",
                "https_proxy",
                "NO_PROXY",
                "no_proxy",
            )
        }

        # 2. Все переменные окружения, имеющие отношение к LLM (без секретов)
        result["llm_endpoint_env"] = os.getenv("LLM_ENDPOINT")

        host = "p001-w003-runai-p001.runai-inference.dc.uz"

        # 3. DNS
        try:
            ip = socket.gethostbyname(host)
            result["dns"] = {"host": host, "resolved_ip": ip}
        except Exception as e:
            result["dns"] = {"host": host, "error": f"{type(e).__name__}: {e}"}

        # 4. Raw GET /v1/models
        try:
            with httpx.Client(timeout=15) as client:
                r = client.get(f"https://{host}/v1/models")
                result["models_check"] = {
                    "status_code": r.status_code,
                    "headers": dict(r.headers),
                    "body": r.text[:500],
                }
        except Exception as e:
            result["models_check"] = {"error": f"{type(e).__name__}: {e}"}

        # 5. Raw POST /v1/chat/completions (без tools)
        try:
            with httpx.Client(timeout=30) as client:
                r = client.post(
                    f"https://{host}/v1/chat/completions",
                    json={
                        "model": "gemma-4-31b-it",
                        "messages": [{"role": "user", "content": "diag"}],
                    },
                )
                result["chat_completions_check"] = {
                    "status_code": r.status_code,
                    "headers": dict(r.headers),
                    "body": r.text[:500],
                }
        except Exception as e:
            result["chat_completions_check"] = {
                "error": f"{type(e).__name__}: {e}"
            }

        # 6. Исходящий IP сервера (через внешний сервис) — полезно понять,
        #    с какого адреса сервер реально стучится наружу
        try:
            with httpx.Client(timeout=10) as client:
                r = client.get("https://api.ipify.org?format=json")
                result["outbound_ip"] = r.json()
        except Exception as e:
            result["outbound_ip"] = {"error": f"{type(e).__name__}: {e}"}

        return JsonResponse(
            result, json_dumps_params={"indent": 2, "ensure_ascii": False}
        )
