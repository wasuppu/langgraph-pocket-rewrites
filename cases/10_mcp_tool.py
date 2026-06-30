"""
案例 10：MCP 工具集成 — LangGraph 版
对应 PocketFlow：10_mcp_tool.py

模式：智能体 + 工具调用
演示：
- PlanNode：分析任务，制定计划
- SelectTool：根据任务选择合适的 MCP 工具
- ExecuteTool：通过模拟的 MCP 协议执行工具
- ReflectNode：反思执行结果，决定是否继续
"""

import operator
from typing import TypedDict, List, Annotated
from langgraph.graph import StateGraph, START, END


# ========== 模拟 MCP 工具 ==========

_MCP_TOOLS = {
    "calculator": {
        "name": "calculator",
        "description": "数学计算工具，支持四则运算",
        "params": {"expression": "str"},
    },
    "weather": {
        "name": "weather",
        "description": "天气查询工具",
        "params": {"city": "str"},
    },
    "translator": {
        "name": "translator",
        "description": "文本翻译工具",
        "params": {"text": "str", "target_lang": "str"},
    },
}


def get_mcp_tools() -> list[dict]:
    return list(_MCP_TOOLS.values())


def mcp_execute(tool_name: str, params: dict) -> str:
    if tool_name == "calculator":
        expr = params.get("expression", "1+1")
        try:
            result = eval(expr)
            return f"计算结果：{expr} = {result}"
        except Exception:
            return f"计算错误：无法计算 {expr}"
    elif tool_name == "weather":
        city = params.get("city", "北京")
        return f"{city}天气：晴，25°C，湿度 45%"
    elif tool_name == "translator":
        text = params.get("text", "")
        lang = params.get("target_lang", "en")
        return f"翻译结果 ({lang}): Translation of '{text}'"
    return f"未知工具：{tool_name}"


# ========== 模拟 LLM ==========

_step = 0


def mock_call_llm(prompt: str) -> str:
    global _step
    _step += 1

    if "制定计划" in prompt or "计划" in prompt:
        return "计划：1) 查询北京天气 2) 计算温度转换为华氏度 3) 翻译天气信息为英文"
    elif "选择" in prompt or "工具" in prompt:
        if _step <= 3:
            return "weather"
        elif _step <= 5:
            return "calculator"
        return "translator"
    elif "反思" in prompt or "评估" in prompt:
        if _step <= 6:
            return "continue"
        return "done"
    return "模拟回复"


# ========== State ==========
# execution_log 使用 operator.add 保证多次工具调用结果追加而非覆盖

class State(TypedDict):
    task: str
    plan: str
    execution_log: Annotated[List[dict], operator.add]
    selected_tool: str


# ========== 节点定义 ==========

def plan_node(state: State) -> dict:
    prompt = f"任务：{state['task']}\n请制定计划。"
    plan = mock_call_llm(prompt)
    print(f"[Plan] {plan}")
    return {"plan": plan}


def select_tool_node(state: State) -> dict:
    available = get_mcp_tools()
    tool_names = [t["name"] for t in available]
    prompt = f"任务：{state['task']}\n可用工具：{tool_names}\n已完成：{state['execution_log']}\n请选择下一个工具。"
    selected = mock_call_llm(prompt)
    print(f"[SelectTool] 选择工具：{selected}")
    return {"selected_tool": selected}


def execute_tool_node(state: State) -> dict:
    tool_name = state["selected_tool"]
    params_map = {
        "weather": {"city": "北京"},
        "calculator": {"expression": "25 * 9 / 5 + 32"},
        "translator": {"text": "北京天气晴朗，25度", "target_lang": "en"},
    }
    params = params_map.get(tool_name, {})
    result = mcp_execute(tool_name, params)
    print(f"[ExecuteTool] {tool_name}({params}) → {result}")
    return {"execution_log": [{"tool": tool_name, "result": result}]}


def reflect_node(state: State) -> dict:
    prompt = f"任务：{state['task']}\n执行记录：{state['execution_log']}\n请反思和评估：任务是否完成？"
    decision = mock_call_llm(prompt)
    print(f"[Reflect] 决策：{decision}")
    return {}


def route_after_reflect(state: State):
    """等价于 PocketFlow: reflect - "continue" >> select / reflect - "done" >> output"""
    # 与 PocketFlow 保持一致：_step <= 6 时继续，否则结束
    if _step > 6:
        return "done"
    return "continue"


def output_node(state: State) -> dict:
    log = state["execution_log"]
    print(f"\n[Output] 任务完成！执行了 {len(log)} 个工具调用：")
    for i, entry in enumerate(log):
        print(f"  {i + 1}. {entry['tool']} → {entry['result']}")
    return {}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("plan", plan_node)
    graph.add_node("select_tool", select_tool_node)
    graph.add_node("execute_tool", execute_tool_node)
    graph.add_node("reflect", reflect_node)
    graph.add_node("output", output_node)

    graph.add_edge(START, "plan")
    graph.add_edge("plan", "select_tool")
    graph.add_edge("select_tool", "execute_tool")
    graph.add_edge("execute_tool", "reflect")

    graph.add_conditional_edges(
        "reflect",
        route_after_reflect,
        {
            "continue": "select_tool",
            "done": "output",
        },
    )

    graph.add_edge("output", END)

    return graph.compile()


if __name__ == "__main__":
    graph = create_graph()

    print("=== MCP 工具集成示例 ===\n")
    graph.invoke({
        "task": "查询北京天气，转换为华氏度，并翻译成英文",
        "plan": "",
        "execution_log": [],
        "selected_tool": "",
    })
