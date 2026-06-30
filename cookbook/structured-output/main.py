"""
Cookbook: 结构化输出 — LangGraph 版
对应 PocketFlow: pocketflow-structured-output/

LLM 从简历中提取结构化 YAML，带注释和技能索引。
包含 assert 校验，校验失败时 LangGraph 默认抛异常（等同 PocketFlow max_retries）。
"""

import os
import yaml
from typing import TypedDict, List
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


class State(TypedDict):
    resume_text: str
    target_skills: List[str]
    structured_data: dict | None


def resume_parser_node(state: State) -> dict:
    """同 PocketFlow ResumeParserNode.exec()"""
    resume_text = state["resume_text"]
    target_skills = state["target_skills"]

    skill_list_for_prompt = "\n".join([f"{i}: {skill}" for i, skill in enumerate(target_skills)])

    prompt = f"""
Analyze the resume below. Output ONLY the requested information in YAML format.

**Resume:**
```
{resume_text}
```

**Target Skills (use these indexes):**
```
{skill_list_for_prompt}
```

**YAML Output Requirements:**
- Extract `name` (string).
- Extract `email` (string).
- Extract `experience` (list of objects with `title` and `company`).
- Extract `skill_indexes` (list of integers found from the Target Skills list).
- **Add a YAML comment (`#`) explaining the source BEFORE `name`, `email`, `experience`, each item in `experience`, and `skill_indexes`.**
Generate the YAML output now:
"""
    response = llm.invoke(prompt)

    yaml_str = response.content.split("```yaml")[1].split("```")[0].strip()
    structured_result = yaml.safe_load(yaml_str)

    # --- Validation（同原版）---
    assert structured_result is not None, "Validation Failed: Parsed YAML is None"
    assert "name" in structured_result, "Validation Failed: Missing 'name'"
    assert "email" in structured_result, "Validation Failed: Missing 'email'"
    assert "experience" in structured_result, "Validation Failed: Missing 'experience'"
    assert isinstance(structured_result.get("experience"), list), "Validation Failed: 'experience' is not a list"
    assert "skill_indexes" in structured_result, "Validation Failed: Missing 'skill_indexes'"
    skill_indexes_val = structured_result.get("skill_indexes")
    assert skill_indexes_val is None or isinstance(skill_indexes_val, list), "Validation Failed: 'skill_indexes' is not a list or None"
    if isinstance(skill_indexes_val, list):
        for index in skill_indexes_val:
            assert isinstance(index, int), f"Validation Failed: Skill index '{index}' is not an integer"

    print("\n=== STRUCTURED RESUME DATA (Comments & Skill Index List) ===\n")
    print(yaml.dump(structured_result, sort_keys=False, allow_unicode=True, default_flow_style=None))
    print("\n============================================================\n")
    print("✅ Extracted resume information.")

    return {"structured_data": structured_result}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("resume_parser", resume_parser_node)
    graph.add_edge(START, "resume_parser")
    graph.add_edge("resume_parser", END)
    return graph.compile()


if __name__ == "__main__":
    print("=== Resume Parser - Structured Output with Indexes & Comments ===\n")

    target_skills_to_find = [
        "Team leadership & management",
        "CRM software",
        "Project management",
        "Public speaking",
        "Microsoft Office",
        "Python",
        "Data Analysis",
    ]

    resume_file = "data.txt"
    try:
        with open(resume_file, "r") as f:
            resume_text = f.read()
    except FileNotFoundError:
        print(f"Error: Resume file '{resume_file}' not found.")
        exit(1)

    graph = create_graph()
    result = graph.invoke({
        "resume_text": resume_text,
        "target_skills": target_skills_to_find,
        "structured_data": None,
    })

    if result.get("structured_data") and "skill_indexes" in result["structured_data"]:
        print("\n--- Found Target Skills (from Indexes) ---")
        found_indexes = result["structured_data"]["skill_indexes"]
        if found_indexes:
            for index in found_indexes:
                if 0 <= index < len(target_skills_to_find):
                    print(f"- {target_skills_to_find[index]} (Index: {index})")
                else:
                    print(f"- Warning: Found invalid skill index {index}")
        else:
            print("No target skills identified from the list.")
        print("----------------------------------------\n")
