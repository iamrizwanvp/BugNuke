import io
import json
from backend.api_executor import execute_http, execute_postman

class Response:
    status = 200
    headers = {"Content-Type": "application/json", "Set-Cookie": "secret"}
    def __enter__(self): return self
    def __exit__(self, *args): pass
    def read(self, limit): return b'{"ok":true}'

def test_http_executor_normalizes_and_asserts_response():
    result = execute_http({"url": "https://example.test/health", "expected_status": 200, "body_contains": "ok"}, opener=lambda request, timeout: Response())
    assert result["assertions"]["passed"] is True
    assert result["headers"]["Set-Cookie"] == "[REDACTED]"

def test_postman_report_is_redacted():
    result = execute_postman("collection.json", runner=lambda *args, **kwargs: type("R", (), {"returncode": 0, "stdout": json.dumps({"request": {"authorization": "secret"}})})())
    assert result["request"]["authorization"] == "[REDACTED]"
