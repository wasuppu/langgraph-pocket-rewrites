"""
Cookbook: Map-Reduce 简历评估 — LangGraph 版
对应 PocketFlow: pocketflow-map-reduce/

Map:  Send API 批量评估每份简历
Reduce: 聚合结果，统计合格人数

获取结构化输出的方式：YAML prompt 约束 + 解析。
这比 with_structured_output() 更通用——因为 with_structured_output()
底层依赖 tool calling，而 DeepSeek 推理模型不支持 tool_choice。
YAML 约束适用于任何模型。
"""

import os
import re
import operator
import yaml
from typing import TypedDict, List, Annotated
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


class State(TypedDict):
    resumes: dict
    evaluations: Annotated[List[dict], operator.add]


class SingleResume(TypedDict):
    filename: str
    content: str


def read_resumes_node(state: State) -> dict:
    resume_files = {}
    data_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data")

    for filename in os.listdir(data_dir):
        if filename.endswith(".txt"):
            file_path = os.path.join(data_dir, filename)
            with open(file_path, "r", encoding="utf-8") as f:
                resume_files[filename] = f.read()

    return {"resumes": resume_files}


def route_to_eval(state: State):
    return [
        Send("eval_single", {"filename": fn, "content": content})
        for fn, content in state["resumes"].items()
    ]


def eval_single(state: SingleResume) -> dict:
    """评估单份简历 — YAML prompt 约束 + 解析"""
    prompt = f"""
Evaluate the following resume and determine if the candidate qualifies for an advanced technical role.
Criteria for qualification:
- At least a bachelor's degree in a relevant field
- At least 3 years of relevant work experience
- Strong technical skills relevant to the position

Resume:
{state['content']}

Return your evaluation in YAML format:
```yaml
candidate_name: [Name of the candidate]
qualifies: [true/false]
reasons:
  - [First reason for qualification/disqualification]
  - [Second reason, if applicable]
```"""
    response = llm.invoke(prompt)

    # 从响应中提取 YAML
    yaml_content = response.content
    if "```yaml" in yaml_content:
        yaml_content = yaml_content.split("```yaml")[1].split("```")[0].strip()
    result = yaml.safe_load(yaml_content)

    # 确保 reasons 是列表
    reasons = result.get("reasons", [])
    if isinstance(reasons, str):
        reasons = [reasons]

    return {"evaluations": [{
        "filename": state["filename"],
        "candidate_name": result.get("candidate_name", "Unknown"),
        "qualifies": result.get("qualifies", False),
        "reasons": reasons,
    }]}


def reduce_results_node(state: State) -> dict:
    evaluations = state["evaluations"]
    total = len(evaluations)
    qualified = [e for e in evaluations if e.get("qualifies", False)]
    qualified_count = len(qualified)
    qualified_names = [e["candidate_name"] for e in qualified]

    print("\n===== Resume Qualification Summary =====")
    print(f"Total candidates evaluated: {total}")
    pct = round(qualified_count / total * 100, 1) if total > 0 else 0
    print(f"Qualified candidates: {qualified_count} ({pct}%)")

    if qualified_names:
        print("\nQualified candidates:")
        for name in qualified_names:
            print(f"- {name}")

    print("\nDetailed evaluation results:")
    for e in evaluations:
        mark = "✓" if e.get("qualifies") else "✗"
        print(f"{mark} {e['candidate_name']} ({e['filename']})")

    return {}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("read_resumes", read_resumes_node)
    graph.add_node("eval_single", eval_single)
    graph.add_node("reduce_results", reduce_results_node)

    graph.add_edge(START, "read_resumes")
    graph.add_conditional_edges("read_resumes", route_to_eval, ["eval_single"])
    graph.add_edge("eval_single", "reduce_results")
    graph.add_edge("reduce_results", END)

    return graph.compile()


if __name__ == "__main__":
    print("Starting resume qualification processing...")
    graph = create_graph()
    graph.invoke({"resumes": {}, "evaluations": []})
    print("\nResume processing complete!")
