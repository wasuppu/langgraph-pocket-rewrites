"""
Cookbook: 发票处理 (Invoice) — LangGraph 版
对应 PocketFlow: pocketflow-invoice/

ExtractFields → Validate
从 PDF 中提取发票字段，验证数学正确性（line items, subtotal, tax, total）
注意：DeepSeek v4-pro 不支持视觉，本例使用 PyMuPDF 提取文本后用 LLM 解析
"""

import sys
import os
import yaml
from typing import TypedDict, List
from langgraph.graph import StateGraph, START, END
from langchain.chat_models import init_chat_model

try:
    import fitz  # PyMuPDF
except ImportError:
    print("pip install pymupdf")
    exit(1)


llm = init_chat_model(
    "deepseek-v4-pro",
    api_key=os.environ["DEEPSEEK_API_KEY"],
    base_url="https://api.deepseek.com",
)


class State(TypedDict):
    pdf_path: str
    extracted: dict | None
    validation_errors: List[str]


# ========== 节点 ==========


def extract_fields_node(state: State) -> dict:
    """同 PocketFlow ExtractFields —— 从 PDF 提取文本后用 LLM 解析"""
    pdf_path = state["pdf_path"]

    print("🔍 Reading PDF text...")
    doc = fitz.open(pdf_path)
    text = ""
    for page in doc:
        text += page.get_text()
    doc.close()

    print("🤔 Extracting invoice fields with LLM...")
    prompt = f"""Extract all fields from this invoice text. Output ONLY yaml:
```yaml
invoice_number: "..."
vendor: "..."
customer: "..."
date: "..."
due_date: "..."
line_items:
  - description: "..."
    quantity: 1
    unit_price: 0.00
    amount: 0.00
subtotal: 0.00
tax_rate: 0.0
tax_amount: 0.00
total: 0.00
```

Invoice text:
{text[:4000]}
```"""
    resp = llm.invoke(prompt)
    yaml_str = resp.content.split("```yaml")[1].split("```")[0].strip()
    data = yaml.safe_load(yaml_str)

    # Coerce numeric fields
    def to_float(v):
        if isinstance(v, (int, float)):
            return float(v)
        return float(str(v).replace(",", "").replace("$", ""))

    for key in ("subtotal", "tax_rate", "tax_amount", "total"):
        if key in data:
            data[key] = to_float(data[key])
    for item in data.get("line_items", []):
        for key in ("quantity", "unit_price", "amount"):
            if key in item:
                item[key] = to_float(item[key])

    print("  Extracted fields:")
    print(f"    Invoice #: {data.get('invoice_number')}")
    print(f"    Vendor: {data.get('vendor')}")
    print(f"    Customer: {data.get('customer')}")
    items = data.get("line_items", [])
    print(f"    Line items: {len(items)}")
    for item in items:
        print(f"      - {item['description']}: {item['quantity']:.0f} x ${item['unit_price']:.2f} = ${item['amount']:.2f}")
    print(f"    Subtotal: ${data.get('subtotal', 0):.2f}")
    print(f"    Tax: ${data.get('tax_amount', 0):.2f}")
    print(f"    Total: ${data.get('total', 0):.2f}")

    return {"extracted": data}


def validate_node(state: State) -> dict:
    """同 PocketFlow Validate —— 验证发票数学正确性"""
    print("🔍 Validating invoice math...")
    data = state["extracted"]
    errors = []

    items = data.get("line_items", [])
    for item in items:
        expected = round(item["quantity"] * item["unit_price"], 2)
        if abs(expected - item["amount"]) > 0.01:
            errors.append(
                f"Line item '{item['description']}' math error: "
                f"{item['quantity']} x ${item['unit_price']:.2f} = ${expected:.2f}, "
                f"but invoice says ${item['amount']:.2f}"
            )

    computed_subtotal = sum(item["amount"] for item in items)
    if abs(computed_subtotal - data["subtotal"]) > 0.01:
        errors.append(
            f"Subtotal mismatch: items sum to ${computed_subtotal:.2f}, "
            f"invoice says ${data['subtotal']:.2f}"
        )

    tax_pct = data["tax_rate"] if data["tax_rate"] > 1 else data["tax_rate"] * 100
    computed_tax = round(data["subtotal"] * tax_pct / 100, 2)
    if abs(computed_tax - data["tax_amount"]) > 0.01:
        errors.append(
            f"Tax mismatch: ${data['subtotal']:.2f} x {tax_pct}% = ${computed_tax:.2f}, "
            f"invoice says ${data['tax_amount']:.2f}"
        )

    computed_total = data["subtotal"] + data["tax_amount"]
    if abs(computed_total - data["total"]) > 0.01:
        errors.append(
            f"Total mismatch: ${data['subtotal']:.2f} + ${data['tax_amount']:.2f} = ${computed_total:.2f}, "
            f"invoice says ${data['total']:.2f}"
        )

    if errors:
        print("  Validation FAILED:")
        for err in errors:
            print(f"    - {err}")
    else:
        print("  Validation passed ✅")

    return {"validation_errors": errors}


def create_graph():
    graph = StateGraph(State)
    graph.add_node("extract_fields", extract_fields_node)
    graph.add_node("validate", validate_node)

    graph.add_edge(START, "extract_fields")
    graph.add_edge("extract_fields", "validate")
    graph.add_edge("validate", END)

    return graph.compile()


if __name__ == "__main__":
    print("🧾 LangGraph Invoice Processor\n")

    pdf_path = "invoice.pdf"
    for arg in sys.argv[1:]:
        if arg.startswith("--path="):
            pdf_path = arg[len("--path="):]
            break

    if not os.path.exists(pdf_path):
        print(f"Error: PDF file '{pdf_path}' not found.")
        print("Run 'python create_invoice.py' from the PocketFlow cookbook first.")
        sys.exit(1)

    print(f"📄 Processing: {pdf_path}\n")

    graph = create_graph()
    result = graph.invoke({
        "pdf_path": pdf_path,
        "extracted": None,
        "validation_errors": [],
    })

    print("\n=== Summary ===")
    if result.get("extracted"):
        data = result["extracted"]
        print(f"  Invoice #: {data.get('invoice_number')}")
        print(f"  Total: ${data.get('total', 0):.2f}")

    errors = result.get("validation_errors", [])
    if errors:
        print(f"  Status: FAILED ({len(errors)} error(s))")
    else:
        print("  Status: PASSED ✅")
