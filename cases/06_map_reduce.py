"""
案例 06：Map-Reduce 批处理 — LangGraph 版
对应 PocketFlow：06_map_reduce.py

模式：Send API 扇出 + 聚合
演示：
- 用 Send API 批量评估简历（替代 PocketFlow 的 BatchNode）
- 每个简历独立评分
- 结果列表聚合排序
"""

import operator
from typing import TypedDict, List, Annotated
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send


# ========== 模拟 LLM 评分 ==========

def mock_eval_resume(resume: str) -> int:
    score = 5
    keywords = {
        "Python": 1, "LLM": 2, "AI": 1, "机器学习": 1,
        "硕士": 1, "博士": 2, "5年": 1, "10年": 2,
        "架构": 1, "开源": 1, "论文": 1,
    }
    for keyword, points in keywords.items():
        if keyword in resume:
            score += points
    return min(score, 10)


# ========== State ==========

class State(TypedDict):
    resumes: List[str]
    scores: Annotated[List[dict], operator.add]


class SingleResumeState(TypedDict):
    resume: str


# ========== 节点定义 ==========

def prepare_eval(state: State) -> dict:
    """等价于 PocketFlow BatchNode.prep()"""
    print(f"[EvalResume] 准备评估 {len(state['resumes'])} 份简历\n")
    return {}


def eval_single(state: SingleResumeState) -> dict:
    """等价于 PocketFlow BatchNode.exec(resume)：每份简历独立评分"""
    resume = state["resume"]
    score = mock_eval_resume(resume)
    name = resume.split("，")[0] if "，" in resume else resume[:10]
    print(f"  评估：{name}... → {score}/10 分")
    return {"scores": [{"resume": resume, "score": score}]}


def route_to_eval(state: State):
    return [Send("eval_single", {"resume": r}) for r in state["resumes"]]


def show_results(state: State) -> dict:
    sorted_results = sorted(state["scores"], key=lambda x: x["score"], reverse=True)
    print(f"\n[结果排名]")
    for i, item in enumerate(sorted_results):
        name = item["resume"].split("，")[0]
        print(f"  #{i + 1} {name} — {item['score']}/10 分")
    print(f"\nTop 3 推荐入围面试！")
    return {}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("prepare_eval", prepare_eval)
    graph.add_node("eval_single", eval_single)
    graph.add_node("show_results", show_results)

    graph.add_edge(START, "prepare_eval")
    graph.add_conditional_edges("prepare_eval", route_to_eval, ["eval_single"])
    graph.add_edge("eval_single", "show_results")
    graph.add_edge("show_results", END)

    return graph.compile()


if __name__ == "__main__":
    resumes = [
        "张三，Python 开发者，5年经验，熟悉 AI 和机器学习",
        "李四，前端工程师，3年经验，擅长 React 和 Vue",
        "王五，AI 研究员，博士学历，发表多篇论文，精通 LLM 和 Python",
        "赵六，全栈工程师，10年经验，有架构设计经验，参与开源项目",
        "陈七，数据分析师，硕士学历，熟悉 Python 和机器学习",
    ]

    graph = create_graph()

    print("=== Map-Reduce 批量简历评估 ===\n")
    graph.invoke({"resumes": resumes, "scores": []})
