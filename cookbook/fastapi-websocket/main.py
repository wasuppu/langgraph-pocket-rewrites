"""
Cookbook: FastAPI WebSocket 聊天 — LangGraph 版
对应 PocketFlow: pocketflow-fastapi-websocket/

WebSocket 连接：接收用户消息 → LangGraph 流式处理 → 返回响应
通过 WebSocket 实时双向通信
"""

import json
import os
import asyncio
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)

app = FastAPI()
app.mount("/static", StaticFiles(directory="static"), name="static")


@app.get("/")
async def get_chat_interface():
    return FileResponse("static/index.html")


class ChatState(dict):
    websocket: WebSocket
    user_message: str
    conversation_history: list


async def chat_node(state: ChatState) -> dict:
    websocket = state["websocket"]
    user_msg = state["user_message"]

    # 构建对话上下文
    history = state.get("conversation_history", [])
    context = ""
    for m in history[-6:]:
        context += f"{m['role'].upper()}: {m['content']}\n"
    context += f"USER: {user_msg}\nASSISTANT:"

    # 流式生成
    full_response = ""
    async for chunk in llm.astream(context):
        content = chunk.content if hasattr(chunk, "content") else str(chunk)
        full_response += content
        await websocket.send_json({"type": "chunk", "content": content})

    await websocket.send_json({"type": "done"})

    history.append({"role": "user", "content": user_msg})
    history.append({"role": "assistant", "content": full_response})
    return {"conversation_history": history}


def create_graph():
    graph = StateGraph(ChatState)
    graph.add_node("chat", chat_node)
    graph.add_edge(START, "chat")
    graph.add_edge("chat", END)
    return graph.compile()


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()

    shared = {
        "websocket": websocket,
        "conversation_history": [],
        "user_message": "",
    }

    try:
        while True:
            data = await websocket.receive_text()
            message = json.loads(data)
            shared["user_message"] = message.get("content", "")

            graph = create_graph()
            await graph.ainvoke(shared)
    except WebSocketDisconnect:
        pass


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
