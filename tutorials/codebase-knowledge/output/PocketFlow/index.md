# 教程：PocketFlow

**PocketFlow** 是一个轻量级的 *LLM* 应用框架，旨在帮助初学者快速构建复杂的 AI 管道。它采用 **节点（Node）** 作为基本执行单元，每个节点包含 **准备（Prep）**、**执行（Exec）**、**后处理（Post）** 三个阶段，并通过 **共享存储（Shared Store）** 实现数据解耦。多个节点通过 **工作流（Flow）** 以链式或条件分支（**动作/转换**）连接，形成可执行的管道。框架还支持 **批处理（Batch）** 和 **异步执行（Async）** 以提升效率，提供 **重试与回退（Retry & Fallback）** 提高鲁棒性。特别地，**工作流本身也是一个节点**，从而实现无限嵌套的层次化结构。


**本地目录：** `../../../PocketFlow`

## 概念关系图

```mermaid
flowchart TD
    A0["节点（Node）"]
    A1["工作流（Flow）"]
    A2["共享存储（Shared Store）"]
    A3["动作/转换（Action & Transition）"]
    A4["批处理（Batch）"]
    A5["异步执行（Async）"]
    A6["重试与回退（Retry & Fallback）"]
    A7["流即节点（Flow as Node）"]
    A1 -- "调度执行" --> A0
    A0 -- "读写数据" --> A2
    A0 -- "定义转换条件" --> A3
    A1 -- "依据动作路由" --> A3
    A4 -- "扩展节点（BatchNode）" --> A0
    A4 -- "扩工作流（BatchFlow）" --> A1
    A5 -- "异步扩展节点" --> A0
    A5 -- "异步扩展工作流" --> A1
    A6 -- "提供容错机制" --> A0
    A7 -- "充当节点" --> A0
    A1 -- "实现嵌套组合" --> A7
```

## 章节目录

1. [节点（Node）](01_节点_node.md)
2. [共享存储（Shared Store）](02_共享存储_shared_store.md)
3. [工作流（Flow）](03_工作流_flow.md)
4. [动作/转换（Action & Transition）](04_动作_转换_action___transition.md)
5. [批处理（Batch）](05_批处理_batch.md)
6. [异步执行（Async）](06_异步执行_async.md)
7. [重试与回退（Retry & Fallback）](07_重试与回退_retry___fallback.md)
8. [流即节点（Flow as Node）](08_流即节点_flow_as_node.md)


---

由 [AI Codebase Knowledge Builder](https://github.com/The-Pocket/Tutorial-Codebase-Knowledge) 生成
