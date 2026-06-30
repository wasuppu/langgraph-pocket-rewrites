"""
AI视频内容生成器 —— LangGraph 版
==================================
基于 LangGraph 的 LLM 问答框架，可扩展为视频脚本生成器。

对应 PocketFlow: PocketFlow-Tutorial-Video-Generator

流程:
  GetQuestion → Answer → END

使用 LangGraph 的 StateGraph 实现简单的 Workflow 模式。
"""

import sys
from typing import TypedDict
from dotenv import load_dotenv
from langgraph.graph import StateGraph, START, END

from utils.call_llm import call_llm

load_dotenv()


# ========== State 定义 ==========


class State(TypedDict):
    """主状态：问题与答案"""
    question: str
    answer: str


# ========== 节点函数 ==========


def get_question_node(state: State) -> dict:
    """获取用户问题（从命令行参数或交互式输入）"""
    question = state.get("question", "")
    if not question:
        question = input("请输入你的问题: ")
    print(f"问题: {question}")
    return {"question": question}


def answer_node(state: State) -> dict:
    """调用 LLM 生成答案"""
    question = state.get("question", "")
    if not question:
        return {"answer": "没有收到问题。"}

    print("正在生成回答...")
    answer = call_llm(question)
    print(f"回答: {answer}")
    return {"answer": answer}


# ========== 图构建 ==========


def create_qa_flow():
    """创建并编译 LangGraph 问答图"""
    graph = StateGraph(State)

    graph.add_node("get_question", get_question_node)
    graph.add_node("answer", answer_node)

    graph.add_edge(START, "get_question")
    graph.add_edge("get_question", "answer")
    graph.add_edge("answer", END)

    return graph.compile()


# ========== 入口 ==========


def main():
    # 支持命令行传参
    question = ""
    if len(sys.argv) > 1:
        question = " ".join(sys.argv[1:])

    graph = create_qa_flow()
    result = graph.invoke({"question": question, "answer": ""})

    print(f"\n{'='*60}")
    print(f"问题: {result.get('question', '')}")
    print(f"回答: {result.get('answer', '')}")
    print(f"{'='*60}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
