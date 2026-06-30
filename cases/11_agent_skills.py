"""
案例 11：智能体技能 (技能路由) — LangGraph 版
对应 PocketFlow：11_agent_skills.py

模式：链式 + 条件分支
演示：
- 把领域知识模块化为技能
- 智能体根据用户请求动态选择匹配的技能
- 将技能指令注入 prompt，执行任务
"""

from pathlib import Path
from typing import TypedDict
from langgraph.graph import StateGraph, START, END


# ========== 模拟 LLM ==========

def mock_select_skill(task: str, skill_names: list) -> str:
    task_lower = task.lower()
    if any(kw in task_lower for kw in ["清单", "checklist", "步骤", "steps", "todo"]):
        return "checklist_writer"
    if any(kw in task_lower for kw in ["摘要", "brief", "总结", "summary", "汇报"]):
        return "executive_brief"
    if any(kw in task_lower for kw in ["评审", "review", "审查", "代码"]):
        return "code_reviewer"
    return skill_names[0] if skill_names else "executive_brief"


def mock_apply_skill(task: str, skill_name: str, skill_content: str) -> str:
    results = {
        "executive_brief": f"""【执行摘要】

关于：{task}

要点：
• LangGraph 是一个基于 LangChain 的有状态图编排框架
• 核心抽象是 StateGraph 和函数式节点
• 支持持久化和人工干预

风险与建议：
• 风险：学习曲线较 PocketFlow 略高
• 建议：从小型项目开始试点，逐步扩大使用范围""",

        "checklist_writer": f"""【实施清单】

任务：{task}

□ 1. 安装 LangGraph（pip install langgraph）
□ 2. 创建项目目录结构（nodes.py / graph.py / utils/）
□ 3. 定义 State TypedDict（设计状态结构）
□ 4. 实现各节点函数（接收 state，返回增量 dict）
□ 5. 构建 StateGraph（add_node + add_edge）
□ 6. 添加条件路由（add_conditional_edges + 路由函数）
□ 7. 编译并测试（graph.compile() + graph.invoke()）

完成标准：所有节点可独立测试，图端到端运行无错误""",

        "code_reviewer": f"""【代码评审报告】

评审对象：{task}

✅ 优点：
• 节点是纯函数，接收 state 返回增量 dict，职责清晰
• TypedDict 定义 state 提供类型安全

⚠️ 建议改进：
• 节点内缺少输入校验，建议添加 assert 检查关键字段
• 建议为关键节点添加错误处理逻辑
• 日志不足，建议在节点中添加调试输出

总评：代码结构良好，补齐校验和错误处理后可上线"""
    }
    return results.get(skill_name, f"[{skill_name}] 已处理任务：{task}")


# ========== 内置技能 ==========

BUILTIN_SKILLS = {
    "executive_brief": """# 执行摘要技能
你正在为高管撰写摘要。
## 规则
- 保持简洁，面向决策
- 以 3 个要点开头
- 包含风险和建议的下一步行动
- 避免实现细节""",

    "checklist_writer": """# 清单编写技能
将请求转换为清晰、可执行的清单。
## 规则
- 使用编号步骤
- 每步简短且可验证
- 标注依赖和阻塞项
- 以"完成标准"结尾""",

    "code_reviewer": """# 代码评审技能
对代码进行专业评审。
## 规则
- 分别列出优点和改进建议
- 关注可读性、健壮性、性能
- 给出具体的修改建议
- 以总评结尾"""
}


def load_skills(skills_dir: str) -> dict:
    skills = {}
    skills_path = Path(skills_dir)
    if skills_path.exists():
        for md_file in sorted(skills_path.glob("*.md")):
            skills[md_file.stem] = md_file.read_text(encoding="utf-8")
    return skills


# ========== State ==========

class State(TypedDict):
    task: str
    skills_dir: str
    selected_skill: str
    skill_content: str
    result: str


# ========== 节点定义 ==========

def select_skill_node(state: State) -> dict:
    """根据用户任务选择最匹配的技能"""
    skills_dir = state.get("skills_dir", "./skills")
    skills = load_skills(skills_dir)
    if not skills:
        skills = BUILTIN_SKILLS
        print("  [Skills] 使用内置技能库")
    else:
        print(f"  [Skills] 从 {skills_dir} 加载了 {len(skills)} 个技能")

    skill_names = list(skills.keys())
    print(f"  [Select] 可用技能：{skill_names}")
    selected = mock_select_skill(state["task"], skill_names)
    print(f"  [Select] 选择技能：{selected}")
    return {
        "selected_skill": selected,
        "skill_content": skills.get(selected, ""),
    }


def apply_skill_node(state: State) -> dict:
    """将选中的技能注入 prompt 并执行任务"""
    result = mock_apply_skill(state["task"], state["selected_skill"], state["skill_content"])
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
    print("=== 智能体技能示例 ===\n")

    graph = create_graph()

    # 示例 1：执行摘要
    print("--- 任务 1：请总结 LangGraph 的核心优势 ---\n")
    result1 = graph.invoke({
        "task": "请总结 LangGraph 的核心优势，给技术 VP 汇报用",
        "skills_dir": "",
        "selected_skill": "",
        "skill_content": "",
        "result": "",
    })
    print(f"\n{result1['result']}\n")

    # 示例 2：实施清单
    print("\n--- 任务 2：搭建一个 LangGraph 项目的步骤清单 ---\n")
    result2 = graph.invoke({
        "task": "搭建一个 LangGraph 项目的步骤清单",
        "skills_dir": "",
        "selected_skill": "",
        "skill_content": "",
        "result": "",
    })
    print(f"\n{result2['result']}\n")

    # 示例 3：代码评审
    print("\n--- 任务 3：评审这段 Node 代码的质量 ---\n")
    result3 = graph.invoke({
        "task": "评审这段 Node 代码的质量",
        "skills_dir": "",
        "selected_skill": "",
        "skill_content": "",
        "result": "",
    })
    print(f"\n{result3['result']}")
