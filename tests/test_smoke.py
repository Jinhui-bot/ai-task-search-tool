# -*- coding: utf-8 -*-
"""冒烟测试：不依赖本机任何真实 Agent 数据，全部用临时目录里的假会话验证核心逻辑。

运行:
    python -m unittest discover -s tests -v
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import agent_task_finder as core  # noqa: E402


def _write_jsonl(path: Path, rows):
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), encoding="utf-8")


class CoreSmokeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

        # 一份 Claude Code 格式会话
        self.claude = self.dir / "claude_s1.jsonl"
        _write_jsonl(self.claude, [
            {"type": "user", "sessionId": "s1", "cwd": "D:/demo", "timestamp": "2026-01-02T03:04:05Z",
             "message": {"role": "user", "content": [{"type": "text", "text": "帮我做一份关于量子计算的培训 PPT"}]}},
            {"type": "assistant", "sessionId": "s1", "cwd": "D:/demo", "timestamp": "2026-01-02T03:05:00Z",
             "message": {"role": "assistant", "content": [{"type": "text", "text": "好的，我来整理大纲。"}]}},
        ])

        # 一份 WorkBuddy 格式会话（用户输入包在 <user_query> 里）
        self.wb = self.dir / "wb_w1.jsonl"
        _write_jsonl(self.wb, [
            {"type": "ai-title", "aiTitle": "制作管理员培训PPT", "sessionId": "w1", "cwd": "E:/ppt",
             "timestamp": 1767225600000},
            {"type": "message", "role": "user", "sessionId": "w1", "timestamp": 1767225601000,
             "content": [{"type": "input_text",
                          "text": "<system-reminder data-role=\"user-context\">ctx</system-reminder>\n"
                                  "<user_query>根据手册做一个管理员培训PPT</user_query>"}]},
            {"type": "message", "role": "assistant", "sessionId": "w1", "timestamp": 1767225602000,
             "content": [{"type": "output_text", "text": "已生成 PPT 大纲"}]},
        ])

        # 隔离全局配置与数据源发现
        self._orig_discover = core.discover_sources
        core.discover_sources = lambda cfg=None: [
            ("claude", "cc", str(self.claude)),
            ("workbuddy", "workbuddy", str(self.wb)),
        ]
        self._orig_config = core.CONFIG_PATH
        core.CONFIG_PATH = self.dir / "config.json"
        self.store = core.Store(self.dir / "index.db")

    def tearDown(self):
        core.discover_sources = self._orig_discover
        core.CONFIG_PATH = self._orig_config
        self.tmp.cleanup()

    def test_index_and_search(self):
        info = self.store.reindex()
        self.assertEqual(info["added"], 2)
        st = self.store.stats()
        self.assertEqual(st["sessions"], 2)

        res = self.store.search("培训")
        self.assertEqual(len(res), 2)

        res_wb = self.store.search("培训", tool="workbuddy")
        self.assertEqual(len(res_wb), 1)
        self.assertEqual(res_wb[0]["title"], "制作管理员培训PPT")

        # 用户消息里的 system-reminder / <user_query> 包装应被去掉
        detail = self.store.get_session(res_wb[0]["id"])
        self.assertEqual(detail["messages"][0]["text"], "根据手册做一个管理员培训PPT")

    def test_incremental_skip(self):
        self.store.reindex()
        info2 = self.store.reindex()
        self.assertEqual(info2["added"], 0)
        self.assertEqual(info2["skipped"], 2)

    def test_custom_agent_roundtrip(self):
        entry = core.add_custom_agent("测试目录", str(self.dir), "auto")
        self.assertTrue(entry["key"].startswith("custom_"))
        self.assertEqual(len(core.load_config()["custom_agents"]), 1)
        self.assertTrue(core.remove_custom_agent(entry["key"]))
        self.assertEqual(core.load_config()["custom_agents"], [])

    def test_detect_format(self):
        self.assertEqual(core.detect_format(str(self.claude)), "cc")
        self.assertEqual(core.detect_format(str(self.wb)), "workbuddy")


if __name__ == "__main__":
    unittest.main()
