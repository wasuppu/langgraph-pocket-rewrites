"""
Cookbook: MCP 工具调用 — LangGraph 版
对应 PocketFlow: pocketflow-mcp/

GetTools → DecideTool → ExecuteTool
发现 MCP 工具 → LLM 选择工具 → 执行并返回结果
"""

import sys
import os
import json
import yaml
from typing import TypedDict, List
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


# ========== 模拟 MCP 工具（同 PocketFlow simple_server.py / utils.py）==========


def get_tools(server_path: str = "simple_server.py") -> list:
    """获取可用 MCP 工具列表"""
    class Tool:
        def __init__(self, name, description, input_schema):
            self.name = name
            self.description = description
            self.inputSchema = input_schema

    return [
        Tool("add", "Add two numbers together", {
            "type": "object",
            "properties": {
                "a": {"type": "integer", "description": "First number"},
                "b": {"type": "integer", "description": "Second number"},
            },
            "required": ["a", "b"],
        }),
        Tool("multiply", "Multiply two numbers", {
            "type": "object",
            "properties": {
                "x": {"type": "integer", "description": "First factor"},
                "y": {"type": "integer", "description": "Second factor"},
            },
            "required": ["x", "y"],
        }),
    ]


def call_tool(server_path: str, tool_name: str, parameters: dict) -> str:
    """执行 MCP 工具"""
    if tool_name == "add":
        return f"{parameters['a']} + {parameters['b']} = {parameters['a'] + parameters['b']}"
    elif tool_name == "multiply":
        return f"{parameters['x']} * {parameters['y']} = {parameters['x'] * parameters['y']}"
    return f"Unknown tool: {tool_name}"


# ========== State ==========


class State(TypedDict):
    question: str
    tools: list
    tool_info: str
    tool_name: str
    parameters: dict
    thinking: str
    result: str


def get_tools_node(state: State) -> dict:
    """同 PocketFlow GetToolsNode"""
    print("🔍 Getting available tools...")
    tools = get_tools()

    tool_info_lines = []
    for i, tool in enumerate(tools, 1):
        properties = tool.inputSchema.get("properties", {})
        required = tool.inputSchema.get("required", [])
        params = []
        for pname, pinfo in properties.items():
            req = "(Required)" if pname in required else "(Optional)"
            params.append(f"    - {pname} ({pinfo.get('type', 'unknown')}): {req}")
        tool_info_lines.append(f"[{i}] {tool.name}\n  Description: {tool.description}\n  Parameters:\n" + "\n".join(params))

    return {"tools": tools, "tool_info": "\n".join(tool_info_lines)}


def decide_tool_node(state: State) -> dict:
    """同 PocketFlow DecideToolNode"""
    print("🤔 Analyzing question and deciding which tool to use...")

    prompt = f"""
### CONTEXT
You are an assistant that can use tools via Model Context Protocol (MCP).

### ACTION SPACE
{state['tool_info']}

### TASK
Answer this question: "{state['question']}"

## NEXT ACTION
Analyze the question, extract any numbers or parameters, and decide which tool to use.
Return your response in this format:

```yaml
thinking: |
    <your step-by-step reasoning about what the question is asking and what numbers to extract>
tool: <name of the tool to use>
reason: <why you chose this tool>
parameters:
    <parameter_name>: <parameter_value>
    <parameter_name>: <parameter_value>
```
IMPORTANT:
1. Extract numbers from the question properly
2. Use proper indentation (4 spaces) for multi-line fields
3. Use the | character for multi-line text fields
"""
    response = llm.invoke(prompt)
    yaml_str = response.content.split("```yaml")[1].split("```")[0].strip()
    decision = yaml.safe_load(yaml_str)

    print(f"💡 Selected tool: {decision['tool']}")
    print(f"🔢 Extracted parameters: {decision['parameters']}")

    return {
        "tool_name": decision["tool"],
        "parameters": decision["parameters"],
        "thinking": decision.get("thinking", ""),
    }


def execute_tool_node(state: State) -> dict:
    """同 PocketFlow ExecuteToolNode"""
    tool_name = state["tool_name"]
    parameters = state["parameters"]
    print(f"🔧 Executing tool '{tool_name}' with parameters: {parameters}")
    result = call_tool("simple_server.py", tool_name, parameters)
    print(f"\n✅ Final Answer: {result}")
    return {"result": result}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("get_tools", get_tools_node)
    graph.add_node("decide_tool", decide_tool_node)
    graph.add_node("execute_tool", execute_tool_node)

    graph.add_edge(START, "get_tools")
    graph.add_edge("get_tools", "decide_tool")
    graph.add_edge("decide_tool", "execute_tool")
    graph.add_edge("execute_tool", END)

    return graph.compile()


if __name__ == "__main__":
    default_question = "What is 982713504867129384651 plus 73916582047365810293746529?"
    question = default_question
    for arg in sys.argv[1:]:
        if arg.startswith("--"):
            question = arg[2:]
            break

    print(f"🤔 Processing question: {question}")
    graph = create_graph()
    graph.invoke({
        "question": question, "tools": [], "tool_info": "",
        "tool_name": "", "parameters": {}, "thinking": "", "result": "",
    })
