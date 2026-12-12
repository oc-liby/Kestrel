#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""import_scan.py 的回归测试。

使用标准库 unittest：
    python tests/test_import_scan.py -v
"""

import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "pentest-flow" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import import_scan  # noqa: E402

NMAP_XML = """<?xml version="1.0"?>
<nmaprun>
 <host>
  <address addr="10.0.0.5" addrtype="ipv4"/>
  <ports>
   <port protocol="tcp" portid="22">
    <state state="open"/>
    <service name="ssh" product="OpenSSH" version="8.0"/>
   </port>
   <port protocol="tcp" portid="443">
    <state state="closed"/>
    <service name="https"/>
   </port>
   <port protocol="tcp" portid="8080">
    <state state="open"/>
    <service name="http" product="nginx"/>
   </port>
  </ports>
 </host>
</nmaprun>
"""

HTTPX_JSONL = "\n".join(
    [
        '{"url":"http://10.0.0.5:8080/admin","host":"10.0.0.5",'
        '"port":8080,"webserver":"nginx","tech":["PHP"]}',
        '{"url":"https://10.0.0.5/","host":"10.0.0.5"}',
    ]
)

PLAN = """# plan

## 攻击面账本

| # | 资产 | 端口 | 服务 | 接口/参数 | 方法 | 类别 | 状态 | 证据 | 下一步 |
|---|---|---|---|---|---|---|---|---|---|
| 1 | 10.0.0.5 | 22 | ssh | - | - | service | untested | evidence/src/a.xml | 服务识别/版本复核 |

## 结束检查

| # | 检查项 | 输出 | 状态 |
|---|---|---|---|
| 1 | a | x | PASS |
"""


def make_work(tmp, plan=PLAN):
    work = Path(tmp) / "Work" / "OC-10.0.0.5"
    (work / "evidence" / "src").mkdir(parents=True)
    (work / "plan.md").write_text(plan, encoding="utf-8", newline="\n")
    return work


class NmapParseTest(unittest.TestCase):
    def test_open_ports_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nmap.xml"
            path.write_text(NMAP_XML, encoding="utf-8")
            entries = import_scan.parse_nmap(path, "evidence/src/nmap.xml")
            self.assertEqual([item["port"] for item in entries], ["22", "8080"])
            self.assertEqual(entries[0]["service"], "OpenSSH 8.0")
            self.assertEqual(entries[1]["service"], "nginx")
            self.assertEqual(entries[0]["status"], "untested")

    def test_cell_escapes_pipe(self):
        with tempfile.TemporaryDirectory() as tmp:
            xml = NMAP_XML.replace('product="nginx"', 'product="we|ird"')
            path = Path(tmp) / "nmap.xml"
            path.write_text(xml, encoding="utf-8")
            entries = import_scan.parse_nmap(path, "evidence/src/nmap.xml")
            self.assertIn("we\\|ird", entries[1]["service"])


class HttpxParseTest(unittest.TestCase):
    def test_jsonl_with_default_and_explicit_ports(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "httpx.jsonl"
            path.write_text(HTTPX_JSONL, encoding="utf-8")
            entries = import_scan.parse_httpx(path, "evidence/src/httpx.jsonl")
            self.assertEqual(len(entries), 2)
            self.assertEqual(entries[0]["port"], "8080")
            self.assertEqual(entries[0]["service"], "http (nginx)")
            self.assertEqual(entries[0]["endpoint"], "/admin")
            self.assertEqual(entries[1]["port"], "443")

    def test_json_array(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "httpx.json"
            path.write_text(
                '[{"url":"http://a/","host":"a"}]', encoding="utf-8"
            )
            entries = import_scan.parse_httpx(path, "evidence/src/httpx.json")
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0]["port"], "80")
            self.assertEqual(entries[0]["asset"], "a")


class LedgerStateTest(unittest.TestCase):
    def test_reads_keys_and_max_id(self):
        keys, max_id = import_scan.ledger_state(PLAN)
        self.assertIn(("10.0.0.5", "22"), keys)
        self.assertEqual(max_id, 1)

    def test_missing_section(self):
        keys, max_id = import_scan.ledger_state("# plan\n")
        self.assertEqual(keys, set())
        self.assertEqual(max_id, 0)


class ImportTest(unittest.TestCase):
    def test_dedupe_and_rows(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            path = work / "evidence" / "src" / "nmap.xml"
            path.write_text(NMAP_XML, encoding="utf-8")
            entries = import_scan.parse_nmap(path, "evidence/src/nmap.xml")
            existing, max_id = import_scan.ledger_state(PLAN)
            kept, skipped = import_scan.dedupe(entries, existing)
            self.assertEqual(skipped, 1)
            self.assertEqual([item["port"] for item in kept], ["8080"])
            rows = import_scan.build_rows(kept, max_id + 1)
            self.assertIn("| 2 | 10.0.0.5 | 8080 |", rows[0])
            # 预览与账本同为 13 列，避免预览/入账两套口径。
            self.assertEqual(len(rows[0].strip("|").split("|")), 13)

    def test_cell_escape_is_idempotent(self):
        once = import_scan._cell("a|b")
        self.assertEqual(once, "a\\|b")
        self.assertEqual(import_scan._cell(once), once)

    def test_append_entries_writes_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            path = work / "evidence" / "src" / "nmap.xml"
            path.write_text(NMAP_XML, encoding="utf-8")
            entries = [{
                "asset": "10.0.0.5", "port": "8080", "service": "nginx",
                "endpoint": "/", "method": "GET", "category": "web",
                "evidence": "evidence/src/nmap.xml", "next": "Web 17 类测试",
            }]
            result = import_scan.append_entries(work, entries)
            self.assertEqual(result["skipped"], 0)
            self.assertEqual(len(result["imported"]), 1)
            self.assertTrue((work / "evidence" / "ledger.jsonl").is_file())
            after = (work / "plan.md").read_text(encoding="utf-8")
            self.assertIn("| 2 | 10.0.0.5 | 8080 | nginx |", after)
            self.assertIn("| web |", after)
            events = import_scan.ledger.load_events(work)
            rows = import_scan.ledger.replay_ledger(events)
            self.assertEqual([row["端口"] for row in rows], ["22", "8080"])

    def test_append_entries_missing_section_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp, plan="# plan\n\n## 复盘\n\n- x\n")
            entries = [{
                "asset": "a", "port": "80", "service": "x", "endpoint": "/",
                "method": "GET", "category": "web",
            }]
            with self.assertRaises(import_scan.ledger.LedgerError):
                import_scan.append_entries(work, entries)


class MainTest(unittest.TestCase):
    def call_main(self, work, input_path, *args):
        out = io.StringIO()
        argv = ["import_scan.py", str(work), "--input", str(input_path)]
        argv.extend(args)
        with mock.patch.object(sys, "argv", argv):
            with contextlib.redirect_stdout(out):
                code = import_scan.main()
        return code, out.getvalue()

    def test_json_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            path = work / "evidence" / "src" / "nmap.xml"
            path.write_text(NMAP_XML, encoding="utf-8")
            code, out = self.call_main(work, path, "--json")
            self.assertEqual(code, 0)
            payload = json.loads(out)
            self.assertEqual(payload["kind"], "nmap")
            self.assertEqual(payload["imported"], 1)
            self.assertEqual(payload["skipped"], 1)

    def test_append(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            path = work / "evidence" / "src" / "nmap.xml"
            path.write_text(NMAP_XML, encoding="utf-8")
            code, out = self.call_main(work, path, "--append")
            self.assertEqual(code, 0, out)
            self.assertIn("已入账", out)
            self.assertTrue((work / "evidence" / "ledger.jsonl").is_file())
            text = (work / "plan.md").read_text(encoding="utf-8")
            self.assertIn("| 2 | 10.0.0.5 | 8080 | nginx |", text)

    def test_bad_work_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = self.call_main(Path(tmp) / "nope", Path(tmp) / "x")
            self.assertEqual(code, 2)
            self.assertIn("工作目录不存在", out)

    def test_bad_input_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            code, out = self.call_main(work, Path(tmp) / "missing.xml")
            self.assertEqual(code, 2)
            self.assertIn("输入文件不存在", out)

    def test_unknown_format(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            path = work / "evidence" / "src" / "scan.dat"
            path.write_text("plain text", encoding="utf-8")
            code, out = self.call_main(work, path)
            self.assertEqual(code, 1)
            self.assertIn("无法判断输入格式", out)


class CliTest(unittest.TestCase):
    def test_cli_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = make_work(tmp)
            path = work / "evidence" / "src" / "httpx.jsonl"
            path.write_text(HTTPX_JSONL, encoding="utf-8")
            cmd = [
                sys.executable,
                str(SCRIPTS / "import_scan.py"),
                str(work),
                "--input",
                str(path),
                "--json",
            ]
            result = subprocess.run(
                cmd, text=True, encoding="utf-8", capture_output=True
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["imported"], 2)
            self.assertEqual(payload["kind"], "httpx")


if __name__ == "__main__":
    unittest.main(verbosity=2)
