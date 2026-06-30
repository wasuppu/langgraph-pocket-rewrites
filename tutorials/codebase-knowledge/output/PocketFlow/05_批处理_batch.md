# 第 5 章：批处理（Batch）

上一章我们学习了**动作/转换（Action & Transition）**——节点执行完后返回一个字符串，让工作流根据结果选择不同的后续路径。现在你已经能用条件分支来控制流程走向了。但还有一个常见的场景没有解决：**当你要处理一堆相似任务时，难道要挨个写节点吗？**

比如你想把一份中文文档翻译成 8 种语言，或者分析 100 份简历。手动复制 8 个翻译节点或者循环 100 次，代码会变得又长又啰嗦。这正是**批处理（Batch）**要帮你解决的问题。

---

## 从一个真实场景开始

假设你有一个英文的 `README.md` 文件，想把它翻译成**中文、西班牙语、日语、德语**等 8 种语言。如果按之前的方式，你需要为每种语言单独写一个翻译节点，然后连成一条线。这太费劲了。

批处理让你可以**只写一个节点，一次性接收所有要翻译的目标语言列表，然后自动对每个元素执行翻译，最后把全部结果汇总**。就像一条分拣流水线：同一批货物依次经过同一个工位，最后统计总数。

---

## 批处理（Batch）是什么？

> **`BatchNode` 让你一次性接收一组数据（列表），对列表中的每个元素独立执行 `exec`，最后在 `post` 中收集所有结果。**  
> **`BatchFlow` 更进一步，让你为每组不同的参数运行整个子流程（一个 `Flow`）。**

**新手类比**：  
- 普通 `Node` = 工位上只处理一个零件。  
- `BatchNode` = 工位上有一个传送带，送来一批零件，工人一个一个加工，最后把成品装箱。  
- `BatchFlow` = 整条流水线可以接收不同的生产订单（参数组），为每个订单重新运行整条线。

---

## 拆解关键子概念

### 1. `BatchNode`——批量处理一组元素

跟普通 `Node` 几乎一样，但是：

- `prep` 返回一个**列表**（元素可以是任何类型）。  
- `exec` 被框架自动循环调用：**对列表中的每个元素执行一次**。  
- `post` 接收的参数 `exec_res_list` 是一个**列表**，包含每个元素对应的 `exec` 结果。

```python
class TranslateTextNode(BatchNode):
    def prep(self, shared):
        # 返回一个列表：每个元素是 (text, language) 元组
        text = shared["text"]
        languages = shared["languages"]
        return [(text, lang) for lang in languages]

    def exec(self, data_tuple):
        text, language = data_tuple
        # 调用 LLM 翻译（略）
        return {"language": language, "translation": translated_text}

    def post(self, shared, prep_res, exec_res_list):
        # exec_res_list 是每个 exec 返回的结果组成的列表
        for result in exec_res_list:
            save_translation(result["language"], result["translation"])
```

**解释**：  
- `prep` 构造了 8 个 `(text, language)` 元组，作为“待办任务列表”。  
- `exec` 被自动调用了 8 次，每次处理一个语言。  
- `post` 收到的 `exec_res_list` 长度也是 8，你可以统一写入文件或数据库。

### 2. `BatchFlow`——为每组参数运行整个子流程

`BatchFlow` 继承自 `Flow`，但它的 `_run` 方法是：

- 先调用 `prep`，返回一个**参数列表**（每个元素是一个字典）。  
- 然后对这个列表中的**每个参数字典**，都运行一遍子流程（从 `start_node` 开始）。  
- 最后调用 `post` 聚合所有子流程的结果。

```python
class SchoolBatchFlow(BatchFlow):
    def prep(self, shared):
        # 列出所有班级文件夹名
        classes = ["class_1", "class_2", "class_3"]
        return [{"class": cls} for cls in classes]

    def post(self, shared, prep_res, exec_res):
        # 计算全校平均分
        all_grades = []
        for class_results in shared["results"].values():
            all_grades.extend(class_results.values())
        print(f"全校平均分: {sum(all_grades)/len(all_grades):.2f}")
```

**关键区别**：  
- `BatchNode` 的 `exec` 在处理**单个元素**。  
- `BatchFlow` 的 `prep` 返回的是**参数列表**，每个参数会传递给子流程的节点，让整个流程像“循环”一样运行。

---

## 用代码实现翻译场景

我们来写一个完整的批量翻译脚本（精简版本，每段代码不超过 10 行）。

### 第一步：定义 `BatchNode`

```python
from pocketflow import BatchNode, Flow
from utils import call_llm  # 假设已有 LLM 调用函数

class TranslateNode(BatchNode):
    def prep(self, shared):
        text = shared["text"]
        # 返回一个列表，每个元素是 (文本, 目标语言)
        return [(text, lang) for lang in shared["languages"]]
```

`prep` 构造了一个 8 元素的列表。

```python
    def exec(self, pair):
        text, lang = pair
        prompt = f"请将以下文本翻译成{lang}，仅返回译文：\n{text}"
        return call_llm(prompt)  # 返回译文字符串
```

`exec` 每次只处理一种语言。

```python
    def post(self, shared, prep_res, exec_res_list):
        # exec_res_list 是8个译文字符串的列表
        translations = dict(zip(shared["languages"], exec_res_list))
        shared["translations"] = translations
```

**解释**：`post` 将语言和译文配对存入 `shared`，供后续使用或保存。

### 第二步：创建并运行 `Flow`

```python
node = TranslateNode(max_retries=3)
flow = Flow(start=node)

shared = {
    "text": "Hello World!",
    "languages": ["中文", "西班牙语", "日语"]
}
flow.run(shared)
print(shared["translations"])  # 输出类似 { "中文": "你好世界！", ... }
```

**输出示例**（非真实 LLM 结果）：  
```
{ "中文": "你好世界！", "西班牙语": "¡Hola Mundo!", "日语": "こんにちは世界！" }
```

**发生了什么**：  
1. `prep` 返回 `[("Hello World!", "中文"), ("Hello World!", "西班牙语"), ("Hello World!", "日语")]`。  
2. `exec` 被自动调用 3 次，每次翻译一种语言。  
3. `post` 把所有译文按语言名存入 `shared["translations"]`。

---

## 内部机制：当 `BatchNode` 的 `exec` 被调用时

对比普通 `Node` 的 `_exec`：

```python
# Node._exec（普通节点）
def _exec(self, prep_res):
    return self.exec(prep_res)  # 只调用一次
```

而 `BatchNode` 重写了 `_exec`：

```python
class BatchNode(Node):
    def _exec(self, items):
        return [super()._exec(i) for i in (items or [])]
```

**逐行解释**：  
1. `items` 是 `prep` 返回的列表（比如上面的 8 个元组）。  
2. 列表推导式：对 `items` 中的每个元素 `i`，调用父类 `Node._exec(i)`。  
3. 父类的 `_exec` 包含重试逻辑，所以每个元素都会独立重试。  
4. 最终返回一个列表，长度与 `items` 相同。

这个设计让 `BatchNode` 自动拥有了“循环 + 聚合”的能力，你只需要关注 `exec` 处理单个元素的逻辑。

### 用时序图看看调用过程

```mermaid
sequenceDiagram
    participant User as 用户代码
    participant Flow as Flow
    participant Batch as TranslateNode
    participant LLM as LLM

    User->>Flow: run(shared)
    Flow->>Batch: _run(shared)
    Batch->>Batch: prep → [("Hello","中文"),("Hello","西班牙语"),...]
    Batch->>Batch: _exec(列表)
    loop 每个语言
        Batch->>Batch: exec("Hello","中文")
        Batch->>LLM: 调用API
        LLM-->>Batch: 返回译文
    end
    Batch-->>Batch: exec全部完成 → [译文1, 译文2, ...]
    Batch->>Batch: post → 存入shared["translations"]
    Batch-->>Flow: 返回动作
    Flow-->>User: 结束
```

**注意**：`BatchNode` 的 `exec` 是**顺序执行**的（一个接一个）。如果你想并行执行，请参考下一章的异步批处理。

---

## 深入一步：`BatchFlow` 的内部实现

`BatchFlow` 的代码同样简短：

```python
class BatchFlow(Flow):
    def _run(self, shared):
        pr = self.prep(shared) or []
        for bp in pr: 
            self._orch(shared, {**self.params, **bp})
        return self.post(shared, pr, None)
```

**逐行解释**：  
1. `pr` = `prep` 返回的参数列表（每个元素是一个字典，如 `{"class": "class_1"}`）。  
2. `for bp in pr`：遍历每个参数组。  
3. `self._orch(shared, {**self.params, **bp})`：用合并后的参数运行整个子流程。`self._orch` 是 `Flow` 中的编排方法，它会从 `start_node` 开始依次执行节点链。  
4. 所有循环结束后，调用 `post` 聚合结果。

**这意味着**：`BatchFlow` 本质上是在 `prep` 返回的参数列表上做循环，每次运行一遍完整的工作流。它非常适合像“处理全校所有班级”这样的场景。

---

## 实际例子：嵌套批处理（学校成绩分析）

假设我们有如下数据目录：

```
school/
  class_1/
    alice.txt
    bob.txt
  class_2/
    charlie.txt
```

我们希望：**对每个学生读取成绩 → 计算平均分 → 再汇总班级平均分 → 再汇总全校平均分**。这正好可以嵌套使用 `BatchFlow`。

### 第一步：最内层的单个学生处理流程

```python
class LoadGrades(Node):
    def prep(self, shared):
        # 根据参数中的 student 文件名读取
        student_file = self.params["student"]
        # 读文件并返回成绩列表
        return [85, 90, 78]

class CalculateAverage(Node):
    def exec(self, grades):
        return sum(grades) / len(grades)

    def post(self, shared, prep_res, exec_res):
        # 存入 shared
        shared["results"][self.params["class"]][self.params["student"]] = exec_res
```

### 第二步：班级批处理 `BatchFlow`

```python
class ClassBatchFlow(BatchFlow):
    def prep(self, shared):
        class_folder = self.params["class"]
        students = [f for f in os.listdir(class_folder)]
        return [{"student": s} for s in students]

    def post(self, shared, prep_res, exec_res):
        # 计算班级平均分
        class_name = self.params["class"]
        scores = shared["results"][class_name].values()
        print(f"班级 {class_name} 平均分: {sum(scores)/len(scores)}")
```

### 第三步：学校批处理 `BatchFlow`（最外层）

```python
class SchoolBatchFlow(BatchFlow):
    def prep(self, shared):
        classes = os.listdir("school")
        return [{"class": cls} for cls in classes]

    def post(self, shared, prep_res, exec_res):
        # 计算全校平均分
        all_scores = []
        for cls_scores in shared["results"].values():
            all_scores.extend(cls_scores.values())
        print(f"全校平均分: {sum(all_scores)/len(all_scores)}")
```

**运行**：

```python
base_flow = LoadGrades() >> CalculateAverage()  # 单个学生流程
class_flow = ClassBatchFlow(start=base_flow)     # 班级批处理
school_flow = SchoolBatchFlow(start=class_flow)  # 学校批处理

shared = {"results": {}}
school_flow.run(shared)
```

**输出**（示例）：  
```
班级 class_1 平均分: 84.33
班级 class_2 平均分: 92.00
全校平均分: 88.17
```

**解释**：  
- 最外层的 `SchoolBatchFlow` 的 `prep` 返回两个班级参数。  
- 对每个班级，`ClassBatchFlow` 的 `prep` 返回该班所有学生文件名。  
- 再对每个学生运行 `LoadGrades → CalculateAverage`，结果层层向上汇总。

---

## 小总结：为什么批处理如此强大？

- ✅ **批量节点**：用 `BatchNode` 省去显式循环，一个节点处理一组数据。  
- ✅ **批量工作流**：用 `BatchFlow` 为每组参数重复运行整个子流程，适合嵌套分层业务。  
- ✅ **组合嵌套**：`BatchFlow` 可以嵌套，从最细粒度到最粗粒度层层汇总。  
- ✅ **与共享存储配合**：每个 `exec` 和 `post` 都共享同一个 `shared`，方便流式累积结果。

现在你已经掌握了用批处理批量翻译、批量评估的技巧。下一章我们将学习**异步执行（Async）**——当一个任务的执行时间很长（比如调用 LLM），如何不阻塞主流程，甚至并行处理多个任务。

---

**你已学会：**  
- `BatchNode` 的 `prep` 返回列表，`exec` 被自动循环，`post` 收集全部结果。  
- `BatchFlow` 的 `prep` 返回参数列表，为每组参数运行整个子流程。  
- 内部实现：`BatchNode._exec` 用列表推导式循环调用 `exec`；`BatchFlow._run` 用 `for` 循环调用 `_orch`。  
- 通过嵌套 `BatchFlow` 实现多层汇总。

如果你已经准备好，我们下一站见。

👉 [下一章：异步执行（Async）](06_异步执行_async.md)

---

由 [AI Codebase Knowledge Builder](https://github.com/The-Pocket/Tutorial-Codebase-Knowledge) 生成
