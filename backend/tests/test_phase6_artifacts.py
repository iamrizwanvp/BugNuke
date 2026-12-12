from pathlib import Path
from tempfile import TemporaryDirectory
from runner.playwright_agent import upload_artifacts

def test_browser_artifacts_use_resumable_upload_contract():
    calls = []
    def request(url, headers, body, method):
        calls.append((url, method, headers, body)); return {"session_id": "s"}
    with TemporaryDirectory() as root:
        file = Path(root) / "trace.zip"; file.write_bytes(b"trace")
        result = upload_artifacts("https://bugnuke.test", "p", "r", "s", "cred", [str(file)], request)
    assert [call[1] for call in calls] == ["POST", "PUT", "POST"]
    assert result[0]["filename"] == "trace.zip"
