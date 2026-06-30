"""
案例 02：写作工作流 (Writing Workflow) — LangGraph 版
对应 PocketFlow：02_writing_workflow.py

模式：链式
演示：
- 三步写作流水线：大纲 → 初稿 → 润色
- 每个节点调用 LLM 完成一个子任务
- state 在节点间传递中间结果
"""

from typing import TypedDict
from langgraph.graph import StateGraph, START, END


# ========== 模拟 LLM ==========

def mock_call_llm(prompt: str) -> str:
    if "大纲" in prompt:
        return (
            "1. LangGraph 简介\n"
            "   - 什么是 LangGraph\n"
            "   - 为什么选择 LangGraph\n"
            "2. 核心概念\n"
            "   - StateGraph：状态图编排\n"
            "   - Node：函数式节点\n"
            "3. 实战案例\n"
            "   - 构建一个简单的聊天机器人\n"
            "4. 总结与展望"
        )
    elif "撰写" in prompt or "文章" in prompt:
        return (
            "# LangGraph 入门指南\n\n"
            "LangGraph 是一个基于 LangChain 的图编排框架。"
            "它的核心理念是状态驱动：通过 TypedDict 定义状态，"
            "通过函数式节点处理数据，通过图编排控制流程。\n\n"
            "## 核心概念\n\n"
            "StateGraph 定义了整个应用的状态结构，"
            "每个节点是一个纯函数，接收状态并返回增量更新。\n\n"
            "## 实战案例\n\n"
            "你只需要几十行代码，就能搭建一个多轮对话机器人。\n\n"
            "## 总结\n\n"
            "LangGraph 用状态驱动的模式简化了 LLM 应用开发。"
        )
    elif "润色" in prompt:
        return (
            "# LangGraph 入门指南\n\n"
            "LangGraph 是一个基于 LangChain 生态的图编排框架。"
            "它的设计哲学清晰而务实：**通过类型化的状态管理（TypedDict）**，"
            "让函数式节点在图中协作，构建从简单链到复杂多智能体系统的各类 LLM 应用。\n\n"
            "## 核心概念\n\n"
            "每个 **StateGraph** 定义了应用的状态类型，"
            "每个节点是一个接收状态、返回增量更新的纯函数，"
            "让数据流变得清晰可预测。\n\n"
            "## 实战案例\n\n"
            "只需几十行代码，你就能搭建一个支持多轮对话的智能机器人。\n\n"
            "## 总结\n\n"
            "LangGraph 用状态驱动的范式，释放了 LLM 编排的最大灵活性。**简单即是力量。**"
        )
    return "模拟 LLM 回复"


# ========== State ==========

class State(TypedDict):
    topic: str
    outline: str
    draft: str
    final_article: str


# ========== 节点定义 ==========

def outline_node(state: State) -> dict:
    prompt = f"为主题'{state['topic']}'列出文章大纲（3-5 个章节）"
    outline = mock_call_llm(prompt)
    print(f"[大纲] 生成完成：\n{outline}\n")
    return {"outline": outline}


def write_draft_node(state: State) -> dict:
    prompt = f"根据以下大纲撰写完整文章：\n{state['outline']}"
    draft = mock_call_llm(prompt)
    print(f"[初稿] 生成完成（{len(draft)} 字）\n")
    return {"draft": draft}


def polish_node(state: State) -> dict:
    prompt = f"润色以下文章，使语言更流畅：\n{state['draft']}"
    polished = mock_call_llm(prompt)
    print(f"[润色] 完成（{len(polished)} 字）\n")
    return {"final_article": polished}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("outline", outline_node)
    graph.add_node("write_draft", write_draft_node)
    graph.add_node("polish", polish_node)

    graph.add_edge(START, "outline")
    graph.add_edge("outline", "write_draft")
    graph.add_edge("write_draft", "polish")
    graph.add_edge("polish", END)

    return graph.compile()


if __name__ == "__main__":
    graph = create_graph()

    print("=== 写作工作流示例 ===\n")
    result = graph.invoke({
        "topic": "LangGraph 入门指南",
        "outline": "",
        "draft": "",
        "final_article": "",
    })

    print("=" * 50)
    print("最终文章：")
    print("=" * 50)
    print(result["final_article"])
