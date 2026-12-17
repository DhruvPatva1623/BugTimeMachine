"""Recognise Lambda HTTP event shapes and derive a stable route template."""

from __future__ import annotations

import re

_ID_SEGMENT = re.compile(
    r"^(\d+|[0-9a-fA-F-]{16,}|[A-Za-z0-9_-]{20,}|.*@.*)$"
)


def normalize_path(path: str) -> str:
    """'/users/42/orders/9f1c...' -> '/users/{id}/orders/{id}' (keeps signatures stable)."""
    return "/".join("{id}" if seg and _ID_SEGMENT.match(seg) else seg for seg in (path or "/").split("/"))


def describe_event(event: object) -> dict:
    """{'event_type', 'method', 'route'} for API Gateway v1/v2, Function URLs and ALB."""
    if not isinstance(event, dict):
        return {"event_type": "other", "method": None, "route": "other"}
    rc = event.get("requestContext") or {}
    if not isinstance(rc, dict):
        rc = {}

    http = rc.get("http")
    if isinstance(http, dict):
        method = http.get("method")
        event_type = "function_url" if "lambda-url" in str(rc.get("domainName", "")) else "apigw_v2"
        route_key = event.get("routeKey") or "$default"
        if route_key == "$default":
            route = f"{method} {normalize_path(event.get('rawPath') or http.get('path') or '/')}"
        else:
            route = route_key
        return {"event_type": event_type, "method": method, "route": route}

    if "elb" in rc:
        method = event.get("httpMethod")
        return {"event_type": "alb", "method": method,
                "route": f"{method} {normalize_path(event.get('path') or '/')}"}

    if "httpMethod" in event:
        method = event.get("httpMethod")
        resource = event.get("resource") or normalize_path(event.get("path") or "/")
        return {"event_type": "apigw_v1", "method": method, "route": f"{method} {resource}"}

    return {"event_type": "other", "method": None, "route": "other"}
