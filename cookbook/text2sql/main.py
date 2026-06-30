"""
Cookbook: Text-to-SQL — LangGraph 版
对应 PocketFlow: pocketflow-text2sql/

GetSchema → GenerateSQL → ExecuteSQL → (error → DebugSQL → ExecuteSQL)
使用 SQLite 真实执行验证，SQL 报错时自动 Debug 修正（最多 3 次）
"""

import sys
import os
import sqlite3
import time
import random
from datetime import datetime, timedelta
import yaml
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)

DB_FILE = "ecommerce.db"


# ========== 数据库填充（同 PocketFlow populate_db.py）==========


def populate_database(db_file=DB_FILE):
    if os.path.exists(db_file):
        os.remove(db_file)

    conn = sqlite3.connect(db_file)
    cursor = conn.cursor()

    cursor.execute("""
    CREATE TABLE customers (
        customer_id INTEGER PRIMARY KEY AUTOINCREMENT,
        first_name TEXT NOT NULL, last_name TEXT NOT NULL,
        email TEXT UNIQUE NOT NULL, registration_date DATE NOT NULL,
        city TEXT, country TEXT DEFAULT 'USA'
    );""")

    cursor.execute("""
    CREATE TABLE products (
        product_id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL, description TEXT, category TEXT NOT NULL,
        price REAL NOT NULL CHECK (price > 0),
        stock_quantity INTEGER NOT NULL DEFAULT 0 CHECK (stock_quantity >= 0)
    );""")

    cursor.execute("""
    CREATE TABLE orders (
        order_id INTEGER PRIMARY KEY AUTOINCREMENT,
        customer_id INTEGER NOT NULL,
        order_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        status TEXT NOT NULL CHECK (status IN ('pending','processing','shipped','delivered','cancelled')),
        total_amount REAL, shipping_address TEXT,
        FOREIGN KEY (customer_id) REFERENCES customers (customer_id)
    );""")

    cursor.execute("""
    CREATE TABLE order_items (
        order_item_id INTEGER PRIMARY KEY AUTOINCREMENT,
        order_id INTEGER NOT NULL, product_id INTEGER NOT NULL,
        quantity INTEGER NOT NULL CHECK (quantity > 0),
        price_per_unit REAL NOT NULL,
        FOREIGN KEY (order_id) REFERENCES orders (order_id),
        FOREIGN KEY (product_id) REFERENCES products (product_id)
    );""")

    customers = [
        ('Alice', 'Smith', 'alice.s@email.com', '2023-01-15', 'New York', 'USA'),
        ('Bob', 'Johnson', 'b.johnson@email.com', '2023-02-20', 'Los Angeles', 'USA'),
        ('Charlie', 'Williams', 'charlie.w@email.com', '2023-03-10', 'Chicago', 'USA'),
        ('Diana', 'Brown', 'diana.b@email.com', '2023-04-05', 'Houston', 'USA'),
        ('Ethan', 'Davis', 'ethan.d@email.com', '2023-05-12', 'Phoenix', 'USA'),
        ('Fiona', 'Miller', 'fiona.m@email.com', '2023-06-18', 'Philadelphia', 'USA'),
        ('George', 'Wilson', 'george.w@email.com', '2023-07-22', 'San Antonio', 'USA'),
        ('Hannah', 'Moore', 'hannah.m@email.com', '2023-08-30', 'San Diego', 'USA'),
        ('Ian', 'Taylor', 'ian.t@email.com', '2023-09-05', 'Dallas', 'USA'),
        ('Julia', 'Anderson', 'julia.a@email.com', '2023-10-11', 'San Jose', 'USA'),
    ]
    cursor.executemany("INSERT INTO customers VALUES (?, ?, ?, ?, ?, ?, ?)", [(i+1,) + c for i, c in enumerate(customers)])

    products = [
        ('Laptop Pro', 'High-end laptop', 'Electronics', 1200.00, 50),
        ('Wireless Mouse', 'Ergonomic mouse', 'Accessories', 25.50, 200),
        ('Mechanical Keyboard', 'RGB keyboard', 'Accessories', 75.00, 150),
        ('4K Monitor', '27-inch 4K UHD', 'Electronics', 350.00, 80),
        ('Smartphone X', 'Latest smartphone', 'Electronics', 999.00, 120),
        ('Coffee Maker', 'Drip coffee maker', 'Home Goods', 50.00, 300),
        ('Running Shoes', 'Comfortable shoes', 'Apparel', 90.00, 250),
        ('Yoga Mat', 'Eco-friendly mat', 'Sports', 30.00, 400),
        ('Desk Lamp', 'Adjustable LED lamp', 'Home Goods', 45.00, 180),
        ('Backpack', 'Durable backpack', 'Accessories', 60.00, 220),
    ]
    cursor.executemany("INSERT INTO products VALUES (?, ?, ?, ?, ?, ?)", [(i+1,) + p for i, p in enumerate(products)])

    start_date = datetime.now() - timedelta(days=60)
    statuses = ['pending', 'processing', 'shipped', 'delivered', 'cancelled']
    for i in range(1, 21):
        cid = random.randint(1, 10)
        od = start_date + timedelta(days=random.randint(0, 59), hours=random.randint(0, 23))
        addr = f"{random.randint(100, 999)} Main St"
        cursor.execute("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)", (i, cid, od.strftime('%Y-%m-%d %H:%M:%S'), random.choice(statuses), None, addr))

    order_totals = {}
    for oid in range(1, 21):
        num_items = random.randint(1, 4)
        total = 0
        for _ in range(num_items):
            pid = random.randint(1, 10)
            qty = random.randint(1, 5)
            cursor.execute("SELECT price FROM products WHERE product_id = ?", (pid,))
            price = cursor.fetchone()[0]
            cursor.execute("INSERT INTO order_items VALUES (?, ?, ?, ?, ?)", (None, oid, pid, qty, price))
            total += qty * price
        order_totals[oid] = round(total, 2)

    for oid, total in order_totals.items():
        cursor.execute("UPDATE orders SET total_amount = ? WHERE order_id = ?", (total, oid))

    conn.commit()
    conn.close()


# ========== State ==========


class State(TypedDict):
    db_path: str
    natural_query: str
    schema: str
    generated_sql: str
    execution_error: str
    debug_attempts: int
    max_debug_attempts: int
    final_result: str | list | None
    final_error: str | None


# ========== 节点（同 PocketFlow nodes.py）==========


def get_schema_node(state: State) -> dict:
    """同 PocketFlow GetSchema"""
    db_path = state["db_path"]
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
    tables = cursor.fetchall()
    schema = []
    for (table_name,) in tables:
        schema.append(f"Table: {table_name}")
        cursor.execute(f"PRAGMA table_info({table_name});")
        for col in cursor.fetchall():
            schema.append(f"  - {col[1]} ({col[2]})")
        schema.append("")
    conn.close()

    schema_text = "\n".join(schema).strip()
    print("\n===== DB SCHEMA =====\n")
    print(schema_text)
    print("\n=====================\n")
    return {"schema": schema_text}


def generate_sql_node(state: State) -> dict:
    """同 PocketFlow GenerateSQL"""
    prompt = f"""
Given SQLite schema:
{state['schema']}

Question: "{state['natural_query']}"

Respond ONLY with a YAML block containing the SQL query under the key 'sql':
```yaml
sql: |
  SELECT ...
```"""
    response = llm.invoke(prompt)
    yaml_str = response.content.split("```yaml")[1].split("```")[0].strip()
    sql_query = yaml.safe_load(yaml_str)["sql"].strip().rstrip(";")

    print(f"\n===== GENERATED SQL =====\n")
    print(sql_query)
    print("\n====================================\n")
    return {"generated_sql": sql_query, "debug_attempts": 0}


def execute_sql_node(state: State) -> dict:
    """同 PocketFlow ExecuteSQL"""
    db_path = state["db_path"]
    sql_query = state["generated_sql"]

    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        start_time = time.time()
        cursor.execute(sql_query)

        is_select = sql_query.strip().upper().startswith(("SELECT", "WITH"))
        if is_select:
            results = cursor.fetchall()
            col_names = [desc[0] for desc in cursor.description] if cursor.description else []
        else:
            conn.commit()
            results = f"Query OK. Rows affected: {cursor.rowcount}"
            col_names = []
        conn.close()
        print(f"SQL executed in {time.time() - start_time:.3f} seconds.")

        print("\n===== SQL EXECUTION SUCCESS =====\n")
        if isinstance(results, list):
            if col_names:
                print(" | ".join(col_names))
                print("-" * (sum(len(str(c)) for c in col_names) + 3 * (len(col_names) - 1)))
            if not results:
                print("(No results found)")
            else:
                for row in results:
                    print(" | ".join(map(str, row)))
        else:
            print(results)
        print("\n=================================\n")
        return {"final_result": results}

    except sqlite3.Error as e:
        print(f"SQLite Error during execution: {e}")
        if "conn" in locals() and conn:
            try:
                conn.close()
            except Exception:
                pass

        new_attempts = state.get("debug_attempts", 0) + 1
        max_attempts = state.get("max_debug_attempts", 3)

        print(f"\n===== SQL EXECUTION FAILED (Attempt {new_attempts}) =====\n")
        print(f"Error: {e}")
        print("=========================================\n")

        if new_attempts >= max_attempts:
            print(f"Max debug attempts ({max_attempts}) reached. Stopping.")
            return {"final_error": f"Failed after {max_attempts} attempts. Last error: {e}"}

        print("Attempting to debug the SQL...")
        return {"execution_error": str(e), "debug_attempts": new_attempts}


def route_after_execute(state: State) -> str:
    if state.get("final_result") is not None:
        return "done"
    if state.get("final_error") is not None:
        return "error_end"
    if state.get("execution_error"):
        return "error_retry"
    return "done"


def debug_sql_node(state: State) -> dict:
    """同 PocketFlow DebugSQL"""
    prompt = f"""
The following SQLite SQL query failed:
```sql
{state['generated_sql']}
```
It was generated for: "{state['natural_query']}"
Schema:
{state['schema']}
Error: "{state['execution_error']}"

Provide a corrected SQLite query.

Respond ONLY with a YAML block containing the corrected SQL under the key 'sql':
```yaml
sql: |
  SELECT ... -- corrected query
```"""
    response = llm.invoke(prompt)
    yaml_str = response.content.split("```yaml")[1].split("```")[0].strip()
    corrected_sql = yaml.safe_load(yaml_str)["sql"].strip().rstrip(";")

    print(f"\n===== REVISED SQL (Attempt {state.get('debug_attempts', 0) + 1}) =====\n")
    print(corrected_sql)
    print("\n====================================\n")
    return {"generated_sql": corrected_sql}


def create_graph():
    """
    同 PocketFlow:
      get_schema >> generate_sql >> execute_sql
      execute_sql - "error_retry" >> debug_sql >> execute_sql
    """
    graph = StateGraph(State)
    graph.add_node("get_schema", get_schema_node)
    graph.add_node("generate_sql", generate_sql_node)
    graph.add_node("execute_sql", execute_sql_node)
    graph.add_node("debug_sql", debug_sql_node)

    graph.add_edge(START, "get_schema")
    graph.add_edge("get_schema", "generate_sql")
    graph.add_edge("generate_sql", "execute_sql")
    graph.add_conditional_edges("execute_sql", route_after_execute, {
        "done": END,
        "error_end": END,
        "error_retry": "debug_sql",
    })
    graph.add_edge("debug_sql", "execute_sql")

    return graph.compile()


if __name__ == "__main__":
    if not os.path.exists(DB_FILE) or os.path.getsize(DB_FILE) == 0:
        print(f"Database at {DB_FILE} missing or empty. Populating...")
        populate_database(DB_FILE)

    if len(sys.argv) > 1:
        query = " ".join(sys.argv[1:])
    else:
        query = "total products per category"

    print(f"\n=== Starting Text-to-SQL Workflow ===")
    print(f"Query: '{query}'")
    print(f"Database: {DB_FILE}")
    print("=" * 45)

    graph = create_graph()
    result = graph.invoke({
        "db_path": DB_FILE,
        "natural_query": query,
        "schema": "",
        "generated_sql": "",
        "execution_error": "",
        "debug_attempts": 0,
        "max_debug_attempts": 3,
        "final_result": None,
        "final_error": None,
    })

    if result.get("final_error"):
        print(f"\n=== Workflow Completed with Error ===")
        print(f"Error: {result['final_error']}")
    else:
        print("\n=== Workflow Completed Successfully ===")
    print("=" * 36)
