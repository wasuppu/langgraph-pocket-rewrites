"""
Cookbook: 嵌套批量处理 — LangGraph 版
对应 PocketFlow: pocketflow-nested-batch/

三层嵌套: School → Class → Student
Send API 双层扇出，计算班级和学校平均分
"""

import os
import operator
from typing import TypedDict, List, Annotated
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send


class State(TypedDict):
    results: dict  # {class_name: {student: average}}
    all_averages: Annotated[List[tuple], operator.add]


class ClassTask(TypedDict):
    class_name: str
    student: str


class SchoolTask(TypedDict):
    class_name: str


# ========== 数据准备 ==========


def create_sample_data():
    os.makedirs("school/class_a", exist_ok=True)
    os.makedirs("school/class_b", exist_ok=True)
    data = {
        "class_a": {"student1.txt": [7.5, 8.0, 9.0], "student2.txt": [8.5, 7.0, 9.5]},
        "class_b": {"student3.txt": [6.5, 8.5, 7.0], "student4.txt": [9.0, 9.5, 8.0]},
    }
    for cn, students in data.items():
        for sn, grades in students.items():
            with open(os.path.join("school", cn, sn), "w") as f:
                for g in grades:
                    f.write(f"{g}\n")


# ========== 节点 ==========


def prepare_school(state: State) -> dict:
    if not os.path.exists("school"):
        create_sample_data()
        print("Created sample grade data...\n")
    return {}


def route_to_classes(state: State):
    classes = [d for d in os.listdir("school") if os.path.isdir(os.path.join("school", d))]
    return [Send("route_to_students", {"class_name": c}) for c in classes]


def route_to_students(state: SchoolTask) -> dict:
    return {}


def route_student_send(state: SchoolTask):
    cn = state["class_name"]
    class_path = os.path.join("school", cn)
    students = [f for f in os.listdir(class_path) if f.endswith(".txt")]
    return [Send("process_student", {"class_name": cn, "student": s}) for s in students]


def process_student(state: ClassTask) -> dict:
    """LoadGrades + CalculateAverage 合并"""
    cn, sn = state["class_name"], state["student"]
    file_path = os.path.join("school", cn, sn)
    with open(file_path) as f:
        grades = [float(line.strip()) for line in f]
    avg = sum(grades) / len(grades)
    print(f"- {sn}: Average = {avg:.1f}")
    return {"all_averages": [(cn, sn, avg)]}


def aggregate_results(state: State) -> dict:
    """计算班级和学校平均分"""
    results = {}
    for cn, sn, avg in state["all_averages"]:
        if cn not in results:
            results[cn] = {}
        results[cn][sn] = avg

    for cn, students in results.items():
        class_avg = sum(students.values()) / len(students)
        label = cn.split("_")[1].upper()
        print(f"Class {label} Average: {class_avg:.2f}\n")

    all_grades = [a for _, _, a in state["all_averages"]]
    school_avg = sum(all_grades) / len(all_grades)
    print(f"School Average: {school_avg:.2f}")

    return {"results": results}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("prepare_school", prepare_school)
    graph.add_node("route_to_students", route_to_students)
    graph.add_node("process_student", process_student)
    graph.add_node("aggregate_results", aggregate_results)

    graph.add_edge(START, "prepare_school")
    graph.add_conditional_edges("prepare_school", route_to_classes, ["route_to_students"])
    graph.add_conditional_edges("route_to_students", route_student_send, ["process_student"])
    graph.add_edge("process_student", "aggregate_results")
    graph.add_edge("aggregate_results", END)

    return graph.compile()


if __name__ == "__main__":
    print("Processing school grades...\n")
    graph = create_graph()
    graph.invoke({"results": {}, "all_averages": []})
