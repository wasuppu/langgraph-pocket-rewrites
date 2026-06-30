# 第 3 章：工作流（Flow）

上一章我们学习了**共享存储（Shared Store）**——所有节点通过同一个 `shared` 字典读写数据，就像工人们共用一块白板。现在你已经知道如何用 `prep` 和 `post` 让节点之间传递数据，但还有一个关键问题没解决：**多个节点的执行顺序谁来管？**

如果只是简单的一串操作，我们可以让节点 A 调用节点 B，节点 B 调用节点 C……但实际场景远比这复杂：

- 有时需要根据条件走不同分支（失败时走错误处理节点）
- 有时需要循环执行（反复问用户问题直到退出）
- 有时需要把一个完整的工作流嵌入到另一个工作流中（就像搭乐高）

这就是本章的主角——**工作流（Flow）** 要解决的问题。

---

## 从一个真实场景开始

想象你正在开发一个**智能问答机器人**：

1. 用户提问后，机器人先判断这个问题是否需要搜索网络（比如问“今天天气怎么样？”就需要搜索，问“Python 是什么？”可以直接回答）。
2. 如果需要搜索，就调用搜索节点获取结果；如果不需要，直接调用 LLM 回答。
3. 搜索完成后，再调用 LLM 基于搜索结果生成最终答案。
4. 最后输出给用户。

这个流程不是简单的线性链条，而是包含**条件分支**和**循环**（搜索后可能还要再次判断）。如果用普通的代码写，你会陷入 `if-else` 的泥潭。

**工作流（Flow）** 正是为此而生——它像一张有向图，你可以把节点当成图中的点，用连线决定执行顺序，甚至根据节点的“返回值”选择不同的路径。

---

## 工作流是什么？

> **工作流（Flow）就像空气吉他里的一首歌谱**：节拍（节点）是固定的，但你可以决定什么时候重复某一段、什么时候跳转到副歌、什么时候结束。

在 PocketFlow 中，`Flow` 是一个特殊的“容器”节点（它本身也是 `Node` 的子类）。你需要指定**起始节点**，然后通过 `>>` 连接节点定义顺序，或者通过 `action` 字符串定义条件分支。

**新手类比**：  
- **节点** = 乐高积木块  
- **工作流** = 把积木块拼成的一个组件  
- **嵌套** = 用组件搭成更大的结构

---

## 关键子概念

### 1. 顺序连接：`node_a >> node_b`

最简单的连接方式：A 执行完后自动执行 B。

```python
node_a >> node_b   # 等价于 node_a.next(node_b)
```

### 2. 条件分支：`node_a - "action" >> node_b`

当 A 的 `post` 方法返回字符串 `"action"` 时，才跳转到 B。如果返回其他值，则走其他分支。

```python
class DecideNode(Node):
    def post(self, shared, prep_res, exec_res):
        # 根据 exec_res 决定动作
        return "search" if needs_search else "answer"

decide = DecideNode()
search = SearchNode()
answer = AnswerNode()

decide - "search" >> search
decide - "answer" >> answer
```

### 3. 循环（自环）

让一个节点执行完后重新回到自己（或之前的节点），实现循环。只需要把目标节点连接到它自己：

```python
chat_node - "continue" >> chat_node  # 无限循环直到返回 None
```

### 4. `Flow` 本身也是一个 `Node`

这意味着你可以把一个 `Flow` 当作普通节点使用，嵌入到另一个 `Flow` 中。我们会在 [第 8 章：流即节点（Flow as Node）](08_流即节点_flow_as_node.md) 详细展开。

---

## 用代码实现问答机器人

让我们逐步构建一个支持条件分支的问答机器人。

### 第一步：编写各个节点

**注意**：每个代码块都不超过 10 行。

```python
from pocketflow import Node

class DecideAction(Node):
    def prep(self, shared):
        return shared["question"]

    def exec(self, question):
        # 简单判断：是否包含 "天气" 等关键词
        return "search" if "天气" in question else "answer"
```

这个节点读取用户问题，判断是否需要搜索，返回动作字符串。

```python
class SearchWeb(Node):
    def exec(self, _):
        return "从网上搜索到的相关信息"
```

为了演示，我们模拟搜索结果。实际中你会调用搜索引擎 API。

```python
class AnswerQuestion(Node):
    def exec(self, data):
        # 使用 shared 中的数据生成答案
        return f"基于问题 '{data}' 的回答"
```

### 第二步：连接节点并创建 Flow

```python
from pocketflow import Flow

decide = DecideAction()
search = SearchWeb()
answer = AnswerQuestion()

# 条件分支
decide - "search" >> search
decide - "answer" >> answer

# 搜索后，让 search 连接到 answer（搜索结果作为上下文）
search >> answer

# 创建 Flow，从 decide 开始
flow = Flow(start=decide)
```

**解释**：  
- `decide` 返回 `"search"` → 走 `search` → 然后自动走 `answer`  
- `decide` 返回 `"answer"` → 跳过 `search`，直接走 `answer`

### 第三步：运行

```python
shared = {"question": "今天天气怎么样？"}
flow.run(shared)
print(shared.get("final_answer", "没有生成答案"))
```

**输出示例**（模拟）：  
```
基于问题 '从网上搜索到的相关信息' 的回答
```

如果问题改为 `"Python 是什么？"`，则输出：  
```
基于问题 'Python 是什么？' 的回答
```

> 💡 注意：我们并没有在节点里显式写 `shared["final_answer"]`，但实际项目中你会在 `post` 里存结果。

---

## 内部机制：调用 Flow 时发生了什么？

当调用 `flow.run(shared)` 时，内部执行以下流程：

```mermaid
sequenceDiagram
    participant User as 用户代码
    participant Flow as Flow 对象
    participant Decide as DecideAction
    participant Search as SearchWeb
    participant Answer as AnswerQuestion
    participant Shared as shared 字典

    User->>Flow: run(shared)
    Flow->>Decide: _run(shared)
    Decide->>Shared: prep → "今天天气怎么样？"
    Decide->>Decide: exec → "search"
    Decide->>Flow: post 返回 action = "search"
    Flow->>Search: 找到后继，_run(shared)
    Search->>Search: exec → 搜索内容
    Search->>Flow: post 返回 action = "default"
    Flow->>Answer: 找到后继（search 的后继），_run(shared)
    Answer->>Answer: exec → 最终回答
    Answer->>Flow: post 返回 action = "default"
    Flow-->>User: 返回最后动作
```

**关键点**：  
- `Flow` 内部用 `_orch` 方法循环：从起始节点开始，每次用 `_run` 执行当前节点，然后根据返回的动作调用 `get_next_node` 获取下一个节点。  
- `get_next_node` 会在当前节点的 `successors` 字典中查找对应动作的后继。如果找不到但存在后继，则默认使用 `"default"` 动作的后继（通过 `>>` 连接默认使用 `"default"` 动作）。

---

## 深入代码：`Flow` 的核心实现

打开 `pocketflow/__init__.py`，让我们看看 `Flow` 的关键方法：

```python
class Flow(BaseNode):
    def __init__(self, start=None):
        super().__init__()
        self.start_node = start   # 存储起始节点

    def get_next_node(self, curr, action):
        # 从当前节点的 successors 字典中查找动作对应的后继
        nxt = curr.successors.get(action or "default")
        if not nxt and curr.successors:
            warnings.warn(f"Flow ends: '{action}' not found in {list(curr.successors)}")
        return nxt
```

**解释**：`successors` 是一个字典，键是动作字符串（如 `"search"`），值是对应的后继节点。通过 `>>` 连接默认将动作设为 `"default"`，通过 `- "action" >>` 指定自定义动作。

```python
class Flow(BaseNode):
    def _orch(self, shared, params=None):
        curr = copy.copy(self.start_node)      # 复制起始节点（避免修改原节点参数）
        p = params or {**self.params}
        last_action = None
        while curr:                             # 循环直到没有后继
            curr.set_params(p)
            last_action = curr._run(shared)    # 执行当前节点，得到动作
            curr = copy.copy(self.get_next_node(curr, last_action))
        return last_action
```

**逐行解释**：  
- `copy.copy`：浅拷贝节点，确保每次循环中节点的 `params` 不互相影响。  
- `while curr`：只要还有后继节点就一直执行。  
- `curr._run(shared)`：调用节点的 `_run` 方法（内部依次调用 `prep`、`_exec`、`post`）。  
- `get_next_node`：根据返回的动作查找后继，如果没有找到则返回 `None`，循环结束。

最后，`Flow` 自己的 `_run` 方法：

```python
class Flow(BaseNode):
    def _run(self, shared):
        p = self.prep(shared)      # Flow 也可以有自己的 prep
        o = self._orch(shared)     # 编排子节点
        return self.post(shared, p, o)  # Flow 也可以有自己的 post
```

**这意味着 Flow 本身也是一个 Node**！它可以有 `prep`、`exec`（内部由 `_orch` 代替）、`post`。因此你可以把 Flow 当作普通节点嵌套使用。

> 🔍 **注意**：`Flow` 的 `exec` 方法实际上被 `_orch` 覆盖了，所以你不需要自己实现 `exec`。但你可以写 `prep` 和 `post` 来对 `shared` 做全局预处理/后处理。

---

## 更多实际例子

### 自循环：聊天机器人

在[第 1 章](01_节点_node.md)的 `ChatNode` 中，我们在 `post` 里返回 `"continue"` 来实现循环。配合 Flow 只需要：

```python
chat = ChatNode()
chat - "continue" >> chat  # 当 post 返回 "continue" 时，重新执行 chat
flow = Flow(start=chat)

shared = {"messages": []}
flow.run(shared)  # 会一直循环直到用户输入 exit
```

### 嵌套 Flow：子流程重用

假设你有一个“写文章”的工作流（生成大纲 → 写内容 → 润色），你想在一个更大的“写报告”工作流中使用它：

```python
article_flow = create_article_flow()  # 返回一个 Flow 对象
report_flow = Flow(start=some_node)
report_node >> article_flow >> another_node  # Flow 可以直接被连接！
```

详见 [第 8 章](08_流即节点_flow_as_node.md)。

---

## 小总结：为什么工作流如此重要？

- ✅ **编排能力**：你可以用图的方式组织多个节点，支持顺序、分支、循环。  
- ✅ **条件跳转**：通过节点的 `post` 返回值，实现灵活的业务逻辑。  
- ✅ **可嵌套**：`Flow` 本身是节点，天然支持组合设计。  
- ✅ **与共享存储无缝配合**：每个节点都访问同一个 `shared`，数据流动清晰。

现在你已经掌握了工作流的核心概念。下一章我们会深入探讨**动作/转换（Action & Transition）**——也就是 `post` 返回的字符串如何影响跳转，以及如何自定义更复杂的分支逻辑。

---

**你已学会：**  
- 用 `>>` 连接节点形成顺序流  
- 用 `node - "action" >> next_node` 实现条件分支  
- 用自环实现循环  
- 理解 `Flow` 内部 `_orch` 的循环调度机制  
- 知道 `Flow` 本身也是 `Node`，可以嵌套

试试用你今天学的知识开发一个简单的智能问答机器人吧！如果你已经准备好，我们下一站见。

👉 [下一章：动作/转换（Action & Transition）](04_动作_转换_action___transition.md)

---

由 [AI Codebase Knowledge Builder](https://github.com/The-Pocket/Tutorial-Codebase-Knowledge) 生成
