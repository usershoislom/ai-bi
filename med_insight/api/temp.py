import asyncio
import json

from mcp_tools import get_region_organizations_metric

REGION_ID = 14  # Toshkent shahri; для Toshkent viloyati поставьте 11

RSHM_METRICS = [
    "total_patients",
    "rshm_questionnaire",
    "doctor_examination",
    "rshm_vph",
    "rshm_cytology",
    "rshm_colposcopy",
]


async def main():
    for metric in RSHM_METRICS:
        result = await get_region_organizations_metric(
            region_id=REGION_ID,
            metric_name=metric,
        )
        print(f"\n=== {metric} ===")
        print(json.dumps(result, ensure_ascii=False, indent=2))


asyncio.run(main())
