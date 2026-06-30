"""
示例 06：LangGraph 重试与兜底
对应 PocketFlow：06_retry_node.py

PocketFlow vs LangGraph 关键区别：
- PocketFlow: max_retries + wait 参数控制重试，exec_fallback 做兜底
- LangGraph:  没有内置的重试机制，需要用 Command(go_to=...) 手动实现循环重试，
  或者在节点内用 try/except 自己处理

两种实现重试的思路：
1. 节点内重试（本例）: 在节点函数内部用循环 + try/except
2. 图级别重试: 用 conditional_edges 让失败时回到当前节点
"""

import random
from typing import TypedDict
from langgraph.graph import StateGraph, START, END


class State(TypedDict):
    prompt: str
    result: str


def unstable_api_node(state: State) -> dict:
    """
    PocketFlow 中由框架自动重试 + exec_fallback 兜底。
    LangGraph 中在节点内部自己处理重试逻辑。
    """
    prompt = state.get("prompt", "Hello")
    max_retries = 5

    for attempt in range(max_retries):
        try:
            # 模拟 60% 概率失败
            if random.random() < 0.6:
                print(f"  [尝试 {attempt + 1}/{max_retries}] API 调用失败！")
                raise ConnectionError("模拟网络错误")

            result = f"API 返回：处理 '{prompt}' 成功"
            print(f"  [尝试 {attempt + 1}/{max_retries}] {result}")
            print(f"  [结果] {result}")
            return {"result": result}

        except Exception as e:
            if attempt == max_retries - 1:
                # 等价于 PocketFlow 的 exec_fallback
                fallback = f"兜底结果：使用缓存回答 '{prompt}'"
                print(f"  [兜底] 所有重试均失败（{e}），使用 fallback: {fallback}")
                return {"result": fallback}

    return {"result": "unreachable"}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("api", unstable_api_node)
    graph.add_edge(START, "api")
    graph.add_edge("api", END)
    return graph.compile()


if __name__ == "__main__":
    random.seed(42)

    graph = create_graph()
    print("=== 运行不稳定 API 示例（节点内重试 max=5）===\n")
    result = graph.invoke({"prompt": "解释量子计算", "result": ""})
    print(f"\n最终结果：{result['result']}")
