# 第 4 章：动作/转换（Action & Transition）

上一章我们学习了**工作流（Flow）**——如何用 `>>` 将节点连接起来，形成一条顺序执行链。但现实中的流程很少是一条直线：有时成功了走一条路，失败了走另一条路；有时需要根据内容决定下一步。这就是本章要解决的——**动作/转换（Action & Transition）**。

## 从一个真实场景开始

想象你正在开发一个**文件上传处理系统**：用户上传一个文件，系统先检查文件格式是否正确（比如只允许 PDF 或图片），如果格式正确就进行压缩处理，如果格式错误就发送提醒通知用户。

如果没有动作/转换机制，你可能会写很多 `if-else` 判断在节点内部，把不同路径的逻辑混在一起。而 PocketFlow 提供了一种优雅的方式：**节点执行完后，返回一个“动作”字符串（如 `"success"` 或 `"fail"`），工作流根据这个字符串自动选择对应的后继节点**。就像火车到了分岔口，调度员（动作）决定了火车该往哪条铁轨走。

## 动作/转换是什么？

> **动作（Action）是节点 `post` 方法返回的一个字符串，它决定了工作流下一步该走哪条路。**  
> **转换（Transition）就是“根据动作选择后继节点”的规则。**

默认情况下，用 `>>` 连接两个节点时，动作是 `"default"`——只要 A 执行完，无论它返回什么，都会走到 B。但当你需要条件分支时，就可以用 `node - "action" >> next_node` 来指定：只有当 A 返回 `"action"` 时，才走到 `next_node`。

**新手类比**：这就像你在手机上点外卖——  
- 节点 = 外卖小哥的每个行动（取餐、配送）。  
- 动作 = 小哥在上一个行动结束后给系统回传的状态码（`"取餐成功"`、`"商家没开门"`、`"地址错误"`）。  
- 转换 = 系统根据状态码决定下一步：如果取餐成功 → 派送；如果商家没开门 → 重新指派；如果地址错误 → 联系用户。

## 拆解关键子概念

### 1. `post` 的返回值就是动作

每个节点的 `post` 方法返回一个字符串（或 `None`）。这个返回值就是**动作（action）**。

```python
class CheckFormat(Node):
    def post(self, shared, prep_res, exec_res):
        if exec_res == "valid":
            return "success"   # 格式正确
        else:
            return "fail"      # 格式错误
```

### 2. 通过 `- "动作" >>` 定义条件分支

```python
check = CheckFormat()
compress = CompressFile()
notify = NotifyUser()

# 如果 check 返回 "success"，走 compress
check - "success" >> compress
# 如果 check 返回 "fail"，走 notify
check - "fail" >> notify
```

### 3. 没有匹配的动作时，流程终止

如果节点的 `post` 返回了一个动作，但当前节点没有为该动作注册后继节点，工作流会发出警告并自然终止。

### 4. `None` 动作：自然终止

`post` 返回 `None` 时，工作流会直接终止（不发出警告）。这通常用于“结束流程”的情况。

## 用代码实现文件上传处理系统

让我们把上面的场景写出来。

### 第一步：编写各个节点

```python
from pocketflow import Node

class CheckFormat(Node):
    def prep(self, shared):
        return shared["filename"]

    def exec(self, filename):
        # 假设只支持 .pdf 和 .jpg
        if filename.endswith((".pdf", ".jpg")):
            return "valid"
        else:
            return "invalid"

    def post(self, shared, prep_res, exec_res):
        if exec_res == "valid":
            shared["status"] = "format_ok"
            return "success"
        else:
            shared["status"] = "format_error"
            return "fail"
```

**解释**：  
- `prep` 从共享存储读取文件名。  
- `exec` 判断扩展名，返回 `"valid"` 或 `"invalid"`。  
- `post` 把状态写入共享存储，并返回动作字符串 `"success"` 或 `"fail"`。

```python
class CompressFile(Node):
    def prep(self, shared):
        return shared["filename"]

    def exec(self, filename):
        # 模拟压缩
        return f"compressed_{filename}"

    def post(self, shared, prep_res, exec_res):
        shared["result"] = exec_res
        return "done"

class NotifyUser(Node):
    def post(self, shared, prep_res, exec_res):
        shared["message"] = f"文件 {shared['filename']} 格式错误，请上传 PDF 或 JPG"
        return "done"
```

### 第二步：连接节点并创建 Flow

```python
from pocketflow import Flow

check = CheckFormat()
compress = CompressFile()
notify = NotifyUser()

# 条件分支
check - "success" >> compress
check - "fail" >> notify

# 创建 Flow，从 check 开始
flow = Flow(start=check)
```

### 第三步：运行并查看结果

**场景 1——文件格式正确**：

```python
shared = {"filename": "report.pdf"}
flow.run(shared)
print(shared.get("result"))    # 输出: compressed_report.pdf
print(shared.get("message"))   # 不输出（因为没有设置）
```

**场景 2——文件格式错误**：

```python
shared = {"filename": "data.txt"}
flow.run(shared)
print(shared.get("result"))    # 不输出（因为没有设置）
print(shared.get("message"))   # 输出: 文件 data.txt 格式错误，请上传 PDF 或 JPG
```

> 💡 注意：同一个共享字典，根据 `check` 返回的动作不同，走到了完全不同的分支。

## 内部机制：Flow 如何根据动作跳转？

当 `Flow.run(shared)` 被调用时，内部发生的事情：

```mermaid
sequenceDiagram
    participant User as 用户代码
    participant Flow as Flow 对象
    participant Check as CheckFormat
    participant Compress as CompressFile
    participant Shared as shared 字典

    User->>Flow: run(shared)
    Flow->>Check: _run(shared)
    Check->>Shared: prep → "report.pdf"
    Check->>Check: exec → "valid"
    Check->>Shared: post → 写入 status="format_ok"
    Check-->>Flow: 返回 action = "success"
    Flow->>Flow: 查找 Check.successors["success"]
    Flow->>Compress: 找到后继compress，_run(shared)
    Compress->>Shared: prep → "report.pdf"
    Compress->>Compress: exec → 压缩
    Compress->>Shared: post → 写入 result
    Compress-->>Flow: 返回 action = "done"
    Flow->>Flow: 查找 Compress.successors["done"] → None，结束
    Flow-->>User: 返回 "done"
```

**关键点**：  
- `Flow` 内部的 `_orch` 方法会调用当前节点的 `_run`，获取返回的动作。  
- 然后调用 `get_next_node(curr, action)`，在 `curr.successors` 字典中查找以 `action` 为键的后继节点。  
- 如果找不到，但节点有其他后继（比如只有 `"default"` 后继），会使用 `"default"` 作为后备（`get_next_node` 的代码在第 3 章已经展示过）。  
- 如果既没有匹配的动作，也没有 `"default"` 后继，则终止并发出警告（如果有其他后缀存在）。

## 深入代码：PocketFlow 中的转换实现

我们已经在前一章看过 `get_next_node` 的代码，这里再重温并强调动作的作用：

```python
class Flow(BaseNode):
    def get_next_node(self, curr, action):
        nxt = curr.successors.get(action or "default")
        if not nxt and curr.successors:
            warnings.warn(f"Flow ends: '{action}' not found in {list(curr.successors)}")
        return nxt
```

**解释**：  
- `action` 是当前节点 `post` 返回的字符串。  
- `curr.successors` 是一个字典，键是动作字符串，值是后继节点。  
- 如果 `action` 为 `None`，会被替换成 `"default"`（但 `None` 通常表示终止，不会走到这里）。  
- 如果找不到匹配，并且节点确实有后继（即非空字典），则发出警告，告知用户这个动作没有对应的路径。  
- 如果节点没有后继（`successors` 为空），则直接返回 `None`，自然终止。

再看 `_orch` 中的关键行：

```python
last_action = curr._run(shared)   # 执行节点，得到动作
curr = copy.copy(self.get_next_node(curr, last_action))  # 根据动作找后继
```

**这里就是“转换”发生的瞬间**——`last_action` 像一个路标，`get_next_node` 根据路标指向下一个节点。

## 常用的动作设计模式

### 模式 1：成功/失败分支

最经典的模式：节点执行后返回 `"success"` 或 `"fail"`，分流处理。

```python
node - "success" >> success_handler
node - "fail" >> fail_handler
```

### 模式 2：重试循环

让节点返回 `"retry"`，重新执行自己。

```python
unreliable_node - "retry" >> unreliable_node   # 自环
```

### 模式 3：多路分支

返回多个不同的动作，比如 `"search"`、`"answer"`、`"clarify"`。

```python
decision - "search" >> search_web
decision - "answer" >> generate_answer
decision - "clarify" >> ask_for_more_info
```

### 模式 4：返回 `None` 结束

当 `post` 返回 `None` 时，Flow 会认为流程自然结束（不会发出警告）。

```python
class EndNode(Node):
    def post(self, shared, prep_res, exec_res):
        shared["done"] = True
        return None   # 告诉 Flow：到这里就结束了
```

## 小总结：为什么动作/转换如此重要？

- ✅ **条件分支**：根据结果选择不同路径，代码更清晰。  
- ✅ **灵活终止**：返回 `None` 即可优雅结束流程。  
- ✅ **与 Flow 无缝集成**：转换逻辑完全由 `Flow` 自动处理，你只需要关心节点的 `post` 返回什么。  
- ✅ **可读性强**：`node - "success" >> next` 一目了然。

**整个 PocketFlow 的节点协作逻辑可以用一张图概括：**

```
节点 A 执行完毕
    ↓
post 返回动作 "x"
    ↓
Flow 在 A 的 successors 中查找 "x"
    ↓
找到 → 执行对应的后继节点 B
未找到 → 如果 A 有 successors（但无匹配），警告并结束；如果无 successors，直接结束
```

现在你已经掌握了条件分支的核心技能。下一章我们将学习**批处理（Batch）**——如何让一个节点一次处理多个数据项，非常适合批量调用 LLM 或批量处理文件。

---

**你已学会：**  
- 动作是 `post` 的返回值（字符串或 `None`）。  
- 用 `node - "action" >> next_node` 定义条件转移。  
- 没有匹配的动作时流程自动终止。  
- `None` 动作意味着“自然结束”。  
- 内部实现：`Flow.get_next_node` 根据动作在 `successors` 字典中查找。

试试用今天学到的知识，给你的问答机器人加上“无法回答时触发人工客服”的分支吧！如果你已经准备好，我们下一站见。

👉 [下一章：批处理（Batch）](05_批处理_batch.md)

---

由 [AI Codebase Knowledge Builder](https://github.com/The-Pocket/Tutorial-Codebase-Knowledge) 生成
