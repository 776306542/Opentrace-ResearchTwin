# Local API integration test (start the backend first)

import json
import urllib.request

BASE = "http://127.0.0.1:8765"


def post(path: str, data: dict | None = None) -> dict:
    body = json.dumps(data).encode() if data else None
    req = urllib.request.Request(
        f"{BASE}{path}",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())


def get(path: str) -> dict:
    with urllib.request.urlopen(f"{BASE}{path}") as resp:
        return json.loads(resp.read())


def main() -> None:
    assert get("/api/health")["status"] == "ok"
    session = post("/api/session/start")
    sid = session["session_id"]
    capture = post(
        "/api/capture/page",
        {
            "session_id": sid,
            "page": {
                "title": "Integration Test",
                "url": "https://example.com/test",
                "hostname": "example.com",
                "raw_text": "OpenTrace integration test page content.",
                "headings": ["Integration Test"],
                "links": ["https://example.com"],
                "scroll_depth": 50,
            },
        },
    )
    assert capture["page_id"] > 0
    ended = post(f"/api/session/end/{sid}")
    assert ended["page_count"] == 1
    print("All integration checks passed.")


if __name__ == "__main__":
    main()
