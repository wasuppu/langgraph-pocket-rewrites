"""
案例 07：并行处理 (8x 加速) — LangGraph 版
对应 PocketFlow：07_parallel_processing.py

模式：Send API + asyncio 并发
演示：
- 使用 Send API 实现真正的并发处理
- 对比串行 vs 并行的性能差异
- I/O 密集场景下可获得 N 倍加速
"""

import asyncio
import time
from typing import TypedDict, Annotated, List
import operator
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send

# ========== State ==========


class State(TypedDict):
    items: List[str]
    results: Annotated[List[str], operator.add]


class SingleItemState(TypedDict):
    item: str


# ========== 并行处理 ==========


async def prepare_parallel(state: State) -> dict:
    items = state["items"]
    print(f"[并行] 准备并发处理 {len(items)} 个任务")
    return {}


async def parallel_process(state: SingleItemState) -> dict:
    """每个 item 并发执行（等价于 PocketFlow AsyncParallelBatchNode.exec_async()）"""
    item = state["item"]
    print(f"  [并行] 开始处理 {item}...")
    await asyncio.sleep(0.5)
    result = f"{item} → 完成"
    print(f"  [并行] {item} 完成")
    return {"results": [result]}


def route_to_parallel(state: State):
    return [Send("parallel_process", {"item": item}) for item in state["items"]]


# ========== 串行处理（对比用）==========


async def sequential_process(state: State) -> dict:
    """串行处理（等价于 PocketFlow SequentialProcess.exec_async()）"""
    items = state["items"]
    results = []
    for item in items:
        print(f"  [串行] 处理 {item}...")
        await asyncio.sleep(0.5)
        results.append(f"{item} → 完成")
        print(f"  [串行] {item} 完成")
    return {"results": results}


# ========== 构建图 ==========


def create_parallel_graph():
    graph = StateGraph(State)
    graph.add_node("prepare_parallel", prepare_parallel)
    graph.add_node("parallel_process", parallel_process)
    graph.add_edge(START, "prepare_parallel")
    graph.add_conditional_edges(
        "prepare_parallel", route_to_parallel, ["parallel_process"]
    )
    graph.add_edge("parallel_process", END)
    return graph.compile()


def create_sequential_graph():
    graph = StateGraph(State)
    graph.add_node("sequential_process", sequential_process)
    graph.add_edge(START, "sequential_process")
    graph.add_edge("sequential_process", END)
    return graph.compile()


async def main():
    items = [f"任务_{i + 1}" for i in range(8)]

    # --- 串行执行 ---
    print("=== 串行处理 ===\n")
    seq_graph = create_sequential_graph()
    start = time.time()
    await seq_graph.ainvoke({"items": items, "results": []})
    seq_time = time.time() - start
    print(f"\n串行耗时：{seq_time:.2f} 秒\n")

    # --- 并行执行 ---
    print("=" * 40)
    print("\n=== 并行处理 ===\n")
    par_graph = create_parallel_graph()
    start = time.time()
    await par_graph.ainvoke({"items": items, "results": []})
    par_time = time.time() - start
    print(f"\n[并行] 全部完成，共 {len(items)} 个结果")
    print(f"\n并行耗时：{par_time:.2f} 秒")
    print(f"加速比：{seq_time / par_time:.1f}x")


if __name__ == "__main__":
    asyncio.run(main())
