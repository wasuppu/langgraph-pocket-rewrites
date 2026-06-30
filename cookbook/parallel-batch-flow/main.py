"""
Cookbook: 异步并行图片处理 — LangGraph 版
对应 PocketFlow: pocketflow-parallel-batch-flow/

Send API + ainvoke 异步：3 张图片 × 3 种滤镜 = 9 个并行处理分支
与 batch-flow 的区别：使用 async/await 实现真正的并发 I/O
"""

import asyncio
import os
import operator
from typing import TypedDict, List, Annotated
from PIL import Image, ImageEnhance, ImageFilter
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send


class State(TypedDict):
    results: Annotated[List[str], operator.add]


class SingleTask(TypedDict):
    input: str
    filter: str


async def process_image(state: SingleTask) -> dict:
    """Load → Filter → Save 三步合一（异步版本）"""
    input_name = state["input"]
    filter_type = state["filter"]

    # Load (sync, PIL doesn't support async)
    image_path = os.path.join("images", input_name)
    image = Image.open(image_path)

    # Filter
    if filter_type == "grayscale":
        filtered = image.convert("L")
    elif filter_type == "blur":
        filtered = image.filter(ImageFilter.BLUR)
    elif filter_type == "sepia":
        enhancer = ImageEnhance.Color(image)
        gray = enhancer.enhance(0.3)
        bright = ImageEnhance.Brightness(gray)
        filtered = bright.enhance(1.2)
    else:
        raise ValueError(f"Unknown filter: {filter_type}")

    # Save (simulated async I/O)
    os.makedirs("output", exist_ok=True)
    name = os.path.splitext(input_name)[0]
    output_path = os.path.join("output", f"{name}_{filter_type}.jpg")
    await asyncio.to_thread(filtered.save, output_path, "JPEG")
    print(f"Saved filtered image to: {output_path}")

    return {"results": [output_path]}


async def prepare(state: State) -> dict:
    return {}


def route_to_process(state: State):
    images = ["cat.jpg", "dog.jpg", "bird.jpg"]
    filters = ["grayscale", "blur", "sepia"]
    return [
        Send("process_image", {"input": img, "filter": f})
        for img in images for f in filters
    ]


def create_graph():
    graph = StateGraph(State)
    graph.add_node("prepare", prepare)
    graph.add_node("process_image", process_image)

    graph.add_edge(START, "prepare")
    graph.add_conditional_edges("prepare", route_to_process, ["process_image"])
    graph.add_edge("process_image", END)

    return graph.compile()


async def main():
    print("Processing images with filters (async)...")
    graph = create_graph()
    result = await graph.ainvoke({"results": []})
    print(f"\nAll images processed successfully! ({len(result['results'])} files)")
    print("Check the 'output' directory for results.")


if __name__ == "__main__":
    asyncio.run(main())
