"""Helpdesk Agent tối thiểu: phân loại ý định + vòng lặp agent có ngân sách bước
và bộ phát hiện lặp. Dựa trên s1_03 (vòng lặp + ngân sách) và s1_04 (điều kiện dừng).

Luồng một câu hỏi:
  1. classify(): ra JSON {intent, order_id, phone}, validate bằng Pydantic (thử lại 1 lần).
  2. run(): vòng lặp  model chọn hành động -> harness chạy Tool -> thêm kết quả -> kiểm tra điều kiện dừng.

Điều kiện dừng do harness kiểm, không phải do model:
  - answer : model trả lời cuối (không gọi Tool nữa)
  - budget : hết ngân sách bước, báo rõ là chưa có câu trả lời
  - loop   : cùng một lời gọi Tool lặp quá `max_repeats` lần -> chuyển nhân viên
"""
import json
import re

from pydantic import ValidationError

from llm import assistant_msg, chat, tool_msg, tool_schema
from schemas import IntentResult
from tools import TOOLS

SCHEMAS = [
    tool_schema("track_order", "Tra tình trạng đơn hàng theo mã đơn, ví dụ BN1024.",
                {"order_id": {"type": "string"}}),
    tool_schema("check_stock", "Tra tồn kho theo mã SKU (vd TSHIRT-WHT-M) hoặc tên sản phẩm (vd 'áo thun').",
                {"query": {"type": "string"}}),
]

SYSTEM = ("Bạn là nhân viên hỗ trợ của Bông Nhỏ Shop. Dùng Tool để lấy dữ kiện, không bịa. "
          "Nếu Tool báo lỗi hoặc bạn không làm được, nói rõ với khách và đề nghị chuyển nhân viên. "
          "Trả lời tiếng Việt, ngắn gọn.")
CLASSIFY_SYSTEM = ("Phân loại tin nhắn của khách. Chỉ trả về JSON dạng "
                   '{"intent": "order_status|stock_check|return_exchange|shipping_info|promotion|other", '
                   '"order_id": "BN1234 hoặc null", "phone": "số điện thoại hoặc null"}')

STATUS_VI = {"processing": "đang xử lý", "shipping": "đang giao", "delivered": "đã giao"}


# ---------------------------------------------------------------- model giả (offline / dự phòng)
def fake_classify(messages, tools=None):
    """Luật cố định đóng vai model phân loại (không phải AI)."""
    text = messages[-1]["content"]
    low = text.lower()
    order = re.search(r"\bBN\d{4}\b", text, re.I)
    phone = re.search(r"(?:\+84|0)[\d .\-]{8,11}\d", text)
    if re.search(r"mã giảm|khuyến mãi|voucher|giảm giá", low):
        intent = "promotion"
    elif re.search(r"đổi|trả hàng|hoàn", low):
        intent = "return_exchange"
    elif order:
        intent = "order_status"
    elif re.search(r"còn hàng|còn size|tồn kho|còn không|size", low):
        intent = "stock_check"
    elif re.search(r"ship|phí|giao hàng|vận chuyển", low):
        intent = "shipping_info"
    elif re.search(r"đơn", low):
        intent = "order_status"
    else:
        intent = "other"
    out = {"intent": intent, "order_id": order.group(0).upper() if order else None,
           "phone": phone.group(0).strip() if phone else None}
    return {"content": json.dumps(out, ensure_ascii=False), "tool_calls": []}


def fake_agent(messages, tools=None):
    """Luật cố định đóng vai model trong vòng lặp: gọi Tool rồi diễn đạt kết quả."""
    question = next(m["content"] for m in messages if m["role"] == "user")
    seen = [json.loads(m["content"]) for m in messages if m["role"] == "tool"]
    if not seen:
        order = re.search(r"\bBN\d{4}\b", question, re.I)
        if order:
            return _call("track_order", {"order_id": order.group(0).upper()})
        product = re.search(r"áo thun|quần jean|váy", question.lower())
        if product and re.search(r"còn|size|tồn", question.lower()):
            return _call("check_stock", {"query": product.group(0)})
        return {"content": "Mình chưa có công cụ để xử lý yêu cầu này, mình chuyển nhân viên hỗ trợ bạn nhé.",
                "tool_calls": []}
    res = seen[-1]
    if "error" in res:
        return {"content": f"Mình không tra được: {res['error']}. Bạn kiểm tra lại giúp mình, "
                           "hoặc mình chuyển nhân viên hỗ trợ nhé.", "tool_calls": []}
    if "status" in res:
        return {"content": f"Đơn {res['order_id']} {STATUS_VI.get(res['status'], res['status'])}, "
                           f"dự kiến {res['eta']}, đơn vị vận chuyển: {res['carrier'] or 'chưa có'}.",
                "tool_calls": []}
    lines = [f"{r['name']} size {r['size']}: " + (f"còn {r['stock']}" if r["stock"] else "hết hàng")
             for r in res["results"]]
    return {"content": "; ".join(lines) + ".", "tool_calls": []}


def _call(name, args):
    return {"content": None, "tool_calls": [{"id": f"call_{name}", "name": name, "args": args}]}


# ---------------------------------------------------------------- tính năng 1: phân loại ra JSON có schema
def parse_intent(raw: str) -> IntentResult:
    start, end = raw.find("{"), raw.rfind("}")           # bỏ phần văn xuôi quanh JSON
    return IntentResult.model_validate(json.loads(raw[start:end + 1]))


def classify(text: str) -> IntentResult:
    messages = [{"role": "system", "content": CLASSIFY_SYSTEM}, {"role": "user", "content": text}]
    for attempt in (1, 2):                               # tối đa 1 lần thử lại, kèm lỗi validate
        raw = chat(messages, fake=fake_classify)["content"] or ""
        try:
            return parse_intent(raw)
        except (ValidationError, ValueError) as e:
            messages += [{"role": "assistant", "content": raw},
                         {"role": "user", "content": f"JSON không hợp lệ ({str(e)[:200]}). Trả lại JSON đúng schema."}]
    return IntentResult(intent="other")                  # không phân loại được thì không đoán


# ---------------------------------------------------------------- tính năng 2: vòng lặp agent
def run(question: str, budget: int = 8, max_repeats: int = 2, fake=fake_agent, log=print) -> dict:
    """Chạy một câu hỏi. Trả về {answer, stop, steps, intent}."""
    intent = classify(question)
    log(f"  intent: {intent.model_dump_json()}")
    messages = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": question}]
    seen: dict[str, int] = {}
    for step in range(1, budget + 1):                     # ngân sách bước
        reply = chat(messages, SCHEMAS, fake=fake)
        messages.append(assistant_msg(reply))
        if not reply["tool_calls"]:                       # điều kiện dừng 1: có câu trả lời cuối
            return {"answer": reply["content"], "stop": "answer", "steps": step, "intent": intent}
        for call in reply["tool_calls"]:
            key = call["name"] + json.dumps(call["args"], sort_keys=True, ensure_ascii=False)
            seen[key] = seen.get(key, 0) + 1
            if seen[key] > max_repeats:                   # bộ phát hiện lặp
                return {"answer": f"Mình gặp lỗi lặp khi gọi {call['name']}, mình chuyển nhân viên hỗ trợ bạn.",
                        "stop": "loop", "steps": step, "intent": intent}
            fn = TOOLS.get(call["name"])
            try:
                result = fn(**call["args"]) if fn else {"error": f"không có tool {call['name']}"}
            except TypeError as e:                        # model gọi sai tham số
                result = {"error": f"tham số không hợp lệ: {e}"}
            log(f"  step {step}: {call['name']}({call['args']}) -> {json.dumps(result, ensure_ascii=False)}")
            messages.append(tool_msg(call["id"], result))
    return {"answer": f"Mình chưa xử lý xong trong {budget} bước nên chưa có câu trả lời; "
                      "mình chuyển nhân viên hỗ trợ bạn.",
            "stop": "budget", "steps": budget, "intent": intent}
