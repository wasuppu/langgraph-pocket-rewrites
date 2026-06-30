"""
Cookbook: 心跳监控 — LangGraph 版
对应 PocketFlow: pocketflow-heartbeat/

WaitNode → EmailFlow (子图: CheckEmail → ProcessEmail) → loop
外层循环等待，内层子图处理新邮件，最多 max_cycles 次
"""

import sys
import time
import os
from typing import TypedDict, List
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


def check_email() -> list:
    """同 PocketFlow utils.check_email —— 模拟收件箱"""
    import random
    if random.random() < 0.4:
        return [
            {"from": "alice@example.com", "subject": "Q3 Report Review", "body": "Hi, can we review the Q3 report before the meeting?"},
            {"from": "bob@example.com", "subject": "New Feature Request", "body": "Customer X is requesting a dark mode option."},
        ]
    return []


class State(TypedDict):
    max_cycles: int
    cycle: int
    emails: List[dict]
    processed: List[str]


# ========== 主图 ==========


def wait_node(state: State) -> dict:
    """同 PocketFlow WaitNode"""
    cycle = state.get("cycle", 0) + 1
    print(f"\n--- 💓 Heartbeat {cycle} ---")
    time.sleep(2)

    max_cycles = state.get("max_cycles", 4)
    if cycle >= max_cycles:
        print("🛑 Max cycles reached. Stopping.")
        return {"cycle": cycle}
    return {"cycle": cycle}


def route_after_wait(state: State) -> str:
    if state["cycle"] >= state.get("max_cycles", 4):
        return "done"
    return "check_email"


def check_email_node(state: State) -> dict:
    """同 PocketFlow CheckEmail"""
    emails = check_email()
    if not emails:
        print("  📭 No new emails.")
        return {}
    print(f"  📬 {len(emails)} new email(s)!")
    return {"emails": emails}


def route_after_check(state: State) -> str:
    if state.get("emails"):
        return "new_email"
    return "back_to_wait"


def process_email_node(state: State) -> dict:
    """同 PocketFlow ProcessEmail"""
    summaries = []
    for e in state["emails"]:
        summary = llm.invoke(
            f"Summarize this email in one sentence and suggest a reply action.\n"
            f"From: {e['from']}\nSubject: {e['subject']}\nBody: {e['body']}"
        ).content
        summaries.append(summary)
        print(f"  💡 {summary}")

    existing = list(state.get("processed", []))
    existing.extend(summaries)
    return {"processed": existing}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("wait", wait_node)
    graph.add_node("check_email", check_email_node)
    graph.add_node("process_email", process_email_node)

    graph.add_edge(START, "wait")
    graph.add_conditional_edges("wait", route_after_wait, {
        "done": END, "check_email": "check_email",
    })
    graph.add_conditional_edges("check_email", route_after_check, {
        "new_email": "process_email", "back_to_wait": "wait",
    })
    graph.add_edge("process_email", "wait")

    return graph.compile()


if __name__ == "__main__":
    max_cycles = 4
    for arg in sys.argv[1:]:
        if arg.startswith("--cycles="):
            max_cycles = int(arg.split("=")[1])

    print("🚀 Starting Heartbeat Email Monitor")
    print(f"   Polling every 2 seconds for {max_cycles} cycles...\n")

    graph = create_graph()
    result = graph.invoke({
        "max_cycles": max_cycles, "cycle": 0,
        "emails": [], "processed": [],
    })

    print("\n✅ Monitor stopped.")
    print(f"📊 Total emails processed: {len(result.get('processed', []))}")
