"""
Cookbook: 异步并行批量 — LangGraph 版
对应 PocketFlow: pocketflow-parallel-batch/

Send API 异步并发：将 README 翻译成 8 种语言。
使用 ainvoke + Send 实现并行，与 batch 的顺序扇出对比。
"""

import asyncio
import time
import os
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


class State(TypedDict):
    text: str
    languages: List[str]
    output_dir: str
    translations: Annotated[List[dict], operator.add]


class SingleTask(TypedDict):
    text: str
    language: str
    output_dir: str


async def prepare(state: State) -> dict:
    print(f"Starting parallel translation into {len(state['languages'])} languages...")
    return {}


async def translate_item(state: SingleTask) -> dict:
    text, language = state["text"], state["language"]

    prompt = f"""
Please translate the following markdown file into {language}.
But keep the original markdown format, links and code blocks.
Directly return the translated text, without any other text or comments.

Original:
{text}

Translated:"""
    result = await llm.ainvoke(prompt)
    print(f"Translated {language} text")

    output_dir = state["output_dir"]
    os.makedirs(output_dir, exist_ok=True)
    filename = os.path.join(output_dir, f"README_{language.upper()}.md")
    try:
        import aiofiles
        async with aiofiles.open(filename, "w", encoding="utf-8") as f:
            await f.write(result.content)
        print(f"Saved translation to {filename}")
    except ImportError:
        with open(filename, "w", encoding="utf-8") as f:
            f.write(result.content)
        print(f"Saved translation to {filename} (sync fallback)")

    return {"translations": [{"language": language, "translation": result.content}]}


def route_to_translate(state: State):
    return [
        Send("translate_item", {
            "text": state["text"],
            "language": lang,
            "output_dir": state["output_dir"],
        })
        for lang in state["languages"]
    ]


def create_graph():
    graph = StateGraph(State)
    graph.add_node("prepare", prepare)
    graph.add_node("translate_item", translate_item)

    graph.add_edge(START, "prepare")
    graph.add_conditional_edges("prepare", route_to_translate, ["translate_item"])
    graph.add_edge("translate_item", END)

    return graph.compile()


async def main():
    source_path = "../../README.md"
    try:
        with open(source_path, "r", encoding="utf-8") as f:
            text = f.read()
    except FileNotFoundError:
        print(f"Error: Could not find {source_path}")
        return

    shared = {
        "text": text,
        "languages": ["Chinese", "Spanish", "Japanese", "German",
                       "Russian", "Portuguese", "French", "Korean"],
        "output_dir": "translations",
        "translations": [],
    }

    graph = create_graph()
    start_time = time.perf_counter()
    await graph.ainvoke(shared)
    duration = time.perf_counter() - start_time

    print(f"\nTotal parallel translation time: {duration:.4f} seconds")
    print("\n=== Translation Complete ===")
    print(f"Translations saved to: {shared['output_dir']}")
    print("============================")


if __name__ == "__main__":
    asyncio.run(main())
