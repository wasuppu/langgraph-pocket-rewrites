"""
Cookbook: Agent Skills (技能路由) — LangGraph 版
对应 PocketFlow: pocketflow-agent-skills/

SelectSkill → ApplySkill
从 filesystem 加载 Markdown 技能文件，按规则匹配后注入 LLM prompt
"""

import sys
import os
from pathlib import Path
from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


def load_skills(skills_dir: str) -> dict:
    skills = {}
    skills_path = Path(skills_dir)
    if skills_path.exists():
        for md_file in sorted(skills_path.glob("*.md")):
            skills[md_file.stem] = md_file.read_text(encoding="utf-8")
    return skills


class State(TypedDict):
    task: str
    skills_dir: str
    selected_skill: str
    selected_skill_content: str
    result: str


def select_skill_node(state: State) -> dict:
    """同 PocketFlow SelectSkill"""
    task = state["task"].lower()
    skills = load_skills(state["skills_dir"])

    # 确定性小路由器
    if "checklist" in task or "steps" in task:
        preferred = "checklist_writer"
    else:
        preferred = "executive_brief"

    if preferred in skills:
        return {"selected_skill": preferred, "selected_skill_content": skills[preferred]}

    name, content = next(iter(skills.items()))
    return {"selected_skill": name, "selected_skill_content": content}


def apply_skill_node(state: State) -> dict:
    """同 PocketFlow ApplySkill"""
    prompt = f"""
You are running an Agent Skill.

Skill name: {state['selected_skill']}

Skill instructions:
---
{state['selected_skill_content']}
---

User task:
{state['task']}

Follow the skill instructions exactly and return the final result only.
""".strip()
    result = llm.invoke(prompt).content
    return {"result": result}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("select_skill", select_skill_node)
    graph.add_node("apply_skill", apply_skill_node)
    graph.add_edge(START, "select_skill")
    graph.add_edge("select_skill", "apply_skill")
    graph.add_edge("apply_skill", END)
    return graph.compile()


if __name__ == "__main__":
    task = "Summarize this launch plan for a VP audience"
    for arg in sys.argv[1:]:
        if arg.startswith("--"):
            task = arg[2:]
            break

    print(f"🧩 Task: {task}")

    graph = create_graph()
    result = graph.invoke({
        "task": task, "skills_dir": "skills",
        "selected_skill": "", "selected_skill_content": "", "result": "",
    })

    print("\n=== Skill Used ===")
    print(result.get("selected_skill", "(none)"))
    print("\n=== Output ===")
    print(result.get("result", "(no result)"))
