"""
Cookbook: PDF 视觉工具 — LangGraph 版
对应 PocketFlow: pocketflow-tool-pdf-vision/

Send API 批量处理 PDFs：PDF → Image → Vision API → Text
每个 PDF: LoadPDF → ExtractText → CombineResults
"""

import os
import base64
import operator
from pathlib import Path
from typing import TypedDict, List, Annotated
from langgraph.graph import StateGraph, START, END
from langgraph.types import Send

try:
    import fitz  # PyMuPDF
except ImportError:
    pass

try:
    from openai import OpenAI
except ImportError:
    pass


# ========== PDF 工具 ==========


def pdf_to_images(pdf_path: str) -> list:
    """同 PocketFlow tools/pdf.py"""
    doc = fitz.open(pdf_path)
    images = []
    for page_num in range(len(doc)):
        page = doc[page_num]
        pix = page.get_pixmap(dpi=200)
        img_bytes = pix.tobytes("png")
        img_b64 = base64.b64encode(img_bytes).decode("utf-8")
        images.append((img_b64, page_num + 1))
    doc.close()
    return images


def extract_text_from_image(image_b64: str, prompt: str = None) -> str:
    """同 PocketFlow tools/vision.py —— 使用 GPT-4o vision"""
    client = OpenAI(api_key=os.environ.get("OPENAI_API_KEY", "your-api-key"))
    if prompt is None:
        prompt = "Extract all text from this document, preserving formatting and layout."

    response = client.chat.completions.create(
        model="gpt-4o",
        messages=[{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_b64}"}},
            ],
        }],
        max_tokens=4096,
    )
    return response.choices[0].message.content


# ========== State ==========


class State(TypedDict):
    pdf_files: List[str]
    extraction_prompt: str
    results: Annotated[List[dict], operator.add]


class SinglePDF(TypedDict):
    pdf_path: str
    extraction_prompt: str


# ========== 节点 ==========


def prepare_pdfs(state: State) -> dict:
    root_dir = Path(__file__).parent
    pdf_dir = root_dir / "pdfs"

    pdf_files = []
    if pdf_dir.exists():
        for f in os.listdir(pdf_dir):
            if f.lower().endswith(".pdf"):
                pdf_files.append(str(pdf_dir / f))

    if not pdf_files:
        print("No PDF files found in 'pdfs' directory!")
        return {"pdf_files": []}

    print(f"Found {len(pdf_files)} PDF files")
    return {"pdf_files": pdf_files}


def route_to_process(state: State):
    prompt = state.get("extraction_prompt", "Extract all text from this document, preserving formatting and layout.")
    return [Send("process_pdf", {"pdf_path": f, "extraction_prompt": prompt}) for f in state["pdf_files"]]


def process_pdf(state: SinglePDF) -> dict:
    """单个 PDF 处理: LoadPDF → ExtractText → CombineResults"""
    pdf_path = state["pdf_path"]
    prompt = state["extraction_prompt"]

    print(f"\nProcessing: {os.path.basename(pdf_path)}")
    print("-" * 50)

    # LoadPDF
    images = pdf_to_images(pdf_path)

    # ExtractText
    extracted = []
    for img_b64, page_num in images:
        text = extract_text_from_image(img_b64, prompt)
        extracted.append({"page": page_num, "text": text})

    # CombineResults
    sorted_results = sorted(extracted, key=lambda x: x["page"])
    combined = []
    for r in sorted_results:
        combined.append(f"=== Page {r['page']} ===\n{r['text']}\n")

    return {"results": [{"filename": os.path.basename(pdf_path), "text": "\n".join(combined)}]}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("prepare_pdfs", prepare_pdfs)
    graph.add_node("process_pdf", process_pdf)

    graph.add_edge(START, "prepare_pdfs")
    graph.add_conditional_edges("prepare_pdfs", route_to_process, ["process_pdf"])
    graph.add_edge("process_pdf", END)

    return graph.compile()


if __name__ == "__main__":
    graph = create_graph()
    result = graph.invoke({
        "pdf_files": [],
        "extraction_prompt": "Extract all text from this document, preserving formatting and layout.",
        "results": [],
    })

    if result.get("results"):
        for r in result["results"]:
            print(f"\nFile: {r['filename']}")
            print("-" * 50)
            print(r["text"])
