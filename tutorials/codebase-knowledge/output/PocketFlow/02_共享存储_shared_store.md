# 第 2 章：共享存储（Shared Store）

上一章我们认识了 **节点（Node）**——每个节点就像工厂流水线上的一个工位，完成准备、执行、后处理三个工序。但有一个问题：**多个工位之间怎么传递物料？** 一个节点处理完的数据，如何交给下一个节点？直接让节点调用节点？那会变成复杂的网状耦合。

这正是 **共享存储（Shared Store）** 要解决的问题。

## 从一个真实场景开始

假设你要搭建一个简单的 **文本处理流水线**：  
1. 把用户输入的文本转成大写  
2. 然后在末尾加上一个感叹号  
3. 最后打印出来

你可以写两个节点：`UpperNode` 负责大写，`ExclaimNode` 负责加感叹号。它们之间需要共享数据——`UpperNode` 处理完的结果要能交给 `ExclaimNode`。  
如果没有共享存储，你也许会让 `UpperNode` 返回结果，然后手动传给 `ExclaimNode`。但节点多了以后，这种手动传递会让代码变得脆弱。  
**共享存储**就像在厨房里放了一张公共台面——厨师 A（节点）把切好的菜放在台面上，厨师 B（节点）直接从台面上取走使用。谁都不用知道对方是谁，只要台面上有标签就行。

## 共享存储是什么？

> **共享存储就是一个 Python 字典 `shared`**。  
> 每个节点都可以从这个字典里读数据（通过 `prep`），也可以往字典里写数据（通过 `post`）。  
> 整个工作流（`Flow`）运行时会把这个字典传递给每一个节点，让所有节点共享同一块“黑板”。

```
                  ┌─────────────────────┐
                  │   shared 字典        │
                  │  { "text": "hello" }  │
                  └─────────┬───────────┘
                            │
          ┌─────────────────┼─────────────────┐
          │                 │                 │
    UpperNode          ExclaimNode      另一个节点...
  (读"text",写大写)   (读大写,加感叹号)   (读/写其他键)
```

核心操作只有两个：  
- **读（Read）**：在 `prep` 中 `return shared["key"]`  
- **写（Write）**：在 `post` 中 `shared["key"] = value`

**新手类比**：就像你在白板上写一个待办事项列表，第一个同事做完后擦掉它并写上完成结果，第二个同事看到结果后继续下一步。白板就是 `shared`，大家只关注自己的那部分，不需要知道其他人具体怎么操作。

## 拆解关键子概念

### 1. `shared` 的创建

`shared` 是一个普通的 Python 字典，由你在调用 `Flow.run(shared)` 时传入。

```python
shared = {"text": "hello world"}  # 你手动创建
flow.run(shared)                  # 传入工作流
```

> 你可以在里面放任何你想共享的数据：字符串、列表、字典，甚至模型对象。

### 2. `prep` 从 `shared` 取数据

节点的 `prep` 方法接收 `shared` 字典，并返回需要传给 `exec` 的数据。

```python
class UpperNode(Node):
    def prep(self, shared):
        return shared["text"]   # 读取出原始文本
```

### 3. `post` 把数据写回 `shared`

节点的 `post` 方法接收 `shared` 字典和之前的返回值，然后在里面存放新结果。

```python
class UpperNode(Node):
    def post(self, shared, prep_res, exec_res):
        shared["text"] = exec_res  # 把大写后的文本写回
```

### 4. 节点之间不直接通信，只通过 `shared` 间接交流

这就实现了**解耦**：你完全可以交换节点的顺序，或者插入新节点，只要它们读写相同的键名即可。

## 用代码实现我们的文本处理场景

让我们写出两个节点，并运行它们。注意每个代码块不超过 10 行。

### 第一步：编写 `UpperNode`

```python
from pocketflow import Node

class UpperNode(Node):
    def prep(self, shared):
        return shared["text"]           # 读：取原始文本

    def exec(self, text):
        return text.upper()             # 执：转大写

    def post(self, shared, prep_res, exec_res):
        shared["text"] = exec_res       # 写：存回大写文本
```

**解释**：  
- `prep` 从 `shared` 拿到 `"text"` 键的值（如 `"hello world"`）  
- `exec` 将其转为大写 (`"HELLO WORLD"`)  
- `post` 把结果写回 `shared["text"]`，覆盖原来的值

### 第二步：编写 `ExclaimNode`

```python
class ExclaimNode(Node):
    def prep(self, shared):
        return shared["text"]           # 读：取大写后的文本

    def exec(self, text):
        return text + "!"               # 执：加感叹号

    def post(self, shared, prep_res, exec_res):
        shared["text"] = exec_res       # 写：存回最终结果
```

**解释**：它做的事和 `UpperNode` 类似，只是执行逻辑不同。注意它读取的键也是 `"text"`，但此时 `shared["text"]` 已经是 `"HELLO WORLD"` 了。

### 第三步：用 `Flow` 连接节点，并运行

```python
from pocketflow import Flow

# 创建节点
upper = UpperNode()
exclaim = ExclaimNode()

# 连接：upper 完成后自动执行 exclaim
upper.next(exclaim)          # 等价于 upper >> exclaim

# 创建工作流，从 upper 开始
flow = Flow(start=upper)

# 准备共享存储
shared = {"text": "hello world"}

# 运行！
flow.run(shared)

# 查看结果
print(shared["text"])        # 输出: HELLO WORLD!
```

**输出**：  
```
HELLO WORLD!
```

**发生了什么？**  
1. `UpperNode` 的 `prep` 从 `shared` 读取 `"hello world"`  
2. `exec` 转为 `"HELLO WORLD"`  
3. `post` 写回 `shared["text"]`  
4. `Flow` 自动找到后继节点 `ExclaimNode`  
5. `ExclaimNode` 的 `prep` 从 `shared` 读取 `"HELLO WORLD"`  
6. `exec` 加上 `"!"` 变成 `"HELLO WORLD!"`  
7. `post` 写回 `shared["text"]`  
8. 最终打印 `"HELLO WORLD!"`

> 💡 注意：这里我们没有显式地把结果从一个节点传给另一个节点——靠的就是 `shared` 字典这个“公共黑板”。

## 内部机制：调用时发生了什么？

让我们用一张简单的时序图看看 `Flow.run(shared)` 内部如何运转：

```mermaid
sequenceDiagram
    participant User as 用户代码
    participant Flow as Flow
    participant Upper as UpperNode
    participant Exclaim as ExclaimNode
    participant Shared as shared字典

    User->>Flow: run(shared)
    Flow->>Upper: _run(shared)
    Upper->>Shared: prep(shared) → "hello world"
    Upper->>Upper: exec("hello world") → "HELLO WORLD"
    Upper->>Shared: post(shared, ..., "HELLO WORLD") → 写入shared["text"]
    Upper-->>Flow: 返回action
    Flow->>Exclaim: 找到后继，调用_run(shared)
    Exclaim->>Shared: prep(shared) → "HELLO WORLD"
    Exclaim->>Exclaim: exec("HELLO WORLD") → "HELLO WORLD!"
    Exclaim->>Shared: post(shared, ..., "HELLO WORLD!") → 写入shared["text"]
    Exclaim-->>Flow: 返回action
    Flow-->>User: 返回最终action
```

**关键点**：  
- `Flow` 内部会遍历节点链，依次调用每个节点的 `_run(shared)`。  
- 每个节点内部通过 `prep` 和 `post` 访问同一个 `shared` 字典。  
- 节点之间不需要知道彼此的存在，只需要知道读写哪个键。

## 深入代码：PocketFlow 内部如何传递 `shared`？

打开 `pocketflow/__init__.py`，找到 `BaseNode` 和 `Flow` 的核心实现：

```python
class BaseNode:
    def _run(self, shared):
        p = self.prep(shared)      # 调用 prep，传入 shared
        e = self._exec(p)          # 执行（内部含重试逻辑）
        return self.post(shared, p, e)  # 调用 post，传入 shared 和结果
```

**解释**：这是所有节点的统一执行逻辑。`shared` 被直接传入 `prep` 和 `post`，节点可以自由读/写其中的内容。

再看 `Flow` 的 `_orch` 方法（简化）：

```python
class Flow(BaseNode):
    def _orch(self, shared, params=None):
        curr = copy.copy(self.start_node)   # 从起始节点开始
        while curr:
            curr.set_params(params or {})
            last_action = curr._run(shared)  # 运行节点，shared 一直传递
            curr = copy.copy(self.get_next_node(curr, last_action))
        return last_action
```

**解释**：`Flow` 用一个循环依次执行每个节点，每次调用 `curr._run(shared)` 时都传入同一个 `shared` 对象。所以不论节点链有多长，所有节点看到的都是同一个字典。

> ⚠️ 这里 `_run` 是内部方法，没有重试逻辑（重试在 `_exec` 中）。但 `shared` 在整个过程都保持同一个引用，节点间修改立即可见。

## 共享存储的好处总结

- ✅ **解耦节点**：节点只关心它需要的键，不关心数据从哪里来、到哪里去。  
- ✅ **灵活扩展**：你想在中间加一个日志节点或者缓存节点，只需要在相应位置插一个节点，读取或写入新的键即可。  
- ✅ **适合 LLM 应用**：很多 LLM 场景需要不断在上下文中添加消息（如 `shared["messages"]`），共享存储天然支持这种累积式数据流。  
- ✅ **与 Flow 完美配合**：下一章我们会看到，`Flow` 自动调度节点，而共享存储让数据流动完全透明。

## 小小练习

试着修改上面的代码，添加一个 `ReverseNode`，实现将最终结果反转（例如 `"HELLO WORLD!"` → `"!DLROW OLLEH"`）。你只需要写一个新节点，把它插入到 `exclaim` 后面，然后重新运行。共享存储会自动传递数据。

---

**你已学会：**  
- 共享存储就是一个普通的 Python 字典 `shared`。  
- 节点通过 `prep` 读、`post` 写，实现数据传递。  
- 所有节点操作同一个字典，从而解耦协作。  
- `Flow` 在内部将 `shared` 依次传递给每个节点。

现在你已经掌握了节点和共享存储这两个核心拼图。下一章我们将系统学习**工作流（Flow）**，它会像工段长一样，帮你把多个节点编排成完整的执行顺序，并支持条件跳转、循环等高级模式。

👉 [下一章：工作流（Flow）](03_工作流_flow.md)

---

由 [AI Codebase Knowledge Builder](https://github.com/The-Pocket/Tutorial-Codebase-Knowledge) 生成
