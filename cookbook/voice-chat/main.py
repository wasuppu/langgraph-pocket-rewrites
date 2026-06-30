"""
Cookbook: 语音聊天 — LangGraph 版
对应 PocketFlow: pocketflow-voice-chat/

CaptureAudio → SpeechToText → ChatLLM → TextToSpeech → (循环)
完整的语音对话 pipeline
"""

import os
from typing import TypedDict, List
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


class State(TypedDict):
    user_audio_data: bytes | None
    user_audio_sample_rate: int | None
    chat_history: List[dict]
    continue_conversation: bool


# ========== 音频工具 ==========


def capture_audio(duration=3, sample_rate=16000):
    """同 PocketFlow utils/speech_to_text.py —— 录制音频"""
    try:
        import sounddevice as sd
        import numpy as np
        print(f"Listening for {duration} seconds...")
        audio = sd.rec(int(duration * sample_rate), samplerate=sample_rate, channels=1)
        sd.wait()
        return audio.flatten().tobytes(), sample_rate
    except ImportError:
        print("sounddevice not installed. Using simulated audio.")
        return b"", sample_rate


def speech_to_text(audio_data, sample_rate):
    """同 PocketFlow utils/speech_to_text.py —— STT"""
    try:
        import whisper
        import numpy as np
        model = whisper.load_model("base")
        audio_np = np.frombuffer(audio_data, dtype=np.float32)
        result = model.transcribe(audio_np)
        return result["text"]
    except ImportError:
        print("whisper not installed. Returning placeholder.")
        return "Tell me about LangGraph"


def text_to_speech(text, output_file="tts_output.mp3"):
    """同 PocketFlow utils/text_to_speech.py —— TTS"""
    try:
        from openai import OpenAI
        client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY", ""))
        response = client.audio.speech.create(model="tts-1", voice="alloy", input=text[:4000])
        response.stream_to_file(output_file)
        return output_file
    except Exception:
        print("TTS unavailable. Printing text instead.")
        return None


# ========== 节点 ==========


def capture_audio_node(state: State) -> dict:
    if not state.get("continue_conversation", True):
        return {}
    print("\nListening for your query...")
    audio, sr = capture_audio()
    return {"user_audio_data": audio, "user_audio_sample_rate": sr}


def speech_to_text_node(state: State) -> dict:
    audio = state.get("user_audio_data")
    sr = state.get("user_audio_sample_rate", 16000)
    if not audio:
        return {}

    text = speech_to_text(audio, sr)
    print(f"You said: {text}")
    return {"chat_history": [{"role": "user", "content": text}]}


def chat_llm_node(state: State) -> dict:
    history = state.get("chat_history", [])
    context = ""
    for m in history[-8:]:
        context += f"{m['role'].upper()}: {m['content']}\n"
    context += "ASSISTANT:"

    response = llm.invoke(context).content
    print(f"Assistant: {response}")
    return {"chat_history": [{"role": "assistant", "content": response}]}


def text_to_speech_node(state: State) -> dict:
    last_msg = state["chat_history"][-1]["content"] if state["chat_history"] else ""
    if last_msg:
        print("Converting response to speech...")
        text_to_speech(last_msg)
    return {}


def route_after_tts(state: State) -> str:
    if state.get("continue_conversation", True):
        return "next_turn"
    return "end"


def create_graph():
    graph = StateGraph(State)
    graph.add_node("capture_audio", capture_audio_node)
    graph.add_node("speech_to_text", speech_to_text_node)
    graph.add_node("chat_llm", chat_llm_node)
    graph.add_node("text_to_speech", text_to_speech_node)

    graph.add_edge(START, "capture_audio")
    graph.add_edge("capture_audio", "speech_to_text")
    graph.add_edge("speech_to_text", "chat_llm")
    graph.add_edge("chat_llm", "text_to_speech")
    graph.add_conditional_edges("text_to_speech", route_after_tts, {
        "next_turn": "capture_audio",
        "end": END,
    })

    return graph.compile()


if __name__ == "__main__":
    print("Starting LangGraph Voice Chat...")
    print("Speak your query after 'Listening for your query...' appears.")
    print("Press Ctrl+C to stop.")

    graph = create_graph()
    graph.invoke({
        "user_audio_data": None, "user_audio_sample_rate": None,
        "chat_history": [], "continue_conversation": True,
    })
