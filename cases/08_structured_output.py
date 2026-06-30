"""
案例 08：结构化输出 (Structured Output) — LangGraph 版
对应 PocketFlow：08_structured_output.py

模式：循环 + 重试 + 校验
演示：
- 让 LLM 生成 JSON 格式输出
- 解析并校验格式
- 格式不对时回到生成节点重试
- 双层保障：节点内解析重试 + 图级别循环重试
"""

import json
import re
from typing import TypedDict
from langgraph.graph import StateGraph, START, END


# ========== 模拟 LLM ==========

_call_count = 0


def mock_call_llm(prompt: str) -> str:
    global _call_count
    _call_count += 1

    if _call_count == 1:
        return "张三的 Python 能力不错，我给 85 分。原因是他有丰富的项目经验。"
    if _call_count == 2:
        return '{"name": "张三", "score": 85}'
    return '{"name": "张三", "score": 85, "reason": "具备扎实的 Python 基础，有多个开源项目经验"}'


# ========== State ==========

class State(TypedDict):
    task: str
    raw_output: str
    result: dict | None
    retry_count: int


# ========== 节点定义 ==========

def generate_json_node(state: State) -> dict:
    prompt = f"""请为以下任务生成严格的 JSON 格式结果：
{state['task']}

输出格式：{{"name": "...", "score": 0-100, "reason": "..."}}
只输出 JSON，不要其他文字。"""
    result = mock_call_llm(prompt)
    print(f"  [Generate] LLM 输出：{result[:80]}...")
    return {"raw_output": result}


def validate_and_store_node(state: State) -> dict:
    """合并校验 + 存储 + 路由逻辑"""
    raw = state["raw_output"]

    try:
        match = re.search(r'\{.*\}', raw, re.DOTALL)
        if not match:
            raise ValueError("输出中未找到 JSON")

        data = json.loads(match.group())

        required = ["name", "score", "reason"]
        for field in required:
            assert field in data, f"缺少 {field} 字段"

        assert isinstance(data["score"], (int, float)), "score 必须是数字"
        assert 0 <= data["score"] <= 100, "score 必须在 0-100 之间"

        print(f"  [Validate] 解析成功：{json.dumps(data, ensure_ascii=False)}")
        return {"result": data}

    except Exception as e:
        print(f"  [Validate] 解析失败：{e}")
        new_count = state.get("retry_count", 0) + 1
        print(f"  [Check] 第 {new_count} 次重试...")
        if new_count >= 5:
            print("  [Check] 超过最大重试次数，放弃")
            return {"retry_count": new_count, "result": None}
        return {"retry_count": new_count}


def route_after_validate(state: State):
    """等价于 PocketFlow: validate - "retry" >> generate / "done" >> output"""
    result = state.get("result")
    if result is not None:
        return "done"
    if state.get("retry_count", 0) >= 5:
        return "give_up"
    return "retry"


def output_node(state: State) -> dict:
    result = state.get("result")
    if result:
        print(f"\n[最终结果] {json.dumps(result, ensure_ascii=False, indent=2)}")
    else:
        print("\n[最终结果] 未能获取有效的结构化输出")
    return {}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("generate_json", generate_json_node)
    graph.add_node("validate_and_store", validate_and_store_node)
    graph.add_node("output", output_node)

    graph.add_edge(START, "generate_json")
    graph.add_edge("generate_json", "validate_and_store")

    graph.add_conditional_edges(
        "validate_and_store",
        route_after_validate,
        {
            "retry": "generate_json",
            "done": "output",
            "give_up": "output",
        },
    )

    graph.add_edge("output", END)

    return graph.compile()


if __name__ == "__main__":
    print("=== 结构化输出示例 ===\n")

    graph = create_graph()

    result = graph.invoke({
        "task": "评估候选人张三的 Python 编程能力",
        "raw_output": "",
        "result": None,
        "retry_count": 0,
    })
