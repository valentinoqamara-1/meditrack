from fastapi.testclient import TestClient
from app.main import app

with TestClient(app) as c:
    tok = c.post("/api/v1/auth/login", json={"username": "admin", "password": "admin123"}).json()["access_token"]
    H = {"Authorization": f"Bearer {tok}"}
    meds = c.get("/api/v1/medicines", headers=H).json()
    par = next(m for m in meds if m["sku"] == "PAR500")
    print("stock PAR500:", par["stock_qty"], "value", par["stock_value"])
    r = c.post("/api/v1/sales", headers={**H, "Idempotency-Key": "k1"},
               json={"items": [{"medicine_id": par["id"], "qty": "250"}], "customer_name": "Test"})
    print("sale status", r.status_code, [ (l["batch_no"], l["qty"]) for l in r.json()["lines"]], r.json()["total_amount"])
    r2 = c.post("/api/v1/sales", headers={**H, "Idempotency-Key": "k1"},
                json={"items": [{"medicine_id": par["id"], "qty": "250"}]})
    print("idempotent same receipt:", r2.json()["receipt_no"] == r.json()["receipt_no"])
    rr = c.post("/api/v1/sales", headers={**H, "Idempotency-Key": "k2"},
                json={"items": [{"medicine_id": par["id"], "qty": "99999"}]})
    print("oversell:", rr.status_code, rr.json()["detail"])
    amx = next(m for m in meds if m["sku"] == "AMX500")
    rp = c.post("/api/v1/sales", headers={**H, "Idempotency-Key": "k3"}, json={"items": [{"medicine_id": amx["id"], "qty": "1"}]})
    print("prescription w/o prescriber:", rp.status_code)
    ln = r.json()["lines"][0]
    print("return:", c.post(f"/api/v1/sales/{r.json()['id']}/return", headers=H,
          json={"line_id": ln["id"], "qty": "10", "destination": "SALEABLE"}).status_code)
    print("report daily:", c.get("/api/v1/reports/summary?period=daily", headers=H).json()["net_profit"])
    print("report yearly:", c.get("/api/v1/reports/summary?period=yearly", headers=H).status_code)
    b = c.get("/api/v1/alerts", headers=H).json()["expiring"][0]
    rc = c.post("/api/v1/recalls", headers=H, json={"batch_id": b["batch_id"], "reason": "Test recall"})
    print("recall:", rc.status_code, rc.json()["trace"]["receipts"][:1])
    print("sale from recalled batch blocked:", c.post("/api/v1/sales", headers={**H, "Idempotency-Key": "k4"},
          json={"items": [{"medicine_id": par["id"], "qty": "1"}]}).status_code)
    print("dispenser cannot report:", c.get("/api/v1/reports/summary", headers={"Authorization": "Bearer " + c.post("/api/v1/auth/login", json={"username":"dispenser","password":"disp123"}).json()["access_token"]}).status_code)
