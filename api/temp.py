# from mcp_tools import get_monitoring_report
# import json

# from_date = "01.01.2020"
# to_date = "31.01.2026"
# region = "UZ-TK"

# result = get_monitoring_report(
#     from_date=from_date,
#     to_date=to_date,
#     region_code=region,
#     lang="ru",
#     chart_types="disease_types"
# )

# print(result)


import asyncio
from agent import llm  # ваш объект ChatOpenAI

async def test():
    resp = await llm.ainvoke([{"role": "user", "content": "привет"}])
    print(resp)

asyncio.run(test())