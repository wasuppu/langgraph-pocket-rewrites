# 第 1 章：节点（Node）

## 从一个真实场景开始

想象一下，你正在开发一个简单的**智能问答机器人**：用户提一个问题，机器人调用大语言模型（LLM）返回答案，然后显示出来。如果调用 LLM 时网络不稳定失败了，你希望能重试一次；如果重试也失败，就给出一个友好的错误提示。

你会怎么组织这段代码？直接把所有逻辑写在一个函数里？那当问题变成“先生成大纲，再逐段写内容，最后润色”时，函数就会膨胀成意大利面条。我们需要一个**更清晰、可复用、可组合**的构造块。

这个构造块就是 **节点（Node）**。

## 节点是什么？

> **节点就像工厂流水线上的一个工位**。原料（数据）从上一个工位流过来，你在工位上完成三道工序：
> 1. **Prep（准备）** —— 从共享仓库取出原料，整理成你需要的格式。
> 2. **Exec（执行）** —— 完成核心任务（比如调用 LLM、处理数据）。
> 3. **Post（后处理）** —— 把成品存回共享仓库，并决定下一个工位是谁。

如果执行时出了差错，你还可以设置**重试次数**和**等待时间**，甚至调用一个“应急方案”（`exec_fallback`）来补救。

在 PocketFlow 里，节点就是你手中的**乐高积木**。所有复杂的工作流（Flow）都是由一块块积木拼接而成的。

## 节点的三个生命周期阶段

让我们用最简化的代码来理解这三个阶段。下面是一个**最小可用的节点**，它只做一件事：从共享数据中读取问题，调用 LLM，存回答案。

```python
from pocketflow import Node
from utils.call_llm import call_llm

class AnswerNode(Node):
    def prep(self, shared):
        # 从共享数据中取出问题
        return shared["question"]   # → 返回一个字符串

    def exec(self, question):
        # 用问题调用大语言模型
        return call_llm(question)   # → 返回模型的回答字符串

    def post(self, shared, prep_res, exec_res):
        # 把答案存回共享数据
        shared["answer"] = exec_res # exec_res 就是 exec 的返回值
```

**新手解释**：  
- `prep` 从共享字典 `shared` 中读出 `"question"` 键对应的值，返回给 `exec`。  
- `exec` 收到这个值，执行核心任务（这里调用了外部的 `call_llm` 函数），并把结果返回。  
- `post` 拿到前两个阶段的返回值（这里我们只关心 `exec_res`），把它写回 `shared`，供下游节点或用户使用。

> 💡 **类比**：就像在厨房做三明治  
> - **Prep**：从冰箱里拿出面包、火腿、生菜（准备原料）。  
> - **Exec**：把原料组合成一个三明治（核心制作）。  
> - **Post**：把做好的三明治放在餐盘上，再决定是送给客人还是自己吃掉（存入共享，判断下一步）。

## 如何运行一个节点？

节点可以单独运行，也可以作为工作流的一部分。单独运行时，你需要手动传递 `shared` 字典：

```python
# 单独运行节点
node = AnswerNode()
shared = {"question": "什么是 Python？"}
node.run(shared)
print(shared["answer"])  # 输出 LLM 的回答
```

**输出示例**（非真实值）：  
```
Python 是一种高级编程语言，以简洁易读著称……
```

> 注意：如果节点有后继节点，单独运行会发出警告。通常我们把节点放入 `Flow`（工作流）中来调度，下一章会详细介绍。

## 节点内部的“防弹衣”：重试与回退

在实际场景中，调用 API 可能因为网络问题而失败。PocketFlow 的 `Node` 内置了**重试机制**。让我们看看如何设置：

```python
class RobustNode(Node):
    def __init__(self):
        super().__init__(max_retries=3, wait=1)  # 最多重试3次，每次间隔1秒

    def exec(self, data):
        # 可能会失败的操作，比如网络请求
        return call_llm(data)

    def exec_fallback(self, prep_res, exc):
        print(f"所有重试都失败了，异常: {exc}")
        return "默认回复：抱歉，目前无法回答。"
```

**发生了什么？**  
- `max_retries=3`：节点会尝试执行 `exec` 最多 3 次。  
- `wait=1`：每次重试前等待 1 秒。  
- 如果第 3 次仍然失败，**不会抛出异常**，而是调用 `exec_fallback` 方法来提供一个“应急返回”值。  
- 如果你没有重写 `exec_fallback`，默认会重新抛出异常。

> 🧠 **思考**：`exec_fallback` 可以返回任何与正常 `exec` 返回值同类型的对象，下游节点不会察觉到异常发生。这在生产环境中非常有用。

## 内部机制：节点运行时发生了什么？

当调用 `node.run(shared)` 时，内部执行以下流程：

```mermaid
sequenceDiagram
    participant User as 用户代码
    participant Node as 节点对象
    participant Prep as prep()
    participant Exec as exec()
    participant Post as post()
    User->>Node: run(shared)
    Node->>Prep: 调用 prep(shared)
    Prep-->>Node: 返回 prep_res
    Node->>Exec: 调用 _exec(prep_res)
    Note over Exec: 内部循环重试
    Exec-->>Node: 返回 exec_res 或 fallback 结果
    Node->>Post: 调用 post(shared, prep_res, exec_res)
    Post-->>Node: 返回 action (字符串)
    Node-->>User: 返回 action
```

**关键点**：  
1. `_exec` 是内部方法，它负责执行 `exec` 并处理重试逻辑。  
2. 如果重试全部失败，`_exec` 会调用 `exec_fallback` 并返回其结果。  
3. `post` 的返回值（一个字符串）决定了下一步的“动作”，用于 `Flow` 中跳转到不同的后继节点（本章不展开）。

## 看看源码：`Node` 类的实现

让我们从 `pocketflow/__init__.py` 中摘取最核心的部分（注意：代码块不超过 10 行，我们分段展示）：

```python
class Node(BaseNode):
    def __init__(self, max_retries=1, wait=0):
        super().__init__()
        self.max_retries, self.wait = max_retries, wait

    def exec_fallback(self, prep_res, exc):
        raise exc  # 默认行为：重新抛出异常
```

这里只存储了重试次数和等待时间。重试逻辑在 `_exec` 中实现：

```python
    def _exec(self, prep_res):
        for self.cur_retry in range(self.max_retries):
            try:
                return self.exec(prep_res)
            except Exception as e:
                if self.cur_retry == self.max_retries - 1:
                    return self.exec_fallback(prep_res, e)
                if self.wait > 0:
                    time.sleep(self.wait)
```

**逐行解释**：  
- 循环 `range(self.max_retries)` 次。  
- 每次尝试执行 `self.exec(prep_res)`。  
- 如果成功，直接返回结果。  
- 如果抛出异常，判断是否最后一次重试：  
  - 是最后一遍 → 调用 `exec_fallback` 并返回它的结果。  
  - 不是最后一遍 → 如果 `wait > 0` 就阻塞等待，然后继续循环。

> 🔍 **注意**：`self.cur_retry` 是一个实例变量，在执行过程中可以被 `exec` 方法访问（如果你需要知道当前是第几次重试的话）。但在新手阶段，你不需要关心它。

最后，`run` 方法来自父类 `BaseNode`（也很简单）：

```python
    def run(self, shared): 
        p = self.prep(shared)
        e = self._exec(p)
        return self.post(shared, p, e)
```

就是依次调用 `prep` -> `_exec` -> `post`。

## 一个完整的例子：ChatNode（聊天节点）

本章开头提到的聊天机器人，就是用节点实现的。让我们看看它的核心结构（来自 `cookbook/pocketflow-chat/main.py`）：

```python
class ChatNode(Node):
    def prep(self, shared):
        if "messages" not in shared:
            shared["messages"] = []
        user_input = input("\nYou: ")
        if user_input.lower() == 'exit':
            return None  # 返回 None 表示结束对话
        shared["messages"].append({"role": "user", "content": user_input})
        return shared["messages"]

    def exec(self, messages):
        if messages is None:
            return None
        return call_llm(messages)  # 调用 LLM

    def post(self, shared, prep_res, exec_res):
        if prep_res is None or exec_res is None:
            print("\nGoodbye!")
            return None  # 返回 None 让 flow 结束
        print(f"\nAssistant: {exec_res}")
        shared["messages"].append({"role": "assistant", "content": exec_res})
        return "continue"  # 返回动作名，让 flow 继续循环
```

**要点**：  
- `prep` 不仅从共享中读取数据，还负责交互（获取用户输入）。  
- 当用户输入 "exit" 时，`prep` 返回 `None`，导致 `exec` 也返回 `None`，`post` 检测到后返回 `None`，结束整个流程。  
- 正常对话时，`post` 返回字符串 `"continue"`，这个字符串用于后续在 `Flow` 中实现自循环（下一章会看到 `chat_node - "continue" >> chat_node` 的写法）。

## 小总结：为什么节点是构建一切的基础？

- ✅ **分工明确**：Prepare → Execute → Post，每个阶段职责清晰。  
- ✅ **可重试、可回退**：内置防御机制，让应用更健壮。  
- ✅ **可组合**：多个节点可以像积木一样拼成工作流（Flow）。  
- ✅ **可复用**：写好的节点可以在不同项目里直接使用。

你可能会想：“那多个节点之间如何共享数据？如何编排执行顺序？” 别急，下一章我们就会介绍**共享存储（Shared Store）**，它是节点之间传递数据的 “传送带”。第三章的**工作流（Flow）** 则负责像工段长一样调度各个节点。

---

**你已学会：**  
- 节点的三大生命周期方法：`prep`, `exec`, `post`。  
- 如何设置重试次数和等待时间。  
- 如何用 `exec_fallback` 优雅处理失败。  
- 节点内部 `_exec` 的执行流程。

现在，去找几个问题练练手吧！如果你已经准备好，我们下一站见。

👉 [下一章：共享存储（Shared Store）](02_共享存储_shared_store.md)

---

由 [AI Codebase Knowledge Builder](https://github.com/The-Pocket/Tutorial-Codebase-Knowledge) 生成
