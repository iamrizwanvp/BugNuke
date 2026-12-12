from uuid import uuid4
from backend.runners import Pair, Hello

def test_windows_runner_can_pair_and_advertise_playwright():
    pair = Pair(token="x" * 20, instance_id=uuid4(), name="Windows desktop", protocol=1, platform="windows")
    hello = Hello(protocol=1, platform="windows", capabilities=["playwright"])
    assert pair.platform == "windows"
    assert hello.capabilities == ["playwright"]
