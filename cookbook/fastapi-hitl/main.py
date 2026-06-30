"""
Cookbook: FastAPI 人工介入 (HITL) — LangGraph 版
对应 PocketFlow: pocketflow-fastapi-hitl/

ProcessTask → ReviewNode (等待人工反馈) → Finalize
通过 asyncio.Event 暂停图执行，等待 HTTP POST 提供反馈后继续
"""

import asyncio
import uuid
import json
import os
from fastapi import FastAPI, Request, HTTPException, status, BackgroundTasks
from fastapi.responses import HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from typing import Dict, Any, Literal

from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)

app = FastAPI(title="LangGraph HITL API")
tasks: Dict[str, Dict[str, Any]] = {}

# Static & Templates
static_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "static"))
if os.path.isdir(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")
template_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "templates"))
templates = Jinja2Templates(directory=template_dir) if os.path.isdir(template_dir) else None


# ========== LangGraph State & Nodes ==========

class HITLState(dict):
    task_input: str
    processed_output: str
    feedback: str | None
    review_event: asyncio.Event | None
    sse_queue: asyncio.Queue | None
    final_result: str | None


async def process_task_node(state: HITLState) -> dict:
    """处理用户输入"""
    prompt = f"Process this task and provide a draft result:\n{state['task_input']}"
    response = llm.invoke(prompt)
    if state.get("sse_queue"):
        await state["sse_queue"].put({"status": "awaiting_feedback", "output": response.content})
    return {"processed_output": response.content}


def route_after_process(state: HITLState) -> str:
    return "review"


async def review_node(state: HITLState) -> dict:
    """等待人工反馈 —— 通过 asyncio.Event 暂停"""
    print(f"Task {state.get('task_id')}: Waiting for human feedback...")
    await state["review_event"].wait()
    feedback = state["feedback"]
    state["review_event"].clear()
    if feedback == "approved":
        if state.get("sse_queue"):
            await state["sse_queue"].put({"status": "processing", "message": "Feedback approved"})
        return {}
    else:
        if state.get("sse_queue"):
            await state["sse_queue"].put({"status": "processing", "message": "Feedback rejected, retrying"})
        prompt = f"Revise this based on feedback (rejected):\n{state['processed_output']}\nFeedback: {feedback}"
        response = llm.invoke(prompt)
        return {"processed_output": response.content}


def route_after_review(state: HITLState) -> str:
    if state["feedback"] == "approved":
        return "finalize"
    return "process_task"


async def finalize_node(state: HITLState) -> dict:
    result = f"Final result: {state['processed_output']}"
    if state.get("sse_queue"):
        await state["sse_queue"].put({"status": "completed", "final_result": result})
        await state["sse_queue"].put(None)  # 关闭 SSE 流
    return {"final_result": result}


def create_graph():
    graph = StateGraph(HITLState)
    graph.add_node("process_task", process_task_node)
    graph.add_node("review", review_node)
    graph.add_node("finalize", finalize_node)

    graph.add_edge(START, "process_task")
    graph.add_conditional_edges("process_task", route_after_process, {"review": "review"})
    graph.add_conditional_edges("review", route_after_review, {
        "finalize": "finalize",
        "process_task": "process_task",
    })
    graph.add_edge("finalize", END)
    return graph.compile()


async def run_flow_background(task_id: str, shared: HITLState):
    if task_id not in tasks:
        return
    tasks[task_id]["status"] = "running"
    await shared["sse_queue"].put({"status": "running"})
    try:
        graph = create_graph()
        await graph.ainvoke(shared)
    except Exception as e:
        tasks[task_id]["status"] = "failed"
        await shared["sse_queue"].put({"status": "failed", "error": str(e)})
        await shared["sse_queue"].put(None)


# ========== FastAPI Routes ==========

class SubmitRequest(BaseModel):
    data: str = Field(..., min_length=1)

class FeedbackRequest(BaseModel):
    feedback: Literal["approved", "rejected"]


@app.get("/", response_class=HTMLResponse)
async def get_index(request: Request):
    if templates is None:
        raise HTTPException(500, "Templates not configured")
    return templates.TemplateResponse("index.html", {"request": request})


@app.post("/submit", status_code=202)
async def submit_task(req: SubmitRequest, background_tasks: BackgroundTasks):
    task_id = str(uuid.uuid4())
    review_event = asyncio.Event()
    sse_queue = asyncio.Queue()

    shared = {
        "task_input": req.data,
        "processed_output": "",
        "feedback": None,
        "review_event": review_event,
        "sse_queue": sse_queue,
        "final_result": None,
        "task_id": task_id,
    }

    tasks[task_id] = {"shared": shared, "status": "pending"}
    await sse_queue.put({"status": "pending", "task_id": task_id})
    background_tasks.add_task(run_flow_background, task_id, shared)
    return {"message": "Task submitted", "task_id": task_id}


@app.post("/feedback/{task_id}")
async def provide_feedback(task_id: str, req: FeedbackRequest):
    if task_id not in tasks:
        raise HTTPException(404, "Task not found")
    info = tasks[task_id]
    shared = info["shared"]
    if shared["review_event"].is_set():
        raise HTTPException(409, "Feedback already sent")
    shared["feedback"] = req.feedback
    await shared["sse_queue"].put({"status": "processing_feedback", "feedback": req.feedback})
    shared["review_event"].set()
    return {"message": f"Feedback '{req.feedback}' received"}


@app.get("/stream/{task_id}")
async def stream_status(task_id: str):
    if task_id not in tasks or "sse_queue" not in tasks[task_id]["shared"]:
        raise HTTPException(404, "Task not found")
    queue = tasks[task_id]["shared"]["sse_queue"]

    async def event_gen():
        while True:
            update = await queue.get()
            if update is None:
                yield f"data: {json.dumps({'status': 'stream_closed'})}\n\n"
                break
            yield f"data: {json.dumps(update)}\n\n"
            queue.task_done()

    return StreamingResponse(event_gen(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
