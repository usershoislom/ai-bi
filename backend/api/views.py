from django.http import JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt
import json

from api.agent import ask_llm

def index(request):
    return render(request, "index.html")


@csrf_exempt
async def chat_view(request):
    if request.method == "POST":
        body = json.loads(request.body)

        prompt = body.get("prompt")

        answer = await ask_llm(prompt)

        return JsonResponse({
            "response": answer
        })