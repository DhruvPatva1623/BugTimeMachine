"""ASGI middleware (FastAPI / Starlette, usually behind Mangum on Lambda).

    app = FastAPI()
    app.add_middleware(bugtime.CaptureMiddleware)
    handler = Mangum(app)

Uses the original Lambda event when Mangum exposes it (scope["aws.event"]); otherwise
builds an API Gateway v2-shaped event from the ASGI scope so replay still works.
"""

from __future__ import annotations

import base64
from typing import Any

from bugtime.capture.core import Capturer


def event_from_scope(scope: dict, body: bytes) -> dict:
    aws_event = scope.get("aws.event")
    if isinstance(aws_event, dict):
        return aws_event
    method = scope.get("method", "GET")
    path = scope.get("path", "/")
    route = getattr(scope.get("route"), "path", None)
    headers = {k.decode("latin-1"): v.decode("latin-1") for k, v in scope.get("headers", [])}
    try:
        text, is_b64 = body.decode("utf-8"), False
    except UnicodeDecodeError:
        text, is_b64 = base64.b64encode(body).decode("ascii"), True
    return {
        "version": "2.0",
        "routeKey": f"{method} {route}" if route else "$default",
        "rawPath": path,
        "rawQueryString": scope.get("query_string", b"").decode("latin-1"),
        "headers": headers,
        "requestContext": {"http": {"method": method, "path": path}},
        "body": text,
        "isBase64Encoded": is_b64,
    }


class CaptureMiddleware:
    def __init__(self, app: Any, capturer: Capturer | None = None):
        self.app = app
        self._capturer = capturer

    def _cap(self) -> Capturer:
        if self._capturer is None:
            from bugtime.capture.decorator import get_capturer

            self._capturer = get_capturer()
        return self._capturer

    async def __call__(self, scope, receive, send):
        if scope.get("type") != "http":
            await self.app(scope, receive, send)
            return

        chunks: list[bytes] = []
        status: dict[str, int | None] = {"code": None}

        async def receive_wrapper():
            message = await receive()
            if message.get("type") == "http.request":
                chunks.append(message.get("body", b""))
            return message

        async def send_wrapper(message):
            if message.get("type") == "http.response.start":
                status["code"] = message.get("status")
            await send(message)

        try:
            await self.app(scope, receive_wrapper, send_wrapper)
        except Exception as exc:
            self._cap().on_exception(event_from_scope(scope, b"".join(chunks)), scope.get("aws.context"), exc)
            raise
        if status["code"] is not None:
            self._cap().on_response(
                event_from_scope(scope, b"".join(chunks)),
                scope.get("aws.context"),
                {"statusCode": status["code"]},
            )
