import time
from datetime import datetime


class RequestLoggingMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        start_time = time.time()

        print("\n" + "=" * 40)
        print(f"[{datetime.now()}] ВХОДЯЩИЙ ЗАПРОС")
        print(f"[{datetime.now()}] Method: {request.method}")
        print(f"[{datetime.now()}] Full URL: {request.build_absolute_uri()}")
        print(
            f"[{datetime.now()}] Client IP: {request.META.get('REMOTE_ADDR')}"
        )
        print(
            f"[{datetime.now()}] Content-Type: {request.headers.get('Content-Type')}"
        )
        print(
            f"[{datetime.now()}] Body length: {len(request.body) if hasattr(request, 'body') else 'N/A'}"
        )
        print("=" * 40 + "\n")

        # Убрали await, вызываем как обычную функцию
        response = self.get_response(request)

        elapsed = time.time() - start_time
        print(f"[{datetime.now()}] ⏱️ Запрос обработан за {elapsed:.2f} сек")
        print(f"[{datetime.now()}] Статус ответа: {response.status_code}")

        return response
