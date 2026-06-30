"""
示例 01：Hello LangGraph
对应 PocketFlow：01_hello_pocketflow.py

PocketFlow vs LangGraph 关键区别：
- PocketFlow: Node 类 (prep/exec/post) → Flow 执行
- LangGraph:  函数式节点 → StateGraph 编译后执行
- PocketFlow: shared 是普通 dict
- LangGraph:  state 是 TypedDict，有类型约束
"""

from typing import TypedDict
from langgraph.graph import StateGraph, START, END


# ========== LangGraph: 用 TypedDict 定义 State（替代 PocketFlow 的 shared dict） ==========

class State(TypedDict):
    name: str
    greeting: str


# ========== LangGraph: 节点是纯函数，不是类 ==========
# 对比 PocketFlow 的 GreetNode:
#   - prep: 从 shared 读 name
#   - exec: 生成问候语
#   - post: 写回 shared["greeting"]
# LangGraph 中这三步合并为一个函数，直接读写 state:

def greet_node(state: State) -> State:
    """等价于 PocketFlow GreetNode 的 prep + exec + post"""
    name = state.get("name", "World")
    greeting = f"Hello, {name}! Welcome to LangGraph."
    print(greeting)
    return {"greeting": greeting}


# ========== 构建图 ==========

def create_graph():
    """等价于 PocketFlow 的 Flow(start=greet)"""
    graph = StateGraph(State)
    graph.add_node("greet", greet_node)
    graph.add_edge(START, "greet")
    graph.add_edge("greet", END)
    return graph.compile()


if __name__ == "__main__":
    graph = create_graph()
    # LangGraph 的 invoke 等价于 PocketFlow 的 flow.run(shared)
    result = graph.invoke({"name": "小明"})
    # 输出：Hello, 小明! Welcome to LangGraph.
