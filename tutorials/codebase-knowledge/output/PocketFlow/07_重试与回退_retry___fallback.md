# 第 7 章：重试与回退（Retry & Fallback）

上一章我们学习了**异步执行（Async）**——如何用 `AsyncNode` 和 `AsyncParallelBatchNode` 让 I/O 任务并发执行，大幅提升吞吐量。但异步并没能解决另一个很现实的问题：**如果 API 调用本身不稳定，偶尔会失败怎么办？**

哪怕你用了并行，单个请求仍然可能因网络抖动、服务器限流或临时故障而抛出异常。如果没有任何保护措施，哪怕只有一个请求失败，整个流程就可能崩溃。

这正是本章要解决的问题——让你的节点穿上“防弹衣”：**自动重试 + 优雅回退**。

---

## 从一个真实场景开始

想象你正在开发一个**智能问答机器人**，用户问一个问题，节点调用大语言模型（LLM）返回答案。LLM 的 API 偶尔会因流量过高返回 503 错误，或者超时。如果你直接调用，一旦出错用户就会看到一个冷冰冰的 `Exception` 信息。

怎么办？最直接的想法是：**如果失败了，就自动再试一次；如果试了好几次都失败，就给用户一个友好的默认回答，而不是崩溃。**

Node 内置的重试与回退机制让你可以轻松实现这个方案。你只需要设置 `max_retries` 和 `wait`，当 `exec` 抛出异常时，框架会自动重试；如果重试全部失败，会调用 `exec_fallback` 返回一个默认值。这就像自动售货机——出货失败时先自动重新操作几次，如果还不行就退钱或显示“请联系客服”。

---

## 重试与回退是什么？

> **重试（Retry）**：当节点的 `exec` 抛出异常时，不立刻报错，而是自动再次调用 `exec`，最多重试 `max_retries` 次，每次间隔 `wait` 秒。  
> **回退（Fallback）**：所有重试都失败后，调用 `exec_fallback` 方法返回一个“应急值”，避免程序崩溃。

**新手类比**：  
- 你往自动售货机里投了一枚硬币，按了可乐按钮。  
- 机器“咔嗒”一声没出货（失败）。  
- 你**重试**：再按一次按钮（机器内部再试一次）。  
- 按了三次还是没动静 -> **回退**：机器弹出“请联系客服”的纸条（返回默认值）。  

在 PocketFlow 里，节点就是这台售货机，你只需要告诉它“最多试几次”和“如果还不行给我个什么结果”。

---

## 拆解关键子概念

### 1. `max_retries` 和 `wait`

在创建节点时设置：

```python
class MyNode(Node):
    def __init__(self):
        super().__init__(max_retries=3, wait=1)  # 最多重试3次，每次间隔1秒
```

- `max_retries`：**包括第一次执行**的总尝试次数。默认是 1（即不重试）。  
- `wait`：每次重试前等待的秒数（可以是小数）。默认是 0（立即重试）。

**注意**：`exec` 本身执行一次算一次“尝试”。如果 `max_retries=3`，则第一次执行 + 两次重试 = 共最多 3 次。

### 2. `exec_fallback`——最后的保险

一旦所有重试都失败，框架不会抛出异常，而是调用这个方法：

```python
def exec_fallback(self, prep_res, exc):
    print(f"所有重试都失败了: {exc}")
    return "抱歉，我暂时无法回答，请稍后再试。"
```

- `prep_res`：`prep` 方法的返回值（你可以在回退中使用它）。  
- `exc`：最后一次抛出的异常对象。  
- 返回值类型应该与正常 `exec` 的返回值类型相同，这样下游节点无需感知异常。

如果你不重写 `exec_fallback`，默认行为是重新抛出异常（即与不设置任何重试时一样）。

### 3. 重试过程的“可感知变量”

在 `exec` 方法内部，你可以通过 `self.cur_retry` 知道当前是第几次尝试（从 0 开始）。这在调试或渐进式策略中很有用，但新手阶段通常不需要关心。

---

## 用代码实现智能问答机器人

让我们用重试与回退来保护我们的 LLM 调用。

### 第一步：定义带重试的节点

```python
from pocketflow import Node
from utils.call_llm import call_llm  # 可能会抛出异常

class RobustChatNode(Node):
    def __init__(self):
        super().__init__(max_retries=3, wait=2)  # 最多3次，每次间隔2秒

    def prep(self, shared):
        return shared["question"]
```

`prep` 简单返回问题。重试和回退的魔法在 `exec` 和 `exec_fallback` 里。

```python
    def exec(self, question):
        # 如果 call_llm 抛出异常，框架会自动重试
        return call_llm(question)

    def exec_fallback(self, prep_res, exc):
        print(f"⚠️ LLM 调用失败，异常：{exc}")
        return "系统正忙，请稍后重试。"
```

**解释**：  
- `exec` 只是调用 `call_llm`——这可能会因网络问题抛出 `ConnectionError` 等异常。  
- `exec_fallback` 返回一个友好的默认回答。

```python
    def post(self, shared, prep_res, exec_res):
        shared["answer"] = exec_res
        return "default"
```

`post` 把最终结果存入共享存储。

### 第二步：创建并运行工作流

```python
from pocketflow import Flow

node = RobustChatNode()
flow = Flow(start=node)

shared = {"question": "什么是 Python？"}
flow.run(shared)
print(shared["answer"])
```

**正常情况输出**（LLM 一次成功）：  
```
Python 是一种高级编程语言……
```

**若第一次失败，重试成功**（控制台有重试日志，最终正常输出答案）。

**若全部失败**（例如 API 彻底不可用），输出：  
```
系统正忙，请稍后重试。
```

> 💡 **注意**：重试是透明的，下游节点通过 `shared["answer"]` 拿到值，完全不知道背后发生了重试和 fallback。

---

## 内部机制：当 `exec` 抛出异常时

让我们用时序图看看重试过程：

```mermaid
sequenceDiagram
    participant Flow as Flow
    participant Node as RobustChatNode
    participant LLM as LLM API

    Flow->>Node: _run(shared)
    Node->>Node: prep → "什么是 Python？"
    Node->>Node: _exec("什么是 Python？")
    Node->>LLM: 第一次 call_llm
    LLM-->>Node: ❌ 连接超时异常
    Note over Node: cur_retry=0，不是最后一次
    Node->>Node: wait 2秒
    Node->>LLM: 第二次 call_llm
    LLM-->>Node: ❌ 服务器内部错误
    Note over Node: cur_retry=1，不是最后一次
    Node->>Node: wait 2秒
    Node->>LLM: 第三次 call_llm
    LLM-->>Node: ✅ 成功返回答案
    Node->>Node: 返回答案
    Node->>Node: post → 存入shared
    Node-->>Flow: 返回动作
```

如果第三次也失败，时序图最后一步会是：

```mermaid
sequenceDiagram
    participant Node as RobustChatNode
    participant LLM as LLM API
    Node->>LLM: 第三次 call_llm
    LLM-->>Node: ❌ 异常
    Note over Node: cur_retry=2，是最后一次
    Node->>Node: 调用 exec_fallback(prep_res, exc)
    Note over Node: 返回默认字符串
    Node->>Node: post（拿到默认值）
```

**关键点**：  
- 重试循环完全在 `_exec` 内部完成。  
- `exec_fallback` 返回的值像正常结果一样进入 `post`。  
- 用户代码（以及下游节点）根本不知道异常发生了。

---

## 深入代码：PocketFlow 中的重试实现

打开 `pocketflow/__init__.py`，看看 `Node` 类的相关代码（我们已经在前几章见过部分，这里聚焦重试）。

### `Node.__init__` 和 `exec_fallback`

```python
class Node(BaseNode):
    def __init__(self, max_retries=1, wait=0):
        super().__init__()
        self.max_retries, self.wait = max_retries, wait

    def exec_fallback(self, prep_res, exc):
        raise exc  # 默认：重新抛出异常
```

**解释**：  
- `__init__` 保存重试次数和等待时间。  
- `exec_fallback` 默认直接抛出异常，这样如果你不重写它，重试全部失败后异常会向上传播到 `_exec` 之外，最终导致 `run` 抛出异常（传统错误处理方式）。

### `_exec`——重试循环的核心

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
1. `for self.cur_retry in range(self.max_retries)`：循环 `max_retries` 次，`self.cur_retry` 从0开始。  
2. `try: return self.exec(prep_res)`：尝试执行你的 `exec` 方法。  
3. `except Exception as e`：如果抛出异常：  
   - 如果 `cur_retry` 是最后一次（`max_retries - 1`），调用 `exec_fallback` 并返回其结果。  
   - 否则，如果 `wait > 0` 就 `time.sleep(self.wait)`，然后继续下一次循环。  
4. 如果某次 `exec` 成功，函数直接返回，循环结束。

> 🔍 **注意**：如果 `max_retries=1`，则循环只执行一次，失败后直接调用 `exec_fallback`。所以重试次数= `max_retries - 1`。

### 与其他节点类型的关系

- **`AsyncNode`** 也有同样的 `_exec`，但使用 `await asyncio.sleep(self.wait)` 避免阻塞事件循环。  
- **`BatchNode`** 和 **`AsyncParallelBatchNode`** 的 `_exec` 会针对每个元素调用父类的 `_exec`（包含重试逻辑），所以每个元素独立重试。

---

## 实际场景：给 LLM 调用加上重试和回退

让我们看一个更完整的例子——来自 `cookbook/pocketflow-node/flow.py` 的摘要：

```python
class Summarize(Node):
    def __init__(self):
        super().__init__(max_retries=3, wait=1)

    def exec(self, prep_res):
        if not prep_res:
            return "Empty text"
        summary = call_llm(prompt)  # may fail
        return summary

    def exec_fallback(self, prep_res, exc):
        return "There was an error processing your request."
```

**解释**：这个 `Summarize` 节点在对文本进行摘要时，如果 LLM 调用失败，最多重试 3 次，最后返回一个默认错误信息。

---

## 回退策略的更多玩法

除了返回固定字符串，`exec_fallback` 还可以做更聪明的事：

### 1. 返回缓存结果

```python
def exec_fallback(self, prep_res, exc):
    # 从缓存中获取上一次的成功结果
    return self.cache.get("last_success", "默认回复")
```

### 2. 使用不同的模型或API

```python
def exec_fallback(self, prep_res, exc):
    # 切换到一个更稳定的备用模型
    return call_llm_fallback(prep_res)
```

### 3. 记录错误并重试流程

```python
def exec_fallback(self, prep_res, exc):
    logger.error(f"LLM failed after {self.max_retries} attempts: {exc}")
    # 可以返回 None，让 post 检测到后终止流程或跳转
    return None
```

**注意**：`exec_fallback` 的返回值会进入 `post`，所以在 `post` 中你可以根据值做进一步决策。

---

## 小总结：为什么重试与回退必不可少？

- ✅ **提升鲁棒性**：瞬时的网络波动不会导致整个应用崩溃。  
- ✅ **用户体验更好**：用默认回复代替异常信息。  
- ✅ **开发成本极低**：只需要设置参数和写一个简单的方法。  
- ✅ **与其他机制无缝集成**：批处理中每个元素独立重试，异步节点也可以异步等待重试。  

现在你已经掌握了“防弹衣”的穿法。下一章我们将学习**流即节点（Flow as Node）**——如何把整个工作流当作一个节点使用，构建出更复杂的嵌套结构。

---

**你已学会：**  
- 用 `max_retries` 和 `wait` 设置重试参数。  
- 用 `exec_fallback` 提供备用返回值。  
- 理解内部 `_exec` 的重试循环逻辑。  
- 知道重试与回退在批处理和异步场景中同样生效。  

试试给你的上一个项目中的关键节点加上重试保护吧！如果你已经准备好，我们下一站见。

👉 [下一章：流即节点（Flow as Node）](08_流即节点_flow_as_node.md)

---

由 [AI Codebase Knowledge Builder](https://github.com/The-Pocket/Tutorial-Codebase-Knowledge) 生成
