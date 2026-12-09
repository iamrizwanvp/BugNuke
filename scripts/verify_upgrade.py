"""Exercise the single-project to authenticated workspace migration on a disposable DB."""
import os
import subprocess
import sys
from uuid import uuid4
from sqlalchemy import create_engine, text
from fastapi.testclient import TestClient

if os.environ.get("BUGNUKE_TEST_DB") != "1":
    raise SystemExit("Use only an isolated disposable test database.")
sys.path.insert(0, os.getcwd())
from backend.db import database_url

command=[sys.executable,"-m","alembic","-c","backend/alembic.ini","upgrade"]
subprocess.run(command+["0001_case_history"],check=True)
case_id,run_id=uuid4(),uuid4()
import json
definition=dict(title="Legacy approval case",engine="API",actor="Buyer",given="Draft",when="Submit",
                then="Pending",rule="Approval rule",source="Policy v1",question="",approved=True)
with create_engine(database_url()).begin() as conn:
    conn.execute(text("INSERT INTO case_revision(case_id,revision,definition) VALUES (:id,1,CAST(:data AS jsonb))"),
                 {"id":case_id,"data":json.dumps(definition)})
    conn.execute(text("""INSERT INTO manual_result(id,case_id,revision,environment,build,observed,passed)
        VALUES (:id,:case,1,'Staging','legacy-1','Approved',false)"""),{"id":run_id,"case":case_id})
subprocess.run(command+["head"],check=True)
from backend.app import app
with TestClient(app,base_url="http://localhost") as client:
    response=client.post("/api/v1/auth/register",json={"email":str(uuid4())+"@example.invalid",
        "password":"migration-fixture-passphrase","name":"Migration tester","organization":"Migrated organization"})
    assert response.status_code==200,response.text
    project=client.get("/api/v1/auth/session").json()["projects"][0]["id"]
    data=client.get("/api/v1/projects/"+project+"/workspace").json()
    assert data["cases"][0]["id"]==str(case_id)
    assert data["runs"][0]["id"]=="MAN-"+str(run_id)
    assert data["runs"][0]["checks"][0]["expected"]=="Pending"
    assert data["runs"][0]["checks"][0]["actual"]=="Approved"
    observations=client.get("/api/v1/projects/"+project+"/memory?state=observed").json()
    assert observations[0]["source"]["id"]==str(run_id)
    assert client.get("/api/v1/projects/"+project+"/memory").json()==[]
print("PASS: existing cases and results are retained and claimed by the first account.")
