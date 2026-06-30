"""
Cookbook: FastAPI 后台任务 — LangGraph 版
对应 PocketFlow: pocketflow-fastapi-background/

GenerateOutline → WriteContent(Send) → ApplyStyle
通过 FastAPI BackgroundTasks 异步执行，SSE 推送进度
"""

import asyncio
import json
import uuid
import os
import yaml
from fastapi import FastAPI, BackgroundTasks, Form
from fastapi.responses import StreamingResponse, FileResponse
from fastapi.staticfiles import StaticFiles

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

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")
active_jobs = {}


class State(TypedDict):
    topic: str
    sse_queue: asyncio.Queue | None
    sections: List[str]
    draft: str
    final_article: str
    content_parts: Annotated[List[str], operator.add]


class SingleSection(TypedDict):
    section: str
    sections: List[str]
    sse_queue: asyncio.Queue | None


def generate_outline_node(state: State) -> dict:
    prompt = f"""
Create a simple outline for an article about {state['topic']}.
Include at most 3 main sections (no subsections).

Output the sections in YAML format as shown below:

```yaml
sections:
    - First section title
    - Second section title
    - Third section title
```"""
    response = llm.invoke(prompt)
    yaml_str = response.content.split("```yaml")[1].split("```")[0].strip()
    sections = yaml.safe_load(yaml_str)["sections"]

    if state.get("sse_queue"):
        state["sse_queue"].put_nowait({"step": "outline", "progress": 33, "data": {"sections": sections}})

    return {"sections": sections}


def route_to_content(state: State):
    return [
        Send("write_content", {
            "section": s,
            "sections": state["sections"],
            "sse_queue": state.get("sse_queue"),
        })
        for s in state["sections"]
    ]


def write_content_node(state: SingleSection) -> dict:
    section = state["section"]
    sections = state["sections"]

    prompt = f"""
Write a short paragraph (MAXIMUM 100 WORDS) about this section:

{section}

Requirements:
- Explain the idea in simple, easy-to-understand terms
- Use everyday language, avoiding jargon
- Keep it very concise (no more than 100 words)
- Include one brief example or analogy
"""
    content = llm.invoke(prompt).content

    idx = sections.index(section) if section in sections else 0
    total = len(sections)
    section_progress = 33 + ((idx + 1) * 33 // total)

    if state.get("sse_queue"):
        state["sse_queue"].put_nowait({
            "step": "content",
            "progress": section_progress,
            "data": {"section": section, "completed_sections": idx + 1, "total_sections": total},
        })

    return {"content_parts": [f"## {section}\n\n{content}\n"]}


def apply_style_node(state: State) -> dict:
    draft = "\n".join(state["content_parts"])
    prompt = f"""
Rewrite the following draft in a conversational, engaging style:

{draft}

Make it:
- Conversational and warm in tone
- Include rhetorical questions that engage the reader
- Add analogies and metaphors where appropriate
- Include a strong opening and conclusion
"""
    final_article = llm.invoke(prompt).content

    if state.get("sse_queue"):
        state["sse_queue"].put_nowait({
            "step": "complete", "progress": 100, "data": {"final_article": final_article},
        })

    return {"final_article": final_article, "draft": draft}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("generate_outline", generate_outline_node)
    graph.add_node("write_content", write_content_node)
    graph.add_node("apply_style", apply_style_node)

    graph.add_edge(START, "generate_outline")
    graph.add_conditional_edges("generate_outline", route_to_content, ["write_content"])
    graph.add_edge("write_content", "apply_style")
    graph.add_edge("apply_style", END)

    return graph.compile()


def run_article_workflow(job_id: str, topic: str):
    try:
        sse_queue = active_jobs[job_id]
        graph = create_graph()
        graph.invoke({
            "topic": topic, "sse_queue": sse_queue,
            "sections": [], "draft": "", "final_article": "",
            "content_parts": [],
        })
    except Exception as e:
        if job_id in active_jobs:
            active_jobs[job_id].put_nowait({"step": "error", "progress": 0, "data": {"error": str(e)}})


@app.post("/start-job")
async def start_job(background_tasks: BackgroundTasks, topic: str = Form(...)):
    job_id = str(uuid.uuid4())
    sse_queue = asyncio.Queue()
    active_jobs[job_id] = sse_queue
    background_tasks.add_task(run_article_workflow, job_id, topic)
    return {"job_id": job_id, "topic": topic, "status": "started"}


@app.get("/progress/{job_id}")
async def get_progress(job_id: str):
    async def event_stream():
        if job_id not in active_jobs:
            yield f"data: {json.dumps({'error': 'Job not found'})}\n\n"
            return
        sse_queue = active_jobs[job_id]
        yield f"data: {json.dumps({'step': 'connected', 'progress': 0, 'data': {'message': 'Connected'}})}\n\n"
        try:
            while True:
                try:
                    msg = await asyncio.wait_for(sse_queue.get(), timeout=1.0)
                    yield f"data: {json.dumps(msg)}\n\n"
                    if msg.get("step") == "complete":
                        del active_jobs[job_id]
                        break
                except asyncio.TimeoutError:
                    yield f"data: {json.dumps({'heartbeat': True})}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'error': str(e)})}\n\n"

    return StreamingResponse(event_stream(), media_type="text/plain", headers={
        "Cache-Control": "no-cache", "Connection": "keep-alive", "Content-Type": "text/event-stream",
    })


@app.get("/")
async def get_index():
    return FileResponse("static/index.html")


@app.get("/progress.html")
async def get_progress_page():
    return FileResponse("static/progress.html")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
