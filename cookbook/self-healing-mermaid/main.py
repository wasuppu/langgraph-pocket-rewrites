"""
Cookbook: 自愈 Mermaid 图生成器 — LangGraph 版
对应 PocketFlow: pocketflow-self-healing-mermaid/

WriteChart → CompileChart → (fix → WriteChart)
生成 Mermaid 图并自动编译验证，语法错误时带反馈重试（最多 3 次）
"""

import sys
import os
import tempfile
import subprocess
from typing import TypedDict, List
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


class State(TypedDict):
    task: str
    chart: str
    attempts: List[dict]


def write_chart_node(state: State) -> dict:
    """同 PocketFlow WriteChart"""
    if "attempts" not in state:
        state["attempts"] = []

    print("✍️  Generating Mermaid diagram...")

    history = "\n\n".join(
        f"Attempt {i+1}:\n```mermaid\n{a['code']}\n```\nError: {a['error']}"
        for i, a in enumerate(state["attempts"])
    )

    prompt = f"""Write a Mermaid diagram for: {state['task']}

Output ONLY the mermaid code in a ```mermaid``` block. Do not include any other text."""

    if history:
        prompt += f"""

Previous failed attempts and their errors:
{history}

Fix the syntax errors from the previous attempts. Make sure the diagram compiles correctly."""

    response = llm.invoke(prompt)
    code = response.content.split("```mermaid")[1].split("```")[0].strip()

    print(f"  Generated chart ({len(code)} chars)")
    return {"chart": code}


def compile_chart_node(state: State) -> dict:
    """同 PocketFlow CompileChart —— 使用 mermaid-cli 实际编译验证"""
    print("🔍 Compiling Mermaid diagram...")

    code = state["chart"]

    with tempfile.NamedTemporaryFile(suffix=".mmd", mode="w", delete=False) as f:
        f.write(code)
        mmd_path = f.name

    svg_path = mmd_path.replace(".mmd", ".svg")

    try:
        result = subprocess.run(
            ["npx", "--yes", "@mermaid-js/mermaid-cli", "-i", mmd_path, "-o", svg_path],
            capture_output=True, text=True, timeout=60,
        )
    except subprocess.TimeoutExpired:
        os.unlink(mmd_path)
        return {}

    os.unlink(mmd_path)
    svg_exists = os.path.exists(svg_path)
    if svg_exists:
        os.unlink(svg_path)

    if result.returncode != 0 or not svg_exists:
        error = result.stderr or result.stdout
        lines = error.split("\n")
        clean = [l for l in lines if "Parse error" in l or "Expecting" in l or "Error" in l]
        clean_error = "\n".join(clean[:3]) if clean else error[:500]

        attempt_num = len(state.get("attempts", [])) + 1
        print(f"  Compilation failed (attempt {attempt_num}/3)")
        print(f"  Error: {clean_error[:200]}")

        new_attempts = list(state.get("attempts", []))
        new_attempts.append({"code": code, "error": clean_error})

        if len(new_attempts) >= 3:
            print("  Max retries reached. Giving up.")

        return {"attempts": new_attempts}

    print("  Compiled successfully! ✅")
    return {}


def route_after_compile(state: State) -> str:
    attempts = state.get("attempts", [])
    if not attempts:
        return "done"
    # 如果最后一个 attempt 在 compile 之后被添加，说明这次编译失败了
    # 检查是否达到 3 次上限
    if len(attempts) >= 3:
        return "done"
    print("  💡 Will retry with error feedback...")
    return "fix"


def create_graph():
    """
    同 PocketFlow:
      write_chart >> compile_chart
      compile_chart - "fix" >> write_chart
    """
    graph = StateGraph(State)
    graph.add_node("write_chart", write_chart_node)
    graph.add_node("compile_chart", compile_chart_node)

    graph.add_edge(START, "write_chart")
    graph.add_edge("write_chart", "compile_chart")
    graph.add_conditional_edges("compile_chart", route_after_compile, {
        "fix": "write_chart",
        "done": END,
    })

    return graph.compile()


if __name__ == "__main__":
    print("🎨 LangGraph Self-Healing Mermaid Generator\n")

    default_task = "A flowchart showing a CI/CD pipeline: code push triggers build, then parallel test and lint, then deploy to staging, manual approval, deploy to production"

    task = default_task
    for arg in sys.argv[1:]:
        if arg.startswith("--"):
            task = arg[2:]
            break

    print(f"🤔 Task: {task}\n")

    graph = create_graph()
    result = graph.invoke({"task": task, "chart": "", "attempts": []})

    print("\n=== Result ===")
    if "chart" in result:
        attempts = result.get("attempts", [])
        if attempts and len(attempts) >= 3:
            print(f"  Status: FAILED after {len(attempts)} attempts")
            print(f"  Last error: {attempts[-1]['error'][:200]}")
        else:
            retries = len(attempts)
            if retries > 0:
                print(f"  Status: SUCCESS (after {retries} retry/retries)")
            else:
                print("  Status: SUCCESS (first attempt)")
        print(f"\n  Mermaid code:\n")
        for line in result["chart"].split("\n"):
            print(f"    {line}")
        print()
