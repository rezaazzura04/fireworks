"""Call an ASGI app directly and record every message it sends. Unlike TestClient this cannot hide how a response is
chunked (some Starlette versions buffer the whole body inside TestClient), so it proves what the server really emits."""
import asyncio


async def _call(app, method, path, query, headers, client, on_body):
    msgs, done, first = [], asyncio.Event(), [True]

    async def receive():
        if first[0]:
            first[0] = False
            return {"type": "http.request", "body": b"", "more_body": False}
        await done.wait()
        return {"type": "http.disconnect"}

    async def send(m):
        msgs.append(m)
        if m["type"] == "http.response.body":
            if on_body:
                on_body(len([x for x in msgs if x["type"] == "http.response.body"]), m)
            if not m.get("more_body"):
                done.set()

    hdrs = {"host": "testserver", **{k.lower(): v for k, v in (headers or {}).items()}}
    scope = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method, "path": path, "raw_path": path.encode(),
             "query_string": query.encode(), "headers": [(k.encode(), v.encode()) for k, v in hdrs.items()], "client": client,
             "server": ("testserver", 80), "scheme": "http", "root_path": ""}
    await app(scope, receive, send)
    return msgs


def asgi_request(app, method, path, query="", headers=None, client=("testclient", 1), on_body=None):
    """-> (status, headers dict (lowercase), [body message bytes in order, including the final empty one]).
    Also lets tests choose the peer address, which older Starlette TestClient versions cannot (no `client=` argument)."""
    msgs = asyncio.run(_call(app, method, path, query, headers, client, on_body))
    start = next(m for m in msgs if m["type"] == "http.response.start")
    headers = {k.decode().lower(): v.decode() for k, v in start["headers"]}
    return start["status"], headers, [m.get("body", b"") for m in msgs if m["type"] == "http.response.body"]


def asgi_get(app, path, query="", on_body=None):
    return asgi_request(app, "GET", path, query, on_body=on_body)
