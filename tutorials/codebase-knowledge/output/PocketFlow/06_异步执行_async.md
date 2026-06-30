# 第 6 章：异步执行（Async）

上一章我们学习了**批处理（Batch）**——如何用一个节点处理一组数据，或者在 `BatchFlow` 中为每组参数重复运行整个工作流。批处理虽然能批量干活，但它是**顺序执行**的：对 `prep` 返回的列表，一个元素接一个元素地处理。如果每个元素都要调用一次 LLM（耗时 2 秒），处理 8 种语言就要等 16 秒。**能不能让这些 LLM 调用同时进行呢？**

就像厨房里有 8 个厨师，每个人负责翻译一种语言，那么 8 种语言就能同时出锅——这就是**异步执行**要解决的问题。

---

## 从一个真实场景开始

假设你要把一份英文 README 文件翻译成 **8 种语言**（中文、西班牙语、日语、德语……）。每个翻译请求需要调用大模型，平均耗时 2 秒。如果顺序执行，总共需要 **16 秒**。如果让 8 个请求同时发送到 LLM 服务器，理论上只需要 **2 秒**（假设服务器能并行处理）。

这就是**异步和并行**的价值——特别是对于 I/O 密集型任务（网络请求、文件读写、数据库查询），异步能让你的程序像“八爪鱼”一样同时伸向多个目标，而不是像“排队买票”一样一个一个来。

---

## 异步执行（Async）是什么？

> **异步（Async）是一种编程模式，让节点在等待 I/O 操作（如网络请求）时，不阻塞其他节点执行。**  
> `AsyncNode` 是 `Node` 的异步版本，用 `prep_async`、`exec_async`、`post_async` 代替同步方法。  
> `AsyncParallelBatchNode` 则更进一步：它对 `exec` 的调用自动使用 `asyncio.gather`，同时并发执行所有元素。

**新手类比**：  
- **同步（Sync）** = 你在餐厅点餐，服务员一个接一个地服务客人，你只能等前面的人点完。  
- **异步（Async）** = 服务员同时服务多个客人：你报完菜名，服务员就去下单，同时继续接待下一位客人。  
- **并行（Parallel）** = 多个服务员同时服务多个客人。  

在 PocketFlow 中，`AsyncParallelBatchNode` 就相当于“多个服务员同时工作”——每个元素的任务同时启动，一起完成。

---

## 拆解关键子概念

### 1. `AsyncNode`——异步版本的普通节点

与 `Node` 几乎一样，但生命周期方法全部变成 `async def`：
- `prep_async(shared)` → 返回数据（通常 await 一些操作，如异步读取文件）
- `exec_async(prep_res)` → 核心异步操作（如 `await call_llm_async(...)`）
- `post_async(shared, prep_res, exec_res)` → 处理结果，返回动作

此外，还有 `exec_fallback_async` 处理重试失败。

**使用方式**：用 `await node.run_async(shared)` 运行，而不是 `node.run(shared)`。

### 2. `AsyncBatchNode`——异步顺序批处理

继承自 `AsyncNode` + `BatchNode`。  
`exec` 仍然是顺序执行的，但每个 `exec` 内部可以是异步的（适合每个元素本身需要等待 I/O 的情况）。

**注意**：虽然每个 `exec` 是异步，但它们仍然是“一个接一个”执行的。要真正并行，用下面的 `AsyncParallelBatchNode`。

### 3. `AsyncParallelBatchNode`——异步并行批处理

这是**本章的主角**。  
它重写了 `_exec` 方法：对 `prep` 返回的列表，不是用 for 循环，而是用 `asyncio.gather` 同时启动所有元素的 `exec`。

**效果**：如果列表有 8 个元素，每个元素调用 LLM 耗时 2 秒，那么总耗时 ≈ 2 秒（不是 16 秒），前提是 LLM 服务器能处理并发请求。

### 4. `AsyncFlow`——异步工作流

`AsyncFlow` 继承自 `Flow` + `AsyncNode`，内部使用 `_orch_async` 方法异步编排子节点。  

你可以用 `flow.run_async(shared)` 启动整个异步工作流。工作流中的节点可以是异步的也可以是同步的（`_orch_async` 会自动检测并正确调用）。

### 5. `AsyncBatchFlow` 和 `AsyncParallelBatchFlow`

- `AsyncBatchFlow`：异步版本的 `BatchFlow`，顺序执行每个参数组的子流程（每组流程内部可能是异步的）。
- `AsyncParallelBatchFlow`：同时启动所有参数组的子流程（并行执行多组流程）。

---

## 用代码实现并行翻译场景

让我们用 `AsyncParallelBatchNode` 解决 8 语言翻译问题。

### 第一步：定义并行翻译节点

```python
from pocketflow import AsyncParallelBatchNode, AsyncFlow
from utils import call_llm_async  # 异步版本

class TranslateNode(AsyncParallelBatchNode):
    async def prep_async(self, shared):
        text = shared["text"]
        languages = shared["languages"]
        return [(text, lang) for lang in languages]
```

`prep_async` 返回一个 8 元素列表，每个元素是一对 `(文本, 语言)`。

```python
    async def exec_async(self, pair):
        text, lang = pair
        prompt = f"翻译成{lang}：\n{text}"
        result = await call_llm_async(prompt)
        return {"lang": lang, "translation": result}
```

`exec_async` 是一个 `async` 函数，内部 `await` 异步 LLM 调用。框架会自动**同时启动 8 个**这样的调用。

```python
    async def post_async(self, shared, prep_res, exec_res_list):
        translations = {}
        for result in exec_res_list:
            translations[result["lang"]] = result["translation"]
        shared["translations"] = translations
        return "default"
```

`post_async` 收到 `exec_res_list`（列表长度=8，元素顺序可能与 `prep` 顺序不同，但内容正确），整合存入 `shared`。

### 第二步：创建并运行异步工作流

```python
# 创建工作流
node = TranslateNode(max_retries=3)
flow = AsyncFlow(start=node)

shared = {
    "text": "Hello World!",
    "languages": ["中文", "西班牙语", "日语", "德语", "俄语", "葡萄牙语", "法语", "韩语"]
}

# 异步运行
import asyncio
await flow.run_async(shared)

print(shared["translations"])
```

**输出示例**（耗时大幅减少）：  
```
{
  "中文": "你好世界！",
  "西班牙语": "¡Hola Mundo!",
  "日语": "こんにちは世界！",
  ...
}
```

> 💡 **提醒**：`run_async` 必须在 `async` 函数中调用，或者用 `asyncio.run(...)` 包装。

---

## 内部机制：`AsyncParallelBatchNode` 如何并行？

当调用 `flow.run_async(shared)` 时，内部发生了这些事：

```mermaid
sequenceDiagram
    participant User as 用户代码
    participant Flow as AsyncFlow
    participant Node as TranslateNode
    participant LLM as LLM服务器们

    User->>Flow: await run_async(shared)
    Flow->>Node: _run_async(shared)
    Node->>Node: await prep_async → 8个任务
    Node->>Node: _exec(任务列表)
    Note over Node: 用 asyncio.gather 同时启动
    par 并行
        Node->>LLM: 请求翻译中文
        Node->>LLM: 请求翻译西班牙语
        Node->>LLM: 请求翻译日语
        Node->>LLM: ...
    end
    LLM-->>Node: 8个翻译结果几乎同时返回
    Node->>Node: 所有结果汇总到列表
    Node->>Node: await post_async → 存入shared
    Node-->>Flow: 返回动作
    Flow-->>User: 完成
```

**关键点**：  
- `_exec` 不是用 for 循环，而是 `asyncio.gather`。  
- `asyncio.gather` 会并发执行所有的 `exec_async` 协程，并等待全部完成。  
- 所以总耗时 ≈ 最慢的那个元素的时间，而不是所有元素时间之和。

---

## 深入代码：PocketFlow 中的异步实现

从 `pocketflow/__init__.py` 中摘取核心代码，理解它是怎么做到的。

### `AsyncNode` 的基础结构

```python
class AsyncNode(Node):
    async def prep_async(self, shared): pass
    async def exec_async(self, prep_res): pass
    async def exec_fallback_async(self, prep_res, exc): raise exc
    async def post_async(self, shared, prep_res, exec_res): pass

    async def _exec(self, prep_res): 
        for self.cur_retry in range(self.max_retries):
            try:
                return await self.exec_async(prep_res)
            except Exception as e:
                if self.cur_retry == self.max_retries - 1:
                    return await self.exec_fallback_async(prep_res, e)
                if self.wait > 0:
                    await asyncio.sleep(self.wait)
```

**解释**：  
- `_exec` 变成了 `async def`，内部用 `await` 调用 `exec_async`。  
- 重试逻辑与同步版本一致，但等待用 `asyncio.sleep` 避免阻塞事件循环。  
- 还有 `run_async` 和 `_run_async` 方法（源码中已提供），它们负责串起 `prep_async` → `_exec` → `post_async`。

### `AsyncParallelBatchNode` 的核心——`_exec` 重写

```python
class AsyncParallelBatchNode(AsyncNode, BatchNode):
    async def _exec(self, items):
        return await asyncio.gather(
            *(super(AsyncParallelBatchNode, self)._exec(i) for i in items)
        )
```

**一行搞定并行**：  
1. `super(AsyncParallelBatchNode, self)._exec(i)` 对每个 `i` 调用父类 `AsyncNode` 的 `_exec`，这个父类 `_exec` 包含重试逻辑，并返回一个协程对象（`async def` 返回的是 awaitable）。  
2. `asyncio.gather(*协程列表)` 并发运行所有协程，并等待全部完成。  
3. 返回一个列表，顺序对应输入的 `items` 顺序（gather 保证顺序）。

> 🎉 **这就是并行执行的全部魔法**！你只需要继承 `AsyncParallelBatchNode`，一切自动并行。

### `AsyncFlow` 的编排

```python
class AsyncFlow(Flow, AsyncNode):
    async def _orch_async(self, shared, params=None):
        curr, p, last_action = copy.copy(self.start_node), (params or {**self.params}), None
        while curr:
            curr.set_params(p)
            # 判断节点是否是异步节点
            if isinstance(curr, AsyncNode):
                last_action = await curr._run_async(shared)
            else:
                last_action = curr._run(shared)
            curr = copy.copy(self.get_next_node(curr, last_action))
        return last_action
```

**解释**：  
- `_orch_async` 是 `Flow._orch` 的异步版本。  
- 它判断当前节点是否为 `AsyncNode` 的实例：如果是，就用 `await curr._run_async(shared)` 运行；如果是同步节点，就用同步 `_run`。  
- 这样你可以在同一个工作流中混合异步和同步节点。

---

## 更多异步节点类型

### 1. `AsyncBatchNode`——异步顺序批处理

如果你希望每个元素**异步**但**不并行**（比如需要对同一资源的顺序访问），可以用它：

```python
class SequentialTranslator(AsyncBatchNode):
    async def exec_async(self, pair):
        text, lang = pair
        return await call_llm_async(f"翻译成{lang}：{text}")
```

它会顺序执行每个元素的 `exec_async`，但因为是异步，不会阻塞事件循环（其他协程可以运行）。并行度取决于你是否在顶层用了 `gather`。

### 2. `AsyncParallelBatchFlow`——并行运行多个子流程

如果你有多个独立的子流程需要同时运行，比如对两个不同的数据集分别做分析，可以用它：

```python
class ParallelAnalysisFlow(AsyncParallelBatchFlow):
    async def prep_async(self, shared):
        return [{"dataset": "A"}, {"dataset": "B"}]
```

它会为每个参数组启动一个独立的子流程运行实例，所有实例**并发执行**。

---

## 实际性能对比

写个简单的测试对比：

| 方式 | 节点类型 | 耗时（8个翻译任务，每个2秒） |
|------|----------|------------------------------|
| 顺序 | `BatchNode` | ~16 秒 |
| 异步顺序 | `AsyncBatchNode` | ~16 秒（但主线程不阻塞） |
| **并行异步** | **`AsyncParallelBatchNode`** | **~2 秒** |

> ⚠️ 实际收益取决于 I/O 瓶颈和服务器并发能力。如果你的 LLM 接口限速（比如每秒只能处理 2 个请求），并行反而可能触发限流。

---

## 小总结：为什么异步执行如此强大？

- ✅ **显著提速**：让 I/O 密集型任务（LLM 调用、网络请求）并发执行，吞吐量提升数倍。  
- ✅ **不阻塞主线程**：异步节点执行期间，事件循环可以处理其他任务（如 UI 响应、日志）。  
- ✅ **简单易用**：只需改三个方法名（加 `_async` 后缀），框架自动处理并发。  
- ✅ **混合兼容**：异步工作流中可以嵌入同步节点，反之亦然。  
- ✅ **多种粒度**：从单节点并行（`AsyncParallelBatchNode`）到整流程并行（`AsyncParallelBatchFlow`）。

现在你已经掌握了异步和并行的核心技巧。下一章我们将学习**重试与回退（Retry & Fallback）**——当节点执行失败时，如何自动重试，甚至在所有重试都失败时优雅地回退到一个备用方案。

---

**你已学会：**  
- `AsyncNode` 的异步生命周期方法：`prep_async`, `exec_async`, `post_async`。  
- `AsyncParallelBatchNode` 如何用 `asyncio.gather` 实现并行批处理。  
- `AsyncFlow` 如何编排混合节点。  
- 内部实现：`_exec` 重写为 `async def`，用 `asyncio.gather` 并发启动。  
- 性能对比：顺序 vs 并行，理解 I/O 密集型场景的巨大收益。

试试用你今天学的知识，把你的翻译脚本改成并行版本，看看速度提升了多少！如果你已经准备好，我们下一站见。

👉 [下一章：重试与回退（Retry & Fallback）](07_重试与回退_retry___fallback.md)

---

由 [AI Codebase Knowledge Builder](https://github.com/The-Pocket/Tutorial-Codebase-Knowledge) 生成
