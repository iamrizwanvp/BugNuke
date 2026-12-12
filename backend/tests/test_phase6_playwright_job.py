from uuid import uuid4
from backend.execution import Submit

def test_playwright_job_manifest_contract():
    job = Submit(case_id=uuid4(), revision=1, runner_id=uuid4(), environment="QA", build="browser-1", adapter="playwright")
    assert job.adapter == "playwright"
    assert job.environment == "QA"
