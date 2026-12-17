"""Sample orders API with three planted bugs.

  POST /orders    pickup orders have no shipping_address      -> KeyError
  POST /users     phone sent as "+91 98765 43210"             -> ValueError
  GET  /discount  ?qty=0                                      -> ZeroDivisionError
"""

import json

import bugtime


def _response(status, payload):
    return {"statusCode": status, "headers": {"content-type": "application/json"}, "body": json.dumps(payload)}


def create_order(body):
    total = sum(item["price"] * item["qty"] for item in body["items"])
    city = body["shipping_address"]["city"]  # BUG: pickup orders omit shipping_address
    return _response(201, {"total": total, "ship_to": city})


def register_user(body):
    phone = int(body["phone"])  # BUG: "+91 98765 43210" is not an int
    return _response(201, {"user": body["name"], "phone": phone})


def discount(query):
    qty = int(query.get("qty", "1"))
    per_item = 100 / qty  # BUG: qty=0
    return _response(200, {"discount_per_item": per_item})


@bugtime.capture
def handler(event, context):
    route = event.get("routeKey")
    body = json.loads(event.get("body") or "{}")
    if route == "POST /orders":
        return create_order(body)
    if route == "POST /users":
        return register_user(body)
    if route == "GET /discount":
        return discount(event.get("queryStringParameters") or {})
    return _response(200, {"ok": True})
