"""2 Tool đọc trên dữ liệu giả JSON (tính năng 2): tra đơn hàng, tra tồn kho.

Tool không bao giờ raise ra ngoài: lỗi trả về dạng {"error": ...} để agent
biết và báo lại khách thay vì crash hoặc bịa kết quả.
"""
import json
from pathlib import Path

DATA = Path(__file__).resolve().parent / "data"


def _load(name: str) -> dict:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def track_order(order_id: str) -> dict:
    """Tra tình trạng đơn hàng theo mã đơn, ví dụ BN1024."""
    order = _load("orders.json").get(order_id.strip().upper())
    if order is None:
        return {"error": f"không tìm thấy đơn {order_id}"}
    private = {"customer", "phone"}                     # không trả thông tin cá nhân của khách ra ngoài
    return {"order_id": order_id.strip().upper(), **{k: v for k, v in order.items() if k not in private}}


_FILLER = {"size", "còn", "hàng", "không", "shop", "màu", "cỡ"}


def _words(text: str) -> set:
    return {w for w in text.lower().replace("-", " ").split()}


def check_stock(query: str) -> dict:
    """Tra tồn kho theo mã SKU (TSHIRT-WHT-M) hoặc mô tả tự nhiên ('áo thun trắng size L')."""
    inventory = _load("inventory.json")
    q = query.strip().lower()
    tokens = _words(q) - _FILLER
    hits = [{"sku": sku, **item} for sku, item in inventory.items()
            if q == sku.lower()
            or (tokens and tokens <= _words(f"{sku} {item['name']} {item['size']} {item['color']}"))]
    if not hits:
        return {"error": f"không tìm thấy sản phẩm '{query}'"}
    return {"results": hits}


TOOLS = {"track_order": track_order, "check_stock": check_stock}
