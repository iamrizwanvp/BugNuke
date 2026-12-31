import os
import unittest
from unittest.mock import patch
from uuid import uuid4
import test_case_generation as generation


@unittest.skipUnless(os.getenv("BUGNUKE_TEST_DB") == "1", "requires disposable database")
class LifecycleTests(unittest.TestCase):
    setUp = generation.GenerationTests.setUp
    provider = generation.GenerationTests.provider
    policy = generation.GenerationTests.policy
    explorer = generation.GenerationTests.explorer
    claim = generation.GenerationTests.claim

    def capture(self, session, controls=None):
        result = self.client.post(self.worker + "/" + session, headers=self.auth,
            json={"index": 0, "path": "/orders", "observation": {"controls": controls or ["Orders"], "links": []}})
        self.assertEqual(result.status_code, 200, result.text)

    @patch("backend.ai_generation.send_json")
    def test_discover_review_replay_pin_invalidate_and_isolation(self, transport):
        self.form.update(tenant="Tenant A", business_module="Sales")
        self.explorer(["browser_snapshot", "browser_navigate"])
        created = self.client.post(self.explore, json=self.start)
        self.assertEqual(created.status_code, 200, created.text)
        session = self.claim()["id"]
        self.capture(session)
        memory_path = self.path + "/memory"
        proposed = self.client.get(memory_path + "?state=proposed").json()
        self.assertEqual(len(proposed), 1)
        item = proposed[0]
        self.assertEqual(item["evidence"]["pages"][0]["path"], "/orders")
        self.assertEqual(item["verification"]["state"], "unverified")
        context = self.ai + "/draft-context"
        self.assertEqual(self.client.post(context, json=self.form).json()["knowledge"], [])
        url = memory_path + "/" + item["id"]
        replay_body = {"revision": 1, "runner_id": self.start["runner_id"]}
        self.assertEqual(self.client.post(url + "/replay", json=replay_body).status_code, 409)
        self.assertEqual(self.client.post(url + "/review", json={"revision":1,"state":"confirmed"}).status_code, 200)
        self.assertEqual(len(self.client.post(context,json=self.form).json()["knowledge"]), 1)
        self.assertEqual(self.client.post(context,json=dict(self.form,tenant="Tenant B")).json()["knowledge"], [])
        replay_body["revision"] = 2
        replay = self.client.post(url + "/replay", json=replay_body)
        self.assertEqual(replay.status_code, 200, replay.text)
        self.assertEqual(self.claim()["base_url"], "https://qa.example.com/orders")
        self.capture(replay.json()["id"])
        verified = self.client.get(memory_path).json()[0]
        self.assertEqual(verified["verification"]["state"], "replay_verified")
        self.assertEqual(verified["revision"], 3)
        transport.return_value = generation.response()
        generated = self.client.post(self.url,json=self.form)
        self.assertEqual(generated.status_code,200,generated.text)
        case = generated.json()["cases"][0]
        self.assertEqual(case["memory_refs"], [{"id":item["id"],"revision":3}])
        self.assertTrue(case["question"])
        case.update(approved=True, question="", then="Reviewed outcome", rule="Reviewed rule", source="Fixture policy")
        case["steps"][0]["expected"] = "Reviewed outcome"
        cid = case.pop("id")
        saved = self.client.put(self.path+"/cases/"+cid,json=case)
        self.assertEqual(saved.status_code,200,saved.text)
        bad = dict(case,tenant="Tenant B")
        self.assertEqual(self.client.put(self.path+"/cases/"+str(uuid4()),json=bad).status_code,409)
        runner = self.path+"/runners/"+self.start["runner_id"]
        self.client.post(runner+"/hello",headers=self.auth,json={"protocol":1,"platform":"windows","capabilities":["fixture_noop"]})
        job = dict(case_id=cid,revision=1,runner_id=self.start["runner_id"],environment="QA",build="fixture",adapter="fixture_noop")
        jid = str(uuid4())
        queued = self.client.put(self.path+"/execution/jobs/"+jid,json=job)
        self.assertEqual(queued.status_code,202,queued.text)
        self.assertEqual(queued.json()["manifest"]["project_knowledge"][0]["revision"],3)
        run_id=str(uuid4())
        manual={"case_id":cid,"revision":1,"environment":"QA","build":"fixture","observed":"Reviewed result","passed":True,
            "checks":[{"observed":"Reviewed result","passed":True} for _ in case["steps"]]}
        recorded=self.client.put(self.path+"/manual-runs/"+run_id,json=manual)
        self.assertEqual(recorded.status_code,200,recorded.text)
        self.assertEqual(recorded.json()["context"]["project_knowledge"][0]["revision"],3)
        marked = self.client.post(url+"/invalidate",json={"revision":3,"reason":"Menu changed"})
        self.assertEqual(marked.status_code,200,marked.text)
        self.assertEqual(self.client.get(memory_path+"/affected-cases").json()[0]["id"],cid)
        self.assertEqual(self.client.post(context,json=self.form).json()["knowledge"],[])
        self.assertEqual(self.client.put(self.path+"/execution/jobs/"+str(uuid4()),json=job).status_code,409)
        lease = {"claim_id":str(uuid4()),"lease_token":"fixture-lease-token-long-enough-123456"}
        self.assertEqual(self.client.post(runner+"/claims",headers=self.auth,json=lease).status_code,409)
        self.assertEqual(self.client.put(self.path+"/manual-runs/"+run_id,json=manual).json(),recorded.json())
        history = self.client.get(url+"/revisions").json()
        self.assertEqual([r["revision"] for r in history],[4,3,2,1])
        from support import account
        other,_,_=account()
        self.assertEqual(other.get(url+"/revisions").status_code,404)

    def test_failed_replay_marks_memory_outdated(self):
        self.explorer(["browser_snapshot", "browser_navigate"])
        self.client.post(self.explore,json=self.start)
        self.capture(self.claim()["id"])
        item=self.client.get(self.path+"/memory?state=proposed").json()[0]
        url=self.path+"/memory/"+item["id"]
        self.client.post(url+"/review",json={"revision":1,"state":"confirmed"})
        result=self.client.post(url+"/replay",json={"revision":2,"runner_id":self.start["runner_id"]})
        self.assertEqual(result.status_code,200,result.text)
        self.claim()
        self.capture(result.json()["id"],["Different menu"])
        changed=self.client.get(url+"/revisions").json()[0]
        self.assertEqual(changed["state"],"outdated")
        self.assertEqual(changed["verification"]["state"],"failed")

    def test_changed_requirement_invalidates_memory(self):
        def save(kind, **values):
            identifier=str(uuid4())
            body={"kind":kind,"title":kind,"approved":True,**values}
            result=self.client.put(self.path+"/catalog/"+identifier,json=body)
            self.assertEqual(result.status_code,200,result.text)
            return {"id":identifier,"revision":1},body
        module,_=save("module")
        workflow,_=save("workflow",module_ref=module)
        requirement,body=save("requirement",workflow_ref=workflow,content="Review orders",source="Policy")
        mid=str(uuid4());url=self.path+"/memory/"+mid
        proposal={"title":"Orders rule","content":"Review orders","category":"business_rule","source":{"kind":"requirement",**requirement}}
        self.assertEqual(self.client.put(url,json=proposal).status_code,200)
        self.assertEqual(self.client.post(url+"/review",json={"revision":1,"state":"confirmed"}).status_code,200)
        changed=self.client.put(self.path+"/catalog/"+requirement["id"],json={**body,"revision":1,"content":"Review selected orders"})
        self.assertEqual(changed.status_code,200,changed.text)
        self.assertEqual(self.client.get(url+"/revisions").json()[0]["state"],"outdated")
        self.assertEqual(self.client.put(self.path+"/memory/"+str(uuid4()),json=proposal).status_code,409)

    def test_multi_role_replay_uses_distinct_saved_accounts(self):
        ids=[str(uuid4()),str(uuid4())]
        env=self.client.put(self.path+"/environments",json={"name":"QA","revision":1,"base_url":"https://qa.example.com",
            "profile":{"project_type":"ERP","description":"Fixture","login_url":"https://qa.example.com/login",
                "accounts":[{"id":id,"role":role,"email":role+"@example.invalid","password":"fixture-password"}
                    for id,role in zip(ids,["Salesperson","Accountant"])]}})
        self.assertEqual(env.status_code,200,env.text)
        self.form.update(environment_revision=2,creation_method="explore",role="Salesperson",additional_roles=["Accountant"])
        self.explorer(["browser_snapshot","browser_navigate","browser_login"])
        self.poll["login_path"]="/login"
        start={**self.start,"account_id":ids[0],"additional_accounts":[ids[1]]}
        created=self.client.post(self.explore,json=start)
        self.assertEqual(created.status_code,200,created.text)
        sid=self.claim()["id"]
        self.capture(sid)
        self.assertEqual(self.claim()["offset"],1)
        result=self.client.post(self.worker+"/"+sid,headers=self.auth,json={"index":1,"path":"/reports","observation":{"controls":["Reports"],"links":[]}})
        self.assertEqual(result.status_code,200,result.text)
        item=self.client.get(self.path+"/memory?state=proposed").json()[0];url=self.path+"/memory/"+item["id"]
        self.client.post(url+"/review",json={"revision":1,"state":"confirmed"})
        replay=self.client.post(url+"/replay",json={"revision":2,"runner_id":self.start["runner_id"],"account_id":ids[0],"additional_accounts":[ids[1]]})
        self.assertEqual(replay.status_code,200,replay.text)
        rid=self.claim()["id"]
        self.capture(rid)
        self.assertEqual(self.claim()["base_url"],"https://qa.example.com/reports")
        self.client.post(self.worker+"/"+rid,headers=self.auth,json={"index":1,"path":"/reports","observation":{"controls":["Reports"],"links":[]}})
        self.assertEqual(self.client.get(url+"/revisions").json()[0]["verification"]["state"],"replay_verified")
