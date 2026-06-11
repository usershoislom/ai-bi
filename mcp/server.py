import json
from datetime import datetime
from dotenv import load_dotenv
from fastmcp import FastMCP
import psycopg
import matplotlib
matplotlib.use("Agg")

import matplotlib.pyplot as plt
import io
import base64
import os


load_dotenv()

mcp = FastMCP("medical-analytics")

DB_URL = os.getenv("DB_URL")


def log_tool(tool_name: str, inputs: dict, result=None):
    print("\n" + "=" * 70)
    print(f"🛠 TOOL: {tool_name}")
    print(f"🕒 TIME: {datetime.now()}")
    print("\n📥 INPUT:")
    print(
        json.dumps(
            inputs,
            ensure_ascii=False,
            indent=2
        )
    )

    if result is not None:
        print("\n📤 OUTPUT:")

        try:

            preview = result

            if isinstance(result, list):
                preview = result[:3]

            print(
                json.dumps(
                    preview,
                    ensure_ascii=False,
                    indent=2,
                    default=str
                )
            )

            if isinstance(result, list):
                print(f"\n📊 ROWS: {len(result)}")

        except Exception as e:
            print(result)

    print("=" * 70 + "\n")


def get_conn():
    return psycopg.connect(DB_URL)



def execute_query(query: str, params=None):

    conn = get_conn()
    cur = conn.cursor()
    cur.execute(query, params or [])
    rows = cur.fetchall()
    columns = [desc[0] for desc in cur.description]
    conn.close()

    return [
        dict(zip(columns, row))
        for row in rows
    ]



@mcp.tool()
def get_deaths_stats(
    region: str = None,
    disease: str = None,
    category: str = None,
    age_group: str = None,
    year: int = None
) -> list[dict]:
    """
    Получить статистику смертности.

    Можно фильтровать:
    - регион
    - болезнь
    - категория болезни
    - возрастная группа
    - год
    """

    log_tool(
        "get_deaths_stats",
        {
            "region": region,
            "disease": disease,
            "category": category,
            "age_group": age_group,
            "year": year
        }
    )

    query = """
        SELECT
            region_name,
            disease_name,
            disease_category,
            age_group,
            year,
            SUM(deaths_total) as deaths
        FROM medical_stats
        WHERE 1=1
    """

    params = []

    if region:
        query += " AND region_name ILIKE %s"
        params.append(f"%{region}%")

    if disease:
        query += " AND disease_name ILIKE %s"
        params.append(f"%{disease}%")

    if category:
        query += " AND disease_category ILIKE %s"
        params.append(f"%{category}%")

    if age_group:
        query += " AND age_group = %s"
        params.append(age_group)

    if year:
        query += " AND year = %s"
        params.append(year)

    query += """
        GROUP BY
            region_name,
            disease_name,
            disease_category,
            age_group,
            year
        ORDER BY deaths DESC
        LIMIT 50
    """
    
    result = execute_query(query, params)

    log_tool(
        "get_deaths_stats RESULT",
        {},
        result
    )

    return result


@mcp.tool()
def get_morbidity_stats(
    region: str = None,
    disease: str = None,
    category: str = None,
    age_group: str = None,
    year: int = None
) -> list[dict]:
    """
    Получить статистику заболеваемости.
    """

    log_tool(
        "get_morbidity_stats",
        {
            "region": region,
            "disease": disease,
            "category": category,
            "age_group": age_group,
            "year": year
        }
    )

    query = """
        SELECT
            region_name,
            disease_name,
            disease_category,
            age_group,
            year,
            SUM(morbidity_total) as morbidity
        FROM medical_stats
        WHERE 1=1
    """

    params = []

    if region:
        query += " AND region_name ILIKE %s"
        params.append(f"%{region}%")

    if disease:
        query += " AND disease_name ILIKE %s"
        params.append(f"%{disease}%")

    if category:
        query += " AND disease_category ILIKE %s"
        params.append(f"%{category}%")

    if age_group:
        query += " AND age_group = %s"
        params.append(age_group)

    if year:
        query += " AND year = %s"
        params.append(year)

    query += """
        GROUP BY
            region_name,
            disease_name,
            disease_category,
            age_group,
            year
        ORDER BY morbidity DESC
        LIMIT 50
    """

    result = execute_query(query, params)

    log_tool(
        "get_morbidity_stats RESULT",
        {},
        result
    )

    return result


@mcp.tool()
def get_hospitalizations_stats(
    region: str = None,
    disease: str = None,
    category: str = None,
    year: int = None
) -> list[dict]:
    """
    Получить статистику госпитализаций.
    """

    log_tool(
        "get_hospitalizations_stats",
        {
            "region": region,
            "disease": disease,
            "category": category,
            "year": year
        }
    )

    query = """
        SELECT
            region_name,
            disease_name,
            year,
            SUM(hospitalizations_total) as hospitalizations,
            AVG(avg_hospital_days) as avg_days
        FROM medical_stats
        WHERE 1=1
    """

    params = []

    if region:
        query += " AND region_name ILIKE %s"
        params.append(f"%{region}%")

    if disease:
        query += " AND disease_name ILIKE %s"
        params.append(f"%{disease}%")

    if category:
        query += " AND disease_category ILIKE %s"
        params.append(f"%{category}%")

    if year:
        query += " AND year = %s"
        params.append(year)

    query += """
        GROUP BY
            region_name,
            disease_name,
            year
        ORDER BY hospitalizations DESC
        LIMIT 50
    """

    result = execute_query(query, params)

    log_tool(
        "get_hospitalizations_stats RESULT",
        {},
        result
    )

    return result


@mcp.tool()
def get_yearly_trend(
    disease: str = None,
    category: str = None,
    region: str = None,
    metric: str = "deaths"
) -> list[dict]:
    """
    Получить динамику по годам.

    metric:
    - deaths
    - morbidity
    - hospitalizations
    """

    log_tool(
        "get_yearly_trend",
        {
            "disease": disease,
            "category": category,
            "region": region,
            "metric": metric
        }
    )

    metric_map = {
        "deaths": "SUM(deaths_total)",
        "morbidity": "SUM(morbidity_total)",
        "hospitalizations": "SUM(hospitalizations_total)"
    }

    metric_sql = metric_map.get(metric)

    if not metric_sql:
        return [{"error": "Invalid metric"}]

    query = f"""
        SELECT
            year,
            {metric_sql} as value
        FROM medical_stats
        WHERE 1=1
    """

    params = []

    if disease:
        query += " AND disease_name ILIKE %s"
        params.append(f"%{disease}%")

    if category:
        query += " AND disease_category ILIKE %s"
        params.append(f"%{category}%")

    if region:
        query += " AND region_name ILIKE %s"
        params.append(f"%{region}%")

    query += """
        GROUP BY year
        ORDER BY year
    """

    result = execute_query(query, params)

    log_tool(
        "get_yearly_trend RESULT",
        {},
        result
    )

    return result


@mcp.tool()
def compare_regions(
    disease: str = None,
    year: int = None,
    metric: str = "deaths"
) -> list[dict]:
    """
    Сравнение регионов.

    metric:
    - deaths
    - morbidity
    - hospitalizations
    """
    log_tool(
        "compare_regions",
        {
            "disease": disease,
            "year": year,
            "metric": metric
        }
    )
    metric_map = {
        "deaths_total": "SUM(deaths_total)",
        "morbidity_total": "SUM(morbidity_total)",
        "hospitalizations_total": "SUM(hospitalizations_total)"
    }

    metric_sql = metric_map.get(metric)

    if not metric_sql:
        return [{"error": "Invalid metric"}]

    query = f"""
        SELECT
            region_name,
            {metric_sql} as value
        FROM medical_stats
        WHERE 1=1
    """

    params = []

    if disease:
        query += " AND disease_name ILIKE %s"
        params.append(f"%{disease}%")

    if year:
        query += " AND year = %s"
        params.append(year)

    query += """
        GROUP BY region_name
        ORDER BY value DESC
    """

    result = execute_query(query, params)

    log_tool(
        "compare_regions RESULT",
        {},
        result
    )

    return result


# =========================
# CHARTS
# =========================

@mcp.tool()
def create_bar_chart(
    data: list[dict],
    title: str = "Статистика",
    x_key: str = "region_name",
    y_key: str = "value"
) -> str:
    """
    Построить bar chart.

    Возвращает base64 PNG.
    """
    log_tool(
        "create_bar_chart",
        {
            "title": title,
            "x_key": x_key,
            "y_key": y_key,
            "data_sample": data[:3]
        }
    )
    x = [str(d[x_key]) for d in data]
    y = [float(d[y_key]) for d in data]

    fig, ax = plt.subplots(figsize=(12, 6))

    ax.barh(x, y)

    ax.set_title(title)

    plt.tight_layout()

    buf = io.BytesIO()

    plt.savefig(buf, format="png", dpi=150)

    plt.close()

    buf.seek(0)

    return base64.b64encode(buf.read()).decode()


@mcp.tool()
def create_line_chart(
    data: list[dict],
    title: str = "Динамика",
    x_key: str = "year",
    y_key: str = "value"
) -> str:
    """
    Построить line chart.

    Возвращает base64 PNG.
    """
    print("Creating line chart with data:", data[:3])
    x = [d[x_key] for d in data]
    y = [float(d[y_key]) for d in data]

    fig, ax = plt.subplots(figsize=(10, 5))
    ax.plot(x, y, marker="o")
    ax.set_title(title)
    plt.tight_layout()
    buf = io.BytesIO()
    plt.savefig(buf, format="png", dpi=150)
    plt.close()
    buf.seek(0)

    return base64.b64encode(buf.read()).decode()


if __name__ == "__main__":

    mcp.run(
        transport="streamable-http",
        host="127.0.0.1",
        port=8001
    )


# from dotenv import load_dotenv
# from fastmcp import FastMCP
# import psycopg
# import matplotlib
# matplotlib.use('Agg')
# import matplotlib.pyplot as plt
# import io, base64, os


# load_dotenv()

# mcp = FastMCP("medical-stats")

# DB_URL = os.getenv("DB_URL")

# def get_conn():
#     return psycopg.connect(DB_URL)

# @mcp.tool()
# def get_mortality_by_region(disease: str = None, year: int = None) -> list[dict]:
#     """Получить смертность по регионам. Опционально фильтр по болезни и году."""
#     conn = get_conn()
#     cur = conn.cursor()
#     query = """
#         SELECT region, SUM(deaths) as total_deaths
#         FROM mortality
#         WHERE 1=1
#     """
#     params = []
#     if disease:
#         query += " AND disease_name ILIKE %s"
#         params.append(f"%{disease}%")
#     if year:
#         query += " AND year = %s"
#         params.append(year)
#     query += " GROUP BY region ORDER BY total_deaths DESC"
#     cur.execute(query, params)
#     rows = cur.fetchall()
#     conn.close()
#     return [{"region": r[0], "deaths": r[1]} for r in rows]

# @mcp.tool()
# def get_incidence_by_year(disease: str = None, region: str = None) -> list[dict]:
#     """Получить динамику заболеваемости по годам."""
#     conn = get_conn()
#     cur = conn.cursor()
#     query = "SELECT year, SUM(cases) FROM incidence WHERE 1=1"
#     params = []
#     if disease:
#         query += " AND disease_name ILIKE %s"
#         params.append(f"%{disease}%")
#     if region:
#         query += " AND region ILIKE %s"
#         params.append(f"%{region}%")
#     query += " GROUP BY year ORDER BY year"
#     cur.execute(query, params)
#     rows = cur.fetchall()
#     conn.close()
#     return [{"year": r[0], "cases": r[1]} for r in rows]

# @mcp.tool()
# def chart_by_regions(data: list[dict], title: str = "По регионам") -> str:
#     """Построить столбчатую диаграмму по регионам. data: [{region, value}]. Возвращает base64 PNG."""
#     regions = [d["region"] for d in data]
#     values = [d.get("deaths") or d.get("cases") or d.get("value") for d in data]
    
#     fig, ax = plt.subplots(figsize=(12, 6))
#     ax.barh(regions, values, color="#2196F3")
#     ax.set_title(title)
#     ax.set_xlabel("Количество")
#     plt.tight_layout()
    
#     buf = io.BytesIO()
#     plt.savefig(buf, format="png", dpi=150)
#     plt.close()
#     buf.seek(0)
#     return base64.b64encode(buf.read()).decode()

# @mcp.tool()
# def chart_by_years(data: list[dict], title: str = "Динамика по годам") -> str:
#     """Построить линейный график по годам. data: [{year, value}]. Возвращает base64 PNG."""
#     years = [d["year"] for d in data]
#     values = [d.get("cases") or d.get("deaths") or d.get("value") for d in data]
    
#     fig, ax = plt.subplots(figsize=(10, 5))
#     ax.plot(years, values, marker="o", color="#E91E63", linewidth=2)
#     ax.fill_between(years, values, alpha=0.1, color="#E91E63")
#     ax.set_title(title)
#     ax.set_xlabel("Год")
#     plt.tight_layout()
    
#     buf = io.BytesIO()
#     plt.savefig(buf, format="png", dpi=150)
#     plt.close()
#     buf.seek(0)
#     return base64.b64encode(buf.read()).decode()

# if __name__ == "__main__":
#     mcp.run(
#         transport="streamable-http",
#         host="127.0.0.1",
#         port=8001
#     )
