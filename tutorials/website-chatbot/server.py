"""
AI网站客服机器人 — Web 服务端
==============================
基于 FastAPI + WebSocket 提供聊天界面和 API。

启动方式:
    uv run python server.py
    然后打开 http://localhost:8000
"""

import asyncio
import json
import re
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from urllib.parse import urlparse
from typing import Dict

from main import create_chatbot_flow

app = FastAPI(title="AI网站客服机器人")

# 挂载静态文件
app.mount("/static", StaticFiles(directory="static"), name="static")


def validate_input(question: str, instruction: str = "") -> tuple[str, str]:
    """验证和清理用户输入"""
    if len(question) > 1000:
        raise ValueError("问题长度不能超过1000个字符")
    if len(instruction) > 2000:
        raise ValueError("指令长度不能超过2000个字符")
    if not question.strip():
        raise ValueError("问题不能为空")

    # XSS防护
    dangerous = [
        r"<script[^>]*>.*?</script>", r"javascript:", r"on\w+\s*=",
        r"<iframe[^>]*>", r"<object[^>]*>", r"<embed[^>]*>",
    ]
    combined = f"{question} {instruction}".lower()
    for pattern in dangerous:
        if re.search(pattern, combined, re.IGNORECASE):
            raise ValueError("输入包含潜在的不安全内容")

    question = question.replace("<", "&lt;").replace(">", "&gt;")
    instruction = instruction.replace("<", "&lt;").replace(">", "&gt;")
    return question.strip(), instruction.strip()


def get_domain(url: str) -> str:
    """从URL提取域名"""
    return urlparse(url).netloc.lower()


@app.get("/", response_class=HTMLResponse)
async def root():
    """配置页面"""
    with open("static/index.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/chatbot", response_class=HTMLResponse)
async def chatbot_page():
    """聊天页面"""
    with open("static/chatbot.html", "r", encoding="utf-8") as f:
        return HTMLResponse(content=f.read())


@app.get("/embed/chatbot.js", response_class=HTMLResponse)
async def chatbot_js():
    """嵌入式聊天JS"""
    with open("static/chatbot.js", "r", encoding="utf-8") as f:
        content = f.read()
    return HTMLResponse(
        content=content,
        headers={"Content-Type": "application/javascript"},
    )


class ConnectionManager:
    """管理 WebSocket 连接及其对话状态"""

    def __init__(self):
        self.state: Dict[WebSocket, dict] = {}
        self.flows: Dict[WebSocket, object] = {}

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.state[ws] = {}
        self.flows[ws] = create_chatbot_flow()
        print("客户端已连接")

    def disconnect(self, ws: WebSocket):
        self.state.pop(ws, None)
        self.flows.pop(ws, None)
        print("客户端已断开")

    def get_state(self, ws: WebSocket) -> dict:
        return self.state.get(ws, {})

    def set_state(self, ws: WebSocket, s: dict):
        self.state[ws] = s

    def get_flow(self, ws: WebSocket):
        return self.flows.get(ws)


manager = ConnectionManager()


@app.websocket("/api/ws/chat")
async def websocket_chat(ws: WebSocket):
    await manager.connect(ws)

    try:
        while True:
            data = await ws.receive_text()
            msg = json.loads(data)
            msg_type = msg.get("type", "")
            payload = msg.get("payload", {})

            # 验证问题
            try:
                question = payload.get("question", "")
                if not question:
                    raise ValueError("问题不能为空")
                question, _ = validate_input(question)
            except ValueError as e:
                await ws.send_text(json.dumps({"type": "error", "payload": str(e)}))
                continue

            shared = manager.get_state(ws)
            flow = manager.get_flow(ws)

            # 新会话初始化
            if msg_type == "start" or not shared:
                current_url = payload.get("current_url", "")
                extra_urls = payload.get("extra_urls", [])[:10]
                instruction = payload.get("instruction", "")
                prefixes = payload.get("prefixes", [])[:10]

                start_urls = []
                if current_url:
                    start_urls.append(current_url)
                start_urls.extend(extra_urls)
                start_urls = list(dict.fromkeys(start_urls))  # 去重保序

                if not start_urls:
                    await ws.send_text(json.dumps({
                        "type": "error",
                        "payload": "至少需要一个URL（当前页面或额外URL）",
                    }))
                    continue

                domains = []
                for u in start_urls:
                    d = get_domain(u)
                    if d and d not in domains:
                        domains.append(d)

                shared = {
                    "start_urls": start_urls,
                    "instruction": instruction,
                    "allowed_domains": prefixes or domains,
                    "max_iterations": 5,
                    "max_pages": 50,
                    "content_max_chars": 10000,
                    "max_urls_per_iteration": 5,
                    "all_discovered_urls": start_urls.copy(),
                    "visited_urls": [],
                    "url_content": {},
                    "url_graph": {},
                    "urls_to_process": list(range(len(start_urls))),
                    "user_question": "",
                    "current_iteration": 0,
                    "decision": "",
                    "decision_reasoning": "",
                    "selected_urls": [],
                    "final_answer": "",
                    "conversation_history": [],
                    "progress_queue": None,
                }

            # 设置本轮问题
            shared["user_question"] = question
            shared["current_iteration"] = 0
            shared["final_answer"] = ""  # 清空最终答案
            shared["urls_to_process"] = list(range(len(shared["start_urls"]))) if msg_type == "start" else []

            # 创建进度队列
            q: asyncio.Queue = asyncio.Queue()
            shared["progress_queue"] = q

            async def run_flow():
                """在线程池中运行同步 LangGraph 流程"""
                try:
                    result = await asyncio.to_thread(flow.invoke, shared)

                    # 将结果同步回 shared（flow.invoke 返回新状态，需要合并）
                    for key in result:
                        if key != "progress_queue":
                            shared[key] = result[key]

                    answer = shared.get("final_answer", "")
                    if answer:
                        useful = shared.get("selected_urls", [])
                        pages = [
                            shared["all_discovered_urls"][i]
                            for i in useful
                            if i < len(shared["all_discovered_urls"])
                        ]
                        q.put_nowait(f"FINAL_ANSWER:::{json.dumps({'answer': answer, 'useful_pages': pages})}")
                    else:
                        q.put_nowait("ERROR:::流程完成但未生成答案。")
                except Exception as e:
                    import traceback
                    traceback.print_exc()
                    q.put_nowait(f"ERROR:::处理出错: {str(e)}")
                finally:
                    q.put_nowait(None)  # 结束信号

            # 启动后台任务
            asyncio.create_task(run_flow())

            # 等待并转发进度消息
            while True:
                progress = await q.get()
                if progress is None:
                    break

                if progress.startswith("FINAL_ANSWER:::"):
                    answer_json = progress.replace("FINAL_ANSWER:::", "", 1)
                    answer_data = json.loads(answer_json)
                    await ws.send_text(json.dumps({
                        "type": "final_answer",
                        "payload": answer_data["answer"],
                        "useful_pages": answer_data.get("useful_pages", []),
                    }))
                elif progress.startswith("ERROR:::"):
                    await ws.send_text(json.dumps({
                        "type": "error",
                        "payload": progress.replace("ERROR:::", "", 1),
                    }))
                else:
                    await ws.send_text(json.dumps({
                        "type": "progress",
                        "payload": progress,
                    }))

            # 保存对话历史
            if shared.get("final_answer"):
                shared["conversation_history"].append({
                    "user": question,
                    "bot": shared["final_answer"],
                })
            shared["urls_to_process"] = []
            manager.set_state(ws, shared)

    except WebSocketDisconnect:
        manager.disconnect(ws)


if __name__ == "__main__":
    import uvicorn
    print("AI网站客服机器人服务启动中...")
    print("打开 http://localhost:8000 访问配置页面")
    print("打开 http://localhost:8000/chatbot 直接进入聊天")
    uvicorn.run(app, host="0.0.0.0", port=8000)
