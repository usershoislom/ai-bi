"""
Одноразовый скрипт: скачивает весь список организаций через
POST /api/auth/v1/organization/list-search (все страницы) и раскладывает
их по регионам эвристически — по совпадению названия района/города
(из districts.json) в названии организации.

Использование:
    python build_org_region_map.py --api-key <KEY> [--environment prod|test] \
        [--districts-path ./data/districts.json] [--out organizations_by_region.py]

После запуска — открыть organizations_by_region.py, проверить блок
"UNMATCHED" (организации, для которых регион не определён) и подправить
руками при необходимости. Дальше скрипт не нужен, можно удалить.
"""

import argparse
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

import httpx

BASE_URLS = {
    "test": "https://test-hc.ssv.uz",
    "prod": "https://hc.ssv.uz",
}

ORG_LIST_SEARCH_PATH = "/api/auth/v1/organization/list-search"
PAGE_SIZE = 100  # безопасное значение; при ошибке уменьшить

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

# Код "UZ-XX" (как в districts.json) -> числовой region_id (как в REGION_NAMES /
# METRICS_MAP регион-параметрах). Подогнать при необходимости под реальные
# коды parent_code в вашем districts.json.
UZ_CODE_TO_REGION_ID = {
    "UZ-QR": 1,
    "UZ-AN": 2,
    "UZ-BU": 3,
    "UZ-JI": 4,
    "UZ-QA": 5,
    "UZ-NW": 6,
    "UZ-NG": 7,
    "UZ-SA": 8,
    "UZ-SU": 9,
    "UZ-SI": 10,
    "UZ-TK": 11,
    "UZ-FA": 12,
    "UZ-XO": 13,
    "UZ-TO": 14,
}


def fetch_all_organizations(base_url: str, api_key: str) -> list[dict]:
    headers = {
        "Accept": "*/*",
        "X-Api-Key": api_key,
        "Content-Type": "application/json",
    }
    url = f"{base_url}{ORG_LIST_SEARCH_PATH}"

    all_orgs: list[dict] = []
    with httpx.Client(timeout=60) as client:
        page = 0
        total_pages = 1
        while page < total_pages:
            resp = client.post(
                url,
                headers=headers,
                json={
                    "page": page,
                    "limit": PAGE_SIZE,
                    "search": {"value": ""},
                },
            )
            resp.raise_for_status()
            data = resp.json()
            all_orgs.extend(data.get("content", []))
            total_pages = data.get("totalPages", 1)
            print(
                f"  страница {page + 1}/{total_pages}, "
                f"организаций получено: {len(all_orgs)}",
                file=sys.stderr,
            )
            page += 1

    return all_orgs


def build_district_index(
    districts: list[dict],
) -> list[tuple[re.Pattern, int]]:
    """
    Готовит список (compiled_regex, region_id) по каждому району/городу,
    отсортированный по длине названия убывания (чтобы более специфичные
    совпадения матчились раньше более общих).
    """
    index: list[tuple[str, int]] = []
    for d in districts:
        parent = d.get("parent_code")
        region_id = UZ_CODE_TO_REGION_ID.get(parent)
        if region_id is None:
            continue
        for field in ("name_uz", "name_uz_cyril", "name_ru", "name_kaa"):
            name = d.get(field)
            if name and len(name) >= 3:
                index.append((name, region_id))

    # длинные названия — раньше, чтобы избежать ложных частичных совпадений
    index.sort(key=lambda x: len(x[0]), reverse=True)
    compiled = [
        (re.compile(re.escape(name), re.IGNORECASE), region_id)
        for name, region_id in index
    ]
    return compiled


def match_region(
    org_name: str, district_index: list[tuple[re.Pattern, int]]
) -> int | None:
    if not org_name:
        return None
    for pattern, region_id in district_index:
        if pattern.search(org_name):
            return region_id
    return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api-key", required=True)
    parser.add_argument(
        "--environment", default="prod", choices=["prod", "test"]
    )
    parser.add_argument(
        "--districts-path",
        default=str(
            Path(__file__).resolve().parent / "data" / "districts.json"
        ),
    )
    parser.add_argument("--out", default="organizations.py")
    args = parser.parse_args()

    base_url = BASE_URLS[args.environment]

    print("Скачиваю организации...", file=sys.stderr)
    orgs = fetch_all_organizations(base_url, args.api_key)
    print(f"Итого организаций: {len(orgs)}", file=sys.stderr)

    with open(args.districts_path, encoding="utf-8") as f:
        districts = json.load(f)
    district_index = build_district_index(districts)
    print(
        f"Проиндексировано районов/городов: {len(district_index)}",
        file=sys.stderr,
    )

    by_region: dict[int, list[dict]] = defaultdict(list)
    unmatched: list[dict] = []

    for org in orgs:
        if org.get("status") != "ACTIVE":
            continue
        org_id = org.get("id")
        name = org.get("name") or ""
        if org.get("regionId") is not None:
            # на случай, если у части записей regionId всё же заполнен
            region_id = org["regionId"]
        else:
            region_id = match_region(name, district_index)

        if region_id is None:
            unmatched.append({"id": org_id, "name": name})
        else:
            by_region[region_id].append({"id": org_id, "name": name})

    print(
        f"Распределено по регионам: {sum(len(v) for v in by_region.values())}",
        file=sys.stderr,
    )
    print(f"Не распределено (UNMATCHED): {len(unmatched)}", file=sys.stderr)

    write_output(args.out, by_region, unmatched)
    print(f"Готово: {args.out}", file=sys.stderr)


def write_output(
    out_path: str, by_region: dict[int, list[dict]], unmatched: list[dict]
) -> None:
    lines = []
    lines.append('"""')
    lines.append("Статический справочник: соответствие организаций регионам.")
    lines.append("")
    lines.append(
        "Сгенерирован автоматически скриптом build_org_region_map.py по эвристике"
    )
    lines.append(
        "совпадения названия района/города (districts.json) в названии организации."
    )
    lines.append(
        "Секция UNMATCHED внизу — организации, для которых регион определить"
    )
    lines.append(
        "не удалось; их нужно разнести по регионам вручную или удалить, если"
    )
    lines.append("они неактуальны/дубликаты.")
    lines.append('"""')
    lines.append("")
    lines.append("ORGANIZATIONS_BY_REGION: dict[int, list[dict]] = {")

    for region_id in sorted(REGION_NAMES.keys()):
        region_name = REGION_NAMES[region_id]
        orgs = sorted(by_region.get(region_id, []), key=lambda o: o["name"])
        lines.append(
            f"    {region_id}: [  # {region_name} ({len(orgs)} организаций)"
        )
        for o in orgs:
            safe_name = o["name"].replace('"', '\\"')
            lines.append(
                f'        {{"id": {o["id"]}, "name": "{safe_name}"}},'
            )
        lines.append("    ],")

    lines.append("}")
    lines.append("")
    lines.append(
        f"# UNMATCHED — {len(unmatched)} организаций, регион не определён эвристикой."
    )
    lines.append(
        "# Разнести вручную по ORGANIZATIONS_BY_REGION выше или удалить неактуальные."
    )
    lines.append("UNMATCHED_ORGANIZATIONS: list[dict] = [")
    for o in sorted(unmatched, key=lambda o: o["name"]):
        safe_name = (o["name"] or "").replace('"', '\\"')
        lines.append(f'    {{"id": {o["id"]}, "name": "{safe_name}"}},')
    lines.append("]")
    lines.append("")
    lines.append("")
    lines.append(
        "def get_organizations_for_region(region_id: int) -> list[dict]:"
    )
    lines.append(
        '    """Вернуть список организаций {"id","name"} для региона, либо [] если не найден."""'
    )
    lines.append("    return ORGANIZATIONS_BY_REGION.get(region_id, [])")
    lines.append("")

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


if __name__ == "__main__":
    main()
