#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""入口回放：新会话从 kt new 起步，全程 kt，事件 via=kt 占比 100%。

对应系统性验收：不真实开战，用一次脚本化回放证明「首调用为 kt」的
路径已建立（new → skill → import → test），且没有绕过入口的直写。
"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "pentest-flow" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import kt  # noqa: E402
import ledger  # noqa: E402

NMAP = """<?xml version="1.0"?>
<nmaprun>
  <host>
    <address addr="10.0.0.5" addrtype="ipv4"/>
    <ports>
      <port portid="80" protocol="tcp">
        <state state="open"/>
        <service name="http" product="nginx" version="1.24"/>
      </port>
    </ports>
  </host>
</nmaprun>
"""


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = kt.main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


class EntryFlowReplayTest(unittest.TestCase):
    def test_new_session_starts_with_kt_and_stays_kt(self):
        with tempfile.TemporaryDirectory() as tmp:
            # 1) 首调用：kt new。事件流尚未创建。
            code, out, err = run(["new", "10.0.0.5", "--cwd", tmp, "--json"])
            self.assertEqual(code, 0, err)
            payload = json.loads(out)
            work = Path(payload["work"])
            self.assertEqual(payload["skill"], "pentest-flow")
            self.assertTrue((work / "plan.md").is_file())
            self.assertFalse((work / "evidence" / "ledger.jsonl").exists())

            # 2) 技能加载：kt skill。
            self.assertEqual(run([
                "skill", "pentest-flow", "--signal", "交战开始",
                "--work", str(work)])[0], 0)
            self.assertEqual(run([
                "skill", "recon", "--signal", "目标确定：10.0.0.5",
                "--work", str(work)])[0], 0)

            # 3) 扫描导入：kt import --append。
            scan = work / "evidence" / "src" / "nmap.xml"
            scan.write_text(NMAP, encoding="utf-8")
            code, _out, err = run([
                "import", "--input", str(scan), "--append",
                "--work", str(work)])
            self.assertEqual(code, 0, err)
            evidence = work / "evidence" / "src" / "nmap.txt"
            evidence.write_text("80/tcp open http nginx 1.24\n",
                                encoding="utf-8")

            # 4) 写结果：kt test。
            code, _out, err = run([
                "test", "#1", "--status", "negative",
                "--evidence", "evidence/src/nmap.txt",
                "--work", str(work)])
            self.assertEqual(code, 0, err)

            events = ledger.load_events(work)
            stats = ledger.entry_via_stats(events)

        self.assertGreaterEqual(stats["total"], 5)
        self.assertEqual(stats["counts"], {"kt": stats["total"]})
        self.assertEqual(stats["ratio"], 1.0)
        entry_events = [
            event for event in events
            if event.get("kind") in ledger.ENTRY_EVENT_KINDS
            and event.get("via") != ledger.VIA_BOOTSTRAP
        ]
        self.assertEqual(entry_events[0]["kind"], "skill_load")
        self.assertEqual(entry_events[0]["via"], "kt")
        kinds = [event["kind"] for event in entry_events]
        self.assertIn("row", kinds)
        self.assertIn("status", kinds)


if __name__ == "__main__":
    unittest.main(verbosity=2)
