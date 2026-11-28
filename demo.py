"""
AskWithData — Interactive Demo Script
====================================
Tests all capabilities of the Analytics Engine:
1. Health check (/ping)
2. Vectorized CSV ingestion for all mock datasets
3. Database schema overview
4. Automated Exploratory Data Analysis (EDA) / Statistical Insights
5. SQL Analytics query execution
6. SQL Guardrail enforcement (blocking destructive commands)
7. Dual-protocol MCP JSON-RPC handshake

Usage:
    python demo.py
"""

import os
import sys
import json
import urllib.request
import urllib.error

# Force utf-8 encoding on stdout for Windows compatibility if supported
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

BASE_URL = os.getenv("SERVER_URL", "http://localhost:8000")
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
MOCK_DATA_DIR = os.path.join(PROJECT_ROOT, "mock_data")

def post_json(path: str, data: dict = None) -> tuple[int, dict]:
    url = f"{BASE_URL}{path}"
    payload = json.dumps(data or {}).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=payload,
        headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, json.loads(body)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")
        try:
            return e.code, json.loads(body)
        except Exception:
            return e.code, {"raw": body}
    except Exception as e:
        return 0, {"error": str(e)}

def get_json(path: str) -> tuple[int, dict]:
    url = f"{BASE_URL}{path}"
    req = urllib.request.Request(url)
    try:
        with urllib.request.urlopen(req) as resp:
            body = resp.read().decode("utf-8")
            return resp.status, json.loads(body)
    except urllib.error.HTTPError as e:
        body = e.read().decode("utf-8")
        try:
            return e.code, json.loads(body)
        except Exception:
            return e.code, {"raw": body}
    except Exception as e:
        return 0, {"error": str(e)}

def banner(title: str):
    print("\n" + "=" * 65)
    print(f"  {title}")
    print("=" * 65)

def main():
    print("[*] Starting AskWithData End-to-End Demo")
    print(f"Target Server: {BASE_URL}")

    # 1. Health check
    banner("1. Testing Server Health (/ping)")
    status, res = get_json("/ping")
    if status != 200:
        print(f"[FAIL] Server not reachable at {BASE_URL} (Status: {status})")
        print("\nPlease start the server in another terminal first:")
        print("    python mcp_server.py")
        sys.exit(1)
    print(f"[OK] Server is healthy! Response: {res}")

    # 2. Ingest CSVs
    banner("2. Vectorized CSV Ingestion (read_csv_auto)")
    csv_files = [
        ("pizzas.csv", "pizzas"),
        ("pizza_types.csv", "pizza_types"),
        ("orders.csv", "orders"),
        ("order_details.csv", "order_details"),
    ]

    for filename, table_name in csv_files:
        filepath = os.path.join(MOCK_DATA_DIR, filename)
        if not os.path.exists(filepath):
            print(f"[WARN] Mock file not found: {filepath}")
            continue

        status, res = post_json("/tools/load_csv_to_table", {
            "file_path": filepath,
            "table_name": table_name
        })
        if res.get("success"):
            print(f"  [OK] Ingested '{filename}' -> table '{table_name}' ({res.get('row_count'):,} rows, {len(res.get('columns', []))} columns)")
        else:
            print(f"  [FAIL] Failed to ingest {filename}: {res.get('error')}")

    # 3. Schema Overview
    banner("3. Database Schema Overview")
    status, res = post_json("/tools/get_schema_overview", {})
    tables = res.get("tables", {})
    print(f"Found {res.get('table_count', 0)} loaded tables in DuckDB:")
    for tbl, info in tables.items():
        cols = ", ".join(c["name"] for c in info.get("columns", []))
        print(f"  * {tbl:14} : {info.get('row_count'):,} rows | Columns: [{cols}]")

    # 4. Initial Insights / EDA
    banner("4. Statistical Insights & EDA (Table: 'pizzas')")
    status, res = post_json("/tools/generate_initial_insights", {"table_name": "pizzas"})
    if "error" not in res:
        print(f"Table: {res.get('table_name')} (Total Rows: {res.get('row_count')})")
        print("  * Numeric Stats (Price):")
        price_stats = res.get("numeric_stats", {}).get("price", {})
        for k, v in price_stats.items():
            print(f"      - {k.capitalize():7}: ${v}")
        print("  * Top Frequencies:")
        for col, freqs in res.get("top_frequencies", {}).items():
            freq_str = ", ".join(f"{f['value']} ({f['count']})" for f in freqs[:3])
            print(f"      - {col}: {freq_str}")
    else:
        print(f"[FAIL] Error generating insights: {res.get('error')}")

    # 5. Analysis Query
    banner("5. SQL Analysis Query (Top 5 Pizzas by Revenue)")
    sql_query = """
    SELECT 
        pt.name AS pizza_name,
        ROUND(SUM(od.quantity * p.price), 2) AS total_revenue,
        SUM(od.quantity) AS total_sold
    FROM order_details od
    JOIN pizzas p ON od.pizza_id = p.pizza_id
    JOIN pizza_types pt ON p.pizza_type_id = pt.pizza_type_id
    GROUP BY pt.name
    ORDER BY total_revenue DESC
    LIMIT 5
    """
    status, res = post_json("/tools/run_analysis_query", {"sql": sql_query})
    if res.get("success"):
        print(f"{'Pizza Name':<32} | {'Revenue':<12} | {'Units Sold':<10}")
        print("-" * 62)
        for row in res.get("rows", []):
            print(f"{row['pizza_name']:<32} | ${row['total_revenue']:<11} | {row['total_sold']:<10}")
    else:
        print(f"[FAIL] Query failed: {res.get('error')}")

    # 6. Guardrail Check
    banner("6. Security Guardrails Check (Preventing Destructive SQL)")
    malicious_query = "DROP TABLE orders"
    print(f"Attempting blocked operation: '{malicious_query}'...")
    status, res = post_json("/tools/execute_cleaning_query", {"sql": malicious_query})
    if not res.get("success"):
        print(f"  [GUARDRAIL OK] Query was successfully blocked:")
        print(f"     \"{res.get('error')}\"")
    else:
        print("  [FAIL] WARNING: Guardrail failed to block query!")

    # 7. MCP JSON-RPC check
    banner("7. Dual-Protocol Check (MCP Server Handshake at /mcp)")
    mcp_init_req = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2024-11-05",
            "clientInfo": {"name": "demo-client", "version": "1.0"},
            "capabilities": {}
        }
    }
    status, res = post_json("/mcp", mcp_init_req)
    if status == 200:
        print(f"  [MCP OK] MCP endpoint at /mcp responded with HTTP {status} (Protocol Initialized)")
    else:
        print(f"  [WARN] MCP returned status {status}")

    banner("[COMPLETE] DEMO COMPLETED SUCCESSFULLY!")
    print("You can also interact visually with Swagger UI at:")
    print("    http://localhost:8000/docs\n")

if __name__ == "__main__":
    main()
