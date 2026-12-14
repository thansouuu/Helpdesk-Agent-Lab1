# Helpdesk Agent — Bông Nhỏ Shop

Lab Buổi 1 · Helpdesk Agent tối thiểu.

## Doanh nghiệp hư cấu

**Bông Nhỏ Shop (BN)** — shop thời trang online bán áo thun, quần jean, váy và phụ kiện.
Mã đơn có dạng `BN` + 4 số (ví dụ `BN1024`). Khách liên hệ qua chat/Zalo.

## 5 loại yêu cầu khách hay gửi

| # | Loại yêu cầu | Ví dụ | `intent` |
|---|---|---|---|
| 1 | Tra cứu tình trạng đơn hàng | "Đơn BN1024 của mình đang ở đâu rồi?" | `order_status` |
| 2 | Hỏi còn hàng / còn size | "Áo thun basic size M màu trắng còn không?" | `stock_check` |
| 3 | Đổi trả sản phẩm | "Mình muốn đổi áo đơn BN1031 sang size L" | `return_exchange` |
| 4 | Phí và thời gian giao hàng | "Ship về Đà Nẵng mất mấy ngày, phí bao nhiêu?" | `shipping_info` |
| 5 | Mã giảm giá, khuyến mãi | "Shop có mã giảm cho đơn đầu tiên không?" | `promotion` |

Yêu cầu ngoài 5 loại trên được xếp vào `other`.

## Cấu trúc

| File | Vai trò |
|---|---|
| `src/schemas.py` | Schema Pydantic `IntentResult` (`intent`, `order_id`, `phone`) |
| `src/tools.py`, `src/data/*.json` | 2 Tool đọc: `track_order`, `check_stock` trên dữ liệu giả |
| `src/llm.py` | Gọi LLM, tự rơi về fake khi API lỗi |
| `src/agent.py` | Phân loại ý định + vòng lặp agent (ngân sách bước, bộ phát hiện lặp) |
| `src/run_samples.py` | Chạy 3 câu hỏi mẫu, ghi `runs/buoi1.txt` |
| `src/demo_stop.py` | Minh họa `budget` và `loop` bằng model giả, ghi `runs/buoi1_stop_demo.txt` |

## Chạy

```bash
pip install -r requirements.txt
python src/run_samples.py            # auto: có key thì gọi API, API lỗi thì rơi về fake
python src/run_samples.py --offline  # luôn dùng fake, không cần mạng/key
python src/run_samples.py --real     # chỉ model thật, lỗi thì báo lỗi
```

Để gọi model thật: sao chép `.env.example` thành `.env` và điền `OPENAI_API_KEY`.

## Điều kiện dừng của vòng lặp (do harness kiểm)

- `answer`: model trả lời cuối, không gọi Tool nữa.
- `budget`: hết ngân sách bước (mặc định 8), báo rõ là chưa có câu trả lời.
- `loop`: cùng một lời gọi Tool lặp quá 2 lần thì dừng và chuyển nhân viên.

Vòng lặp dựa trên `s1_03` (vòng lặp + ngân sách bước) và `s1_04` (bộ phát hiện lặp) của giảng viên. Qwen thật hiếm khi lặp nên `python src/demo_stop.py` dùng một model giả "không bao giờ bỏ cuộc" để chứng minh hai điều kiện này hoạt động (kết quả trong `runs/buoi1_stop_demo.txt`).

## Về model giả (fake) và output

Fake là các hàm luật cố định trong `agent.py`, **không phải AI**. Nó giúp repo chạy được khi không có key hoặc khi API của trường lỗi (502/504). Dòng `Backend:` ở đầu `runs/buoi1.txt` cho biết lần chạy đó dùng model thật hay fake.
