"""
Cookbook: Streamlit 状态机 (FSM) — LangGraph 版
对应 PocketFlow: pocketflow-streamlit-fsm/

Streamlit session_state + LangGraph 图执行
状态驱动的 UI: initial_input → user_feedback → final
"""

import base64
import os
import streamlit as st
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


class FSMState(dict):
    stage: str
    task_input: str
    generated_image: str
    final_result: str
    error_message: str


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


def generate_node(state: FSMState) -> dict:
    """生成图像描述（LLM 生成 prompt，然后通过工具生成图片）"""
    prompt = f"Generate a detailed image generation prompt based on: {state['task_input']}"
    response = llm.invoke(prompt)

    # 调用图片生成工具（示例中使用 utils/generate_image.py）
    try:
        from utils.generate_image import generate_image
        image_b64 = generate_image(response.content)
        return {"generated_image": image_b64, "stage": "user_feedback"}
    except ImportError:
        # 回退到模拟
        import base64 as b64
        placeholder = b64.b64encode(b"placeholder").decode()
        return {"generated_image": placeholder, "stage": "user_feedback"}


def create_graph():
    graph = StateGraph(FSMState)
    graph.add_node("generate", generate_node)
    graph.add_edge(START, "generate")
    graph.add_edge("generate", END)
    return graph.compile()


st.title("LangGraph Image Generation HITL")

# 初始化 session state
if "stage" not in st.session_state:
    st.session_state.stage = "initial_input"
    st.session_state.task_input = ""
    st.session_state.generated_image = ""
    st.session_state.final_result = ""
    st.session_state.error_message = ""

if st.session_state.stage == "initial_input":
    st.header("1. Generate Image")
    prompt = st.text_area("Enter image prompt:", value=st.session_state.task_input, height=100)

    if st.button("Generate Image"):
        if prompt.strip():
            st.session_state.task_input = prompt
            st.session_state.error_message = ""
            try:
                with st.spinner("Generating image..."):
                    graph = create_graph()
                    graph.invoke(st.session_state)
                st.rerun()
            except Exception as e:
                st.session_state.error_message = str(e)
        else:
            st.error("Please enter a prompt")

elif st.session_state.stage == "user_feedback":
    st.header("2. Review Generated Image")
    if st.session_state.generated_image:
        image_bytes = base64.b64decode(st.session_state.generated_image)
        st.image(image_bytes, caption=f"Prompt: {st.session_state.task_input}")
        col1, col2 = st.columns(2)
        with col1:
            if st.button("Approve", use_container_width=True):
                st.session_state.final_result = st.session_state.generated_image
                st.session_state.stage = "final"
                st.rerun()
        with col2:
            if st.button("Regenerate", use_container_width=True):
                try:
                    with st.spinner("Regenerating image..."):
                        graph = create_graph()
                        graph.invoke(st.session_state)
                    st.rerun()
                except Exception as e:
                    st.session_state.error_message = str(e)

elif st.session_state.stage == "final":
    st.header("3. Final Result")
    st.success("Image approved!")
    if st.session_state.final_result:
        image_bytes = base64.b64decode(st.session_state.final_result)
        st.image(image_bytes, caption=f"Final: {st.session_state.task_input}")
    if st.button("Start Over", use_container_width=True):
        st.session_state.stage = "initial_input"
        st.session_state.task_input = ""
        st.session_state.generated_image = ""
        st.session_state.final_result = ""
        st.session_state.error_message = ""
        st.rerun()
