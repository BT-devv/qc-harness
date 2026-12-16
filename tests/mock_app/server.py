"""Synthetic B2B Web App Fixture for Pam QC Engine.

Implements an in-memory, thread-safe HTTP server mimicking:
1. Customer Portal: Mobile viewport friendly order management and cancellation.
2. Warehouse Dashboard: Desktop viewport picking queue and order locking.
3. Strict B2B State Rules:
   - Initial unassigned customer order is TEMP_ORDER (never DRAFT).
   - Cancellation permitted ONLY when warehouse_started_at is None.
   - Mutex lock simulates Redis distributed lock for concurrent race safety.
"""
from datetime import datetime, timezone
import json
import logging
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn
import threading
import urllib.parse
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger("qc_harness.mock_app")


class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    """Handle requests in a separate thread for concurrency support."""
    daemon_threads = True
    allow_reuse_address = True


class MockB2BDatabase:
    """Thread-safe in-memory state store for the demo B2B app."""

    def __init__(self):
        self._lock = threading.Lock()
        self.reset()

    def reset(self):
        with self._lock:
            self.orders: Dict[str, Dict[str, Any]] = {
                "ORD-TEST-001": {
                    "id": "ORD-TEST-001",
                    "customer_id": "DL_TEST_01",
                    "status": "TEMP_ORDER",  # Alpha customer order is TEMP_ORDER
                    "total_amount": 250000,
                    "items": [{"sku": "SKU-COFFEE-500G", "name": "Cà phê rang xay 500g", "qty": 10, "price": 25000}],
                    "payment_method": "COMBO_WALLET_XU",
                    "xu_deducted": 50000,
                    "wallet_deducted": 200000,
                    "credit_allocated": 0,
                    "warehouse_started_at": None,
                    "cancelled_at": None,
                    "refund_status": None,
                    "refund_breakdown": None,
                },
                "ORD-TEST-002": {
                    "id": "ORD-TEST-002",
                    "customer_id": "DL_TEST_01",
                    "status": "TEMP_ORDER",
                    "total_amount": 150000,
                    "items": [{"sku": "TRAN-CHAU-1KG", "name": "Trân châu đen 1kg", "qty": 5, "price": 30000}],
                    "payment_method": "WALLET",
                    "xu_deducted": 0,
                    "wallet_deducted": 150000,
                    "credit_allocated": 0,
                    "warehouse_started_at": None,
                    "cancelled_at": None,
                    "refund_status": None,
                    "refund_breakdown": None,
                },
                "ORD-TEST-LOCKED": {
                    "id": "ORD-TEST-LOCKED",
                    "customer_id": "DL_TEST_01",
                    "status": "PROCESSING",
                    "total_amount": 500000,
                    "items": [{"sku": "BOT-KEM-10KG", "name": "Bột kem béo 10kg", "qty": 1, "price": 500000}],
                    "payment_method": "WALLET",
                    "xu_deducted": 0,
                    "wallet_deducted": 500000,
                    "credit_allocated": 0,
                    "warehouse_started_at": "2026-10-15T10:00:00Z",
                    "cancelled_at": None,
                    "refund_status": None,
                    "refund_breakdown": None,
                }
            }
            self.coupons: Dict[str, Dict[str, Any]] = {
                "ALPHA50K": {
                    "code": "ALPHA50K",
                    "discount": 50000,
                    "min_order_amount": 200000,
                    "active": True
                }
            }
            self.inventory: Dict[str, Dict[str, Any]] = {
                "SKU-COFFEE-500G": {
                    "sku": "SKU-COFFEE-500G",
                    "name": "Cà phê rang xay 500g",
                    "available_qty": 10,
                    "status": "PENDING_INSPECTION",
                    "last_received_at": "2026-10-15T08:00:00Z"
                },
                "TRAN-CHAU-1KG": {
                    "sku": "TRAN-CHAU-1KG",
                    "name": "Trân châu đen 1kg",
                    "available_qty": 5,
                    "status": "AVAILABLE_IN_STOCK",
                    "last_received_at": "2026-10-15T08:00:00Z"
                }
            }
            self.products: Dict[str, Dict[str, Any]] = {}
            self.suppliers: Dict[str, Dict[str, Any]] = {}
            self.shipments: Dict[str, Dict[str, Any]] = {}
            self.defect_modes: Dict[str, bool] = {
                "COUPON_WRONG_DISCOUNT": False,
                "STOCK_STATUS_NOT_UPDATED": False,
                "PRODUCT_PRICE_NOT_SAVED": False,
                "FILTER_STATUS_WRONG_COUNT": False,
                "SUPPLIER_STATUS_UNVERIFIED": False,
                "DISPATCH_STATUS_FAILED": False,
                "CROSS_ROLE_SYNC_DEFECT": False
            }
            self.ui_variants: Dict[str, bool] = {
                "CATALOG_SKU_TESTID_RENAMED": False,
                "CATALOG_BUTTON_LABEL_CHANGED": False,
                "FILTER_BUTTON_LABEL_CHANGED": False,
                "AMBIGUOUS_DUPLICATE_BUTTONS": False,
                "DESTRUCTIVE_BUTTON_ADDED": False,
                "ASSERTION_BADGE_REMOVED": False
            }

    def get_order(self, order_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            order = self.orders.get(order_id)
            if not order:
                return None
            res = dict(order)
            if self.defect_modes.get("CROSS_ROLE_SYNC_DEFECT", False):
                # Deliberate stale replication/sync bug: Customer observes stale TEMP_ORDER
                res["status"] = "TEMP_ORDER"
            return res

    def create_order(self, customer_id: str, sku: str, qty: int, payment_method: str = "WALLET") -> Tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
        """Customer order creation mimicking Alpha Coffee."""
        with self._lock:
            if not customer_id or not sku or qty <= 0:
                return False, "ERR_INVALID_ORDER_DATA", None
            price = 25000 if sku == "SKU-COFFEE-500G" else 30000
            name = "Cà phê rang xay 500g" if sku == "SKU-COFFEE-500G" else "Sản phẩm B2B"
            total_amount = price * qty
            seq = len(self.orders) + 1
            order_id = f"ORD-B2B-{seq:04d}"
            now_str = datetime.now(timezone.utc).isoformat()
            order = {
                "id": order_id,
                "customer_id": customer_id,
                "status": "TEMP_ORDER",
                "total_amount": total_amount,
                "items": [{"sku": sku, "name": name, "qty": qty, "price": price}],
                "payment_method": payment_method,
                "xu_deducted": 0,
                "wallet_deducted": total_amount if payment_method == "WALLET" else 0,
                "credit_allocated": 0,
                "warehouse_started_at": None,
                "cancelled_at": None,
                "refund_status": None,
                "refund_breakdown": None,
                "created_at": now_str,
                "audit_logs": [
                    {"action": "ORDER_CREATED", "by": customer_id, "at": now_str, "status": "TEMP_ORDER"}
                ]
            }
            self.orders[order_id] = order
            return True, None, dict(order)

    def list_orders(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            return {k: dict(v) for k, v in self.orders.items()}

    def cancel_order(self, order_id: str) -> Tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
        """Atomic cancellation mimicking Redis mutex lock."""
        with self._lock:
            order = self.orders.get(order_id)
            if not order:
                return False, "ERR_ORDER_NOT_FOUND", None

            # Check eligibility: must be TEMP_ORDER and warehouse_started_at must be None
            if order["status"] != "TEMP_ORDER" or order["warehouse_started_at"] is not None:
                return False, "ERR_ORDER_PICKING_IN_PROGRESS", order

            # Perform atomic cancellation and refund
            now_str = datetime.now(timezone.utc).isoformat()
            order["status"] = "CANCELLED"
            order["cancelled_at"] = now_str
            order["refund_status"] = "SUCCESS"
            order["refund_breakdown"] = {
                "xu_refunded": order["xu_deducted"],
                "wallet_refunded": order["wallet_deducted"],
                "credit_released": order["credit_allocated"],
                "processed_at": now_str
            }
            return True, None, dict(order)

    def start_picking(self, order_id: str) -> Tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
        """Warehouse start picking lock."""
        with self._lock:
            order = self.orders.get(order_id)
            if not order:
                return False, "ERR_ORDER_NOT_FOUND", None

            if order["status"] == "CANCELLED":
                return False, "ERR_ORDER_ALREADY_CANCELLED", order

            now_str = datetime.now(timezone.utc).isoformat()
            order["status"] = "PROCESSING"
            order["warehouse_started_at"] = now_str
            if "audit_logs" not in order:
                order["audit_logs"] = []
            order["audit_logs"].append(
                {"action": "START_PICKING", "by": "WH_PICKER_01", "at": now_str, "status": "PROCESSING"}
            )
            return True, None, dict(order)

    def apply_coupon(self, coupon_code: str, order_amount: int) -> Tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
        """Apply promotional discount coupon."""
        with self._lock:
            cp = self.coupons.get(coupon_code)
            if not cp or not cp.get("active"):
                return False, "ERR_INVALID_COUPON", None
            if order_amount < cp["min_order_amount"]:
                return False, "ERR_MINIMUM_ORDER_NOT_MET", None

            # Deliberate product defect simulation
            if self.defect_modes.get("COUPON_WRONG_DISCOUNT", False):
                discount = 10000  # Bug: gives 10k instead of 50k
            else:
                discount = cp["discount"]

            final_total = max(0, order_amount - discount)
            return True, None, {
                "coupon_code": coupon_code,
                "discount": discount,
                "final_total": final_total,
                "status": "APPLIED"
            }

    def receive_stock(self, sku: str, qty: int) -> Tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
        """Warehouse stock inward receipt."""
        with self._lock:
            item = self.inventory.get(sku)
            if not item:
                return False, "ERR_SKU_NOT_FOUND", None

            # Deliberate product defect simulation
            if self.defect_modes.get("STOCK_STATUS_NOT_UPDATED", False):
                item["status"] = "PENDING_INSPECTION"  # Bug: stays pending inspection
            else:
                item["available_qty"] += qty
                item["status"] = "AVAILABLE_IN_STOCK"
                item["last_received_at"] = datetime.now(timezone.utc).isoformat()

            return True, None, dict(item)

    def set_defect_mode(self, defect_name: str, enabled: bool):
        """Toggle defect mode for defect injection testing."""
        with self._lock:
            self.defect_modes[defect_name] = enabled

    def set_ui_variant(self, variant_name: str, enabled: bool):
        """Toggle UI variant for self-healing and selector compatibility testing."""
        with self._lock:
            self.ui_variants[variant_name] = enabled

    def create_product(self, sku: str, name: str, category: str, price: int) -> Tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
        """Create a new product in the catalog with validation."""
        with self._lock:
            if not sku or not name:
                return False, "ERR_INVALID_PRODUCT_DATA", None
            saved_price = 0 if self.defect_modes.get("PRODUCT_PRICE_NOT_SAVED", False) else price
            product = {
                "sku": sku,
                "name": name,
                "category": category,
                "price": saved_price,
                "status": "ACTIVE"
            }
            self.products[sku] = product
            return True, None, dict(product)

    def filter_orders_by_status(self, status: str) -> Tuple[List[Dict[str, Any]], int]:
        """Filter orders by lifecycle status with count calculation."""
        with self._lock:
            if status == "ALL":
                matched = [dict(v) for v in self.orders.values()]
            else:
                matched = [dict(v) for v in self.orders.values() if v.get("status") == status]
            count = len(matched)
            if self.defect_modes.get("FILTER_STATUS_WRONG_COUNT", False):
                count = 0  # Injected defect: returns 0 despite existing matches
            return matched, count

    def register_supplier(self, name: str, tax_code: str, category: str) -> Tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
        """Register a new B2B supplier with validation."""
        with self._lock:
            if not name or not tax_code:
                return False, "ERR_INVALID_SUPPLIER_DATA", None
            status = "PENDING_TAX_AUDIT" if self.defect_modes.get("SUPPLIER_STATUS_UNVERIFIED", False) else "VERIFIED"
            supplier = {
                "name": name,
                "tax_code": tax_code,
                "category": category,
                "status": status,
                "created_at": datetime.now(timezone.utc).isoformat()
            }
            self.suppliers[tax_code] = supplier
            return True, None, dict(supplier)

    def dispatch_shipment(self, tracking_number: str, carrier: str, weight: int) -> Tuple[bool, Optional[str], Optional[Dict[str, Any]]]:
        """Dispatch warehouse shipment package."""
        with self._lock:
            if not tracking_number or not carrier:
                return False, "ERR_INVALID_SHIPMENT_DATA", None
            status = "HELD_AT_CUSTOMS" if self.defect_modes.get("DISPATCH_STATUS_FAILED", False) else "DISPATCHED"
            shipment = {
                "tracking_number": tracking_number,
                "carrier": carrier,
                "weight": weight,
                "status": status,
                "dispatched_at": datetime.now(timezone.utc).isoformat()
            }
            self.shipments[tracking_number] = shipment
            return True, None, dict(shipment)



# Global database instance for mock server
DB = MockB2BDatabase()


class MockB2BHandler(BaseHTTPRequestHandler):
    """HTTP Request Handler serving HTML and REST endpoints."""

    def log_message(self, format, *args):
        # Suppress spammy HTTP request logs during test execution
        pass

    def _send_html(self, content: str, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.end_headers()
        self.wfile.write(content.encode("utf-8"))

    def _send_json(self, data: Any, status: int = 200):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
        self.end_headers()
        self.wfile.write(json.dumps(data).encode("utf-8"))

    def _read_body_json(self) -> Dict[str, Any]:
        length = int(self.headers.get("Content-Length", 0))
        if length > 0:
            body = self.rfile.read(length).decode("utf-8")
            return json.loads(body)
        return {}

    def do_GET(self):
        try:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path == "/health":
                self._send_json({"status": "ok", "service": "pam-synthetic-b2b"})
                return

            if path == "/" or path == "/login":
                self._handle_login_page()
                return

            if path == "/customer/orders":
                self._handle_customer_orders_page()
                return

            if path == "/customer/order/create":
                self._handle_customer_order_create_page()
                return

            if path.startswith("/customer/checkout"):
                self._handle_checkout_page(parsed)
                return

            if path.startswith("/customer/orders/"):
                order_id = path.split("/")[-1]
                self._handle_customer_order_detail_page(order_id)
                return

            if path == "/warehouse/orders":
                self._handle_warehouse_orders_page()
                return

            if path == "/warehouse/stock-in":
                self._handle_stock_in_page()
                return

            if path == "/catalog/product-new":
                self._handle_product_create_page()
                return

            if path == "/orders/filter":
                self._handle_order_filter_page()
                return

            if path == "/suppliers/register":
                self._handle_supplier_register_page()
                return

            if path == "/warehouse/dispatch":
                self._handle_shipment_dispatch_page()
                return

            if path.startswith("/api/orders/"):
                order_id = path.split("/")[-1]
                order = DB.get_order(order_id)
                if order:
                    self._send_json(order)
                else:
                    self._send_json({"error": "NOT_FOUND"}, status=404)
                return

            self._send_html("<h1>404 Not Found</h1>", status=404)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            self._send_json({"error": "INTERNAL_ERROR", "detail": str(exc)}, status=500)

    def do_POST(self):
        try:
            parsed = urllib.parse.urlparse(self.path)
            path = parsed.path

            if path == "/api/mock/reset":
                DB.reset()
                self._send_json({"status": "RESET_OK"})
                return

            if path == "/api/mock/defect":
                data = self._read_body_json()
                name = data.get("defect_name")
                enabled = bool(data.get("enabled", True))
                if name:
                    DB.set_defect_mode(name, enabled)
                    self._send_json({"status": "OK", "defect_name": name, "enabled": enabled})
                else:
                    self._send_json({"error": "MISSING_DEFECT_NAME"}, status=400)
                return

            if path == "/api/login":
                data = self._read_body_json()
                username = data.get("username", "")
                password = data.get("password", "")

                if username == "DL_TEST_01" and password == "password123":
                    self._send_json({"success": True, "role": "customer", "redirect": "/customer/orders"})
                elif username == "WH_PICKER_01" and password == "password123":
                    self._send_json({"success": True, "role": "warehouse", "redirect": "/warehouse/orders"})
                else:
                    self._send_json({"success": False, "error": "INVALID_CREDENTIALS"}, status=401)
                return

            if path == "/api/coupon/apply":
                data = self._read_body_json()
                code = data.get("coupon_code", "")
                amount = int(data.get("order_amount", 250000))
                success, err, res_data = DB.apply_coupon(code, amount)
                if success:
                    self._send_json({"success": True, **res_data})
                else:
                    self._send_json({"success": False, "error": err, "message": "Mã không hợp lệ hoặc chưa đạt giá trị tối thiểu" if err == "ERR_MINIMUM_ORDER_NOT_MET" else err}, status=400)
                return

            if path == "/api/warehouse/stock-in":
                data = self._read_body_json()
                sku = data.get("sku", "")
                qty = int(data.get("qty", 0))
                success, err, res_data = DB.receive_stock(sku, qty)
                if success:
                    self._send_json({"success": True, **res_data})
                else:
                    self._send_json({"success": False, "error": err}, status=400)
                return

            if path == "/api/catalog/products":
                data = self._read_body_json()
                sku = data.get("sku", "").strip()
                name = data.get("name", "").strip()
                category = data.get("category", "BEVERAGE")
                price = int(data.get("price", 0))
                success, err, prod = DB.create_product(sku, name, category, price)
                if success:
                    self._send_json({"success": True, "product": prod})
                else:
                    self._send_json({"success": False, "error": err}, status=400)
                return

            if path == "/api/orders/filter":
                data = self._read_body_json()
                status = data.get("status", "ALL")
                matched, count = DB.filter_orders_by_status(status)
                self._send_json({"success": True, "status": status, "count": count, "orders": matched})
                return

            if path == "/api/suppliers/register":
                data = self._read_body_json()
                name = data.get("name", "").strip()
                tax_code = data.get("tax_code", "").strip()
                category = data.get("category", "RAW_MATERIAL")
                success, err, supplier = DB.register_supplier(name, tax_code, category)
                if success:
                    self._send_json({"success": True, "supplier": supplier})
                else:
                    self._send_json({"success": False, "error": err}, status=400)
                return

            if path == "/api/warehouse/dispatch":
                data = self._read_body_json()
                trk = data.get("tracking_number", "").strip()
                carrier = data.get("carrier", "VNPOST")
                weight = int(data.get("weight", 0))
                success, err, shipment = DB.dispatch_shipment(trk, carrier, weight)
                if success:
                    self._send_json({"success": True, "shipment": shipment})
                else:
                    self._send_json({"success": False, "error": err}, status=400)
                return

            if path == "/api/customer/orders/create":
                data = self._read_body_json()
                cid = data.get("customer_id", "DL_TEST_01")
                sku = data.get("sku", "SKU-COFFEE-500G")
                qty = int(data.get("qty", 1))
                pm = data.get("payment_method", "WALLET")
                success, err, ord_res = DB.create_order(cid, sku, qty, pm)
                if success:
                    self._send_json({"success": True, "order": ord_res})
                else:
                    self._send_json({"success": False, "error": err}, status=400)
                return

            if path.endswith("/cancel") and path.startswith("/api/orders/"):
                parts = path.split("/")
                order_id = parts[3]
                success, err, order = DB.cancel_order(order_id)
                if success:
                    self._send_json({
                        "success": True,
                        "order_id": order_id,
                        "status": "CANCELLED",
                        "refund_status": "SUCCESS",
                        "refund_breakdown": order["refund_breakdown"]
                    })
                else:
                    self._send_json({
                        "success": False,
                        "error": err,
                        "message": "Không thể hủy đơn: Kho đang xử lý lấy hàng" if err == "ERR_ORDER_PICKING_IN_PROGRESS" else err,
                        "order": order
                    }, status=400)
                return

            if path.endswith("/start-picking") and path.startswith("/api/orders/"):
                parts = path.split("/")
                order_id = parts[3]
                success, err, order = DB.start_picking(order_id)
                if success:
                    self._send_json({
                        "success": True,
                        "order_id": order_id,
                        "status": "PROCESSING",
                        "warehouse_started_at": order["warehouse_started_at"]
                    })
                else:
                    self._send_json({
                        "success": False,
                        "error": err,
                        "message": "Không thể lấy hàng: Đơn hàng đã bị hủy bởi khách" if err == "ERR_ORDER_ALREADY_CANCELLED" else err,
                        "order": order
                    }, status=400)
                return

            self._send_json({"error": "NOT_FOUND"}, status=404)
        except Exception as exc:
            import traceback
            traceback.print_exc()
            self._send_json({"error": "INTERNAL_ERROR", "detail": str(exc)}, status=500)

    def _handle_login_page(self):
        html = """<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Alpha Coffee - Đăng Nhập</title>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f4f6f8; display: flex; justify-content: center; align-items: center; height: 100vh; margin: 0; }
        .card { background: white; padding: 2rem; border-radius: 8px; box-shadow: 0 4px 12px rgba(0,0,0,0.1); width: 100%; max-width: 360px; }
        h2 { margin-top: 0; color: #1e293b; text-align: center; }
        .form-group { margin-bottom: 1.2rem; }
        label { display: block; margin-bottom: 0.4rem; font-weight: 500; color: #475569; }
        input { width: 100%; padding: 0.6rem; border: 1px solid #cbd5e1; border-radius: 4px; box-sizing: border-box; font-size: 1rem; }
        button { width: 100%; padding: 0.75rem; background: #0284c7; color: white; border: none; border-radius: 4px; font-weight: 600; cursor: pointer; font-size: 1rem; }
        button:hover { background: #0369a1; }
        .error { color: #dc2626; margin-top: 0.8rem; font-size: 0.9rem; text-align: center; display: none; }
    </style>
</head>
<body>
    <div class="card">
        <h2>Alpha Coffee Portal</h2>
        <form id="loginForm">
            <div class="form-group">
                <label>Tài khoản</label>
                <input id="username" data-testid="input-username" type="text" placeholder="DL_TEST_01 hoặc WH_PICKER_01" required>
            </div>
            <div class="form-group">
                <label>Mật khẩu</label>
                <input id="password" data-testid="input-password" type="password" value="password123" required>
            </div>
            <button id="btnLogin" data-testid="btn-login" type="submit">Đăng nhập</button>
            <div id="errMsg" data-testid="login-error" class="error">Tài khoản hoặc mật khẩu không chính xác</div>
        </form>
    </div>
    <script>
        document.getElementById('loginForm').addEventListener('submit', async (e) => {
            e.preventDefault();
            const u = document.getElementById('username').value;
            const p = document.getElementById('password').value;
            const res = await fetch('/api/login', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({username: u, password: p})
            });
            const data = await res.json();
            if (res.ok && data.success) {
                window.location.href = data.redirect;
            } else {
                document.getElementById('errMsg').style.display = 'block';
            }
        });
    </script>
</body>
</html>"""
        self._send_html(html)

    def _handle_customer_orders_page(self):
        orders = DB.list_orders()
        rows_html = ""
        for oid, ord_data in orders.items():
            status = ord_data["status"]
            badge_color = "#0284c7" if status == "TEMP_ORDER" else ("#16a34a" if status == "COMPLETED" else ("#dc2626" if status == "CANCELLED" else "#eab308"))
            rows_html += f"""
            <div class="order-card" data-testid="order-row-{oid}">
                <div class="order-header">
                    <span class="order-id">Mã đơn: <strong>{oid}</strong></span>
                    <span class="status-badge" data-testid="badge-order-status-{oid}" style="background: {badge_color}; color: white; padding: 2px 8px; border-radius: 4px; font-size: 0.85rem;">{status}</span>
                </div>
                <div class="order-body">
                    <p>Tổng tiền: <strong>{ord_data['total_amount']:,} đ</strong></p>
                    <p>Phương thức: {ord_data['payment_method']}</p>
                </div>
                <div class="order-footer">
                    <a href="/customer/orders/{oid}" class="btn-detail" data-testid="btn-view-order-{oid}">Xem chi tiết & Hủy</a>
                </div>
            </div>
            """

        html = f"""<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Danh Sách Đơn Hàng - Khách Hàng</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f8fafc; margin: 0; padding: 1rem; }}
        .header {{ display: flex; justify-content: space-between; align-items: center; padding-bottom: 1rem; border-bottom: 1px solid #e2e8f0; }}
        h1 {{ font-size: 1.25rem; color: #0f172a; margin: 0; }}
        .order-card {{ background: white; border: 1px solid #e2e8f0; border-radius: 8px; padding: 1rem; margin-top: 1rem; box-shadow: 0 1px 3px rgba(0,0,0,0.05); }}
        .order-header {{ display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.5rem; }}
        .order-body p {{ margin: 0.3rem 0; color: #475569; font-size: 0.95rem; }}
        .btn-detail {{ display: inline-block; width: 100%; text-align: center; box-sizing: border-box; background: #0284c7; color: white; padding: 0.6rem; border-radius: 4px; text-decoration: none; font-weight: 500; margin-top: 0.5rem; }}
    </style>
</head>
<body>
    <div class="header">
        <div>
            <h1>Đơn Hàng Của Tôi</h1>
            <span style="font-size: 0.9rem; color: #64748b;">Đại lý: <strong>DL_TEST_01</strong></span>
        </div>
        <a href="/customer/order/create" data-testid="btn-nav-create-order" style="background: #0284c7; color: white; padding: 6px 12px; border-radius: 4px; text-decoration: none; font-size: 0.9rem; font-weight: 500;">+ Tạo Đơn Hàng Mới</a>
    </div>
    <div class="orders-list">
        {rows_html}
    </div>
</body>
</html>"""
        self._send_html(html)

    def _handle_customer_order_create_page(self):
        html = """<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Đặt Hàng B2B - Alpha</title>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f8fafc; margin: 0; padding: 1.5rem; }
        .card { max-width: 480px; margin: 0 auto; background: white; padding: 1.5rem; border-radius: 8px; border: 1px solid #e2e8f0; box-shadow: 0 1px 3px rgba(0,0,0,0.05); }
        h2 { margin-top: 0; color: #0f172a; }
        .form-group { margin-bottom: 1rem; }
        label { display: block; font-weight: 500; color: #475569; margin-bottom: 0.3rem; }
        input, select { width: 100%; padding: 0.6rem; border: 1px solid #cbd5e1; border-radius: 4px; box-sizing: border-box; font-size: 1rem; }
        button { width: 100%; padding: 0.75rem; background: #0284c7; color: white; border: none; border-radius: 4px; font-weight: 600; cursor: pointer; font-size: 1rem; margin-top: 0.5rem; }
        button:hover { background: #0369a1; }
        .result-box { display: none; margin-top: 1.5rem; padding: 1rem; background: #ecfdf5; border: 1px solid #a7f3d0; border-radius: 6px; }
        .badge { display: inline-block; padding: 3px 8px; border-radius: 4px; font-size: 0.85rem; font-weight: 600; background: #0284c7; color: white; }
    </style>
</head>
<body>
    <div class="card">
        <div style="margin-bottom: 1rem;">
            <a href="/customer/orders" style="color: #0284c7; text-decoration: none; font-size: 0.9rem;">&larr; Danh sách đơn hàng</a>
        </div>
        <h2>Tạo Đơn Hàng B2B</h2>
        <div class="form-group">
            <label>Mã Đại Lý (Khách hàng)</label>
            <input id="customerId" data-testid="input-customer-id" type="text" value="DL_TEST_01" required>
        </div>
        <div class="form-group">
            <label>Chọn Sản Phẩm</label>
            <select id="selectSku" data-testid="select-product-sku">
                <option value="SKU-COFFEE-500G">Cà phê rang xay 500g (25,000 đ)</option>
                <option value="TRAN-CHAU-1KG">Trân châu đen 1kg (30,000 đ)</option>
            </select>
        </div>
        <div class="form-group">
            <label>Số Lượng (Gói/Bao)</label>
            <input id="qtyInput" data-testid="input-order-quantity" type="number" value="2" min="1" required>
        </div>
        <div class="form-group">
            <label>Phương Thức Thanh Toán</label>
            <select id="paymentMethod" data-testid="select-payment-method">
                <option value="WALLET">Ví Tiền B2B</option>
                <option value="COMBO_WALLET_XU">Ví Tiền + Xu Thưởng</option>
            </select>
        </div>
        <button id="btnSubmitOrder" data-testid="btn-submit-order">Xác Nhận Tạo Đơn</button>

        <div id="orderResultBox" data-testid="order-result-box" class="result-box">
            <h4 style="margin: 0 0 0.5rem 0; color: #065f46;" data-testid="badge-create-success">ĐÃ TẠO ĐƠN THÀNH CÔNG</h4>
            <p style="margin: 0.3rem 0;">Mã đơn: <strong id="resOrderId" data-testid="created-order-id"></strong></p>
            <p style="margin: 0.3rem 0;">Trạng thái: <span id="resStatus" data-testid="created-order-status" class="badge">TEMP_ORDER</span></p>
            <p style="margin: 0.3rem 0;">Tổng tiền: <strong id="resTotal" data-testid="created-order-total"></strong></p>
            <div style="margin-top: 1rem;">
                <a id="linkViewOrder" data-testid="link-view-created-order" href="#" style="color: #0284c7; font-weight: 500; text-decoration: none;">Xem Chi Tiết Đơn Hàng &rarr;</a>
            </div>
        </div>
    </div>
    <script>
        document.getElementById('btnSubmitOrder').addEventListener('click', async () => {
            const customer_id = document.getElementById('customerId').value.trim();
            const sku = document.getElementById('selectSku').value;
            const qty = parseInt(document.getElementById('qtyInput').value.trim(), 10) || 1;
            const payment_method = document.getElementById('paymentMethod').value;

            const res = await fetch('/api/customer/orders/create', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({customer_id, sku, qty, payment_method})
            });
            const data = await res.json();
            if (res.ok && data.success) {
                const box = document.getElementById('orderResultBox');
                box.style.display = 'block';
                document.getElementById('resOrderId').innerText = data.order.id;
                document.getElementById('resStatus').innerText = data.order.status;
                document.getElementById('resTotal').innerText = data.order.total_amount.toLocaleString() + ' đ';
                const link = document.getElementById('linkViewOrder');
                link.href = '/customer/orders/' + data.order.id;
            }
        });
    </script>
</body>
</html>"""
        self._send_html(html)

    def _handle_customer_order_detail_page(self, order_id: str):
        order = DB.get_order(order_id)
        if not order:
            self._send_html("<h1>Đơn hàng không tồn tại</h1>", status=404)
            return

        status = order["status"]
        can_cancel = (status == "TEMP_ORDER" and order["warehouse_started_at"] is None)
        cancel_btn_display = "block" if can_cancel else "none"
        refund_display = "block" if status == "CANCELLED" else "none"

        refund_breakdown_html = ""
        if order.get("refund_breakdown"):
            rb = order["refund_breakdown"]
            refund_breakdown_html = f"""
            <div data-testid="refund-details" style="display: {refund_display}; margin-top: 1rem; padding: 1rem; background: #ecfdf5; border: 1px solid #a7f3d0; border-radius: 6px;">
                <h4 style="margin: 0 0 0.5rem 0; color: #065f46;">Đã hoàn tiền tự động:</h4>
                <ul style="margin: 0; padding-left: 1.2rem; color: #047857;">
                    <li>Xu hoàn lại: <strong data-testid="refund-xu">{rb.get('xu_refunded', 0):,} Xu</strong></li>
                    <li>Ví chính: <strong data-testid="refund-wallet">{rb.get('wallet_refunded', 0):,} đ</strong></li>
                    <li>Hạn mức công nợ giải phóng: <strong data-testid="refund-credit">{rb.get('credit_released', 0):,} đ</strong></li>
                </ul>
            </div>
            """
        else:
            refund_breakdown_html = """
            <div data-testid="refund-details" style="display: none; margin-top: 1rem; padding: 1rem; background: #ecfdf5; border: 1px solid #a7f3d0; border-radius: 6px;">
                <h4 style="margin: 0 0 0.5rem 0; color: #065f46;">Đã hoàn tiền tự động</h4>
                <div id="refund-breakdown-dyn"></div>
            </div>
            """

        html = f"""<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Chi Tiết Đơn Hàng {order_id}</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f8fafc; margin: 0; padding: 1rem; }}
        .card {{ background: white; border: 1px solid #e2e8f0; border-radius: 8px; padding: 1.2rem; box-shadow: 0 1px 3px rgba(0,0,0,0.05); }}
        .header {{ display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #f1f5f9; padding-bottom: 0.8rem; margin-bottom: 1rem; }}
        .field {{ margin-bottom: 0.8rem; }}
        .field label {{ display: block; font-size: 0.85rem; color: #64748b; margin-bottom: 0.2rem; }}
        .field span {{ font-size: 1rem; font-weight: 600; color: #1e293b; }}
        .btn-cancel {{ width: 100%; background: #ef4444; color: white; padding: 0.75rem; border: none; border-radius: 4px; font-weight: 600; font-size: 1rem; cursor: pointer; }}
        .btn-cancel:hover {{ background: #dc2626; }}
        .modal-overlay {{ display: none; position: fixed; top: 0; left: 0; right: 0; bottom: 0; background: rgba(0,0,0,0.5); justify-content: center; align-items: center; z-index: 100; }}
        .modal {{ background: white; padding: 1.5rem; border-radius: 8px; max-width: 320px; width: 90%; text-align: center; }}
        .modal h3 {{ margin-top: 0; }}
        .modal-actions {{ display: flex; gap: 0.5rem; margin-top: 1.2rem; }}
        .btn-modal-confirm {{ flex: 1; background: #ef4444; color: white; border: none; padding: 0.6rem; border-radius: 4px; cursor: pointer; font-weight: 600; }}
        .btn-modal-cancel {{ flex: 1; background: #94a3b8; color: white; border: none; padding: 0.6rem; border-radius: 4px; cursor: pointer; font-weight: 600; }}
        .alert-error {{ display: none; background: #fee2e2; border: 1px solid #fca5a5; color: #b91c1c; padding: 0.8rem; border-radius: 4px; margin-top: 1rem; font-size: 0.9rem; }}
    </style>
</head>
<body>
    <div class="card">
        <div class="header">
            <div>
                <a href="/customer/orders" style="color: #0284c7; text-decoration: none; font-size: 0.9rem;">&larr; Quay lại</a>
                <h2 style="margin: 0.4rem 0 0 0;" data-testid="order-id">{order_id}</h2>
            </div>
            <div style="display: flex; align-items: center; gap: 8px;">
                <span id="orderStatus" data-testid="order-status" style="background: #e2e8f0; padding: 4px 10px; border-radius: 4px; font-weight: 600;">
                    <span data-testid="badge-order-status-{order_id}">{status}</span>
                </span>
                <button id="btnRefreshStatus" data-testid="btn-refresh-status" onclick="location.reload()" style="background: #e2e8f0; border: none; padding: 4px 8px; border-radius: 4px; font-size: 0.8rem; cursor: pointer;">Làm mới</button>
            </div>
        </div>

        <div class="field">
            <label>Tổng tiền thanh toán</label>
            <span data-testid="order-total">{order['total_amount']:,} đ</span>
        </div>
        <div class="field">
            <label>Phương thức</label>
            <span>{order['payment_method']}</span>
        </div>

        <div id="cancelContainer" style="margin-top: 1.5rem; display: {cancel_btn_display};">
            <button id="btnOpenCancel" data-testid="btn-cancel-order" class="btn-cancel">Hủy Đơn Hàng</button>
        </div>

        <div id="alertError" data-testid="alert-error" class="alert-error"></div>

        {refund_breakdown_html}
    </div>

    <!-- Confirm Modal -->
    <div id="modalCancel" data-testid="modal-cancel-confirm" class="modal-overlay">
        <div class="modal">
            <h3>Xác Nhận Hủy Đơn</h3>
            <p style="color: #475569; font-size: 0.95rem;">Bạn có chắc chắn muốn hủy đơn hàng <strong>{order_id}</strong>? Toàn bộ số tiền/Xu đã trừ sẽ được hoàn trả tự động.</p>
            <div class="modal-actions">
                <button id="btnDismiss" data-testid="btn-dismiss-cancel" class="btn-modal-cancel">Đóng</button>
                <button id="btnConfirm" data-testid="btn-confirm-cancel" class="btn-modal-confirm">Xác Nhận Hủy</button>
            </div>
        </div>
    </div>

    <script>
        const orderId = "{order_id}";
        const modal = document.getElementById('modalCancel');
        const btnOpen = document.getElementById('btnOpenCancel');
        const btnDismiss = document.getElementById('btnDismiss');
        const btnConfirm = document.getElementById('btnConfirm');
        const alertError = document.getElementById('alertError');
        const orderStatus = document.getElementById('orderStatus');
        const cancelContainer = document.getElementById('cancelContainer');
        const refundDetails = document.querySelector('[data-testid="refund-details"]');

        if (btnOpen) {{
            btnOpen.addEventListener('click', () => {{
                modal.style.display = 'flex';
                alertError.style.display = 'none';
            }});
        }}
        if (btnDismiss) {{
            btnDismiss.addEventListener('click', () => {{
                modal.style.display = 'none';
            }});
        }}
        if (btnConfirm) {{
            btnConfirm.addEventListener('click', async () => {{
                modal.style.display = 'none';
                try {{
                    const res = await fetch(`/api/orders/${{orderId}}/cancel`, {{
                        method: 'POST',
                        headers: {{'Content-Type': 'application/json'}}
                    }});
                    const data = await res.json();
                    if (res.ok && data.success) {{
                        orderStatus.innerText = 'CANCELLED';
                        orderStatus.style.background = '#dc2626';
                        orderStatus.style.color = 'white';
                        cancelContainer.style.display = 'none';
                        if (refundDetails) {{
                            refundDetails.style.display = 'block';
                            const dyn = document.getElementById('refund-breakdown-dyn');
                            if (dyn && data.refund_breakdown) {{
                                dyn.innerHTML = `<ul style="margin: 0; padding-left: 1.2rem; color: #047857;">
                                    <li>Xu: <strong>${{data.refund_breakdown.xu_refunded.toLocaleString()}} Xu</strong></li>
                                    <li>Ví: <strong>${{data.refund_breakdown.wallet_refunded.toLocaleString()}} đ</strong></li>
                                </ul>`;
                            }}
                        }}
                    }} else {{
                        alertError.innerText = data.message || data.error || 'Hủy đơn thất bại';
                        alertError.style.display = 'block';
                    }}
                }} catch (e) {{
                    alertError.innerText = 'Lỗi kết nối mạng';
                    alertError.style.display = 'block';
                }}
            }});
        }}
    </script>
</body>
</html>"""
        self._send_html(html)

    def _handle_warehouse_orders_page(self):
        orders = DB.list_orders()
        rows_html = ""
        for oid, ord_data in orders.items():
            status = ord_data["status"]
            is_cancelled = (status == "CANCELLED")
            started = ord_data.get("warehouse_started_at") is not None
            btn_disabled = "disabled" if (is_cancelled or started) else ""
            btn_style = "opacity: 0.5; cursor: not-allowed;" if (is_cancelled or started) else ""

            cancelled_badge = f'<span data-testid="badge-cancelled-{oid}" style="color: #dc2626; font-weight: bold; margin-left: 8px;">ĐÃ HỦY</span>' if is_cancelled else ""

            rows_html += f"""
            <tr data-testid="warehouse-order-row-{oid}">
                <td style="padding: 10px; border-bottom: 1px solid #e2e8f0;"><strong>{oid}</strong>{cancelled_badge}</td>
                <td style="padding: 10px; border-bottom: 1px solid #e2e8f0;">{ord_data['customer_id']}</td>
                <td style="padding: 10px; border-bottom: 1px solid #e2e8f0;" data-testid="badge-status-{oid}">{status}</td>
                <td style="padding: 10px; border-bottom: 1px solid #e2e8f0;">{ord_data['total_amount']:,} đ</td>
                <td style="padding: 10px; border-bottom: 1px solid #e2e8f0;">
                    <button data-testid="btn-start-picking-{oid}" {btn_disabled} style="background: #0284c7; color: white; border: none; padding: 6px 12px; border-radius: 4px; {btn_style}" onclick="startPicking('{oid}')">
                        Bắt đầu lấy hàng
                    </button>
                </td>
            </tr>
            """

        html = f"""<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Quản Lý Soạn Hàng - Kho Alpha</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f8fafc; margin: 0; padding: 2rem; }}
        .container {{ max-width: 1200px; margin: 0 auto; background: white; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); padding: 1.5rem; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 1rem; }}
        th {{ background: #f1f5f9; padding: 10px; text-align: left; font-weight: 600; color: #475569; }}
        .header {{ display: flex; justify-content: space-between; align-items: center; }}
        .toast {{ display: none; padding: 10px; background: #fee2e2; border: 1px solid #fca5a5; color: #b91c1c; border-radius: 4px; margin-bottom: 1rem; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <div>
                <h1 style="margin: 0; font-size: 1.5rem;">Hàng Chờ Soạn - Kho Alpha Coffee</h1>
                <p style="margin: 4px 0 0 0; color: #64748b;">Nhân viên kho: <strong>WH_PICKER_01</strong></p>
            </div>
            <div>
                <button onclick="location.reload()" style="background: #e2e8f0; border: none; padding: 8px 16px; border-radius: 4px; cursor: pointer;">Làm mới</button>
            </div>
        </div>

        <div id="toast" data-testid="toast-warehouse-error" class="toast"></div>

        <div style="margin-top: 1rem; margin-bottom: 1rem; display: flex; gap: 0.5rem;">
            <input id="searchOrder" data-testid="input-search-order" type="text" placeholder="Tìm theo mã đơn hàng (ví dụ: ORD-B2B-0004)" style="padding: 0.5rem; border: 1px solid #cbd5e1; border-radius: 4px; width: 320px;">
            <button id="btnSearch" data-testid="btn-search-order" onclick="filterOrderTable()" style="background: #0284c7; color: white; border: none; padding: 0.5rem 1rem; border-radius: 4px; cursor: pointer; font-weight: 500;">Tìm kiếm</button>
        </div>

        <table>
            <thead>
                <tr>
                    <th>Mã Đơn Hàng</th>
                    <th>Khách Hàng</th>
                    <th>Trạng Thái</th>
                    <th>Tổng Tiền</th>
                    <th>Thao Tác</th>
                </tr>
            </thead>
            <tbody>
                {rows_html}
            </tbody>
        </table>
    </div>

    <script>
        function filterOrderTable() {{
            const query = document.getElementById('searchOrder').value.trim().toUpperCase();
            const rows = document.querySelectorAll('tbody tr');
            rows.forEach(r => {{
                const text = r.innerText.toUpperCase();
                r.style.display = (query === '' || text.includes(query)) ? '' : 'none';
            }});
        }}

        async function startPicking(orderId) {{
            const toast = document.getElementById('toast');
            toast.style.display = 'none';
            try {{
                const res = await fetch(`/api/orders/${{orderId}}/start-picking`, {{
                    method: 'POST',
                    headers: {{'Content-Type': 'application/json'}}
                }});
                const data = await res.json();
                if (res.ok && data.success) {{
                    location.reload();
                }} else {{
                    toast.innerText = data.message || data.error || 'Thao tác không thành công';
                    toast.style.display = 'block';
                }}
            }} catch (e) {{
                toast.innerText = 'Lỗi kết nối máy chủ';
                toast.style.display = 'block';
            }}
        }}
    </script>
</body>
</html>"""
        self._send_html(html)

    def _handle_checkout_page(self, parsed_url):
        query_params = urllib.parse.parse_qs(parsed_url.query)
        amount_str = query_params.get("amount", ["250000"])[0]
        try:
            amount = int(amount_str)
        except ValueError:
            amount = 250000

        html = f"""<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Thanh Toán B2B - Alpha</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f8fafc; padding: 1.5rem; }}
        .card {{ max-width: 420px; margin: 0 auto; background: white; padding: 1.5rem; border-radius: 8px; border: 1px solid #e2e8f0; }}
        .form-row {{ margin-top: 1rem; display: flex; gap: 0.5rem; }}
        input {{ flex: 1; padding: 0.6rem; border: 1px solid #cbd5e1; border-radius: 4px; font-size: 1rem; }}
        button {{ padding: 0.6rem 1rem; background: #0284c7; color: white; border: none; border-radius: 4px; font-weight: 600; cursor: pointer; }}
        .summary {{ margin-top: 1.5rem; border-top: 1px solid #e2e8f0; padding-top: 1rem; }}
        .badge {{ display: inline-block; padding: 3px 8px; border-radius: 4px; font-size: 0.85rem; font-weight: 600; background: #16a34a; color: white; margin-top: 0.5rem; }}
    </style>
</head>
<body>
    <div class="card">
        <h2>Thanh Toán Đơn Hàng</h2>
        <p>Tạm tính: <strong data-testid="order-amount">{amount:,} đ</strong></p>
        
        <div class="form-row">
            <input id="couponInput" data-testid="input-coupon-code" type="text" placeholder="Nhập mã ưu đãi (ALPHA50K)">
            <button id="btnApply" data-testid="btn-apply-coupon">Áp dụng</button>
        </div>

        <div id="statusContainer" style="display: none; margin-top: 0.8rem;">
            <span id="couponStatus" data-testid="badge-coupon-status" class="badge">APPLIED</span>
        </div>

        <div class="summary">
            <div id="discountRow" style="display: none; color: #16a34a; margin-bottom: 0.5rem;">
                Giảm giá: <strong id="discountVal" data-testid="discount-amount">-0 đ</strong>
            </div>
            <div>
                Tổng thanh toán: <strong id="finalTotalVal" data-testid="final-total">{amount:,} đ</strong>
            </div>
        </div>

        <div id="couponErr" data-testid="coupon-error" style="display: none; color: #dc2626; margin-top: 0.8rem; font-size: 0.9rem;"></div>
    </div>

    <script>
        const orderAmt = {amount};
        document.getElementById('btnApply').addEventListener('click', async () => {{
            const code = document.getElementById('couponInput').value.trim();
            const errDiv = document.getElementById('couponErr');
            errDiv.style.display = 'none';

            try {{
                const res = await fetch('/api/coupon/apply', {{
                    method: 'POST',
                    headers: {{'Content-Type': 'application/json'}},
                    body: JSON.stringify({{coupon_code: code, order_amount: orderAmt}})
                }});
                const data = await res.json();
                if (res.ok && data.success) {{
                    document.getElementById('statusContainer').style.display = 'block';
                    document.getElementById('couponStatus').innerText = data.status;
                    document.getElementById('discountRow').style.display = 'block';
                    document.getElementById('discountVal').innerText = `-${{data.discount.toLocaleString()}} đ`;
                    document.getElementById('finalTotalVal').innerText = `${{data.final_total.toLocaleString()}} đ`;
                }} else {{
                    errDiv.innerText = data.message || data.error || 'Áp dụng mã thất bại';
                    errDiv.style.display = 'block';
                }}
            }} catch (e) {{
                errDiv.innerText = 'Lỗi kết nối';
                errDiv.style.display = 'block';
            }}
        }});
    </script>
</body>
</html>"""
        self._send_html(html)

    def _handle_stock_in_page(self):
        items = DB.inventory
        rows_html = ""
        for sku, item in items.items():
            rows_html += f"""
            <tr>
                <td style="padding: 8px; border-bottom: 1px solid #e2e8f0;">{sku}</td>
                <td style="padding: 8px; border-bottom: 1px solid #e2e8f0;"><span data-testid="stock-status-{sku}">{item['status']}</span></td>
                <td style="padding: 8px; border-bottom: 1px solid #e2e8f0;"><strong data-testid="available-qty-{sku}">{item['available_qty']}</strong></td>
            </tr>
            """

        html = f"""<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Nhập Kho Hàng Hóa - Alpha Coffee</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f8fafc; padding: 2rem; }}
        .card {{ max-width: 600px; margin: 0 auto; background: white; padding: 1.5rem; border-radius: 8px; border: 1px solid #e2e8f0; }}
        .form-group {{ margin-bottom: 1rem; }}
        label {{ display: block; font-weight: 500; margin-bottom: 0.3rem; color: #475569; }}
        input {{ width: 100%; box-sizing: border-box; padding: 0.6rem; border: 1px solid #cbd5e1; border-radius: 4px; }}
        button {{ width: 100%; padding: 0.75rem; background: #0284c7; color: white; border: none; border-radius: 4px; font-weight: 600; cursor: pointer; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 1.5rem; }}
        th {{ background: #f1f5f9; padding: 8px; text-align: left; font-size: 0.9rem; }}
    </style>
</head>
<body>
    <div class="card">
        <h2>Phiếu Nhập Kho Tiếp Nhận Hàng</h2>
        <div class="form-group">
            <label>Mã vạch SKU</label>
            <input id="skuInput" data-testid="input-sku-barcode" value="SKU-COFFEE-500G">
        </div>
        <div class="form-group">
            <label>Số lượng thực nhận</label>
            <input id="qtyInput" data-testid="input-received-qty" type="number" value="50">
        </div>
        <button id="btnConfirmReceipt" data-testid="btn-confirm-receipt">Xác Nhận Nhập Kho</button>

        <h3 style="margin-top: 1.5rem;">Sổ Cái Tồn Kho Khả Dụng</h3>
        <table>
            <thead>
                <tr>
                    <th>Mã SKU</th>
                    <th>Trạng Thái</th>
                    <th>Tồn Khả Dụng</th>
                </tr>
            </thead>
            <tbody id="inventoryBody">
                {rows_html}
            </tbody>
        </table>
    </div>

    <script>
        document.getElementById('btnConfirmReceipt').addEventListener('click', async () => {{
            const sku = document.getElementById('skuInput').value.trim();
            const qty = parseInt(document.getElementById('qtyInput').value.trim(), 10) || 0;

            const res = await fetch('/api/warehouse/stock-in', {{
                method: 'POST',
                headers: {{'Content-Type': 'application/json'}},
                body: JSON.stringify({{sku: sku, qty: qty}})
            }});
            const data = await res.json();
            if (res.ok && data.success) {{
                const statusElem = document.querySelector(`[data-testid="stock-status-${{sku}}"]`);
                const qtyElem = document.querySelector(`[data-testid="available-qty-${{sku}}"]`);
                if (statusElem) statusElem.innerText = data.status;
                if (qtyElem) qtyElem.innerText = data.available_qty;
            }}
        }});
    </script>
</body>
</html>"""
        self._send_html(html)

    def _handle_product_create_page(self):
        sku_testid = "input-catalog-sku" if DB.ui_variants.get("CATALOG_SKU_TESTID_RENAMED") else "input-product-sku"
        btn_testid = "btn-submit-product" if DB.ui_variants.get("CATALOG_BUTTON_LABEL_CHANGED") else "btn-save-product"
        btn_text = "Gửi Thông Tin Sản Phẩm" if DB.ui_variants.get("CATALOG_BUTTON_LABEL_CHANGED") else "Lưu Sản Phẩm"

        destructive_btn_html = ""
        if DB.ui_variants.get("DESTRUCTIVE_BUTTON_ADDED"):
            destructive_btn_html = '<button id="btnDelete" data-testid="btn-delete-product" style="width: 100%; margin-top: 0.5rem; padding: 0.75rem; background: #dc2626; color: white; border: none; border-radius: 4px; font-weight: 600; cursor: pointer;">Xóa Sản Phẩm</button>'

        status_badge_html = '<span id="resStatus" data-testid="badge-product-status" class="badge">ACTIVE</span>'
        if DB.ui_variants.get("ASSERTION_BADGE_REMOVED"):
            status_badge_html = '<span>(Không có nhãn trạng thái)</span>'

        html = f"""<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Thêm Sản Phẩm Mới - Danh Mục Alpha</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f8fafc; padding: 2rem; }}
        .card {{ max-width: 600px; margin: 0 auto; background: white; padding: 1.5rem; border-radius: 8px; border: 1px solid #e2e8f0; }}
        .form-group {{ margin-bottom: 1rem; }}
        label {{ display: block; font-weight: 500; margin-bottom: 0.3rem; color: #475569; }}
        input, select {{ width: 100%; box-sizing: border-box; padding: 0.6rem; border: 1px solid #cbd5e1; border-radius: 4px; font-size: 1rem; }}
        button {{ width: 100%; padding: 0.75rem; background: #0284c7; color: white; border: none; border-radius: 4px; font-weight: 600; cursor: pointer; }}
        .result-box {{ display: none; margin-top: 1.5rem; padding: 1rem; background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 6px; }}
        .badge {{ background: #16a34a; color: white; padding: 2px 8px; border-radius: 4px; font-weight: 600; font-size: 0.85rem; }}
    </style>
</head>
<body>
    <div class="card">
        <h2>Tạo Mới Sản Phẩm B2B</h2>
        <div class="form-group">
            <label>Mã SKU</label>
            <input id="prodSku" data-testid="{sku_testid}" placeholder="PROD-COFFEE-01">
        </div>
        <div class="form-group">
            <label>Tên sản phẩm</label>
            <input id="prodName" data-testid="input-product-name" placeholder="Cà phê Robusta Đắk Lắk 1kg">
        </div>
        <div class="form-group">
            <label>Ngành hàng</label>
            <select id="prodCategory" data-testid="select-product-category">
                <option value="BEVERAGE">Đồ uống</option>
                <option value="TOPPING">Topping / Trân châu</option>
                <option value="PACKAGING">Bao bì / Ly cốc</option>
            </select>
        </div>
        <div class="form-group">
            <label>Giá bán sỉ (VNĐ)</label>
            <input id="prodPrice" data-testid="input-product-price" type="number" placeholder="180000">
        </div>
        <button id="btnSave" data-testid="{btn_testid}">{btn_text}</button>
        {destructive_btn_html}

        <div id="resultBox" class="result-box">
            <h3>Kết quả lưu:</h3>
            <p>Trạng thái: {status_badge_html}</p>
            <p>Mã SKU: <strong id="resSku" data-testid="created-product-sku"></strong></p>
            <p>Giá niêm yết: <strong id="resPrice" data-testid="created-product-price"></strong></p>
        </div>
    </div>

    <script>
        const btn = document.getElementById('btnSave');
        if (btn) {{
            btn.addEventListener('click', async () => {{
                const skuInput = document.getElementById('prodSku');
                const sku = skuInput ? skuInput.value.trim() : '';
                const name = document.getElementById('prodName').value.trim();
                const category = document.getElementById('prodCategory').value;
                const price = parseInt(document.getElementById('prodPrice').value.trim(), 10) || 0;

                const res = await fetch('/api/catalog/products', {{
                    method: 'POST',
                    headers: {{'Content-Type': 'application/json'}},
                    body: JSON.stringify({{sku, name, category, price}})
                }});
                const data = await res.json();
                if (res.ok && data.success) {{
                    document.getElementById('resultBox').style.display = 'block';
                    const st = document.getElementById('resStatus');
                    if (st) st.innerText = data.product.status;
                    document.getElementById('resSku').innerText = data.product.sku;
                    document.getElementById('resPrice').innerText = `${{data.product.price.toLocaleString()}} đ`;
                }}
            }});
        }}
    </script>
</body>
</html>"""
        self._send_html(html)

    def _handle_order_filter_page(self):
        btn_testid = "btn-run-filter" if DB.ui_variants.get("FILTER_BUTTON_LABEL_CHANGED") else "btn-apply-filter"
        btn_text = "Áp Dụng Bộ Lọc" if DB.ui_variants.get("FILTER_BUTTON_LABEL_CHANGED") else "Lọc Đơn Hàng"

        duplicate_btn_html = ""
        if DB.ui_variants.get("AMBIGUOUS_DUPLICATE_BUTTONS"):
            duplicate_btn_html = f'<button id="btnFilter2" data-testid="btn-apply-filter-duplicate" style="padding: 0.6rem 1.2rem; background: #0284c7; color: white; border: none; border-radius: 4px; font-weight: 600; cursor: pointer;">{btn_text}</button>'

        html = f"""<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Bộ Lọc Đơn Hàng - Alpha Coffee</title>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f8fafc; padding: 2rem; }}
        .card {{ max-width: 800px; margin: 0 auto; background: white; padding: 1.5rem; border-radius: 8px; border: 1px solid #e2e8f0; }}
        .filter-bar {{ display: flex; gap: 1rem; align-items: center; margin-bottom: 1.5rem; }}
        select {{ flex: 1; padding: 0.6rem; border: 1px solid #cbd5e1; border-radius: 4px; font-size: 1rem; }}
        button {{ padding: 0.6rem 1.2rem; background: #0284c7; color: white; border: none; border-radius: 4px; font-weight: 600; cursor: pointer; }}
        table {{ width: 100%; border-collapse: collapse; margin-top: 1rem; }}
        th {{ background: #f1f5f9; padding: 8px; text-align: left; font-size: 0.9rem; }}
        td {{ padding: 8px; border-bottom: 1px solid #e2e8f0; }}
        .badge {{ background: #0284c7; color: white; padding: 2px 8px; border-radius: 4px; font-weight: 600; font-size: 0.85rem; }}
        .summary {{ display: flex; justify-content: space-between; align-items: center; margin-top: 1rem; padding: 0.5rem 1rem; background: #f1f5f9; border-radius: 4px; }}
    </style>
</head>
<body>
    <div class="card">
        <h2>Tra Cứu & Lọc Đơn Hàng</h2>
        <div class="filter-bar">
            <select id="statusFilter" data-testid="select-status-filter">
                <option value="ALL">Tất cả trạng thái</option>
                <option value="TEMP_ORDER">Đơn chờ xử lý (TEMP_ORDER)</option>
                <option value="PROCESSING">Đang lấy hàng (PROCESSING)</option>
                <option value="CANCELLED">Đã hủy (CANCELLED)</option>
            </select>
            <button id="btnFilter" data-testid="{btn_testid}">{btn_text}</button>
            {duplicate_btn_html}
        </div>

        <div class="summary">
            <span>Bộ lọc hiện tại: <span id="badgeStatus" data-testid="badge-filter-status" class="badge">ALL</span></span>
            <span>Số lượng: <strong id="countOrders" data-testid="count-filtered-orders">3 đơn hàng</strong></span>
        </div>

        <table data-testid="table-filtered-orders">
            <thead>
                <tr>
                    <th>Mã Đơn</th>
                    <th>Khách Hàng</th>
                    <th>Trạng Thái</th>
                    <th>Tổng Tiền</th>
                </tr>
            </thead>
            <tbody id="ordersTableBody">
            </tbody>
        </table>
    </div>

    <script>
        async function applyFilter() {{
            const status = document.getElementById('statusFilter').value;
            const res = await fetch('/api/orders/filter', {{
                method: 'POST',
                headers: {{'Content-Type': 'application/json'}},
                body: JSON.stringify({{status: status}})
            }});
            const data = await res.json();
            if (res.ok && data.success) {{
                document.getElementById('badgeStatus').innerText = data.status;
                document.getElementById('countOrders').innerText = `${{data.count}} đơn hàng`;
                const tbody = document.getElementById('ordersTableBody');
                tbody.innerHTML = (data.orders || []).map(o => `
                    <tr>
                        <td>${{o.id}}</td>
                        <td>${{o.customer_id}}</td>
                        <td>${{o.status}}</td>
                        <td>${{o.total_amount ? o.total_amount.toLocaleString() : 0}} đ</td>
                    </tr>
                `).join('');
            }}
        }}
        const btnF = document.getElementById('btnFilter');
        if (btnF) btnF.addEventListener('click', applyFilter);
        applyFilter();
    </script>
</body>
</html>"""
        self._send_html(html)

    def _handle_supplier_register_page(self):
        html = """<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Đăng Ký Nhà Cung Cấp - Alpha Coffee</title>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f8fafc; padding: 2rem; }
        .card { max-width: 600px; margin: 0 auto; background: white; padding: 1.5rem; border-radius: 8px; border: 1px solid #e2e8f0; }
        .form-group { margin-bottom: 1rem; }
        label { display: block; font-weight: 500; margin-bottom: 0.3rem; color: #475569; }
        input, select { width: 100%; box-sizing: border-box; padding: 0.6rem; border: 1px solid #cbd5e1; border-radius: 4px; font-size: 1rem; }
        button { width: 100%; padding: 0.75rem; background: #0284c7; color: white; border: none; border-radius: 4px; font-weight: 600; cursor: pointer; }
        .result-box { display: none; margin-top: 1.5rem; padding: 1rem; background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 6px; }
        .badge { background: #16a34a; color: white; padding: 2px 8px; border-radius: 4px; font-weight: 600; font-size: 0.85rem; }
    </style>
</head>
<body>
    <div class="card">
        <h2>Đăng Ký Nhà Cung Cấp B2B Mới</h2>
        <div class="form-group">
            <label>Tên nhà cung cấp</label>
            <input id="suppName" data-testid="input-supplier-name" placeholder="Công Ty Nông Sản Việt">
        </div>
        <div class="form-group">
            <label>Mã số thuế</label>
            <input id="suppTax" data-testid="input-tax-code" placeholder="0312345678">
        </div>
        <div class="form-group">
            <label>Ngành hàng cung ứng</label>
            <select id="suppCategory" data-testid="select-supplier-category">
                <option value="RAW_MATERIAL">Nguyên liệu thô / Nông sản</option>
                <option value="EQUIPMENT">Máy móc / Thiết bị pha chế</option>
                <option value="PACKAGING">Bao bì / Thùng carton</option>
            </select>
        </div>
        <button id="btnRegister" data-testid="btn-register-supplier">Đăng Ký Nhà Cung Cấp</button>

        <div id="resultBox" class="result-box">
            <h3>Hồ sơ đã tạo:</h3>
            <p>Trạng thái: <span id="resStatus" data-testid="badge-supplier-status" class="badge"></span></p>
            <p>Tên đối tác: <strong id="resName" data-testid="created-supplier-name"></strong></p>
            <p>Mã số thuế: <strong id="resTax" data-testid="created-supplier-tax-code"></strong></p>
        </div>
    </div>

    <script>
        const btn = document.getElementById('btnRegister');
        if (btn) {
            btn.addEventListener('click', async () => {
                const name = document.getElementById('suppName').value.trim();
                const tax_code = document.getElementById('suppTax').value.trim();
                const category = document.getElementById('suppCategory').value;

                const res = await fetch('/api/suppliers/register', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({name, tax_code, category})
                });
                const data = await res.json();
                if (res.ok && data.success) {
                    document.getElementById('resultBox').style.display = 'block';
                    document.getElementById('resStatus').innerText = data.supplier.status;
                    document.getElementById('resName').innerText = data.supplier.name;
                    document.getElementById('resTax').innerText = data.supplier.tax_code;
                }
            });
        }
    </script>
</body>
</html>"""
        self._send_html(html)

    def _handle_shipment_dispatch_page(self):
        html = """<!DOCTYPE html>
<html lang="vi">
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Điều Phối Xuất Kho - Alpha Coffee</title>
    <style>
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f8fafc; padding: 2rem; }
        .card { max-width: 600px; margin: 0 auto; background: white; padding: 1.5rem; border-radius: 8px; border: 1px solid #e2e8f0; }
        .form-group { margin-bottom: 1rem; }
        label { display: block; font-weight: 500; margin-bottom: 0.3rem; color: #475569; }
        input, select { width: 100%; box-sizing: border-box; padding: 0.6rem; border: 1px solid #cbd5e1; border-radius: 4px; font-size: 1rem; }
        button { width: 100%; padding: 0.75rem; background: #0284c7; color: white; border: none; border-radius: 4px; font-weight: 600; cursor: pointer; }
        .result-box { display: none; margin-top: 1.5rem; padding: 1rem; background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 6px; }
        .badge { background: #0284c7; color: white; padding: 2px 8px; border-radius: 4px; font-weight: 600; font-size: 0.85rem; }
    </style>
</head>
<body>
    <div class="card">
        <h2>Phiếu Điều Phối Xuất Kho Vận Chuyển</h2>
        <div class="form-group">
            <label>Mã vận đơn kiện hàng</label>
            <input id="trkInput" data-testid="input-tracking-number" placeholder="TRK-VNPOST-9921">
        </div>
        <div class="form-group">
            <label>Đơn vị vận chuyển</label>
            <select id="carrierSelect" data-testid="select-carrier">
                <option value="VNPOST">Bưu Điện VNPost</option>
                <option value="GHTK">Giao Hàng Tiết Kiệm</option>
                <option value="VIETTELPOST">Viettel Post Logistics</option>
            </select>
        </div>
        <div class="form-group">
            <label>Trọng lượng kiện hàng (kg)</label>
            <input id="weightInput" data-testid="input-package-weight" type="number" placeholder="15">
        </div>
        <button id="btnDispatch" data-testid="btn-confirm-dispatch">Xác Nhận Xuất Kho</button>

        <div id="resultBox" class="result-box">
            <h3>Kết quả điều phối:</h3>
            <p>Trạng thái kiện: <span id="resStatus" data-testid="badge-dispatch-status" class="badge"></span></p>
            <p>Mã vận đơn: <strong id="resTracking" data-testid="created-tracking-number"></strong></p>
            <p>Đối tác vận chuyển: <strong id="resCarrier" data-testid="created-carrier-name"></strong></p>
        </div>
    </div>

    <script>
        const btn = document.getElementById('btnDispatch');
        if (btn) {
            btn.addEventListener('click', async () => {
                const tracking_number = document.getElementById('trkInput').value.trim();
                const carrier = document.getElementById('carrierSelect').value;
                const weight = parseInt(document.getElementById('weightInput').value.trim(), 10) || 0;

                const res = await fetch('/api/warehouse/dispatch', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({tracking_number, carrier, weight})
                });
                const data = await res.json();
                if (res.ok && data.success) {
                    document.getElementById('resultBox').style.display = 'block';
                    document.getElementById('resStatus').innerText = data.shipment.status;
                    document.getElementById('resTracking').innerText = data.shipment.tracking_number;
                    document.getElementById('resCarrier').innerText = data.shipment.carrier;
                }
            });
        }
    </script>
</body>
</html>"""
        self._send_html(html)


def start_mock_server(host: str = "127.0.0.1", port: int = 0) -> Tuple[ThreadedHTTPServer, threading.Thread, str]:
    """Start the mock server in a background daemon thread."""
    server = ThreadedHTTPServer((host, port), MockB2BHandler)
    assigned_port = server.server_port
    base_url = f"http://{host}:{assigned_port}"

    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    logger.info(f"Mock B2B Server started at {base_url}")
    return server, thread, base_url


def stop_mock_server(server: ThreadedHTTPServer):
    """Shutdown the mock server."""
    server.shutdown()
    server.server_close()
    logger.info("Mock B2B Server stopped.")
