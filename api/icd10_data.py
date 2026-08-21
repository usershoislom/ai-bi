import json, os

_ICD10_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "data", "rb_icd10_fixed.json"
)
with open(_ICD10_PATH, encoding="utf-8") as _f:
    ICD10_DATA = json.load(_f)

ICD10_BY_CODE = {
    item["code"]: {
        "ru": item.get("name_ru") or item["code"],
        "uz": item.get("name_uz") or item["code"],
    }
    for item in ICD10_DATA
}
