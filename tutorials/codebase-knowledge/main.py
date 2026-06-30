"""
AI代码库知识库 —— LangGraph 版
================================
将 GitHub 仓库或本地代码目录分析整理为新手友好的中文教程。

对应 PocketFlow: PocketFlow-Tutorial-Codebase-Knowledge

流程:
  FetchRepo → IdentifyAbstractions → AnalyzeRelationships →
  OrderChapters → [WriteChapter ⇄ route] → CombineTutorial

使用 LangGraph 的 StateGraph + 条件边循环实现章节逐个撰写。
"""

import argparse
import logging
import re
import sys
import os
import operator
import fnmatch
import yaml
from typing import TypedDict, List, Annotated
from dotenv import load_dotenv
from langgraph.graph import StateGraph, START, END

from utils.call_llm import call_llm
from utils.crawl_github_files import crawl_github_files
from utils.crawl_local_files import crawl_local_files

load_dotenv()

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    handlers=[logging.StreamHandler(), logging.FileHandler("codebase_knowledge.log")],
)
logger = logging.getLogger(__name__)

# 默认文件过滤模式
DEFAULT_INCLUDE = [
    "*.py", "*.js", "*.jsx", "*.ts", "*.tsx", "*.go", "*.java",
    "*.c", "*.cc", "*.cpp", "*.h", "*.md", "*.rst",
    "*Dockerfile", "*Makefile", "*.yaml", "*.yml",
]
DEFAULT_EXCLUDE = [
    "assets/*", "data/*", "images/*", "public/*", "static/*", "temp/*",
    "*docs/*", "*venv/*", "*.venv/*", "*test*", "*tests/*",
    "*examples/*", "v1/*", "*dist/*", "*build/*",
    "*experimental/*", "*deprecated/*", "*misc/*", "*legacy/*",
    ".git/*", ".github/*", ".next/*", ".vscode/*",
    "*obj/*", "*bin/*", "*node_modules/*", "*.log",
]


# ========== State 定义 ==========


class State(TypedDict):
    """主状态：贯穿整个分析流程"""
    # 输入
    repo_url: str
    local_dir: str
    project_name: str
    github_token: str
    output_dir: str
    include_patterns: List[str]
    exclude_patterns: List[str]
    max_file_size: int
    max_abstraction_num: int

    # 中间结果
    files: List[tuple]         # [(路径, 内容), ...]
    abstractions: List[dict]   # [{name, description, files: [int]}, ...]
    relationships: dict        # {summary: str, details: [{from, to, label}]}
    chapter_order: List[int]   # 按教学顺序排列的抽象概念索引

    # 章节撰写循环
    chapter_index: int         # 当前正在撰写的章节序号（从0开始）
    chapters_written: Annotated[List[str], operator.add]  # 已完成的章节内容

    # 章节元数据（在 order_chapters 节点中预计算）
    chapter_filenames: dict    # {abstraction_index: {num, name, filename}}
    full_chapter_listing: str  # 完整章节列表文本

    # 输出
    final_output_dir: str


# ========== 辅助函数 ==========


def _matches_patterns(file_path: str, patterns: List[str]) -> bool:
    """检查文件路径是否匹配任一模式"""
    for p in patterns:
        if fnmatch.fnmatch(file_path, p):
            return True
    return False


def _get_content_for_indices(files_data: List[tuple], indices: List[int]) -> dict:
    """根据索引列表获取对应的文件内容"""
    content_map = {}
    for i in indices:
        if 0 <= i < len(files_data):
            path, content = files_data[i]
            content_map[f"{i} # {path}"] = content
    return content_map


# ========== 节点函数 ==========


def fetch_repo_node(state: State) -> dict:
    """第一步：抓取代码库文件"""
    repo_url = state.get("repo_url")
    local_dir = state.get("local_dir")
    project_name = state.get("project_name")

    # 自动推导项目名
    if not project_name:
        if repo_url:
            project_name = repo_url.split("/")[-1].replace(".git", "")
        else:
            project_name = os.path.basename(os.path.abspath(local_dir))

    include_patterns = set(state.get("include_patterns", DEFAULT_INCLUDE))
    exclude_patterns = set(state.get("exclude_patterns", DEFAULT_EXCLUDE))
    max_file_size = state.get("max_file_size", 100000)

    if repo_url:
        logger.info(f"正在抓取GitHub仓库: {repo_url}")
        result = crawl_github_files(
            repo_url=repo_url,
            token=state.get("github_token"),
            include_patterns=include_patterns,
            exclude_patterns=exclude_patterns,
            max_file_size=max_file_size,
            use_relative_paths=True,
        )
    else:
        logger.info(f"正在扫描本地目录: {local_dir}")
        result = crawl_local_files(
            directory=local_dir,
            include_patterns=include_patterns,
            exclude_patterns=exclude_patterns,
            max_file_size=max_file_size,
            use_relative_paths=True,
        )

    files_list = list(result.get("files", {}).items())
    if len(files_list) == 0:
        raise ValueError("未能获取到任何文件，请检查仓库地址或目录路径")

    logger.info(f"已抓取 {len(files_list)} 个文件")
    return {"project_name": project_name, "files": files_list}


def identify_abstractions_node(state: State) -> dict:
    """第二步：用LLM识别代码库的核心抽象概念"""
    files_data = state["files"]
    project_name = state["project_name"]
    max_num = state.get("max_abstraction_num", 10)

    # 构建LLM上下文
    context_lines = []
    file_info = []
    for i, (path, content) in enumerate(files_data):
        context_lines.append(f"--- 文件索引 {i}: {path} ---\n{content}\n")
        file_info.append((i, path))

    context = "\n".join(context_lines)
    file_listing = "\n".join([f"- {idx} # {path}" for idx, path in file_info])

    prompt = f"""针对项目 `{project_name}`：

代码库内容：
{context}

请分析以上代码库，找出其中最核心的 {5}-{max_num} 个重要概念（抽象），帮助新手快速理解整个项目。

对每个概念，提供：
1. 一个简洁的 `name`（概念名称）
2. 一段面向初学者的 `description`（约100字），用简单的比喻解释它是什么
3. 相关的 `file_indices` 列表（整数），使用 `idx # 路径/注释` 格式

文件中出现的文件索引和路径列表：
{file_listing}

请以YAML格式输出：

```yaml
- name: |
    查询处理
  description: |
    解释这个抽象概念是什么。
    就像一个中央调度员，负责将请求路由到正确的处理程序。
  file_indices:
    - 0 # path/to/file1.py
    - 3 # path/to/related.py
- name: |
    查询优化
  description: |
    另一个核心概念，类似于对象的蓝图模板。
  file_indices:
    - 5 # path/to/another.js
# ... 最多 {max_num} 个抽象概念
```"""

    logger.info("正在用LLM识别核心抽象概念...")
    response = call_llm(prompt)

    # 解析与验证
    yaml_str = response.split("```yaml")[1].split("```")[0].strip() if "```yaml" in response else response
    abstractions = yaml.safe_load(yaml_str)

    if not isinstance(abstractions, list):
        raise ValueError("LLM输出不是列表格式")

    validated = []
    for item in abstractions:
        if not all(k in item for k in ["name", "description", "file_indices"]):
            raise ValueError(f"概念条目缺少必要字段: {item}")

        # 解析文件索引
        indices = []
        for entry in item["file_indices"]:
            try:
                if isinstance(entry, int):
                    idx = entry
                elif isinstance(entry, str) and "#" in entry:
                    idx = int(entry.split("#")[0].strip())
                else:
                    idx = int(str(entry).strip())
                if 0 <= idx < len(files_data):
                    indices.append(idx)
            except (ValueError, TypeError):
                pass

        validated.append({
            "name": item["name"].strip(),
            "description": item["description"].strip(),
            "files": sorted(list(set(indices))),
        })

    logger.info(f"识别出 {len(validated)} 个核心概念")
    for i, a in enumerate(validated):
        logger.info(f"  概念{i}: {a['name']}（关联 {len(a['files'])} 个文件）")

    return {"abstractions": validated}


def analyze_relationships_node(state: State) -> dict:
    """第三步：用LLM分析抽象概念之间的关系"""
    abstractions = state["abstractions"]
    files_data = state["files"]
    project_name = state["project_name"]

    # 构建上下文
    all_relevant_indices = set()
    context = "已识别的核心概念：\n"
    abstraction_info = []
    for i, a in enumerate(abstractions):
        file_indices_str = ", ".join(map(str, a["files"]))
        context += f"- 索引 {i}: {a['name']}（相关文件索引: [{file_indices_str}]）\n  {a['description']}\n"
        abstraction_info.append(f"{i} # {a['name']}")
        all_relevant_indices.update(a["files"])

    context += "\n相关代码片段（含文件路径）：\n"
    relevant_files = _get_content_for_indices(files_data, sorted(all_relevant_indices))
    context += "\n\n".join([
        f"--- 文件: {idx_path} ---\n{content}"
        for idx_path, content in relevant_files.items()
    ])

    prompt = f"""基于以下来自项目 `{project_name}` 的抽象概念和相关代码：

概念索引和名称列表：
{chr(10).join(abstraction_info)}

详细上下文（概念描述和代码）：
{context}

请提供：
1. 一个项目高层 `summary`，用几句面向初学者的句子概括项目的主要目的和功能。使用 **粗体** 和 *斜体* 来突出重点概念。
2. 一个 `relationships` 列表，描述这些抽象概念之间的关键交互。对每个关系，指定：
    - `from_abstraction`: 来源抽象概念的索引（如 `0 # 概念名1`）
    - `to_abstraction`: 目标抽象概念的索引（如 `1 # 概念名2`）
    - `label`: 简短的交互标签（如 "管理"、"继承"、"调用"）

请确保**每个抽象概念至少出现在一个关系中**（作为来源或目标）。

以YAML格式输出：

```yaml
summary: |
  对项目的简要说明。
  可以包含多行，用 **粗体** 和 *斜体* 来强调重要概念。
relationships:
  - from_abstraction: 0 # 概念名1
    to_abstraction: 1 # 概念名2
    label: "管理"
  - from_abstraction: 2 # 概念名3
    to_abstraction: 0 # 概念名1
    label: "提供配置"
```"""

    logger.info("正在用LLM分析概念关系...")
    response = call_llm(prompt)

    # 解析与验证
    yaml_str = response.split("```yaml")[1].split("```")[0].strip() if "```yaml" in response else response
    data = yaml.safe_load(yaml_str)

    if not isinstance(data, dict) or "summary" not in data or "relationships" not in data:
        raise ValueError("LLM输出格式不正确，缺少 summary 或 relationships")

    # 验证关系
    validated_rels = []
    for rel in data["relationships"]:
        try:
            from_idx = int(str(rel["from_abstraction"]).split("#")[0].strip())
            to_idx = int(str(rel["to_abstraction"]).split("#")[0].strip())
            if 0 <= from_idx < len(abstractions) and 0 <= to_idx < len(abstractions):
                validated_rels.append({
                    "from": from_idx,
                    "to": to_idx,
                    "label": rel["label"],
                })
        except (ValueError, TypeError, KeyError):
            pass

    logger.info(f"生成了项目摘要和 {len(validated_rels)} 条关系")

    return {"relationships": {"summary": data["summary"], "details": validated_rels}}


def order_chapters_node(state: State) -> dict:
    """第四步：确定最佳教学顺序，并预计算章节元数据"""
    abstractions = state["abstractions"]
    relationships = state["relationships"]

    # 构建上下文
    abstraction_listing = "\n".join([
        f"- {i} # {a['name']}" for i, a in enumerate(abstractions)
    ])

    context = f"项目摘要:\n{relationships['summary']}\n\n"
    context += "概念间关系（索引对应上述列表）：\n"
    for rel in relationships["details"]:
        from_name = abstractions[rel["from"]]["name"]
        to_name = abstractions[rel["to"]]["name"]
        context += f"- 从 {rel['from']}（{from_name}）到 {rel['to']}（{to_name}）: {rel['label']}\n"

    prompt = f"""基于以下项目抽象概念及其关系，来自项目 `{state['project_name']}`：

概念列表（索引 # 名称）：
{abstraction_listing}

关系与项目摘要：
{context}

如果你要为这个项目编写一份入门教程，解释这些概念的最佳顺序是什么？
理想情况下，先讲解最重要的、基础性的、面向用户的概念或入口点，然后逐步深入到更详细的实现细节或辅助概念。

输出按顺序排列的概念索引列表，使用 `idx # 概念名` 格式以便清晰地标注。

```yaml
- 2 # 基础概念
- 0 # 核心类A
- 1 # 核心类B（依赖核心类A）
- ...
```"""

    logger.info("正在用LLM确定章节顺序...")
    response = call_llm(prompt)

    # 解析与验证
    yaml_str = response.split("```yaml")[1].split("```")[0].strip() if "```yaml" in response else response
    raw_order = yaml.safe_load(yaml_str)

    if not isinstance(raw_order, list):
        raise ValueError("LLM输出不是列表格式")

    ordered_indices = []
    seen = set()
    for entry in raw_order:
        try:
            if isinstance(entry, int):
                idx = entry
            elif isinstance(entry, str) and "#" in entry:
                idx = int(entry.split("#")[0].strip())
            else:
                idx = int(str(entry).strip())
            if 0 <= idx < len(abstractions) and idx not in seen:
                ordered_indices.append(idx)
                seen.add(idx)
        except (ValueError, TypeError):
            pass

    if len(ordered_indices) != len(abstractions):
        raise ValueError(f"排序后的概念数量 ({len(ordered_indices)}) 与抽象概念总数 ({len(abstractions)}) 不一致")

    logger.info(f"章节顺序: {ordered_indices}")

    # ---- 预计算章节元数据（文件名映射、完整列表等）----
    chapter_filenames = {}
    chapter_links = []
    for i, ab_idx in enumerate(ordered_indices):
        name = abstractions[ab_idx]["name"]
        # 提取中文作为文件名主体，去除后面的英文和标点
        chinese_parts = re.findall(r'[一-鿿]+', name)
        if chinese_parts:
            safe_name = '_'.join(chinese_parts)
        else:
            # 没有中文时使用字母数字
            safe_name = re.sub(r'[^\w]', '_', name).strip('_').lower()
        safe_name = safe_name.strip('_') or f"chapter_{i+1}"
        filename = f"{i+1:02d}_{safe_name}.md"
        chapter_filenames[ab_idx] = {"num": i + 1, "name": name, "filename": filename}
        chapter_links.append(f"{i+1}. [{name}]({filename})")

    full_chapter_listing = "\n".join(chapter_links)
    logger.info(f"章节元数据已预计算，共 {len(chapter_links)} 章")

    return {
        "chapter_order": ordered_indices,
        "chapter_filenames": chapter_filenames,
        "full_chapter_listing": full_chapter_listing,
        "chapter_index": 0,
    }


def write_chapter_node(state: State) -> dict:
    """第五步：撰写当前章节（每次调用只写一章，通过条件边循环）"""
    idx = state["chapter_index"]
    chapter_order = state["chapter_order"]
    abstractions = state["abstractions"]
    files_data = state["files"]
    project_name = state["project_name"]
    chapter_filenames = state["chapter_filenames"]
    full_chapter_listing = state["full_chapter_listing"]
    chapters_written = state.get("chapters_written", [])

    if idx >= len(chapter_order):
        return {"chapter_index": idx}  # 安全保护

    ab_idx = chapter_order[idx]
    abstraction = abstractions[ab_idx]
    name = abstraction["name"]
    description = abstraction["description"]
    chapter_num = idx + 1

    logger.info(f"正在撰写第 {chapter_num}/{len(chapter_order)} 章: {name}")

    # 获取相关文件内容
    related_indices = abstraction.get("files", [])
    related_files = _get_content_for_indices(files_data, related_indices)
    file_context = "\n\n".join([
        f"--- 文件: {idx_path.split('# ')[1] if '# ' in idx_path else idx_path} ---\n{content}"
        for idx_path, content in related_files.items()
    ])

    # 前一章/后一章信息
    prev_chapter = chapter_filenames.get(chapter_order[idx - 1]) if idx > 0 else None
    next_chapter = chapter_filenames.get(chapter_order[idx + 1]) if idx < len(chapter_order) - 1 else None

    # 已写章节摘要（用于上下文过渡）
    prev_summary = "\n---\n".join(chapters_written) if chapters_written else "这是第一章。"

    prompt = f"""请为项目 `{project_name}` 撰写一份非常新手友好的教程章节（Markdown格式），主题为："{name}"。这是第 {chapter_num} 章。

## 概念详情

- 名称：{name}
- 描述：{description}

## 完整教程结构

{full_chapter_listing}

## 前几章的上下文

{prev_summary}

## 相关代码片段

{file_context if file_context else "未提供此概念的特定代码片段"}

## 撰写要求

- 以清晰的标题开头（如 `# 第 {chapter_num} 章：{name}`）

- 如果这不是第一章，用一个简短的过渡段落开头，引用前一章{f' [{prev_chapter["name"]}]({prev_chapter["filename"]})' if prev_chapter else ''}

- 先用一个具体的使用场景作为例子，说明这个抽象概念解决了什么问题。整章内容应引导读者理解如何解决这个使用场景。保持非常简单和新手友好。

- 如果概念较复杂，将其拆解为关键子概念，逐一用非常新手友好的方式解释。

- 解释如何使用这个抽象概念来解决实际场景。给出代码片段的示例输入和输出（如果输出不是具体的值，则描述性地概括）。

- **每个代码块不超过10行**！如果代码较长，拆分成小块并逐一讲解。积极地简化代码使其最小化。用注释跳过不重要的实现细节。每个代码块后面紧跟一段新手友好的解释。

- 描述内部实现，帮助理解底层机制。先用非代码或轻代码的方式逐步讲解当调用该抽象概念时发生了什么。推荐使用简单的 mermaid 时序图（sequenceDiagram），保持最少参与者（最多5个）以确保清晰。

- 然后深入代码细节，引用文件进行内部实现的讲解。同样保持简单和新手友好。

- **重要**：当引用其他章节中的核心概念时，务必使用 Markdown 链接：`[章节标题](文件名.md)`。参考上面的"完整教程结构"找到正确的文件名。

- 使用 mermaid 图表说明复杂概念（```mermaid 格式）

- 全文大量使用类比和举例，帮助初学者理解

- 以简短的结论结束本章，总结所学内容，并过渡到下一章{f' → [下一章：{next_chapter["name"]}]({next_chapter["filename"]})' if next_chapter else ''}

- 语气热情友好，易于新手理解

- **只输出** Markdown 内容（不需要用 ```markdown``` 标签包裹）"""

    chapter_content = call_llm(prompt)

    # 确保有正确的标题
    expected_heading = f"# 第 {chapter_num} 章：{name}"
    if not chapter_content.strip().startswith(f"# 第 {chapter_num}"):
        lines = chapter_content.strip().split("\n")
        if lines and lines[0].strip().startswith("#"):
            lines[0] = expected_heading
            chapter_content = "\n".join(lines)
        else:
            chapter_content = f"{expected_heading}\n\n{chapter_content}"

    logger.info(f"第 {chapter_num} 章撰写完成，共 {len(chapter_content)} 字符")

    return {
        "chapters_written": [chapter_content],
        "chapter_index": idx + 1,
    }


def route_after_write(state: State) -> str:
    """判断是否还有章节需要撰写"""
    if state["chapter_index"] < len(state["chapter_order"]):
        return "write_chapter"
    return "combine_tutorial"


def combine_tutorial_node(state: State) -> dict:
    """第六步：将所有章节和索引文件写入磁盘"""
    project_name = state["project_name"]
    output_base = state.get("output_dir", "output")
    output_path = os.path.join(output_base, project_name)
    repo_url = state.get("repo_url", "")
    local_dir = state.get("local_dir", "")

    abstractions = state["abstractions"]
    relationships = state["relationships"]
    chapter_order = state["chapter_order"]
    chapters_written = state.get("chapters_written", [])
    chapter_filenames = state["chapter_filenames"]

    # --- 生成 Mermaid 关系图 ---
    mermaid_lines = ["flowchart TD"]
    for i, a in enumerate(abstractions):
        node_id = f"A{i}"
        safe_name = a["name"].replace('"', "")
        mermaid_lines.append(f'    {node_id}["{safe_name}"]')
    for rel in relationships["details"]:
        from_id = f"A{rel['from']}"
        to_id = f"A{rel['to']}"
        edge_label = rel["label"].replace('"', "").replace("\n", " ")[:30]
        mermaid_lines.append(f'    {from_id} -- "{edge_label}" --> {to_id}')
    mermaid_diagram = "\n".join(mermaid_lines)

    # --- 生成 index.md ---
    source_info = ""
    if repo_url:
        source_info = f"**源码仓库：** [{repo_url}]({repo_url})\n\n"
    elif local_dir:
        source_info = f"**本地目录：** `{local_dir}`\n\n"

    index_content = f"# 教程：{project_name}\n\n"
    index_content += f"{relationships['summary']}\n\n"
    index_content += source_info
    index_content += "## 概念关系图\n\n"
    index_content += "```mermaid\n" + mermaid_diagram + "\n```\n\n"
    index_content += "## 章节目录\n\n"

    chapter_files = []
    for i, ab_idx in enumerate(chapter_order):
        if i < len(chapters_written):
            meta = chapter_filenames[ab_idx]
            index_content += f"{meta['num']}. [{meta['name']}]({meta['filename']})\n"

            content = chapters_written[i]
            if not content.endswith("\n\n"):
                content += "\n\n"
            content += (
                "---\n\n"
                '由 [AI 代码库知识构建工具](https://github.com/The-Pocket/Tutorial-Codebase-Knowledge) 自动生成\n'
            )
            chapter_files.append({"filename": meta["filename"], "content": content})

    index_content += (
        "\n\n---\n\n"
        '由 [AI 代码库知识构建工具](https://github.com/The-Pocket/Tutorial-Codebase-Knowledge) 自动生成\n'
    )

    # --- 写入文件 ---
    os.makedirs(output_path, exist_ok=True)

    index_filepath = os.path.join(output_path, "index.md")
    with open(index_filepath, "w", encoding="utf-8") as f:
        f.write(index_content)
    logger.info(f"已写入: {index_filepath}")

    for ch in chapter_files:
        filepath = os.path.join(output_path, ch["filename"])
        with open(filepath, "w", encoding="utf-8") as f:
            f.write(ch["content"])
        logger.info(f"已写入: {filepath}")

    logger.info(f"教程生成完毕！输出目录: {os.path.abspath(output_path)}")
    return {"final_output_dir": os.path.abspath(output_path)}


# ========== 图构建 ==========


def create_tutorial_flow():
    """创建并编译 LangGraph 图"""
    graph = StateGraph(State)

    # 添加节点
    graph.add_node("fetch_repo", fetch_repo_node)
    graph.add_node("identify_abstractions", identify_abstractions_node)
    graph.add_node("analyze_relationships", analyze_relationships_node)
    graph.add_node("order_chapters", order_chapters_node)
    graph.add_node("write_chapter", write_chapter_node)
    graph.add_node("combine_tutorial", combine_tutorial_node)

    # 线性连线（前四步）
    graph.add_edge(START, "fetch_repo")
    graph.add_edge("fetch_repo", "identify_abstractions")
    graph.add_edge("identify_abstractions", "analyze_relationships")
    graph.add_edge("analyze_relationships", "order_chapters")

    # 章节撰写循环
    graph.add_edge("order_chapters", "write_chapter")
    graph.add_conditional_edges("write_chapter", route_after_write, {
        "write_chapter": "write_chapter",
        "combine_tutorial": "combine_tutorial",
    })

    # 结束
    graph.add_edge("combine_tutorial", END)

    return graph.compile()


# ========== 入口 ==========


def main():
    parser = argparse.ArgumentParser(
        description="AI代码库知识库 —— 将GitHub仓库或本地代码转化为新手友好的中文教程"
    )

    source_group = parser.add_mutually_exclusive_group(required=True)
    source_group.add_argument("--repo", help="GitHub仓库URL")
    source_group.add_argument("--dir", help="本地目录路径")

    parser.add_argument("-n", "--name", help="项目名称（可选，默认从URL/目录名推导）")
    parser.add_argument("-t", "--token", help="GitHub个人访问令牌（也可通过GITHUB_TOKEN环境变量设置）")
    parser.add_argument("-o", "--output", default="output", help="输出目录（默认: ./output）")
    parser.add_argument("-i", "--include", nargs="+", help="包含的文件模式（如 '*.py' '*.js'）")
    parser.add_argument("-e", "--exclude", nargs="+", help="排除的文件模式（如 'tests/*' 'docs/*'）")
    parser.add_argument("-s", "--max-size", type=int, default=100000, help="最大文件大小（字节，默认: 100000）")
    parser.add_argument("--max-abstractions", type=int, default=10, help="最多识别的抽象概念数（默认: 10）")

    args = parser.parse_args()

    # GitHub token
    github_token = None
    if args.repo:
        github_token = args.token or os.environ.get("GITHUB_TOKEN")
        if not github_token:
            print("⚠️ 未提供 GitHub token，访问公开仓库可能受限。")

    # 初始化状态
    initial_state = {
        "repo_url": args.repo or "",
        "local_dir": args.dir or "",
        "project_name": args.name or "",
        "github_token": github_token or "",
        "output_dir": args.output,
        "include_patterns": list(args.include) if args.include else DEFAULT_INCLUDE,
        "exclude_patterns": list(args.exclude) if args.exclude else DEFAULT_EXCLUDE,
        "max_file_size": args.max_size,
        "max_abstraction_num": args.max_abstractions,
        "files": [],
        "abstractions": [],
        "relationships": {},
        "chapter_order": [],
        "chapter_index": 0,
        "chapters_written": [],
        "chapter_filenames": {},
        "full_chapter_listing": "",
        "final_output_dir": "",
    }

    print(f"开始分析: {args.repo or args.dir}")
    print(f"输出目录: {os.path.abspath(args.output)}")

    graph = create_tutorial_flow()
    result = graph.invoke(initial_state)

    print("\n" + "=" * 60)
    print(f"✨ 教程生成完毕！")
    print(f"📂 输出目录: {result.get('final_output_dir', '')}")
    print("=" * 60 + "\n")

    return 0


if __name__ == "__main__":
    sys.exit(main())
