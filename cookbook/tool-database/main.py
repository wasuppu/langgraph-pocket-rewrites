"""
Cookbook: 数据库工具 — LangGraph 版
对应 PocketFlow: pocketflow-tool-database/

InitDatabase → CreateTask → ListTasks
使用 SQLite 执行真实数据库操作
"""

import sqlite3
import os
from typing import TypedDict, List
from langgraph.graph import StateGraph, START, END


DB_FILE = "example.db"


def execute_sql(query: str, params: tuple = None) -> list:
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    if params:
        cursor.execute(query, params)
    else:
        cursor.execute(query)
    conn.commit()
    if query.strip().upper().startswith("SELECT"):
        result = cursor.fetchall()
    else:
        result = []
    conn.close()
    return result


def init_db():
    execute_sql("""
    CREATE TABLE IF NOT EXISTS tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT,
        status TEXT DEFAULT 'pending',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)


class State(TypedDict):
    task_title: str
    task_description: str
    db_status: str
    task_status: str
    tasks: list


def init_database_node(state: State) -> dict:
    """同 PocketFlow InitDatabaseNode"""
    init_db()
    return {"db_status": "Database initialized"}


def create_task_node(state: State) -> dict:
    """同 PocketFlow CreateTaskNode"""
    query = "INSERT INTO tasks (title, description) VALUES (?, ?)"
    execute_sql(query, (state["task_title"], state["task_description"]))
    return {"task_status": "Task created successfully"}


def list_tasks_node(state: State) -> dict:
    """同 PocketFlow ListTasksNode"""
    tasks = execute_sql("SELECT * FROM tasks")
    return {"tasks": tasks}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("init_database", init_database_node)
    graph.add_node("create_task", create_task_node)
    graph.add_node("list_tasks", list_tasks_node)

    graph.add_edge(START, "init_database")
    graph.add_edge("init_database", "create_task")
    graph.add_edge("create_task", "list_tasks")
    graph.add_edge("list_tasks", END)

    return graph.compile()


if __name__ == "__main__":
    graph = create_graph()
    result = graph.invoke({
        "task_title": "Example Task",
        "task_description": "This is an example task created using LangGraph",
        "db_status": "", "task_status": "", "tasks": [],
    })

    print("Database Status:", result.get("db_status"))
    print("Task Status:", result.get("task_status"))
    print("\nAll Tasks:")
    for task in result.get("tasks", []):
        print(f"- ID: {task[0]}")
        print(f"  Title: {task[1]}")
        print(f"  Description: {task[2]}")
        print(f"  Status: {task[3]}")
        print(f"  Created: {task[4]}")
        print()
