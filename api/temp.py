import asyncio, os, time
from openai import AsyncOpenAI

client = AsyncOpenAI(
    base_url="https://p001-w003-runai-p001.runai-inference.dc.uz/v1",
    api_key="EMPTY",
)


async def main():
    stream = await client.chat.completions.create(
        model=os.getenv("LLM_MODEL", "gemma-4-31b-it"),
        messages=[
            {"role": "user", "content": "Расскажи длинную историю про космос"}
        ],
        stream=True,
    )
    last = time.time()
    async for chunk in stream:
        now = time.time()
        print(
            f"+{now - last:.3f}s",
            (
                chunk.model_dump()["choices"][0]["delta"]["content"]
                if chunk.model_dump()["choices"][0]["delta"]["content"]
                else ""
            ),
            end="",
        )
        last = now


asyncio.run(main())
