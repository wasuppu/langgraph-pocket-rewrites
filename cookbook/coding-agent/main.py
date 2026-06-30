"""
Cookbook: 编码智能体 — LangGraph 版
对应 PocketFlow: pocketflow-coding-agent/

Agent 工具调用循环：CompactHistory → DecideAction → Tool → loop
- list_files / grep_search / read_file / patch_file / run_command / done
- 历史压缩：超过 30 步自动摘要前 15 步
- 记忆持久化：写入 .memory.md 跨会话保留
"""

import sys
import os
import json
import re
import subprocess
import difflib
from typing import TypedDict, List
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model
from setup_test_project import setup_test_project, WORKDIR


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)

MAX_STEPS = 50
COMPACT_AFTER = 30

TOOL_DESC = """- list_files(directory='.') — List all files
- grep_search(pattern, path='.') — Search for pattern in .py files
- read_file(path, start=1, end=None) — Read file with line numbers
- patch_file(path, old_str, new_str) — Replace old_str with new_str
- run_command(cmd) — Run shell command
- done(result) — Task complete"""


def _path(workdir, p):
    return os.path.join(workdir, p)


def load_memory(workdir):
    memory_file = os.path.join(workdir, ".memory.md")
    if os.path.exists(memory_file):
        with open(memory_file) as f:
            return f.read()
    return ""


def save_memory(workdir, history):
    memory_file = os.path.join(workdir, ".memory.md")
    summary = llm.invoke(
        "Summarize key learnings from this coding session in 2-3 bullets:\n"
        + "\n".join(f"- {h['tool']}: {h['result']}" for h in history[-5:])
    ).content
    with open(memory_file, "w") as f:
        f.write(summary)


def load_skills(workdir):
    p = os.path.join(workdir, "AGENTS.md")
    if os.path.exists(p):
        with open(p) as f:
            return f.read()
    return ""


# ========== State ==========


class State(TypedDict):
    task: str
    workdir: str
    history: List[dict]
    step: int
    tool_call: dict
    result: str
    _patch_content: str
    _patch_result: str


# ========== 节点 ==========


def compact_history_node(state: State) -> dict:
    history = state.get("history", [])
    if len(history) <= COMPACT_AFTER:
        return {}
    old = history[:len(history) - COMPACT_AFTER // 2]
    recent = history[len(history) - COMPACT_AFTER // 2:]
    old_text = "\n".join(f"- {h['tool']}: {h['result']}" for h in old)
    summary = llm.invoke(f"Summarize these past actions briefly:\n{old_text}").content
    return {"history": [{"tool": "summary", "args": {}, "result": summary}] + recent}


def decide_action_node(state: State) -> dict:
    history = state.get("history", [])
    workdir = state["workdir"]
    skills = load_skills(workdir)
    memory = load_memory(workdir)

    history_text = ""
    for h in history:
        args_str = ", ".join(f"{k}={repr(v)}" for k, v in h.get("args", {}).items())
        history_text += f"\n[{h['tool']}({args_str})]\n{h['result']}\n"

    parts = ["You are a coding agent. Your job: fix failing tests."]
    if skills:
        parts.append(f"Project rules:\n{skills}")
    if memory:
        parts.append(f"Memory from past sessions:\n{memory}")
    parts.append(f"Available tools:\n{TOOL_DESC}")
    parts.append(f"Task: {state['task']}")
    parts.append(f"History:{history_text or ' (none yet — start by running the tests)'}")
    parts.append('Pick ONE tool. Output ONLY json:\n```json\n{"tool": "tool_name", "args": {"arg1": "value1"}, "reason": "why"}\n```')

    resp = llm.invoke("\n\n".join(parts))
    json_str = resp.content.split("```json")[1].split("```")[0].strip()
    parsed = json.loads(json_str)
    assert "tool" in parsed

    tool = parsed.get("tool", "done")
    step = state.get("step", 0) + 1

    if tool == "done" or step >= MAX_STEPS:
        result = parsed.get("result", parsed.get("args", {}).get("result", ""))
        if state.get("history"):
            save_memory(state["workdir"], state["history"])
        return {"step": step, "result": result}

    print(f"  🔧 [{step}] {tool} — {parsed.get('reason', '')}")
    return {"step": step, "tool_call": parsed}


def route_after_decide(state: State) -> str:
    if state.get("result"):
        return "done"
    tool = state.get("tool_call", {}).get("tool", "done")
    if tool in ("list_files", "grep_search", "read_file", "patch_file", "run_command"):
        return tool
    # 未知工具，回退
    if "history" not in state:
        state["history"] = []
    state["history"].append({
        "tool": tool, "args": {},
        "result": f"Unknown tool '{tool}'. Use: list_files, grep_search, read_file, patch_file, run_command"
    })
    return "compact"


def list_files_node(state: State) -> dict:
    args = state["tool_call"].get("args", {})
    workdir = state["workdir"]
    result = []
    for root, _, files in os.walk(_path(workdir, args.get("directory", "."))):
        for f in files:
            if not f.startswith("."):
                result.append(os.path.relpath(os.path.join(root, f), workdir))
    output = "\n".join(result)
    state.setdefault("history", []).append({"tool": "list_files", "args": args, "result": output})
    print(f"  ✅ {output[:200]}")
    return {}


def grep_search_node(state: State) -> dict:
    args = state["tool_call"].get("args", {})
    workdir = state["workdir"]
    pattern, path = args.get("pattern", ""), args.get("path", ".")
    results = []
    for root, _, files in os.walk(_path(workdir, path)):
        for fname in files:
            if not fname.endswith(".py"):
                continue
            with open(os.path.join(root, fname)) as f:
                for i, line in enumerate(f, 1):
                    if re.search(pattern, line):
                        results.append(f"{os.path.relpath(os.path.join(root, fname), workdir)}:{i}: {line.rstrip()}")
    output = "\n".join(results) or "No matches"
    state.setdefault("history", []).append({"tool": "grep_search", "args": args, "result": output})
    print(f"  ✅ {output[:200]}")
    return {}


def read_file_node(state: State) -> dict:
    args = state["tool_call"].get("args", {})
    workdir = state["workdir"]
    with open(_path(workdir, args["path"])) as f:
        lines = f.readlines()
    end = args.get("end") or len(lines)
    start = args.get("start", 1)
    output = "".join(f"{i}: {l}" for i, l in enumerate(lines[start - 1:end], start))
    state.setdefault("history", []).append({"tool": "read_file", "args": args, "result": output})
    print(f"  ✅ Read {len(lines)} lines from {args['path']}")
    return {}


def run_command_node(state: State) -> dict:
    args = state["tool_call"].get("args", {})
    workdir = state["workdir"]
    r = subprocess.run(args["cmd"], shell=True, capture_output=True, text=True, cwd=workdir, timeout=30)
    output = (r.stdout + r.stderr) or "(no output)"
    state.setdefault("history", []).append({"tool": "run_command", "args": args, "result": output})
    print(f"  ✅ {output[:200]}")
    return {}


# patch_file 作为子流程（节点内处理）


def patch_file_node(state: State) -> dict:
    args = state["tool_call"].get("args", {})
    workdir = state["workdir"]
    path = args["path"]
    old_str = args["old_str"]
    new_str = args["new_str"]

    fpath = _path(workdir, path)
    with open(fpath) as f:
        content = f.read()

    if old_str not in content:
        lines = content.split("\n")
        n = old_str.count("\n") + 1
        chunks = ["\n".join(lines[i : i + n]) for i in range(len(lines))]
        best = difflib.get_close_matches(old_str, chunks, n=1, cutoff=0.4)
        if best:
            result = f"ERROR: old_str not found. Did you mean:\n{best[0]}"
        else:
            result = f"ERROR: old_str not found in {path}"
    elif content.count(old_str) > 1:
        result = f"ERROR: old_str appears {content.count(old_str)} times. Include more context."
    else:
        with open(fpath, "w") as f:
            f.write(content.replace(old_str, new_str, 1))
        result = f"Patched {path}"

    state.setdefault("history", []).append({"tool": "patch_file", "args": args, "result": result})
    print(f"  ✍️ {result[:200]}")
    return {}


# ========== 图 ==========


def create_graph():
    graph = StateGraph(State)
    graph.add_node("compact", compact_history_node)
    graph.add_node("decide", decide_action_node)
    graph.add_node("list_files", list_files_node)
    graph.add_node("grep_search", grep_search_node)
    graph.add_node("read_file", read_file_node)
    graph.add_node("patch_file", patch_file_node)
    graph.add_node("run_command", run_command_node)

    graph.add_edge(START, "compact")
    graph.add_edge("compact", "decide")
    graph.add_conditional_edges("decide", route_after_decide, {
        "done": END,
        "compact": "compact",
        "list_files": "compact",
        "grep_search": "compact",
        "read_file": "compact",
        "patch_file": "compact",
        "run_command": "compact",
    })
    # 所有 tool 节点完成后回到 compact
    for tool in ("list_files", "grep_search", "read_file", "patch_file", "run_command"):
        graph.add_edge(tool, "compact")

    return graph.compile()


if __name__ == "__main__":
    default_task = (
        "Implement the skeleton functions to make all tests pass. "
        "Run: python -m pytest test_tokenizer.py test_parser.py test_executor.py -v"
    )
    task = default_task
    for arg in sys.argv[1:]:
        if arg.startswith("--"):
            task = arg[2:]
            break

    setup_test_project()

    print(f"🤖 Coding Agent starting...")
    print(f"📋 Task: {task}")
    print(f"📁 Working in: {WORKDIR}\n")

    graph = create_graph()
    result = graph.invoke({
        "task": task, "workdir": WORKDIR,
        "history": [], "step": 0, "tool_call": {}, "result": "",
        "_patch_content": "", "_patch_result": "",
    })

    print(f"\n🎯 Result: {result.get('result', '')}")
