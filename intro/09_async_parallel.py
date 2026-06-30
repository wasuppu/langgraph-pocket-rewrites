"""
示例 09：LangGraph 异步并发
对应 PocketFlow：09_async_parallel.py

PocketFlow vs LangGraph 关键区别：
- PocketFlow: AsyncParallelBatchNode + asyncio.gather 实现并发
- LangGraph:  ainvoke + Send API 原生支持异步并发
"""

import asyncio
import time
from typing import TypedDict, Annotated, List
import operator
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send


# 主 State：管理 URL 列表和聚合结果
class State(TypedDict):
    urls: List[str]
    results: Annotated[List[str], operator.add]


# SingleState：每个并行任务只包含单个 URL
class SingleState(TypedDict):
    url: str


# ========== 并行节点 ==========

async def prepare_node(state: State) -> dict:
    urls = state["urls"]
    print(f"[AsyncParallel] 准备并行获取 {len(urls)} 个 URL")
    return {}


async def fetch_url_node(state: SingleState) -> dict:
    """等价于 PocketFlow AsyncParallelBatchNode.exec_async()"""
    url = state["url"]
    print(f"  开始获取：{url}")
    await asyncio.sleep(1)
    result = f"内容来自 {url}"
    print(f"  完成获取：{url}")
    return {"results": [result]}


def route_to_fetch(state: State):
    return [Send("fetch", {"url": url}) for url in state["urls"]]


# ========== 串行节点（对比用）==========

async def sequential_fetch_node(state: State) -> dict:
    """串行获取（等价于 PocketFlow SequentialFetchNode）"""
    urls = state["urls"]
    results = []
    for url in urls:
        print(f"  开始获取：{url}")
        await asyncio.sleep(1)
        results.append(f"内容来自 {url}")
        print(f"  完成获取：{url}")
    return {"results": results}


def create_parallel_graph():
    graph = StateGraph(State)
    graph.add_node("prepare", prepare_node)
    graph.add_node("fetch", fetch_url_node)
    graph.add_edge(START, "prepare")
    graph.add_conditional_edges("prepare", route_to_fetch, ["fetch"])
    graph.add_edge("fetch", END)
    return graph.compile()


def create_sequential_graph():
    graph = StateGraph(State)
    graph.add_node("fetch_seq", sequential_fetch_node)
    graph.add_edge(START, "fetch_seq")
    graph.add_edge("fetch_seq", END)
    return graph.compile()


async def main():
    urls = [
        "https://api.example.com/data1",
        "https://api.example.com/data2",
        "https://api.example.com/data3",
        "https://api.example.com/data4",
    ]

    # --- 串行执行 ---
    print("=== 串行获取（逐个等待）===\n")
    seq_graph = create_sequential_graph()
    start = time.time()
    await seq_graph.ainvoke({"urls": urls, "results": []})
    seq_time = time.time() - start
    print(f"\n串行耗时：{seq_time:.2f} 秒\n")

    # --- 并行执行 ---
    print("=" * 40)
    print("=== 并行获取（asyncio.gather）===\n")
    par_graph = create_parallel_graph()
    start = time.time()
    await par_graph.ainvoke({"urls": urls, "results": []})
    par_time = time.time() - start
    print(f"\n[AsyncParallel] 全部完成，共 {len(urls)} 个结果")
    print(f"\n并行耗时：{par_time:.2f} 秒")
    print(f"加速比：{seq_time / par_time:.1f}x")


if __name__ == "__main__":
    asyncio.run(main())
