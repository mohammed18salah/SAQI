import csv
from io import StringIO
import json
import time
import unittest
from copy import deepcopy
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from saqi.api import Bridge, start_server
from saqi.config import load_config
from saqi.runtime import PortablePlant, Runtime, new_run


class LocalApiTest(unittest.TestCase):
    def setUp(self):
        cfg = load_config()
        self.run = new_run("api-test")
        self.bridge = Bridge(cfg, self.run)
        self.runtime = Runtime(cfg, "standalone", self.run, {}, self.bridge)
        self.server = start_server(self.bridge, 0)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.plant = PortablePlant(cfg)
        self.client = "test-client"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.runtime.close("api_test_ended")

    def request(self, path, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = Request(self.url + path, data=data, headers={"Content-Type": "application/json"})
        try:
            response = urlopen(req, timeout=3)
        except HTTPError as exc:
            response = exc
        with response:
            contents = response.read()
            if response.headers.get_content_type() == "application/json":
                contents = json.loads(contents)
            return response.code, contents

    def lease(self):
        return self.request("/api/v1/lease", {"clientId": self.client, "runId": self.run.name})

    def body(self, request_id, action, args, confirm=True):
        return {"apiVersion": 1, "runId": self.run.name, "requestId": request_id,
                "clientId": self.client, "issuedAt": time.time(), "action": action,
                "args": args, "confirm": confirm}

    def tick(self, count=1):
        for _ in range(count):
            self.plant.apply(self.runtime.step(self.plant.position))

    def submit(self, command):
        return self.request("/api/v1/commands", command)

    def receipt(self, request_id):
        return self.request("/api/v1/commands/" + request_id)[1]

    def test_confirmation_replay_validation_and_exports(self):
        # Inspect without taking control.
        code, snapshot = self.request("/api/v1/snapshot")
        self.assertEqual(code, 200)
        self.assertEqual(snapshot["engine"], "standalone")
        self.assertEqual(self.request("/")[0], 200)
        self.assertEqual(self.request("/api/v1/camera.png")[0], 404)
        self.assertEqual(self.lease()[0], 200)
        command = self.body("mode-0001", "cleaning_mode", {"mode": "approval"}, confirm=False)
        self.assertEqual(self.submit(command)[1]["status"], "confirmation_required")
        self.tick()
        self.assertEqual(self.runtime.control.mode, "automatic")
        command["confirm"] = True
        self.assertEqual(self.submit(command)[0], 202)
        self.assertEqual(self.submit(command)[1]["status"], "queued")
        self.tick()
        self.assertEqual(self.receipt("mode-0001")["status"], "applied")
        self.assertEqual(self.submit(command)[1]["status"], "applied")
        self.assertEqual(self.submit({**command, "args": {"mode": "automatic"}})[0], 400)
        invalid = self.body("bad-shares", "set_shares", {"sharePct": {"A": 35, "B": 28, "C": 22, "D": 18}})
        self.assertEqual(self.submit(invalid)[0], 202)
        self.tick(34)
        self.assertEqual(self.receipt("bad-shares")["status"], "rejected")
        self.assertEqual(self.runtime.control.plots["A"].spec["sharePct"], 32)
        events = self.request("/api/v1/events?after=0")[1]["events"]
        self.assertEqual(sum(e.get("requestId") == "mode-0001" for e in events), 1)
        self.assertEqual(self.request("/api/v1/export.json")[1]["cleaner"]["mode"], "approval")
        csv_data = self.request("/api/v1/export.csv")[1].decode()
        self.assertEqual({row["id"] for row in csv.DictReader(StringIO(csv_data))}, {"A", "B", "C", "D"})

    def test_lease_loss_and_stale_command(self):
        self.assertEqual(self.lease()[0], 200)
        command = self.body("stale-001", "manual_gate", {"plot": "A", "openingPct": 70})
        command["issuedAt"] -= 100
        self.assertEqual(self.submit(command)[0], 400)
        command = self.body("stale-002", "manual_gate", {"plot": "A", "openingPct": 70})
        self.assertEqual(self.submit(command)[0], 202)
        with self.bridge.lock:
            self.bridge.commands[0]["received"] -= 100
        self.tick()
        self.assertEqual(self.receipt("stale-002")["status"], "rejected")
        command = self.body("lost-0001", "manual_gate", {"plot": "A", "openingPct": 70})
        self.assertEqual(self.submit(command)[0], 202)
        with self.bridge.lock:
            self.bridge.deadline = 0
        self.assertEqual(self.lease()[0], 200)
        self.tick()
        self.assertEqual(self.receipt("lost-0001")["status"], "rejected")
        self.assertEqual(self.runtime.control.hold, "operator_link_lost")
        self.assertIsNone(self.runtime.control.plots["A"].manual)
        self.assertEqual(self.submit(self.body("resume-01", "resume", {}))[0], 202)
        self.tick()
        self.assertIsNone(self.runtime.control.hold)

    def test_stage2_settings_transport_and_reset(self):
        from saqi.settings import load_saved

        cfg = self.runtime.cfg
        path = self.run / "operator-test.json"
        self.runtime.use_saved_settings(path)
        self.assertEqual(self.lease()[0], 200)

        def apply(request, action, args, expected="applied"):
            self.assertEqual(self.submit(self.body(request, action, args))[0], 202)
            self.tick()
            receipt = self.receipt(request)
            self.assertEqual(receipt["status"], expected, receipt)

        edited = deepcopy(self.runtime.settings)
        edited["plots"]["A"].update(startPct=40, sharePct=33)
        apply("config-01", "apply_settings", edited, expected="rejected")
        self.assertFalse(path.exists())
        self.assertEqual(self.runtime.control.plots["A"].spec["startPct"], 34)
        edited["plots"]["B"]["sharePct"] = 27
        edited["source"]["headerMaxLps"] = 20
        edited["power"]["reserveWh"] = 9
        edited["cleaningMode"] = "approval"
        apply("config-02", "apply_settings", edited)
        self.assertEqual(load_saved(cfg, path), edited)
        self.assertEqual(self.runtime.control.source["headerMaxLps"], 20)
        self.assertEqual(self.runtime.control.power["reserveWh"], 9)
        self.assertEqual(self.runtime.control.mode, "approval")
        apply("manual-001", "irrigation_mode", {"mode": "manual"})
        apply("manual-002", "manual_gate", {"plot": "A", "openingPct": 40})
        self.tick(50)
        p = self.runtime.control.plots["A"]
        self.assertGreater(p.flow, 1)
        self.assertGreater(self.runtime.control.position.gates["A"], .15)
        apply("manual-003", "manual_gate", {"plot": "A", "openingPct": 0})
        self.tick(60)
        self.assertTrue(self.runtime.control.gate_closed("A"))
        apply("manual-004", "close_all", {})
        self.assertEqual(self.runtime.control.irrigation_mode, "manual")
        self.assertTrue(all(g.requested == 0 for g in self.runtime.control.plots.values()))
        apply("config-03", "restore_defaults", {})
        self.assertEqual(load_saved(cfg, path)["source"]["headerMaxLps"], cfg["source"]["headerMaxLps"])
        apply("transport-01", "set_transport", {"paused": True, "speed": 2})
        frozen = self.runtime.control.tick
        self.tick(10)
        self.assertEqual(self.runtime.control.tick, frozen)
        self.assertEqual(self.runtime.speed, 2)
        apply("transport-02", "set_transport", {"paused": False})
        self.assertGreater(self.runtime.control.tick, frozen)
        apply("reset-001", "reset_run", {})
        self.tick(4)
        self.assertNotEqual(self.runtime.archive.path.name, self.run.name)
        self.assertEqual(self.runtime.archive.manifest["previousRunId"], self.run.name)
        self.assertEqual(json.loads((self.run / "run.json").read_bytes())["endReason"], "operator_reset")
        self.assertEqual(self.request("/api/v1/export.settings.json")[1]["settings"], self.runtime.settings)


if __name__ == "__main__":
    unittest.main(verbosity=2)
