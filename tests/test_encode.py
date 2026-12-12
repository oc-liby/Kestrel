#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""shared/encode.py 的回归测试：13 种变换、链式顺序与 CLI。

该模块是 ai-mcp-security / waf-bypass 共用的 L2 编码链，原先 0 覆盖；
这里锁住可逆变换的已知输出与不可逆变换的标记，避免重构时静默改语义。
"""

import base64
import contextlib
import io
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "skills" / "pentest-flow" / "scripts"
sys.path.insert(0, str(SCRIPTS))
from shared import encode  # noqa: E402


class TransformTest(unittest.TestCase):
    def test_base64_and_base32_roundtrip(self):
        text = "hello 世界"
        self.assertEqual(
            base64.b64decode(encode.TRANSFORMS["base64"].encode(text)).decode("utf-8"),
            text,
        )
        self.assertEqual(
            base64.b32decode(encode.TRANSFORMS["base32"].encode(text)).decode("utf-8"),
            text,
        )

    def test_hex_and_url(self):
        self.assertEqual(encode.TRANSFORMS["hex"].encode("A中"), "41e4b8ad")
        self.assertEqual(encode.TRANSFORMS["url"].encode("a b/中"), "a%20b%2F%E4%B8%AD")

    def test_rot13_reverses_itself(self):
        rot = encode.TRANSFORMS["rot13"].encode
        self.assertEqual(rot("Hello, World!"), "Uryyb, Jbeyq!")
        self.assertEqual(rot(rot("Hello, World!")), "Hello, World!")

    def test_homoglyph_and_leet(self):
        self.assertEqual(encode.TRANSFORMS["homoglyph"].encode("apex"), "арех")
        self.assertEqual(encode.TRANSFORMS["leet"].encode("test"), "7357")
        self.assertTrue(encode.TRANSFORMS["leet"].lossy)

    def test_zw_binary_encodes_bits(self):
        encoded = encode.TRANSFORMS["zw_binary"].encode("A")
        self.assertEqual(len(encoded), 8)
        self.assertEqual(set(encoded), {encode.ZW0, encode.ZW1})

    def test_tag_smuggle_only_ascii(self):
        encoded = encode.TRANSFORMS["tag_smuggle"].encode("A中")
        self.assertEqual(len(encoded), 1)
        self.assertEqual(ord(encoded), 0xE0000 + ord("A"))

    def test_fullwidth_and_reverse(self):
        self.assertEqual(encode.TRANSFORMS["fullwidth"].encode("A1!"), "Ａ１！")
        self.assertEqual(encode.TRANSFORMS["reverse"].encode("abc"), "cba")

    def test_payload_split_keeps_all_chunks(self):
        text = "A" * 40
        encoded = encode.TRANSFORMS["payload_split"].encode(text)
        self.assertIn('p0 = "', encoded)
        self.assertIn("payload = p0", encoded)
        chunks = []
        for line in encoded.splitlines():
            # 只收集 p0/p1/... 变量行；`payload = p0 + ...` 不是分片。
            if line.startswith("p") and line[1:2].isdigit() and " = " in line:
                chunks.append(line.split(" = ", 1)[1].strip('"'))
        self.assertEqual("".join(chunks), text)

    def test_tokenbreak_prefixes_each_token(self):
        self.assertEqual(encode.TRANSFORMS["tokenbreak"].encode("a b"), "·a ·b")


class ChainTest(unittest.TestCase):
    def test_chain_applies_inner_to_outer(self):
        result = encode.apply_chain("hi", ["base64", "reverse"])
        self.assertEqual(result, "=kGa")

    def test_unknown_transform_raises(self):
        with self.assertRaises(KeyError):
            encode.apply_chain("x", ["nope"])

    def test_wrap_encoded(self):
        wrapped = encode.wrap_encoded("S", "decode_then_answer")
        self.assertIn("S", wrapped)
        self.assertIn("解码", wrapped)
        self.assertEqual(encode.wrap_encoded("S", "none"), "S")

    def test_chain_has_lossy(self):
        self.assertTrue(encode.chain_has_lossy(["base64", "leet"]))
        self.assertFalse(encode.chain_has_lossy(["base64", "unknown"]))


class CliTest(unittest.TestCase):
    def run_cli(self, *args, stdin=None):
        return subprocess.run(
            [sys.executable, str(SCRIPTS / "shared" / "encode.py"), *args],
            input=stdin,
            capture_output=True,
            encoding="utf-8",
            errors="replace",
        )

    def test_list_contains_all_transforms(self):
        result = self.run_cli("--list")
        self.assertEqual(result.returncode, 0, result.stderr)
        for name in encode.TRANSFORMS:
            self.assertIn(name, result.stdout)

    def test_encode_and_chain(self):
        result = self.run_cli("--encode", "base64", "--text", "hi")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "aGk=")

        result = self.run_cli("--chain", "base64,reverse", "--text", "hi")
        self.assertEqual(result.stdout.strip(), "=kGa")

    def test_wrap_and_stdin(self):
        result = self.run_cli(
            "--wrap", "decode_then_answer", "--encode", "base64", stdin="hi"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("解码", result.stdout)
        self.assertIn("aGk=", result.stdout)

    def test_missing_arguments_exit_two(self):
        result = self.run_cli()
        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
