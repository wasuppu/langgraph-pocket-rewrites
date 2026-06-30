"""
Cookbook: TDD 代码生成器 — LangGraph 版
对应 PocketFlow: pocketflow-code-generator/

GenerateTests → ImplementFunction → RunTests → (failure → Revise → RunTests)
Send API 并行执行测试，conditional_edges 驱动自校正循环
"""

import sys
import os
import io
import traceback
from contextlib import redirect_stdout, redirect_stderr
import operator
import yaml
from typing import TypedDict, List, Annotated
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


# ========== 代码执行器（同 PocketFlow utils/code_executor.py）==========


def execute_python(function_code: str, input_data):
    try:
        namespace = {"__builtins__": __builtins__}
        stdout_capture = io.StringIO()
        stderr_capture = io.StringIO()

        with redirect_stdout(stdout_capture), redirect_stderr(stderr_capture):
            exec(function_code, namespace)

            if "run_code" not in namespace:
                return None, "Function 'run_code' not found"

            run_code = namespace["run_code"]

            if isinstance(input_data, dict):
                result = run_code(**input_data)
            elif isinstance(input_data, (list, tuple)):
                result = run_code(*input_data)
            else:
                result = run_code(input_data)

            return result, None

    except Exception as e:
        return None, f"{type(e).__name__}: {str(e)}"


# ========== State ==========


class State(TypedDict):
    problem: str
    test_cases: List[dict]
    function_code: str
    test_results: Annotated[List[dict], operator.add]
    iteration_count: int
    max_iterations: int


class SingleTest(TypedDict):
    function_code: str
    test_case: dict


# ========== 节点（同 PocketFlow nodes.py）==========


def generate_tests_node(state: State) -> dict:
    """同 PocketFlow GenerateTestCases"""
    prompt = f"""Generate 5-7 test cases for this coding problem:

{state['problem']}

Output in this YAML format with reasoning:
```yaml
reasoning: |
    The input parameters should be: param1 as a string, and param2 as a number.
    To test the function, I will consider basic cases, edge cases, and corner cases.
    For this problem, I need to test...
test_cases:
  - name: "Basic case"
    input: {{param1: value1, param2: value2}}
    expected: result1
  - name: "Edge case - empty"
    input: {{param1: value3, param2: value4}}
    expected: result2
```"""
    response = llm.invoke(prompt)
    yaml_str = response.content.split("```yaml")[1].split("```")[0].strip()
    result = yaml.safe_load(yaml_str)

    assert "test_cases" in result, "Result must have 'test_cases' field"
    assert isinstance(result["test_cases"], list), "test_cases must be a list"
    for i, tc in enumerate(result["test_cases"]):
        assert "name" in tc, f"Test case {i} missing 'name'"
        assert "input" in tc, f"Test case {i} missing 'input'"
        assert "expected" in tc, f"Test case {i} missing 'expected'"

    print(f"\n=== Generated {len(result['test_cases'])} Test Cases ===")
    for i, tc in enumerate(result["test_cases"], 1):
        print(f"{i}. {tc['name']}")
        print(f"   input: {tc['input']}")
        print(f"   expected: {tc['expected']}")

    return {"test_cases": result["test_cases"]}


def implement_function_node(state: State) -> dict:
    """同 PocketFlow ImplementFunction"""
    formatted_tests = ""
    for i, test in enumerate(state["test_cases"], 1):
        formatted_tests += f"{i}. {test['name']}\n"
        formatted_tests += f"   input: {test['input']}\n"
        formatted_tests += f"   expected: {test['expected']}\n\n"

    prompt = f"""Implement a solution for this problem:

{state['problem']}

Test cases to consider:
{formatted_tests}

IMPORTANT: The function name must be exactly "run_code"

Output in this YAML format:
```yaml
reasoning: |
    To implement this function, I will...
    My approach is...
function_code: |
    def run_code(...):
        # your implementation
        return result
```"""
    response = llm.invoke(prompt)
    yaml_str = response.content.split("```yaml")[1].split("```")[0].strip()
    result = yaml.safe_load(yaml_str)

    assert "function_code" in result, "Result must have 'function_code' field"
    assert isinstance(result["function_code"], str), "function_code must be string"
    assert "def run_code" in result["function_code"], "Function must be named 'run_code'"

    print(f"\n=== Implemented Function ===")
    print(result["function_code"])

    return {"function_code": result["function_code"]}


def route_to_run_tests(state: State):
    return [
        Send("run_single_test", {"function_code": state["function_code"], "test_case": tc})
        for tc in state["test_cases"]
    ]


def run_single_test(state: SingleTest) -> dict:
    """同 PocketFlow RunTests.exec()"""
    function_code = state["function_code"]
    test_case = state["test_case"]
    output, error = execute_python(function_code, test_case["input"])

    if error:
        return {"test_results": [{
            "test_case": test_case, "passed": False,
            "actual": None, "expected": test_case["expected"], "error": error,
        }]}

    passed = output == test_case["expected"]
    return {"test_results": [{
        "test_case": test_case, "passed": passed,
        "actual": output, "expected": test_case["expected"],
        "error": None if passed else f"Expected {test_case['expected']}, got {output}",
    }]}


def aggregate_results_node(state: State) -> dict:
    """同 PocketFlow RunTests.post()"""
    results = state["test_results"]
    all_passed = all(r["passed"] for r in results)
    iteration = state.get("iteration_count", 0) + 1

    passed_count = len([r for r in results if r["passed"]])
    total_count = len(results)
    print(f"\n=== Test Results: {passed_count}/{total_count} Passed ===")

    failed = [r for r in results if not r["passed"]]
    if failed:
        print("Failed tests:")
        for i, r in enumerate(failed, 1):
            tc = r["test_case"]
            print(f"{i}. {tc['name']}:")
            if r["error"]:
                print(f"   error: {r['error']}")
            else:
                print(f"   output: {r['actual']}")
            print(f"   expected: {r['expected']}")

    return {"iteration_count": iteration}


def route_after_results(state: State) -> str:
    results = state["test_results"]
    all_passed = all(r["passed"] for r in results)
    if all_passed:
        return "success"
    if state["iteration_count"] >= state.get("max_iterations", 5):
        return "max_iterations"
    return "failure"


def revise_node(state: State) -> dict:
    """同 PocketFlow Revise"""
    failed = [r for r in state["test_results"] if not r["passed"]]

    formatted_tests = ""
    for i, test in enumerate(state["test_cases"], 1):
        formatted_tests += f"{i}. {test['name']}\n"
        formatted_tests += f"   input: {test['input']}\n"
        formatted_tests += f"   expected: {test['expected']}\n\n"

    formatted_failures = ""
    for i, r in enumerate(failed, 1):
        tc = r["test_case"]
        formatted_failures += f"{i}. {tc['name']}:\n"
        if r["error"]:
            formatted_failures += f"   error: {r['error']}\n"
        else:
            formatted_failures += f"   output: {r['actual']}\n"
        formatted_failures += f"   expected: {r['expected']}\n\n"

    prompt = f"""Problem: {state['problem']}

Current test cases:
{formatted_tests}

Current function:
```python
{state['function_code']}
```

Failed tests:
{formatted_failures}

Analyze the failures and output revisions in YAML. You can revise test cases, function code, or both:

```yaml
reasoning: |
    Looking at the failures, I see that...
    The issue appears to be...
    I will revise...
test_cases:  # Dictionary mapping test case index (1-based) to revised test case
  1:
    name: "Revised test name"
    input: {{...}}
    expected: ...
function_code: |  # Include this if revising function
  def run_code(...):
    return ...
```"""
    response = llm.invoke(prompt)
    yaml_str = response.content.split("```yaml")[1].split("```")[0].strip()
    result = yaml.safe_load(yaml_str)

    assert result is not None

    print(f"\n=== Revisions (Iteration {state['iteration_count']}) ===")

    current_tests = list(state["test_cases"])
    if "test_cases" in result:
        print("Revising test cases:")
        for index_str, revised_test in result["test_cases"].items():
            index = int(index_str) - 1
            if 0 <= index < len(current_tests):
                old = current_tests[index]
                print(f"  Test {index_str}: '{old['name']}' -> '{revised_test['name']}'")
                print(f"    old input: {old['input']}")
                print(f"    new input: {revised_test['input']}")
                print(f"    old expected: {old['expected']}")
                print(f"    new expected: {revised_test['expected']}")
                current_tests[index] = revised_test

    new_func = state["function_code"]
    if "function_code" in result:
        print("Revising function code:")
        print(result["function_code"])
        new_func = result["function_code"]

    return {
        "test_cases": current_tests,
        "function_code": new_func,
        "test_results": [],
    }


# ========== 图编排（同 PocketFlow flow.py）==========


def create_graph():
    """
    同 PocketFlow:
      generate_tests >> implement_function >> run_tests
      run_tests - "failure" >> revise
      revise >> run_tests
    """
    graph = StateGraph(State)
    graph.add_node("generate_tests", generate_tests_node)
    graph.add_node("implement_function", implement_function_node)
    graph.add_node("run_single_test", run_single_test)
    graph.add_node("aggregate_results", aggregate_results_node)
    graph.add_node("revise", revise_node)

    graph.add_edge(START, "generate_tests")
    graph.add_edge("generate_tests", "implement_function")
    graph.add_conditional_edges("implement_function", route_to_run_tests, ["run_single_test"])
    graph.add_edge("run_single_test", "aggregate_results")
    graph.add_conditional_edges("aggregate_results", route_after_results, {
        "success": END,
        "max_iterations": END,
        "failure": "revise",
    })
    graph.add_edge("revise", "implement_function")

    return graph.compile()


if __name__ == "__main__":
    print("Starting PocketFlow Code Generator...")

    if len(sys.argv) > 1:
        problem = " ".join(sys.argv[1:])
    else:
        problem = """Two Sum

Given an array of integers nums and an integer target, return indices of the two numbers such that they add up to target.

You may assume that each input would have exactly one solution, and you may not use the same element twice.

Example 1:
Input: nums = [2,7,11,15], target = 9
Output: [0,1]

Example 2:
Input: nums = [3,2,4], target = 6
Output: [1,2]

Example 3:
Input: nums = [3,3], target = 6
Output: [0,1]"""

    graph = create_graph()
    result = graph.invoke({
        "problem": problem,
        "test_cases": [],
        "function_code": "",
        "test_results": [],
        "iteration_count": 0,
        "max_iterations": 5,
    })

    print("\n=== Final Results ===")
    print(f"Problem: {result['problem'][:50]}...")
    print(f"Iterations: {result['iteration_count']}")
    print(f"Function:\n{result['function_code']}")
    passed = len([r for r in result["test_results"] if r["passed"]])
    total = len(result["test_results"])
    print(f"Test Results: {passed}/{total} passed")
