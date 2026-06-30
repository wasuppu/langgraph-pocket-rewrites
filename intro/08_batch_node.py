"""
示例 08：LangGraph 批量处理（Send API）
对应 PocketFlow：08_batch_node.py

PocketFlow vs LangGraph 关键区别：
- PocketFlow: BatchNode.prep() 返回列表，exec() 对每个元素顺序执行
- LangGraph:  用 Send API 实现扇出（fan-out），每个 item 创建独立分支

LangGraph Send API 标准范式：
- 主 State 管理列表和聚合结果
- SingleState 只包含单个 item 的字段
- 路由函数返回 Send("node", SingleState) 列表
"""

import operator
from typing import TypedDict, Annotated, List
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send


# 主 State：管理批量数据和聚合结果
class State(TypedDict):
    texts: List[str]
    translations: Annotated[List[str], operator.add]


# SingleState：每个批处理项只包含单个元素
class SingleState(TypedDict):
    text: str


def prepare_texts(state: State) -> dict:
    """等价于 PocketFlow BatchNode.prep()"""
    texts = state["texts"]
    print(f"[BatchNode] 准备翻译 {len(texts)} 条文本")
    return {}


def translate_item(state: SingleState) -> dict:
    """等价于 PocketFlow BatchNode.exec(item)：每次只处理一个文本"""
    translation = f"[EN] {state['text']} → translated"
    print(f"  翻译：{state['text']} → {translation}")
    return {"translations": [translation]}


def route_to_translate(state: State):
    """等价于 PocketFlow BatchNode.prep() 返回列表"""
    return [Send("translate_item", {"text": text}) for text in state["texts"]]


def create_graph():
    graph = StateGraph(State)
    graph.add_node("prepare", prepare_texts)
    graph.add_node("translate_item", translate_item)

    graph.add_edge(START, "prepare")
    graph.add_conditional_edges("prepare", route_to_translate, ["translate_item"])
    graph.add_edge("translate_item", END)

    return graph.compile()


if __name__ == "__main__":
    texts = [
        "你好世界",
        "PocketFlow 很简单",
        "批量处理真方便",
        "每个元素独立重试",
    ]

    graph = create_graph()

    print("=== BatchNode 批量处理示例 ===\n")
    result = graph.invoke({"texts": texts, "translations": []})

    print(f"\n[BatchNode] 完成，共 {len(result['translations'])} 条翻译结果")
    print("\n--- 翻译结果 ---")
    for original, translated in zip(texts, result["translations"]):
        print(f"  {original} → {translated}")
