"""
Cookbook: 批量翻译 — LangGraph 版
对应 PocketFlow: pocketflow-batch/

Send API 扇出：将 README 翻译成 8 种语言，每个语言一个分支。
"""

import os
import time
import operator
from typing import TypedDict, List, Annotated
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send
from langchain.chat_models import init_chat_model

llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)

# ========== State ==========


class State(TypedDict):
    text: str
    languages: List[str]
    output_dir: str
    translations: Annotated[List[dict], operator.add]


class SingleTask(TypedDict):
    text: str
    language: str
    output_dir: str


# ========== 节点 ==========


def prepare(state: State) -> dict:
    print(
        f"Starting sequential translation into {len(state['languages'])} languages..."
    )
    return {}


def translate_item(state: SingleTask) -> dict:
    text, language = state["text"], state["language"]

    prompt = f"""
Please translate the following markdown file into {language}.
But keep the original markdown format, links and code blocks.
Directly return the translated text, without any other text or comments.

Original:
{text}

Translated:"""
    result = llm.invoke(prompt)

    output_dir = state["output_dir"]
    os.makedirs(output_dir, exist_ok=True)
    filename = os.path.join(output_dir, f"README_{language.upper()}.md")
    with open(filename, "w", encoding="utf-8") as f:
        f.write(result.content)
    print(f"Saved translation to {filename}")

    return {"translations": [{"language": language, "translation": result.content}]}


def route_to_translate(state: State):
    return [
        Send(
            "translate_item",
            {
                "text": state["text"],
                "language": lang,
                "output_dir": state["output_dir"],
            },
        )
        for lang in state["languages"]
    ]


# ========== 图 ==========


def create_graph():
    graph = StateGraph(State)
    graph.add_node("prepare", prepare)
    graph.add_node("translate_item", translate_item)

    graph.add_edge(START, "prepare")
    graph.add_conditional_edges("prepare", route_to_translate, ["translate_item"])
    graph.add_edge("translate_item", END)

    return graph.compile()


if __name__ == "__main__":
    with open("../../README.md", "r") as f:
        text = f.read()

    shared = {
        "text": text,
        "languages": [
            "Chinese",
            "Spanish",
            "Japanese",
            "German",
            "Russian",
            "Portuguese",
            "French",
            "Korean",
        ],
        "output_dir": "translations",
        "translations": [],
    }

    start_time = time.perf_counter()
    graph = create_graph()
    result = graph.invoke(shared)
    duration = time.perf_counter() - start_time

    print(f"\nTotal sequential translation time: {duration:.4f} seconds")
    print("\n=== Translation Complete ===")
    print(f"Translations saved to: {result['output_dir']}")
    print("============================")
