"""
Cookbook: 批量节点 (CSV) — LangGraph 版
对应 PocketFlow: pocketflow-batch-node/

Send API + pandas 分块处理大 CSV 文件
每块独立处理，结果汇总统计
"""

import os
import operator
from typing import TypedDict, List, Annotated
import numpy as np
import pandas as pd
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send


class State(TypedDict):
    input_file: str
    chunk_stats: Annotated[List[dict], operator.add]
    statistics: dict


class SingleChunk(TypedDict):
    chunk_json: str


def prepare_chunks(state: State) -> dict:
    """同 PocketFlow CSVProcessor.prep() —— 将 CSV 分块"""
    print(f"Processing {state['input_file']} in chunks...")

    # 确保示例数据存在
    if not os.path.exists(state["input_file"]):
        os.makedirs("data", exist_ok=True)
        np.random.seed(42)
        n_rows = 10000
        df = pd.DataFrame({
            "date": pd.date_range("2024-01-01", periods=n_rows),
            "amount": np.random.normal(100, 30, n_rows).round(2),
            "product": np.random.choice(["A", "B", "C"], n_rows),
        })
        df.to_csv(state["input_file"], index=False)

    return {}


def route_to_chunks(state: State):
    chunks = pd.read_csv(state["input_file"], chunksize=1000)
    return [Send("process_chunk", {"chunk_json": chunk.to_json()}) for chunk in chunks]


def process_chunk(state: SingleChunk) -> dict:
    """同 PocketFlow CSVProcessor.exec()"""
    chunk = pd.read_json(state["chunk_json"])
    return {"chunk_stats": [{
        "total_sales": chunk["amount"].sum(),
        "num_transactions": len(chunk),
        "total_amount": chunk["amount"].sum(),
    }]}


def show_stats_node(state: State) -> dict:
    """同 PocketFlow ShowStats"""
    stats = state["chunk_stats"]
    total_sales = sum(r["total_sales"] for r in stats)
    total_transactions = sum(r["num_transactions"] for r in stats)
    total_amount = sum(r["total_amount"] for r in stats)

    print("\nFinal Statistics:")
    print(f"- Total Sales: ${total_sales:,.2f}")
    print(f"- Average Sale: ${total_amount / total_transactions:,.2f}")
    print(f"- Total Transactions: {total_transactions:,}\n")
    return {"statistics": {
        "total_sales": total_sales,
        "average_sale": total_amount / total_transactions,
        "total_transactions": total_transactions,
    }}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("prepare_chunks", prepare_chunks)
    graph.add_node("process_chunk", process_chunk)
    graph.add_node("show_stats", show_stats_node)

    graph.add_edge(START, "prepare_chunks")
    graph.add_conditional_edges("prepare_chunks", route_to_chunks, ["process_chunk"])
    graph.add_edge("process_chunk", "show_stats")
    graph.add_edge("show_stats", END)

    return graph.compile()


if __name__ == "__main__":
    os.makedirs("data", exist_ok=True)
    graph = create_graph()
    graph.invoke({"input_file": "data/sales.csv", "chunk_stats": [], "statistics": {}})
