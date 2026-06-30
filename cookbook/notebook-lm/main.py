"""
Cookbook: Notebook LM (播客生成) — LangGraph 版
对应 PocketFlow: pocketflow-notebook-lm/

AnalyzeDocs → WriteScript → GenerateAudio
分析文档 → 生成播客脚本 → TTS 转音频
"""

import sys
import os
import yaml
from typing import TypedDict, List, Annotated
import operator
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)

DOCS = {
    "overview": "LangGraph is a framework for building stateful, multi-actor applications with LLMs. It uses StateGraph as the core abstraction.",
    "nodes": "Nodes are Python functions that receive state and return a dict of state updates. They can be sync or async.",
    "edges": "Edges connect nodes. add_edge for unconditional, add_conditional_edges for branching based on routing functions.",
    "send": "Send API enables parallel execution by fanning out to multiple instances of the same node.",
}


class State(TypedDict):
    docs: dict
    output_file: str
    nuggets: Annotated[List[str], operator.add]
    script: str
    audio_file: str


class SingleDoc(TypedDict):
    doc_name: str
    doc_content: str


def analyze_docs(state: State) -> dict:
    print("🔍 Step 1 — Analyzing documents for interesting nuggets")
    return {}


def route_to_analyze(state: State):
    return [Send("analyze_single", {"doc_name": k, "doc_content": v}) for k, v in state["docs"].items()]


def analyze_single(state: SingleDoc) -> dict:
    prompt = f"""Analyze this document and extract 1-2 interesting nuggets or insights:

Document: {state['doc_name']}
Content: {state['doc_content']}

Return YAML:
```yaml
nuggets:
  - "interesting fact or insight here"
```"""
    response = llm.invoke(prompt)
    yaml_str = response.content.split("```yaml")[1].split("```")[0].strip()
    data = yaml.safe_load(yaml_str)
    return {"nuggets": data.get("nuggets", [])}


def write_script_node(state: State) -> dict:
    print("✍️  Step 2 — Writing conversational podcast script")
    nuggets = "\n".join(state["nuggets"])
    prompt = f"""Write a short conversational podcast script based on these nuggets:

{nuggets}

The script should:
- Have two hosts (Alex and Sam) having a natural conversation
- Be engaging and accessible to a general audience
- Be about 2-3 minutes when spoken

Format as:
Alex: [dialogue]
Sam: [dialogue]
..."""
    script = llm.invoke(prompt).content
    return {"script": script}


def generate_audio_node(state: State) -> dict:
    print("🎙️  Step 3 — Converting script to audio with TTS")
    try:
        import openai
        client = openai.OpenAI(api_key=os.environ.get("OPENAI_API_KEY", ""))
        response = client.audio.speech.create(
            model="tts-1",
            voice="alloy",
            input=state["script"][:4000],
        )
        output_file = state.get("output_file", "podcast.mp3")
        response.stream_to_file(output_file)
        return {"audio_file": output_file}
    except Exception as e:
        print(f"TTS failed: {e}. Script saved as text.")
        with open("podcast_script.txt", "w") as f:
            f.write(state["script"])
        return {"audio_file": "podcast_script.txt"}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("analyze_docs", analyze_docs)
    graph.add_node("analyze_single", analyze_single)
    graph.add_node("write_script", write_script_node)
    graph.add_node("generate_audio", generate_audio_node)

    graph.add_edge(START, "analyze_docs")
    graph.add_conditional_edges("analyze_docs", route_to_analyze, ["analyze_single"])
    graph.add_edge("analyze_single", "write_script")
    graph.add_edge("write_script", "generate_audio")
    graph.add_edge("generate_audio", END)

    return graph.compile()


if __name__ == "__main__":
    output_file = "podcast.mp3"
    for arg in sys.argv[1:]:
        if arg.startswith("--"):
            output_file = arg[2:]
            break

    print("🎧 Starting Podcast Generation Pipeline")
    print("=" * 50)
    print(f"  📄 {len(DOCS)} source documents")
    print(f"  💾 Output: {output_file}")
    print()

    graph = create_graph()
    result = graph.invoke({
        "docs": DOCS, "output_file": output_file,
        "nuggets": [], "script": "", "audio_file": "",
    })

    print("\n" + "=" * 50)
    print(f"🎧 Podcast saved to: {result.get('audio_file', output_file)}")
    print("=" * 50)
