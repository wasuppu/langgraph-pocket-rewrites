"""
AI编程助手 —— LangGraph 版
===========================
基于 LangGraph 的智能代码编辑 Agent，能理解自然语言指令并操作文件。

对应 PocketFlow: PocketFlow-Tutorial-Cursor

流程（Agent循环）:
  MainAgent → [read_file|grep_search|list_dir|delete_file|edit_file|finish]
  ↑                                                                         ↓
  └──────────── 所有操作完成后回到 MainAgent ────────────────────────────────┘
                                          finish → FormatResponse → END

编辑子流程: edit_file → ReadTarget → AnalyzePlan → ApplyChanges → MainAgent
"""

import argparse
import logging
import os
import sys
import yaml
from datetime import datetime
from typing import TypedDict, List
from dotenv import load_dotenv
from langgraph.graph import StateGraph, START, END

from utils.call_llm import call_llm
from utils.read_file import read_file
from utils.delete_file import delete_file
from utils.replace_file import replace_file
from utils.search_ops import grep_search
from utils.dir_ops import list_dir

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(), logging.FileHandler("coding_agent.log")],
)
logger = logging.getLogger("coding_agent")


# ========== State 定义 ==========


class State(TypedDict):
    """主状态：贯穿整个 Agent 循环"""
    # 用户输入
    user_query: str
    working_dir: str

    # Agent 决策
    tool: str                    # 选中的工具名
    tool_reason: str             # 决策理由
    tool_params: dict            # 工具参数

    # 操作历史
    history: List[dict]          # [{tool, reason, params, result, timestamp}, ...]

    # 编辑子流程
    file_content: str            # read_target 读取的文件内容
    edit_reasoning: str          # analyze_plan 的分析推理
    edit_operations: list        # analyze_plan 生成的编辑操作列表

    # 最终输出
    response: str


# ========== 辅助函数 ==========


def _format_history(history: List[dict]) -> str:
    """格式化操作历史为可读文本"""
    if not history:
        return "暂无操作记录。"

    lines = []
    for i, action in enumerate(history):
        lines.append(f"操作 {i+1}:")
        lines.append(f"  - 工具: {action['tool']}")
        lines.append(f"  - 理由: {action.get('reason', '无')}")

        params = action.get("params", {})
        if params:
            params_str = ", ".join(f"{k}={v}" for k, v in params.items())
            lines.append(f"  - 参数: {params_str}")

        result = action.get("result")
        if result:
            if isinstance(result, dict):
                success = result.get("success", False)
                lines.append(f"  - 结果: {'成功' if success else '失败'}")
                if action["tool"] == "read_file" and success:
                    lines.append(f"  - 内容: {result.get('content', '')}")
                elif action["tool"] == "grep_search" and success:
                    matches = result.get("matches", [])
                    lines.append(f"  - 匹配数: {len(matches)}")
                    for m in matches[:5]:
                        lines.append(f"    {m.get('file')}:{m.get('line_number')}: {m.get('content')}")
                elif action["tool"] == "list_dir" and success:
                    lines.append("  - 目录结构:")
                    tree = result.get("tree_visualization", "")
                    for line in tree.split("\n"):
                        if line.strip():
                            lines.append(f"    {line}")
            else:
                lines.append(f"  - 结果: {result}")

        lines.append("")

    return "\n".join(lines)


# ========== 节点函数 ==========


def main_agent_node(state: State) -> dict:
    """主决策节点：LLM 分析用户请求和历史，决定下一步使用哪个工具"""
    history_str = _format_history(state.get("history", []))

    prompt = f"""你是一个编程助手，帮助用户修改和导航代码。根据以下请求，决定使用哪个工具。

## 用户请求

{state['user_query']}

## 已执行的操作

{history_str}

## 可用工具

1. **read_file**: 读取文件内容
   - 参数: target_file（文件路径）
   - 示例:
     tool: read_file
     reason: 需要读取 main.py 了解其结构
     params:
       target_file: main.py

2. **edit_file**: 修改文件内容
   - 参数: target_file（文件路径）, instructions（修改说明）, code_edit（代码编辑模式）
   - code_edit 格式使用 "// ... 现有代码 ..." 表示不需要修改的部分
   - 示例:
     tool: edit_file
     reason: 需要给文件读取函数添加错误处理
     params:
       target_file: utils/read_file.py
       instructions: 在文件读取操作周围添加 try-except 块
       code_edit: |
            // ... 现有文件读取代码 ...
            function newEdit() {{
                // 新代码
            }}
            // ... 现有文件读取代码 ...

3. **delete_file**: 删除文件
   - 参数: target_file（文件路径）
   - 示例:
     tool: delete_file
     reason: 临时文件不再需要
     params:
       target_file: temp.txt

4. **grep_search**: 在文件中搜索模式
   - 参数: query（搜索内容）, case_sensitive（可选，是否区分大小写）, include_pattern（可选，如 "*.py"）
   - 示例:
     tool: grep_search
     reason: 需要找到所有出现 'logger' 的 Python 文件
     params:
       query: logger
       include_pattern: "*.py"
       case_sensitive: false

5. **list_dir**: 列出目录内容
   - 参数: relative_workspace_path（相对于工作目录的路径）
   - 示例:
     tool: list_dir
     reason: 需要查看 utils 目录下的所有文件
     params:
       relative_workspace_path: utils

6. **finish**: 完成任务，给出最终回复
   - 无需参数
   - 示例:
     tool: finish
     reason: 已完成用户要求的全部操作
     params: {{}}

请以 YAML 格式返回（必须包含```yaml代码块）：

```yaml
tool: read_file  # 六选一: read_file, edit_file, delete_file, grep_search, list_dir, finish
reason: |
  详细说明选择该工具的理由
params:
  target_file: main.py
```"""

    logger.info("主决策节点正在分析...")
    response = call_llm(prompt)

    # 解析 YAML
    yaml_str = response.split("```yaml")[1].split("```")[0].strip() if "```yaml" in response else response
    decision = yaml.safe_load(yaml_str)

    tool = decision.get("tool", "finish")
    reason = decision.get("reason", "")
    params = decision.get("params", {})

    if tool != "finish" and not params:
        tool = "finish"
        reason = "工具参数缺失，终止操作"

    logger.info(f"决策: {tool} — {reason[:80]}")

    # 记录到历史
    history = state.get("history", [])
    history.append({
        "tool": tool,
        "reason": reason,
        "params": params,
        "result": None,
        "timestamp": datetime.now().isoformat(),
    })

    return {
        "tool": tool,
        "tool_reason": reason,
        "tool_params": params,
        "history": history,
    }


def route_tool(state: State) -> str:
    """根据选中的工具路由到对应的操作节点"""
    return state["tool"]


def read_action_node(state: State) -> dict:
    """执行 read_file 操作"""
    params = state.get("tool_params", {})
    file_path = params.get("target_file", "")
    working_dir = state.get("working_dir", "")
    full_path = os.path.join(working_dir, file_path) if working_dir else file_path

    logger.info(f"读取文件: {full_path}")
    content, success = read_file(full_path)

    # 更新历史
    history = state.get("history", [])
    if history:
        history[-1]["result"] = {"success": success, "content": content}

    return {"history": history}


def grep_action_node(state: State) -> dict:
    """执行 grep_search 操作"""
    params = state.get("tool_params", {})
    query = params.get("query", "")
    working_dir = state.get("working_dir", "")

    logger.info(f"搜索: {query}")
    matches, success = grep_search(
        query=query,
        case_sensitive=params.get("case_sensitive", False),
        include_pattern=params.get("include_pattern"),
        exclude_pattern=params.get("exclude_pattern"),
        working_dir=working_dir,
    )

    history = state.get("history", [])
    if history:
        history[-1]["result"] = {"success": success, "matches": matches}

    return {"history": history}


def list_dir_action_node(state: State) -> dict:
    """执行 list_dir 操作"""
    params = state.get("tool_params", {})
    path = params.get("relative_workspace_path", ".")
    working_dir = state.get("working_dir", "")
    full_path = os.path.join(working_dir, path) if working_dir else path

    logger.info(f"列出目录: {full_path}")
    success, tree_str = list_dir(full_path)

    history = state.get("history", [])
    if history:
        history[-1]["result"] = {"success": success, "tree_visualization": tree_str}

    return {"history": history}


def delete_action_node(state: State) -> dict:
    """执行 delete_file 操作"""
    params = state.get("tool_params", {})
    file_path = params.get("target_file", "")
    working_dir = state.get("working_dir", "")
    full_path = os.path.join(working_dir, file_path) if working_dir else file_path

    logger.info(f"删除文件: {full_path}")
    msg, success = delete_file(full_path)

    history = state.get("history", [])
    if history:
        history[-1]["result"] = {"success": success, "message": msg}

    return {"history": history}


# ===== 编辑子流程节点 =====


def read_target_node(state: State) -> dict:
    """编辑子流程第一步：读取目标文件（不存在时返回空，表示创建新文件）"""
    params = state.get("tool_params", {})
    file_path = params.get("target_file", "")
    working_dir = state.get("working_dir", "")
    full_path = os.path.join(working_dir, file_path) if working_dir else file_path

    logger.info(f"编辑前读取: {full_path}")
    if not os.path.exists(full_path):
        logger.info(f"文件不存在，将作为新文件创建")
        return {"file_content": ""}  # 空内容表示新文件

    content, _ = read_file(full_path)
    return {"file_content": content}


def analyze_plan_node(state: State) -> dict:
    """编辑子流程第二步：LLM 分析编辑指令，生成具体的行操作"""
    file_content = state.get("file_content", "")
    params = state.get("tool_params", {})
    instructions = params.get("instructions", "")
    code_edit = params.get("code_edit", "")

    file_lines = file_content.split("\n")
    total_lines = len(file_lines)

    prompt = f"""作为代码编辑助手，我需要将以下编辑指令和编辑模式转换为具体的编辑操作（start_line、end_line、replacement）。

## 文件内容（带行号）

{file_content}

## 编辑说明

{instructions}

## 代码编辑模式（"// ... 现有代码 ..." 表示不需要修改的部分）

{code_edit}

请分析文件内容和编辑模式，确定具体的修改位置。注意 start_line 和 end_line 是 1-based 且包含的。

如果要在文件末尾追加内容，将 start_line 和 end_line 都设为 {total_lines + 1}。

以 YAML 格式返回：

```yaml
reasoning: |
  详细说明你的分析思路。
  解释你如何确定编辑位置。
  精确说明为什么 start_line 和 end_line 是这个值。

operations:
  - start_line: 10
    end_line: 15
    replacement: |
      def process_file(filename):
          try:
              with open(filename, 'r') as f:
                  return f.read()
          except FileNotFoundError:
              return None
  - start_line: 25
    end_line: 25
    replacement: |
      logger.info("文件处理完成")
```"""

    logger.info("正在分析编辑计划...")
    response = call_llm(prompt)

    yaml_str = response.split("```yaml")[1].split("```")[0].strip() if "```yaml" in response else response
    result = yaml.safe_load(yaml_str)

    reasoning = result.get("reasoning", "")
    operations = result.get("operations", [])

    # 验证操作
    for op in operations:
        if not all(k in op for k in ["start_line", "end_line", "replacement"]):
            raise ValueError(f"编辑操作缺少必要字段: {op}")

    logger.info(f"分析完成: {len(operations)} 个编辑操作")
    return {
        "edit_reasoning": reasoning,
        "edit_operations": operations,
    }


def apply_changes_node(state: State) -> dict:
    """编辑子流程第三步：应用所有编辑操作（支持创建新文件）"""
    operations = state.get("edit_operations", [])
    params = state.get("tool_params", {})
    file_path = params.get("target_file", "")
    working_dir = state.get("working_dir", "")
    full_path = os.path.join(working_dir, file_path) if working_dir else file_path

    file_exists = os.path.exists(full_path)

    # 按起始行降序排列（从文件底部开始编辑，保持行号有效）
    sorted_ops = sorted(operations, key=lambda op: op["start_line"], reverse=True)

    logger.info(f"正在应用 {len(sorted_ops)} 个编辑操作到 {full_path}（{'已存在' if file_exists else '新建'}）...")

    results = []
    for op in sorted_ops:
        if not file_exists:
            # 新文件：直接写入内容（忽略行号，因为是空文件）
            from utils.insert_file import insert_file
            msg, success = insert_file(full_path, op["replacement"])
        else:
            msg, success = replace_file(
                target_file=full_path,
                start_line=op["start_line"],
                end_line=op["end_line"],
                content=op["replacement"],
            )
        results.append({"success": success, "message": msg})
        file_exists = True  # 第一个操作成功后文件就已存在

    all_ok = all(r["success"] for r in results)

    history = state.get("history", [])
    if history:
        history[-1]["result"] = {
            "success": all_ok,
            "operations": len(results),
            "details": results,
            "reasoning": state.get("edit_reasoning", ""),
        }

    logger.info(f"编辑完成: {sum(1 for r in results if r['success'])}/{len(results)} 个操作成功")
    return {"history": history}


def format_response_node(state: State) -> dict:
    """最终节点：LLM 生成总结性回复"""
    history = state.get("history", [])
    actions_summary = _format_history(history)

    prompt = f"""你是一个编程助手。你刚刚根据用户请求执行了一系列操作。请总结你所做的工作。

## 用户请求

{state['user_query']}

## 已执行的操作

{actions_summary}

请生成一个全面且简洁的回复，包括：
1. 执行了哪些操作
2. 发现了什么或修改了什么
3. 用户可以进行的下一步操作

注意：
- 重点放在结果和产出上，而不是具体使用的工具
- 就像直接与用户对话一样撰写
- 提供代码示例或结构化信息时，使用 YAML 格式并用代码块包裹
- 使用中文回复"""

    logger.info("正在生成最终回复...")
    response = call_llm(prompt)

    logger.info(f"最终回复: {response[:200]}...")
    return {"response": response}


# ========== 图构建 ==========


def create_agent_flow():
    """创建并编译 LangGraph 图"""
    graph = StateGraph(State)

    # 添加节点
    graph.add_node("main_agent", main_agent_node)
    graph.add_node("read_action", read_action_node)
    graph.add_node("grep_action", grep_action_node)
    graph.add_node("list_dir_action", list_dir_action_node)
    graph.add_node("delete_action", delete_action_node)
    graph.add_node("read_target", read_target_node)
    graph.add_node("analyze_plan", analyze_plan_node)
    graph.add_node("apply_changes", apply_changes_node)
    graph.add_node("format_response", format_response_node)

    # 主决策节点的条件路由
    graph.add_edge(START, "main_agent")
    graph.add_conditional_edges("main_agent", route_tool, {
        "read_file": "read_action",
        "grep_search": "grep_action",
        "list_dir": "list_dir_action",
        "delete_file": "delete_action",
        "edit_file": "read_target",
        "finish": "format_response",
    })

    # 操作节点执行完毕后回到主决策节点
    graph.add_edge("read_action", "main_agent")
    graph.add_edge("grep_action", "main_agent")
    graph.add_edge("list_dir_action", "main_agent")
    graph.add_edge("delete_action", "main_agent")

    # 编辑子流程
    graph.add_edge("read_target", "analyze_plan")
    graph.add_edge("analyze_plan", "apply_changes")
    graph.add_edge("apply_changes", "main_agent")  # 编辑完成后回到主决策

    # 结束
    graph.add_edge("format_response", END)

    return graph.compile()


# ========== 入口 ==========


def main():
    parser = argparse.ArgumentParser(
        description="AI编程助手 —— 基于 LangGraph 的智能代码编辑 Agent"
    )
    parser.add_argument("--query", "-q", type=str, help="用户请求（自然语言）")
    parser.add_argument("--working-dir", "-d", type=str,
                        default=os.path.join(os.getcwd(), "project"),
                        help="工作目录（默认: ./project）")
    args = parser.parse_args()

    query = args.query
    if not query:
        query = input("请描述你需要我帮你做什么: ")

    initial_state = {
        "user_query": query,
        "working_dir": args.working_dir,
        "tool": "",
        "tool_reason": "",
        "tool_params": {},
        "history": [],
        "file_content": "",
        "edit_reasoning": "",
        "edit_operations": [],
        "response": "",
    }

    logger.info(f"工作目录: {args.working_dir}")
    logger.info(f"用户请求: {query}")

    graph = create_agent_flow()
    result = graph.invoke(initial_state)

    print("\n" + "=" * 60)
    print("AI 编程助手回复:")
    print("=" * 60)
    print(result.get("response", "未能生成回复。"))
    print()

    return 0


if __name__ == "__main__":
    sys.exit(main())
