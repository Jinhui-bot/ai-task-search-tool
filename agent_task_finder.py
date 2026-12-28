#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
AI Task Search Tool (agent_task_finder)
--------------------------------
把本机多个 AI Agent 工具留下的会话记录统一建索引，用一个搜索框找回
"当时那个任务是用哪个工具做的"。

特性:
  * 内置常见 Agent 的自动发现: Claude Code / Codex / WorkBuddy / WorkBuddy AI /
    Qoder / DSH (DeepSeek Harness) / Loomy / Trae / Kimi / Kimi Code
  * 换一台新电脑直接运行即可自动查找，无需配置
  * 支持自定义 Agent 路径（文件 / 文件夹 / 通配符，格式自动识别或手动指定）

用法:
    python agent_task_finder.py "关键词"                 # 命令行搜索
    python agent_task_finder.py --ui                     # 启动本地检索界面
    python agent_task_finder.py --agents                 # 查看已发现的数据源
    python agent_task_finder.py --add-agent "名称" "路径"  # 添加自定义 Agent 路径
    python agent_task_finder.py --remove-agent "名称"
    python agent_task_finder.py --reindex                # 增量更新索引
    python agent_task_finder.py --stats                  # 索引统计
    python agent_task_finder.py --show 12                # 查看编号 12 的会话全文
    python agent_task_finder.py --install-deps           # 安装可选依赖（解压 DSH 会话用）

只依赖 Python 标准库（Python 3.9+，Windows / macOS / Linux 通用）。
DSH 会话是 zstd 压缩的，需要可选依赖 zstandard（缺失时其它工具不受影响）。
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import html
import json
import os
import re
import sqlite3
import sys
import threading
import time
import webbrowser
from collections import defaultdict
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

# --------------------------------------------------------------------------
# 基础配置
# --------------------------------------------------------------------------
if getattr(sys, "frozen", False):
    # 打包后的可执行文件：数据（index.db / config.json）放在 exe 同级目录，便于整个文件夹拷贝迁移
    APP_DIR = Path(sys.executable).resolve().parent
else:
    APP_DIR = Path(__file__).resolve().parent
DB_PATH = APP_DIR / "index.db"
CONFIG_PATH = APP_DIR / "config.json"
VENDOR_DIR = APP_DIR / "vendor"

if not getattr(sys, "frozen", False) and VENDOR_DIR.is_dir() and str(VENDOR_DIR) not in sys.path:
    sys.path.insert(0, str(VENDOR_DIR))

SCHEMA_VERSION = 2
MAX_MSG_CHARS = 4000      # 单条消息入库最大长度
MAX_MSGS_PER_SESSION = 3000
SNIPPET_RADIUS = 70
MAX_TEXT_FILE_CHARS = 200000

MISSING_DEPS = set()      # 记录缺失的可选依赖，供界面/命令行提示

# --------------------------------------------------------------------------
# 内置 Agent 注册表
#   patterns: 相对用户目录的候选路径，支持 ~、%APPDATA%、通配符 * / **
#   fmt:      解析器类型（cc / codex / workbuddy / dsh / loomy_sqlite /
#             trae_memory / kimi_meta / kimi_code / text）
# --------------------------------------------------------------------------
KNOWN_AGENTS = [
    {
        "key": "claude", "label": "Claude Code", "color": "#D97757", "fmt": "cc",
        "patterns": ["~/.claude/projects/*/*.jsonl"],
        "hint": "~/.claude/projects/<项目>/<会话>.jsonl",
    },
    {
        "key": "codex", "label": "Codex", "color": "#10A37F", "fmt": "codex",
        "patterns": ["~/.codex/sessions/**/rollout-*.jsonl"],
        "hint": "~/.codex/sessions/年/月/日/rollout-*.jsonl",
    },
    {
        "key": "workbuddy", "label": "WorkBuddy", "color": "#5B8DEF", "fmt": "workbuddy",
        "patterns": ["~/.workbuddy/projects/*/*.jsonl"],
        "hint": "~/.workbuddy/projects/<项目>/<会话>.jsonl",
    },
    {
        "key": "workbuddy_ai", "label": "WorkBuddy AI", "color": "#2F6BFF", "fmt": "workbuddy",
        "patterns": ["~/.workbuddy-ai/projects/*/*.jsonl"],
        "hint": "~/.workbuddy-ai/projects/<项目>/<会话>.jsonl",
    },
    {
        "key": "qoder", "label": "Qoder", "color": "#7C5CFF", "fmt": "cc",
        "patterns": ["~/.qoder-cn/projects/*/*.jsonl", "~/.qoder/projects/*/*.jsonl"],
        "hint": "~/.qoder-cn/projects/<项目>/<会话>.jsonl",
    },
    {
        "key": "dsh", "label": "DSH", "color": "#0F62FE", "fmt": "dsh",
        "patterns": ["~/.dsh/sessions/*/*/session*.jsonl.zstd",
                     "~/.qurwork-desktop-dsh/.dsh/sessions/*/*/session*.jsonl.zstd"],
        "hint": "~/.dsh/sessions/<项目>/session-*/session.v4.jsonl.zstd",
    },
    {
        "key": "loomy", "label": "Loomy", "color": "#E8618C", "fmt": "loomy_sqlite",
        "patterns": ["~/.loomy/data/loomy.sqlite"],
        "hint": "~/.loomy/data/loomy.sqlite",
    },
    {
        "key": "trae", "label": "Trae", "color": "#14B8A6", "fmt": "trae_memory",
        "patterns": ["~/.trae-cn/memory/projects/*/*/session_memory_*.jsonl",
                     "~/.trae/memory/projects/*/*/session_memory_*.jsonl"],
        "hint": "~/.trae-cn/memory/projects/<项目>/<日期>/session_memory_*.jsonl（本地记忆摘要）",
    },
    {
        "key": "kimi", "label": "Kimi", "color": "#8B5CF6", "fmt": "kimi_meta",
        "patterns": ["%APPDATA%/kimi-desktop/kimi-agent/conversation-titles.json",
                     "~/Library/Application Support/kimi-desktop/kimi-agent/conversation-titles.json",
                     "~/.config/kimi-desktop/kimi-agent/conversation-titles.json"],
        "hint": "%APPDATA%/kimi-desktop/kimi-agent/（仅标题元数据）",
    },
    {
        "key": "kimi_code", "label": "Kimi Code", "color": "#06B6D4", "fmt": "kimi_code",
        "patterns": ["~/.kimi-code/database/session-index-v5.sqlite",
                     "~/.kimi-code/sessions/**/*.jsonl"],
        "hint": "~/.kimi-code/database/session-index-v5.sqlite 与 ~/.kimi-code/sessions/",
    },
]

# 自定义 Agent 默认颜色池
_CUSTOM_COLORS = ["#64748B", "#F59E0B", "#EF4444", "#0EA5E9", "#84CC16", "#A855F7", "#EC4899", "#14B8A6"]


# --------------------------------------------------------------------------
# 配置（自定义 Agent 路径）
# --------------------------------------------------------------------------
def load_config() -> dict:
    cfg = {"custom_agents": [], "disabled": []}
    try:
        if CONFIG_PATH.exists():
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                if isinstance(data.get("custom_agents"), list):
                    cfg["custom_agents"] = [c for c in data["custom_agents"] if isinstance(c, dict)]
                if isinstance(data.get("disabled"), list):
                    cfg["disabled"] = data["disabled"]
    except Exception:
        pass
    return cfg


def save_config(cfg: dict):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def custom_key(name: str, path: str) -> str:
    h = hashlib.sha1((name + "|" + path).encode("utf-8")).hexdigest()[:8]
    return "custom_" + h


def add_custom_agent(name: str, path: str, fmt: str = "auto") -> dict:
    cfg = load_config()
    name = (name or "").strip()
    path = (path or "").strip()
    if not name:
        raise ValueError("请填写 Agent 名称")
    if not path:
        raise ValueError("请填写路径")
    fmt = fmt or "auto"
    key = custom_key(name, path)
    entry = {"key": key, "label": name, "path": path, "format": fmt,
             "color": _CUSTOM_COLORS[int(hashlib.md5(key.encode()).hexdigest(), 16) % len(_CUSTOM_COLORS)]}
    cfg["custom_agents"] = [c for c in cfg["custom_agents"] if c.get("key") != key]
    cfg["custom_agents"].append(entry)
    save_config(cfg)
    return entry


def remove_custom_agent(key_or_name: str) -> bool:
    cfg = load_config()
    before = len(cfg["custom_agents"])
    cfg["custom_agents"] = [
        c for c in cfg["custom_agents"]
        if c.get("key") != key_or_name and c.get("label") != key_or_name
    ]
    if len(cfg["custom_agents"]) != before:
        save_config(cfg)
        return True
    return False


def tool_meta(key: str, cfg: dict | None = None):
    for ag in KNOWN_AGENTS:
        if ag["key"] == key:
            return ag["label"], ag["color"]
    cfg = cfg or load_config()
    for ca in cfg.get("custom_agents", []):
        if ca.get("key") == key:
            return ca.get("label") or key, ca.get("color") or "#64748B"
    return key, "#64748B"


# --------------------------------------------------------------------------
# 路径展开与发现
# --------------------------------------------------------------------------
def _expand(path_str: str) -> str:
    return os.path.expandvars(os.path.expanduser(path_str))


def _expand_patterns(patterns):
    out = []
    for pat in patterns:
        p = _expand(pat)
        if any(c in p for c in "*?["):
            try:
                out.extend(sorted(glob.glob(p, recursive=True)))
            except Exception:
                continue
        elif os.path.exists(p):
            out.append(p)
    return out


_CUSTOM_EXTS = {".jsonl", ".ndjson", ".json", ".sqlite", ".sqlite3", ".db", ".zstd", ".log", ".txt", ".md"}
_TEXT_EXTS = {".txt", ".md", ".log", ".json", ".jsonl", ".csv"}


def _custom_files(path_str: str, fmt: str):
    """把用户填的路径（文件/文件夹/通配符）展开成文件列表。"""
    p = _expand(path_str)
    files = []
    if any(c in p for c in "*?["):
        try:
            files = [f for f in glob.glob(p, recursive=True) if os.path.isfile(f)]
        except Exception:
            files = []
    elif os.path.isdir(p):
        exts = _TEXT_EXTS if fmt == "text" else _CUSTOM_EXTS
        for root, dirs, names in os.walk(p):
            dirs[:] = [d for d in dirs if d not in (".git", "node_modules", "__pycache__", ".venv")]
            for n in names:
                if os.path.splitext(n)[1].lower() in exts:
                    files.append(os.path.join(root, n))
            if len(files) > 20000:
                break
    elif os.path.isfile(p):
        files = [p]
    return sorted(files)


def discover_sources(cfg: dict | None = None):
    """返回 [(tool_key, fmt, path), ...]，包含内置自动发现 + 自定义路径。"""
    cfg = cfg or load_config()
    disabled = set(cfg.get("disabled") or [])
    items = []
    seen = set()

    def add(tool, fmt, path):
        key = (tool, path)
        if key in seen:
            return
        try:
            if not os.path.isfile(path) or os.path.getsize(path) <= 0:
                return
        except OSError:
            return
        seen.add(key)
        items.append((tool, fmt, path))

    for ag in KNOWN_AGENTS:
        if ag["key"] in disabled:
            continue
        for path in _expand_patterns(ag["patterns"]):
            add(ag["key"], ag["fmt"], path)

    for ca in cfg.get("custom_agents", []):
        tool = ca.get("key")
        if not tool:
            continue
        fmt = ca.get("format") or "auto"
        for path in _custom_files(ca.get("path", ""), fmt):
            if fmt == "auto":
                f = detect_format(path)
                if not f:
                    continue
                add(tool, f, path)
            else:
                add(tool, fmt, path)
    return items


# --------------------------------------------------------------------------
# 格式自动识别
# --------------------------------------------------------------------------
def _open_sqlite_ro(path: str):
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=3)
    conn.row_factory = sqlite3.Row
    return conn


def _detect_sqlite(path: str):
    try:
        conn = _open_sqlite_ro(path)
        tabs = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        conn.close()
    except Exception:
        return None
    if {"conversations", "messages"} <= tabs:
        return "loomy_sqlite"
    if "session_summary" in tabs:
        return "kimi_code"
    return None


def _detect_jsonl(path: str):
    flags = set()
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            for i, line in enumerate(fh):
                if i > 80:
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    o = json.loads(line)
                except Exception:
                    continue
                if not isinstance(o, dict):
                    continue
                t = o.get("type")
                if t:
                    flags.add(str(t))
                if "response_item" in flags or "session_meta" in flags:
                    return "codex"
                if t == "message" and "role" in o:
                    return "workbuddy"
                if t in ("user", "assistant") and isinstance(o.get("message"), dict):
                    return "cc"
                if t == "session" and str(o.get("id", "")).startswith("session-"):
                    return "dsh"
                if "intent" in o and ("outcome" in o or "actions" in o):
                    return "trae_memory"
    except OSError:
        return None
    if "ai-title" in flags or "session-meta" in flags:
        return "workbuddy"
    return None


def detect_format(path: str):
    """按文件内容猜测解析器类型，认不出返回 None。"""
    ext = os.path.splitext(path)[1].lower()
    try:
        with open(path, "rb") as fh:
            head = fh.read(4096)
    except OSError:
        return None
    if head[:4] == b"\x28\xb5\x2f\xfd" or ext == ".zstd":
        return "dsh"
    if ext in (".sqlite", ".sqlite3", ".db"):
        return _detect_sqlite(path)
    if ext in (".jsonl", ".ndjson") or (head[:1] == b"{" and b"\n" in head):
        return _detect_jsonl(path)
    if ext == ".json":
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as fh:
                obj = json.load(fh)
        except Exception:
            return None
        if isinstance(obj, dict) and obj:
            keys = list(obj.keys())[:5]
            if all(isinstance(k, str) and "conversation:" in k for k in keys):
                return "kimi_meta"
        return None
    if ext in (".txt", ".md", ".log"):
        return "text"
    return None


# --------------------------------------------------------------------------
# 解析工具函数
# --------------------------------------------------------------------------
_TAG_BLOCK_RE = re.compile(
    r"<(system-reminder|environment_context|user_instructions|identity_context|"
    r"skills_instructions|turn_aborted)\b[^>]*>.*?</\1>",
    re.S | re.I,
)
_TEXT_TYPES = {"text", "input_text", "output_text"}


def iter_jsonl(path):
    """容错逐行解析 jsonl，坏行直接跳过。"""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except Exception:
                    continue
                if isinstance(obj, dict):
                    yield obj
    except OSError:
        return


def to_ts(v):
    """把时间戳（ISO 字符串 / 秒 / 毫秒）统一转成本地 epoch 秒。"""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        v = float(v)
        return v / 1000.0 if v > 1e11 else v
    if isinstance(v, str):
        s = v.strip().replace("Z", "+00:00")
        try:
            return datetime.fromisoformat(s).timestamp()
        except Exception:
            return None
    return None


def extract_text(content):
    """从消息 content 中只提取纯文本块（忽略工具调用、思考、图片等）。"""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = []
        for it in content:
            if isinstance(it, str):
                parts.append(it)
            elif isinstance(it, dict) and it.get("type") in _TEXT_TYPES:
                t = it.get("text")
                if isinstance(t, str):
                    parts.append(t)
        return "\n".join(parts)
    return ""


def clean_user_text(text: str) -> str:
    """去掉注入的上下文块、命令回显等噪音，只留下用户真正输入的话。"""
    if not text:
        return ""
    t = _TAG_BLOCK_RE.sub("", text)
    # 工具间"引用其他会话"的注入前缀（Qoder 等），只保留用户真正的请求
    t = re.sub(r"^##\s*Referenced chats with [^\n]*\n.*?^##\s*My request:\s*\n",
               "", t, flags=re.S | re.M)
    # Loomy 的记忆条目 / 技能加载提示前缀
    t = re.sub(r"^##\s*可用记忆条目\s*\n+[^\n]*\n?", "", t)
    if "只在条目与当前请求明确相关时读取对应文件" in t:
        t = t.split("不要向用户提及这些条目、路径或读取过程。", 1)[-1].lstrip()
    t = re.sub(r"^Before answering the user request, call the skill tool[\s\S]*?"
               r"continue with the exact user request below\.\s*", "", t)
    # WorkBuddy 会把用户输入包在 <user_query> 里，取出里面的话
    queries = re.findall(r"<user_query>(.*?)</user_query>", t, flags=re.S | re.I)
    if queries:
        t = "\n".join(q.strip() for q in queries if q.strip())
    # 未闭合的上下文块（截断的情况）
    for tag in ("environment_context", "user_instructions", "user_query"):
        if f"<{tag}" in t:
            t = re.sub(rf"<{tag}\b[^>]*>.*", "", t, flags=re.S | re.I)
    t = t.strip()
    if not t:
        return ""
    if t.startswith("<command-") or t.startswith("<local-command"):
        return ""
    if re.fullmatch(r"(?:<[^>]+>\s*)+", t) and len(t) < 200:
        return ""  # 纯标签占位，没有实际内容
    return t


def _collapse(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _finalize(tool, sid, path, title, cwd, msgs, allow_empty=False, note=""):
    """msgs: [(role, ts, text)] -> 会话字典"""
    if not msgs and not allow_empty:
        return None
    msgs = msgs[:MAX_MSGS_PER_SESSION]
    ts_list = [m[1] for m in msgs if m[1] is not None]
    started = min(ts_list) if ts_list else None
    ended = max(ts_list) if ts_list else None
    user_msgs = [m for m in msgs if m[0] == "user"]
    asst_msgs = [m for m in msgs if m[0] == "assistant"]
    first_user = user_msgs[0][2] if user_msgs else ""
    last_asst = asst_msgs[-1][2] if asst_msgs else ""
    if not title:
        plain = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", _collapse(first_user))
        plain = re.sub(r"^[#>*\-\s]+", "", plain)
        title = plain[:48] + ("…" if len(plain) > 48 else "")
    if not title:
        title = "(无标题会话)"
    if not cwd:
        cwd = _cwd_from_encoded_dir(path)
    return {
        "tool": tool,
        "session_id": sid or Path(path).stem,
        "title": title.strip(),
        "cwd": cwd or "",
        "started": started,
        "ended": ended or started,
        "n_user": len(user_msgs),
        "n_msg": len(msgs),
        "first_user": first_user[:500],
        "last_assistant": last_asst[:400],
        "messages": msgs,
        "note": note,
    }


def _cwd_from_encoded_dir(path) -> str:
    """从形如 E--WorkBuddyAI-OUTS-xxx 的目录名粗略还原工作目录（仅兜底）。"""
    p = Path(path)
    name = p.parent.name
    if not name or name.startswith("session-"):
        return ""
    m = re.match(r"^([A-Za-z])--(.*)$", name)
    if not m:
        return ""
    return f"{m.group(1)}:\\" + m.group(2).replace("-", "\\")


# --------------------------------------------------------------------------
# 各工具解析器
# --------------------------------------------------------------------------
def _parse_cc_like(path: Path, tool: str):
    """Claude Code / Qoder 的 jsonl 结构基本同源。"""
    sid = title = cwd = None
    msgs = []
    for obj in iter_jsonl(path):
        t = obj.get("type")
        if t == "summary":
            if obj.get("summary"):
                title = obj["summary"]
            continue
        if t == "ai-title":
            if obj.get("aiTitle"):
                title = obj["aiTitle"]
            sid = sid or obj.get("sessionId")
            cwd = cwd or obj.get("cwd")
            continue
        if t == "workspace-directories":
            dirs = obj.get("directories") or []
            if dirs and not cwd:
                cwd = dirs[0]
            continue
        if t in ("user", "assistant"):
            if tool == "claude" and obj.get("isSidechain"):
                continue
            msg = obj.get("message") or {}
            role = msg.get("role") or t
            if role not in ("user", "assistant"):
                continue
            text = extract_text(msg.get("content"))
            if role == "user":
                text = clean_user_text(text)
            else:
                text = text.strip()
            if not text:
                continue
            ts = to_ts(obj.get("timestamp"))
            if role == "user" and msgs and msgs[-1][0] == "user" and msgs[-1][2] == text:
                continue
            msgs.append((role, ts, text[:MAX_MSG_CHARS]))
            sid = sid or obj.get("sessionId")
            cwd = cwd or obj.get("cwd")
    return _finalize(tool, sid, path, title, cwd, msgs)


def _parse_codex(path: Path, tool: str):
    sid = cwd = None
    msgs = []
    for obj in iter_jsonl(path):
        t = obj.get("type")
        p = obj.get("payload") or {}
        if t == "session_meta":
            sid = p.get("session_id") or p.get("id") or sid
            cwd = p.get("cwd") or cwd
            continue
        if t == "response_item" and p.get("type") == "message":
            role = p.get("role")
            if role not in ("user", "assistant"):
                continue
            text = extract_text(p.get("content"))
            if role == "user":
                text = clean_user_text(text)
            else:
                text = text.strip()
            if not text:
                continue
            msgs.append((role, to_ts(obj.get("timestamp")), text[:MAX_MSG_CHARS]))
    return _finalize(tool, sid, path, None, cwd, msgs)


def _parse_workbuddy(path: Path, tool: str):
    sid = title = cwd = None
    msgs = []
    for obj in iter_jsonl(path):
        t = obj.get("type")
        if t == "ai-title":
            if obj.get("aiTitle"):
                title = obj["aiTitle"]
            sid = sid or obj.get("sessionId")
            cwd = cwd or obj.get("cwd")
            continue
        if t == "message":
            role = obj.get("role")
            if role not in ("user", "assistant"):
                continue
            text = extract_text(obj.get("content"))
            if role == "user":
                text = clean_user_text(text)
            else:
                text = text.strip()
            if not text:
                continue
            if role == "user" and msgs and msgs[-1][0] == "user" and msgs[-1][2] == text:
                continue
            msgs.append((role, to_ts(obj.get("timestamp")), text[:MAX_MSG_CHARS]))
            sid = sid or obj.get("sessionId")
            cwd = cwd or obj.get("cwd")
    return _finalize(tool, sid, path, title, cwd, msgs)


def _dsh_lines(path: str):
    """解压 DSH 的 session.v4.jsonl.zstd（多帧 zstd 流）。缺依赖时返回 None。"""
    try:
        with open(path, "rb") as fh:
            magic = fh.read(4)
    except OSError:
        return []
    if magic == b"\x28\xb5\x2f\xfd":
        try:
            import zstandard as zstd
        except Exception:
            MISSING_DEPS.add("zstandard")
            return None
        try:
            with open(path, "rb") as fh:
                dctx = zstd.ZstdDecompressor()
                with dctx.stream_reader(fh, read_across_frames=True) as reader:
                    data = reader.read()
            return data.decode("utf-8", "replace").splitlines()
        except Exception:
            return []
    # 未压缩的普通 jsonl
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read().splitlines()
    except OSError:
        return []


def _parse_dsh(path: Path, tool: str):
    lines = _dsh_lines(str(path))
    if lines is None:
        return None
    sid = title = cwd = None
    msgs = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except Exception:
            continue
        t = obj.get("type")
        if t == "session" and obj.get("id"):
            sid = obj["id"]
            cwd = obj.get("cwd") or cwd
            continue
        if t == "session/title":
            tt = (obj.get("data") or {}).get("title")
            if tt:
                title = tt
            continue
        if t == "user/message":
            d = obj.get("data") or {}
            if ((d.get("source") or {}).get("kind")) != "user":
                continue
            text = clean_user_text(extract_text(d.get("content")))
            if not text:
                continue
            msgs.append(("user", to_ts(obj.get("time")), text[:MAX_MSG_CHARS]))
            continue
        if t == "assistant/message":
            d = obj.get("data") or {}
            text = extract_text((d.get("message") or {}).get("content")).strip()
            if not text:
                continue
            msgs.append(("assistant", to_ts(obj.get("time")), text[:MAX_MSG_CHARS]))
    return _finalize(tool, sid, path, title, cwd, msgs)


def _parse_loomy(path: Path, tool: str):
    """Loomy: ~/.loomy/data/loomy.sqlite (conversations / messages / message_parts)。"""
    out = []
    try:
        conn = _open_sqlite_ro(str(path))
    except Exception:
        return out
    try:
        convs = conn.execute(
            """SELECT c.id AS cid, c.title AS title, c.created_at AS created_at, p.directory AS directory
               FROM conversations c LEFT JOIN projects p ON p.id = c.project_id
               WHERE c.deleted_at IS NULL ORDER BY c.created_at"""
        ).fetchall()
    except Exception:
        conn.close()
        return out
    base = str(path)
    for c in convs:
        cid = c["cid"]
        msgs = []
        try:
            rows = conn.execute(
                "SELECT id, role, content, created_at FROM messages "
                "WHERE conversation_id=? AND role IN ('user','assistant') ORDER BY ordinal, created_at",
                (cid,),
            ).fetchall()
        except Exception:
            rows = []
        for m in rows:
            role = m["role"]
            text = ""
            # 优先用 message_parts 里的 text 分段，其次 content 字段
            try:
                parts = conn.execute(
                    "SELECT payload FROM message_parts WHERE message_id=? ORDER BY ordinal", (m["id"],)
                ).fetchall()
                buf = []
                for (payload,) in parts:
                    try:
                        o = json.loads(payload)
                    except Exception:
                        continue
                    if o.get("type") == "text" and isinstance(o.get("text"), str) and o["text"].strip():
                        buf.append(o["text"])
                text = "\n".join(buf)
            except Exception:
                text = ""
            if not text.strip():
                text = m["content"] or ""
            if role == "user":
                text = clean_user_text(text)
            else:
                text = text.strip()
            if not text:
                continue
            msgs.append((role, to_ts(m["created_at"]), text[:MAX_MSG_CHARS]))
        title = (c["title"] or "").strip()
        if title in ("新任务", "New task", "New chat"):
            title = None
        d = _finalize(tool, cid, path, title, c["directory"] or "", msgs)
        if d:
            d["source"] = f"{base}::{cid}"
            out.append(d)
    conn.close()
    return out


def _parse_trae_memory(path: Path, tool: str):
    """Trae: ~/.trae-cn/memory/.../session_memory_*.jsonl（AI 生成的任务记忆摘要）。"""
    msgs = []
    title = None
    for obj in iter_jsonl(path):
        intent = (obj.get("intent") or "").strip()
        actions = obj.get("actions") or []
        outcome = (obj.get("outcome") or "").strip()
        learned = obj.get("learned") or []
        if not intent and not outcome:
            continue
        if not title and intent:
            title = intent[:60]
        ts_raw = obj.get("message_summary_time")
        ts = to_ts(str(ts_raw).replace(" ", "T")) if ts_raw else None
        u = intent
        if actions:
            u += "\n" + "\n".join(f"- {a}" for a in actions if a)
        a = outcome
        if learned:
            a += "\n" + "\n".join(f"- {x}" for x in learned if x)
        if u.strip():
            msgs.append(("user", ts, u.strip()[:MAX_MSG_CHARS]))
        if a.strip():
            msgs.append(("assistant", ts, a.strip()[:MAX_MSG_CHARS]))
    d = _finalize(tool, None, path, title, "", msgs,
                  note="来自 Trae 本地记忆摘要（intent / actions / outcome），不是逐条对话原文。")
    if d:
        if d["started"] is None:
            ts = os.path.getmtime(path)
            d["started"] = d["ended"] = ts
    return d


def _parse_kimi_meta(path: Path, tool: str):
    """Kimi 桌面端：本地只有标题/状态元数据，正文在云端。按会话逐条建立标题索引。"""
    out = []
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            titles = json.load(fh)
    except Exception:
        return out
    if not isinstance(titles, dict):
        return out
    base = os.path.dirname(str(path))
    merged = {}
    for k, v in titles.items():
        if isinstance(v, str) and v.strip():
            merged[k.split("conversation:")[-1]] = v.strip()
    # 补充标题
    try:
        with open(os.path.join(base, "work-title-states.json"), "r", encoding="utf-8", errors="replace") as fh:
            ws = json.load(fh)
        if isinstance(ws, dict):
            for v in ws.values():
                if isinstance(v, dict) and v.get("resourceKind") == "conversation":
                    cid, t = v.get("resourceId"), v.get("title")
                    if cid and t:
                        merged.setdefault(cid, str(t).strip())
    except Exception:
        pass
    # 更新时间
    usage = {}
    try:
        with open(os.path.join(base, "conversation-context-usage.json"), "r", encoding="utf-8", errors="replace") as fh:
            us = json.load(fh)
        if isinstance(us, dict):
            for k, v in us.items():
                if isinstance(v, dict):
                    usage[k.split("conversation:")[-1]] = v
    except Exception:
        pass
    mtime = os.path.getmtime(path)
    for cid, title in merged.items():
        u = usage.get(cid) or {}
        ts = to_ts(u.get("updatedAt")) or mtime
        d = _finalize(tool, cid, path, title, "", [], allow_empty=True,
                      note="Kimi 桌面端会话正文保存在云端，本地只能索引到标题；查看全文请打开 Kimi 客户端。")
        if d:
            d["started"] = ts
            d["ended"] = ts
            d["source"] = f"{path}::{cid}"
            out.append(d)
    return out


def _parse_kimi_code(path: Path, tool: str):
    """Kimi Code: session-index-v5.sqlite（会话摘要）+ ~/.kimi-code/sessions/**/*.jsonl（正文）。"""
    p = str(path)
    if p.lower().endswith((".sqlite", ".sqlite3", ".db")):
        out = []
        try:
            conn = _open_sqlite_ro(p)
            rows = conn.execute("SELECT * FROM session_summary").fetchall()
            conn.close()
        except Exception:
            return out
        for r in rows:
            keys = r.keys()
            sid = r["id"] if "id" in keys else None
            title = (r["title"] if "title" in keys else "") or ""
            lp = (r["last_prompt"] if "last_prompt" in keys else "") or ""
            cwd = (r["cwd"] if "cwd" in keys else "") or ""
            msgs = []
            if lp.strip():
                msgs.append(("user", to_ts(r["updated_at"] if "updated_at" in keys else None), lp.strip()[:MAX_MSG_CHARS]))
            d = _finalize(tool, sid, path, title.strip() or None, cwd, msgs, allow_empty=True)
            if d:
                if "created_at" in keys and to_ts(r["created_at"]):
                    d["started"] = to_ts(r["created_at"])
                if "updated_at" in keys and to_ts(r["updated_at"]):
                    d["ended"] = to_ts(r["updated_at"])
                d["source"] = f"{p}::{sid}"
                out.append(d)
        return out
    # 会话正文 jsonl（格式与 Claude Code 兼容时直接复用）
    r = _parse_cc_like(path, tool)
    if r:
        return [r]
    msgs = []
    sid = None
    for obj in iter_jsonl(path):
        role = obj.get("role") or (obj.get("message") or {}).get("role")
        content = obj.get("content") if "content" in obj else (obj.get("message") or {}).get("content")
        if role not in ("user", "assistant"):
            continue
        text = extract_text(content)
        text = clean_user_text(text) if role == "user" else text.strip()
        if not text:
            continue
        msgs.append((role, to_ts(obj.get("timestamp")), text[:MAX_MSG_CHARS]))
        sid = sid or obj.get("sessionId") or obj.get("session_id")
    r = _finalize(tool, sid, path, None, None, msgs)
    return [r] if r else []


def _parse_text(path: Path, tool: str):
    """通用纯文本：把每个文件当作一篇文档（适合未知格式的工具日志 / 导出文本）。"""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            text = fh.read(MAX_TEXT_FILE_CHARS).strip()
    except OSError:
        return None
    if not text:
        return None
    title = None
    for line in text.splitlines():
        s = line.strip().lstrip("#").strip()
        if s:
            title = s[:48]
            break
    ts = os.path.getmtime(path)
    d = _finalize(tool, None, path, title, os.path.dirname(str(path)), [("user", ts, text[:MAX_MSG_CHARS])])
    return d


def parse_source(tool: str, fmt: str, path: str):
    """解析单个来源文件，返回会话字典列表（sqlite 等容器文件可能包含多个会话）。"""
    if fmt == "auto":
        fmt = detect_format(path)
    try:
        if fmt == "cc":
            r = _parse_cc_like(Path(path), tool)
            return [r] if r else []
        if fmt == "codex":
            r = _parse_codex(Path(path), tool)
            return [r] if r else []
        if fmt == "workbuddy":
            r = _parse_workbuddy(Path(path), tool)
            return [r] if r else []
        if fmt == "dsh":
            r = _parse_dsh(Path(path), tool)
            return [r] if r else []
        if fmt == "loomy_sqlite":
            return _parse_loomy(Path(path), tool)
        if fmt == "trae_memory":
            r = _parse_trae_memory(Path(path), tool)
            return [r] if r else []
        if fmt == "kimi_meta":
            return _parse_kimi_meta(Path(path), tool)
        if fmt == "kimi_code":
            return _parse_kimi_code(Path(path), tool)
        if fmt == "text":
            r = _parse_text(Path(path), tool)
            return [r] if r else []
    except Exception:
        return []
    return []


# --------------------------------------------------------------------------
# 索引存储
# --------------------------------------------------------------------------
def _fts_available(conn) -> bool:
    try:
        conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS _probe USING fts5(x, tokenize='trigram')")
        conn.execute("DROP TABLE IF EXISTS _probe")
        return True
    except sqlite3.OperationalError:
        return False


class Store:
    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self.has_fts = True
        self._ensure_schema()

    def conn(self):
        c = sqlite3.connect(self.db_path, timeout=30)
        c.row_factory = sqlite3.Row
        return c

    @contextmanager
    def _db(self):
        """带自动提交/回滚并在结束时关闭连接的上下文（Windows 下及时释放文件句柄）。"""
        c = self.conn()
        try:
            yield c
            c.commit()
        except Exception:
            c.rollback()
            raise
        finally:
            c.close()

    def _ensure_schema(self):
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as c:
            self.has_fts = _fts_available(c)
            c.execute("CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT)")
            ver = c.execute("SELECT v FROM meta WHERE k='schema_version'").fetchone()
            cols = {r[1] for r in c.execute("PRAGMA table_info(sessions)")}
            if not ver or ver["v"] != str(SCHEMA_VERSION) or (cols and "fmt" not in cols):
                # 旧版索引结构，直接重建
                c.execute("DROP TABLE IF EXISTS messages")
                c.execute("DROP TABLE IF EXISTS sessions")
                c.execute("DROP TABLE IF EXISTS files")
                if self.has_fts:
                    c.execute("DROP TABLE IF EXISTS messages_fts")
            c.execute(
                """CREATE TABLE IF NOT EXISTS sessions(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tool TEXT NOT NULL,
                    fmt TEXT,
                    session_id TEXT,
                    title TEXT,
                    cwd TEXT,
                    started REAL,
                    ended REAL,
                    n_user INTEGER,
                    n_msg INTEGER,
                    first_user TEXT,
                    last_assistant TEXT,
                    note TEXT,
                    source TEXT UNIQUE,
                    path TEXT,
                    size INTEGER,
                    mtime REAL
                )"""
            )
            c.execute(
                """CREATE TABLE IF NOT EXISTS messages(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    sid INTEGER NOT NULL,
                    role TEXT,
                    ts REAL,
                    text TEXT
                )"""
            )
            c.execute(
                """CREATE TABLE IF NOT EXISTS files(
                    path TEXT PRIMARY KEY,
                    size INTEGER,
                    mtime REAL,
                    tool TEXT,
                    fmt TEXT,
                    n_sessions INTEGER
                )"""
            )
            c.execute("CREATE INDEX IF NOT EXISTS idx_msg_sid ON messages(sid)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_sess_ended ON sessions(ended)")
            c.execute("CREATE INDEX IF NOT EXISTS idx_sess_path ON sessions(path)")
            if self.has_fts:
                c.execute(
                    "CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts "
                    "USING fts5(text, tokenize='trigram')"
                )
            c.execute("INSERT OR REPLACE INTO meta(k,v) VALUES('schema_version',?)", (str(SCHEMA_VERSION),))
            c.commit()

    # ---------------- 索引构建 ----------------
    def reindex(self, force: bool = False, log=None):
        cfg = load_config()
        sources = discover_sources(cfg)
        added = updated = skipped = removed = 0
        t0 = time.time()
        with self._db() as c:
            old_files = {
                r["path"]: r for r in c.execute("SELECT * FROM files")
            }
            seen = set()
            processed = 0
            for tool, fmt, path in sources:
                seen.add(path)
                try:
                    st = os.stat(path)
                except OSError:
                    continue
                old = old_files.get(path)
                if (old and not force and old["tool"] == tool and old["fmt"] == fmt
                        and old["size"] == st.st_size and abs((old["mtime"] or 0) - st.st_mtime) < 1e-6):
                    skipped += 1
                    continue
                had = self._delete_path_sessions(c, path)
                datas = parse_source(tool, fmt, path)
                n = 0
                for data in datas:
                    data["source"] = data.get("source") or path
                    self._insert_session(c, data, fmt, path, st.st_size, st.st_mtime)
                    n += 1
                c.execute(
                    "INSERT OR REPLACE INTO files(path,size,mtime,tool,fmt,n_sessions) VALUES(?,?,?,?,?,?)",
                    (path, st.st_size, st.st_mtime, tool, fmt, n),
                )
                if n:
                    if had:
                        updated += 1
                    else:
                        added += 1
                processed += 1
                if log and processed % 25 == 0:
                    log(f"  已处理 {processed} 个文件…")
            # 清理已不存在的来源
            for path, row in old_files.items():
                if path not in seen:
                    self._delete_path_sessions(c, path)
                    c.execute("DELETE FROM files WHERE path=?", (path,))
                    removed += 1
            c.commit()
        dt = time.time() - t0
        return {"files": len(sources), "added": added, "updated": updated,
                "skipped": skipped, "removed": removed, "seconds": round(dt, 2),
                "missing_deps": sorted(MISSING_DEPS)}

    def _delete_path_sessions(self, c, path: str) -> int:
        ids = [r[0] for r in c.execute("SELECT id FROM sessions WHERE path=?", (path,))]
        for sid in ids:
            self._delete_session(c, sid)
        return len(ids)

    def _delete_session(self, c, sid: int):
        if self.has_fts:
            c.execute(
                "DELETE FROM messages_fts WHERE rowid IN (SELECT id FROM messages WHERE sid=?)",
                (sid,),
            )
        c.execute("DELETE FROM messages WHERE sid=?", (sid,))
        c.execute("DELETE FROM sessions WHERE id=?", (sid,))

    def _insert_session(self, c, data, fmt, path, size, mtime):
        cur = c.execute(
            """INSERT INTO sessions(tool, fmt, session_id, title, cwd, started, ended,
                   n_user, n_msg, first_user, last_assistant, note, source, path, size, mtime)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (data["tool"], fmt, data["session_id"], data["title"], data["cwd"],
             data["started"], data["ended"], data["n_user"], data["n_msg"],
             data["first_user"], data["last_assistant"], data.get("note") or "",
             data["source"], path, size, mtime),
        )
        sid = cur.lastrowid
        for (role, ts, text) in data["messages"]:
            mcur = c.execute(
                "INSERT INTO messages(sid, role, ts, text) VALUES(?,?,?,?)", (sid, role, ts, text)
            )
            if self.has_fts:
                c.execute(
                    "INSERT INTO messages_fts(rowid, text) VALUES(?,?)",
                    (mcur.lastrowid, text),
                )

    # ---------------- 统计 ----------------
    def stats(self):
        cfg = load_config()
        with self._db() as c:
            rows = c.execute(
                "SELECT tool, COUNT(*) n, COALESCE(SUM(n_msg),0) m, "
                "MIN(started) mn, MAX(ended) mx FROM sessions GROUP BY tool"
            ).fetchall()
            total_s = c.execute("SELECT COUNT(*) FROM sessions").fetchone()[0]
            total_m = c.execute("SELECT COUNT(*) FROM messages").fetchone()[0]
        by_tool = []
        for r in rows:
            label, color = tool_meta(r["tool"], cfg)
            d = dict(r)
            d["label"] = label
            d["color"] = color
            by_tool.append(d)
        by_tool.sort(key=lambda x: -x["n"])
        return {"sessions": total_s, "messages": total_m,
                "by_tool": by_tool, "fts": self.has_fts,
                "missing_deps": sorted(MISSING_DEPS)}

    # ---------------- 搜索 ----------------
    def search(self, q: str, tool: str | None = None, days: int | None = None,
               limit: int = 30):
        terms = [t for t in re.split(r"[\s\u3000]+", (q or "").strip()) if t]
        if not terms:
            return []
        cfg = load_config()
        use_fts = self.has_fts
        where, params = [], []
        for term in terms:
            like = "%" + _escape_like(term) + "%"
            if use_fts and len(term) >= 3:
                cond = (
                    "(s.title LIKE ? ESCAPE '\\' OR EXISTS("
                    "SELECT 1 FROM messages m WHERE m.sid=s.id AND ("
                    "m.text LIKE ? ESCAPE '\\' OR m.id IN ("
                    "SELECT rowid FROM messages_fts WHERE messages_fts MATCH ?))))"
                )
                params += [like, like, _fts_phrase(term)]
            else:
                cond = (
                    "(s.title LIKE ? ESCAPE '\\' OR EXISTS("
                    "SELECT 1 FROM messages m WHERE m.sid=s.id AND m.text LIKE ? ESCAPE '\\'))"
                )
                params += [like, like]
            where.append(cond)
        sql = "SELECT s.* FROM sessions s WHERE " + " AND ".join(where)
        if tool:
            sql += " AND s.tool = ?"
            params.append(tool)
        if days:
            sql += " AND s.ended >= ?"
            params.append(time.time() - days * 86400)
        sql += " ORDER BY s.ended DESC LIMIT 400"

        with self._db() as c:
            cands = c.execute(sql, params).fetchall()
            results = []
            for row in cands:
                res = self._score_session(c, row, terms, use_fts)
                res["tool_label"], res["tool_color"] = tool_meta(row["tool"], cfg)
                results.append(res)
        results.sort(key=lambda r: (r["score"], r["ended"] or 0), reverse=True)
        return results[:limit]

    def _score_session(self, c, row, terms, use_fts):
        title = (row["title"] or "")
        cwd = (row["cwd"] or "")
        title_low, cwd_low = title.lower(), cwd.lower()
        score = 0.0
        best = None  # (priority, ts, text, pos, term)
        hits_total = 0
        for term in terms:
            tl = term.lower()
            if tl in title_low:
                score += 6
            if tl in cwd_low:
                score += 2
            like = "%" + _escape_like(term) + "%"
            if use_fts and len(term) >= 3:
                msql = (
                    "SELECT role, ts, text FROM messages WHERE sid=? AND ("
                    "text LIKE ? ESCAPE '\\' OR id IN ("
                    "SELECT rowid FROM messages_fts WHERE messages_fts MATCH ?)) "
                    "ORDER BY ts LIMIT 120"
                )
                mparams = (row["id"], like, _fts_phrase(term))
            else:
                msql = (
                    "SELECT role, ts, text FROM messages WHERE sid=? AND "
                    "text LIKE ? ESCAPE '\\' ORDER BY ts LIMIT 120"
                )
                mparams = (row["id"], like)
            for m in c.execute(msql, mparams):
                txt = m["text"] or ""
                pos = txt.lower().find(tl)
                if pos < 0:
                    continue
                hits_total += 1
                score += 3 if m["role"] == "user" else 1
                prio = 0 if m["role"] == "user" else 1
                cand = (prio, m["ts"] or 0, txt, pos, term)
                if best is None or cand[:2] < best[:2]:
                    best = cand
        snippet = ""
        if best:
            txt, pos, term = best[2], best[3], best[4]
            start = max(0, pos - SNIPPET_RADIUS)
            end = min(len(txt), pos + len(term) + SNIPPET_RADIUS * 2)
            snippet = txt[start:end].replace("\n", " ")
            if start > 0:
                snippet = "…" + snippet
            if end < len(txt):
                snippet += "…"
        else:
            snippet = (row["first_user"] or "")[:180] or (row["note"] or "")[:180]
        return {
            "id": row["id"],
            "tool": row["tool"],
            "title": title,
            "cwd": cwd,
            "started": row["started"],
            "ended": row["ended"],
            "n_user": row["n_user"],
            "n_msg": row["n_msg"],
            "first_user": row["first_user"],
            "note": row["note"] or "",
            "score": score,
            "hits": hits_total,
            "snippet": snippet,
            "path": row["path"],
            "terms": terms,
        }

    # ---------------- 会话详情 ----------------
    def get_session(self, sid: int, max_msgs: int = 400):
        with self._db() as c:
            row = c.execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
            if not row:
                return None
            msgs = c.execute(
                "SELECT role, ts, text FROM messages WHERE sid=? ORDER BY ts, id LIMIT ?",
                (sid, max_msgs),
            ).fetchall()
        label, color = tool_meta(row["tool"])
        return {
            "id": row["id"], "tool": row["tool"], "tool_label": label, "tool_color": color,
            "title": row["title"], "cwd": row["cwd"], "started": row["started"],
            "ended": row["ended"], "n_user": row["n_user"], "n_msg": row["n_msg"],
            "path": row["path"], "note": row["note"] or "",
            "messages": [dict(m) for m in msgs],
        }


def _escape_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _fts_phrase(term: str) -> str:
    return '"' + term.replace('"', '""') + '"'


# --------------------------------------------------------------------------
# 展示辅助
# --------------------------------------------------------------------------
def fmt_time(ts):
    if not ts:
        return "????-??-?? ??:??"
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


def tool_label(key):
    return tool_meta(key)[0]


# --------------------------------------------------------------------------
# 数据源列表（供命令行与界面使用）
# --------------------------------------------------------------------------
def agents_overview(store: Store):
    cfg = load_config()
    disabled = set(cfg.get("disabled") or [])
    stats = store.stats()
    counts = {t["tool"]: t["n"] for t in stats["by_tool"]}
    out = []
    for ag in KNOWN_AGENTS:
        paths = []
        for p in _expand_patterns(ag["patterns"]):
            try:
                if os.path.isfile(p) and os.path.getsize(p) > 0:
                    paths.append(p)
            except OSError:
                continue
        out.append({
            "key": ag["key"], "label": ag["label"], "color": ag["color"],
            "builtin": True, "enabled": ag["key"] not in disabled,
            "found": len(paths) > 0, "file_count": len(paths),
            "paths": paths[:5], "hint": ag["hint"],
            "sessions": counts.get(ag["key"], 0),
        })
    for ca in cfg.get("custom_agents", []):
        key = ca.get("key")
        files = _custom_files(ca.get("path", ""), ca.get("format") or "auto")
        out.append({
            "key": key, "label": ca.get("label") or key, "color": ca.get("color") or "#64748B",
            "builtin": False, "enabled": True, "found": len(files) > 0,
            "file_count": len(files), "paths": [ca.get("path", "")], "hint": "",
            "format": ca.get("format") or "auto",
            "sessions": counts.get(key, 0),
        })
    return out


# --------------------------------------------------------------------------
# 命令行
# --------------------------------------------------------------------------
def cmd_search(args, store: Store):
    q = " ".join(args.query)
    if not q.strip():
        print("请输入搜索关键词，例如: python agent_task_finder.py 培训 PPT")
        return 1
    results = store.search(q, tool=args.tool, days=args.days, limit=args.limit)
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
        return 0
    if not results:
        print(f'没有找到与 "{q}" 相关的会话。可尝试: --reindex 重建索引，或换一个更短的关键词。')
        return 0
    print(f'\n找到 {len(results)} 个相关会话（关键词: {q}）\n' + "=" * 72)
    for i, r in enumerate(results, 1):
        print(f"\n[{i}] {r['tool_label']}  |  {fmt_time(r['ended'])}  |  编号 {r['id']}")
        print(f"    标题: {r['title']}")
        if r["cwd"]:
            print(f"    目录: {r['cwd']}")
        print(f"    消息: 用户 {r['n_user']} 条 / 共 {r['n_msg']} 条   命中 {r['hits']} 处")
        if r.get("note"):
            print(f"    说明: {r['note']}")
        print(f"    片段: {r['snippet']}")
    print("\n" + "=" * 72)
    print("查看某个会话全文: python agent_task_finder.py --show <编号>")
    return 0


def cmd_show(args, store: Store):
    data = store.get_session(args.show)
    if not data:
        print(f"未找到编号为 {args.show} 的会话。")
        return 1
    print("=" * 72)
    print(f"工具: {data['tool_label']}    时间: {fmt_time(data['started'])} ~ {fmt_time(data['ended'])}")
    print(f"标题: {data['title']}")
    print(f"目录: {data['cwd']}")
    print(f"源文件: {data['path']}")
    if data.get("note"):
        print(f"说明: {data['note']}")
    print("=" * 72)
    if not data["messages"]:
        print("\n（本地没有可展示的消息正文）")
    for m in data["messages"]:
        who = "我" if m["role"] == "user" else "AI"
        print(f"\n--- {who} [{fmt_time(m['ts'])}] ---")
        print(m["text"][:2000] + ("…" if len(m["text"]) > 2000 else ""))
    return 0


def cmd_stats(store: Store):
    st = store.stats()
    print(f"索引位置: {store.db_path}")
    print(f"会话总数: {st['sessions']}    消息总数: {st['messages']}    全文索引: {'开启' if st['fts'] else '未启用(降级为 LIKE 匹配)'}")
    print("-" * 60)
    for t in st["by_tool"]:
        print(f"  {t['label']:<14} {t['n']:>4} 个会话  {t['m']:>5} 条消息   "
              f"{fmt_time(t['mn'])} ~ {fmt_time(t['mx'])}")
    if st.get("missing_deps"):
        print("-" * 60)
        print("缺少可选依赖: " + ", ".join(st["missing_deps"]))
        print("  运行  python agent_task_finder.py --install-deps  安装（用于解压 DSH 会话）")
    return 0


def cmd_agents(store: Store):
    overview = agents_overview(store)
    print("内置 Agent（自动发现，无需配置）")
    print("-" * 72)
    for a in overview:
        if not a["builtin"]:
            continue
        mark = "✔" if a["found"] else "·"
        status = f"{a['sessions']} 个会话" if a["found"] else "未发现数据（未安装或路径不存在）"
        print(f"  {mark} {a['label']:<12} {status:<22} {a['hint']}")
    custom = [a for a in overview if not a["builtin"]]
    print("\n自定义 Agent 路径")
    print("-" * 72)
    if not custom:
        print("  （暂无）")
    for a in custom:
        status = f"{a['sessions']} 个会话 / {a['file_count']} 个文件" if a["found"] else "路径不存在或无匹配文件"
        print(f"  • {a['label']:<12} {status:<26} {a['paths'][0]}  [格式: {a.get('format')}]")
    print("\n添加自定义路径:  python agent_task_finder.py --add-agent \"名称\" \"路径\"")
    print("移除自定义路径:  python agent_task_finder.py --remove-agent \"名称\"")
    print("格式可选: auto（默认，自动识别）/ claude / codex / workbuddy / dsh / loomy / trae / kimi / kimi_code / text")
    print("路径写法: 单个文件、整个文件夹（递归扫描）、或通配符，例如 D:\\\\backup\\\\*\\\\*.jsonl")
    return 0


def cmd_add_agent(args, store: Store):
    name, path = args.add_agent
    try:
        entry = add_custom_agent(name, path, args.format)
    except ValueError as e:
        print(f"添加失败: {e}")
        return 1
    files = _custom_files(entry["path"], entry["format"])
    if not files:
        print(f"提示: 路径 \"{path}\" 下没有找到可扫描的文件（已保存配置，可随时修改或移除）。")
    else:
        detected = 0
        for f in files[:200]:
            if entry["format"] != "auto" or detect_format(f):
                detected += 1
        print(f"路径匹配到 {len(files)} 个文件，可识别 {detected} 个。")
    info = store.reindex()
    print(f"已添加自定义 Agent「{name}」并完成扫描: 新增 {info['added']} 个会话，更新 {info['updated']} 个。")
    return 0


def cmd_remove_agent(args, store: Store):
    if not remove_custom_agent(args.remove_agent):
        print(f"未找到名为「{args.remove_agent}」的自定义 Agent。")
        return 1
    info = store.reindex()
    print(f"已移除「{args.remove_agent}」，清理后会话总数见 --stats。")
    return 0


def cmd_install_deps():
    import subprocess
    VENDOR_DIR.mkdir(parents=True, exist_ok=True)
    print("正在安装可选依赖 zstandard 到 vendor 目录…")
    r = subprocess.call([sys.executable, "-m", "pip", "install", "--target", str(VENDOR_DIR),
                         "zstandard", "--disable-pip-version-check", "-q"])
    if r == 0:
        print("安装完成。重新运行 --reindex 即可索引 DSH 会话。")
        return 0
    print("安装失败，请检查网络或手动执行: pip install zstandard")
    return 1


# --------------------------------------------------------------------------
# 本地检索界面
# --------------------------------------------------------------------------
PAGE_HTML = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>AI Task Search Tool</title>
<style>
  :root{
    --bg:#f5f6f8; --card:#ffffff; --line:#e6e8ec; --text:#1c1f23; --muted:#6b7280;
    --accent:#2f6bff; --mark:#ffe58a; --shadow:0 1px 2px rgba(16,24,40,.06),0 4px 16px rgba(16,24,40,.06);
  }
  *{box-sizing:border-box}
  body{margin:0;background:var(--bg);color:var(--text);
       font-family:-apple-system,BlinkMacSystemFont,"Segoe UI","PingFang SC","Microsoft YaHei",sans-serif;}
  .wrap{max-width:920px;margin:0 auto;padding:28px 20px 80px}
  header{display:flex;align-items:flex-end;justify-content:space-between;gap:16px;margin-bottom:18px}
  h1{font-size:24px;margin:0 0 4px;letter-spacing:.2px}
  .sub{color:var(--muted);font-size:13px}
  .sub b{color:var(--text);font-weight:600}
  .head-actions{display:flex;gap:8px}
  .btn{border:1px solid var(--line);background:var(--card);color:var(--text);border-radius:8px;
       padding:7px 12px;font-size:13px;cursor:pointer;white-space:nowrap}
  .btn:hover{border-color:#c9ced6}
  .btn:disabled{opacity:.55;cursor:default}
  .btn.primary{background:var(--accent);border-color:var(--accent);color:#fff}
  .btn.primary:hover{background:#2459dd}
  .searchbar{position:sticky;top:0;z-index:5;background:linear-gradient(var(--bg) 78%,rgba(245,246,248,0));padding:8px 0 14px}
  .searchbox{display:flex;align-items:center;gap:10px;background:var(--card);border:1px solid var(--line);
             border-radius:12px;padding:10px 14px;box-shadow:var(--shadow)}
  .searchbox:focus-within{border-color:var(--accent);box-shadow:0 0 0 3px rgba(47,107,255,.12)}
  .searchbox svg{flex:none;opacity:.5}
  #q{flex:1;border:0;outline:0;font-size:16px;background:transparent;color:var(--text)}
  #q::placeholder{color:#9aa1ab}
  .filters{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px;align-items:center}
  .chip{border:1px solid var(--line);background:var(--card);border-radius:999px;padding:5px 12px;font-size:13px;
        cursor:pointer;color:#3b4250;user-select:none}
  .chip .cnt{color:var(--muted);margin-left:4px;font-size:12px}
  .chip.active{background:#1c1f23;border-color:#1c1f23;color:#fff}
  .chip.active .cnt{color:#c8cdd6}
  select{border:1px solid var(--line);background:var(--card);border-radius:999px;padding:5px 10px;font-size:13px;color:#3b4250;outline:0}
  .hint{color:var(--muted);font-size:12.5px;margin:14px 2px}
  .warn{background:#fff7e6;border:1px solid #ffe2a8;color:#8a5a00;font-size:12.5px;border-radius:8px;padding:8px 12px;margin:10px 0}
  .card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px;margin-bottom:12px;
        box-shadow:var(--shadow);transition:border-color .15s}
  .card:hover{border-color:#cfd6e2}
  .card-top{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:6px}
  .badge{font-size:12px;font-weight:600;color:#fff;border-radius:6px;padding:2px 8px;letter-spacing:.2px}
  .time{color:var(--muted);font-size:12.5px;font-variant-numeric:tabular-nums}
  .meta{color:var(--muted);font-size:12.5px;margin-left:auto}
  .title{font-size:15.5px;font-weight:600;line-height:1.45;margin:2px 0 4px;word-break:break-word}
  .cwd{color:var(--muted);font-size:12.5px;word-break:break-all;margin-bottom:6px}
  .snippet{font-size:13.5px;line-height:1.65;color:#39404a;word-break:break-word}
  mark{background:var(--mark);color:inherit;border-radius:3px;padding:0 2px}
  .actions{margin-top:8px;display:flex;gap:10px}
  .link{font-size:12.5px;color:var(--accent);cursor:pointer;background:none;border:0;padding:0}
  .link:hover{text-decoration:underline}
  .detail{margin-top:12px;border-top:1px dashed var(--line);padding-top:10px;max-height:460px;overflow:auto}
  .notebox{background:#f1f5ff;border:1px solid #dbe5ff;color:#33508f;font-size:12.5px;border-radius:8px;padding:8px 10px;margin-bottom:8px}
  .msg{margin:8px 0;padding:8px 10px;border-radius:8px;font-size:13px;line-height:1.65;white-space:pre-wrap;word-break:break-word}
  .msg.user{background:#eef3ff;border:1px solid #dbe5ff}
  .msg.assistant{background:#f7f8fa;border:1px solid #eceef1}
  .msg .who{display:block;font-size:11.5px;color:var(--muted);margin-bottom:2px}
  .empty{text-align:center;padding:60px 20px;color:var(--muted)}
  .empty .big{font-size:40px;margin-bottom:10px;opacity:.35}
  .tips{max-width:560px;margin:18px auto 0;text-align:left;font-size:13px;line-height:1.9;color:var(--muted)}
  .tips code{background:#eceff3;padding:1px 6px;border-radius:4px;color:#333}
  .toast{position:fixed;left:50%;bottom:26px;transform:translateX(-50%);background:#1c1f23;color:#fff;
         font-size:13px;padding:8px 16px;border-radius:999px;opacity:0;transition:opacity .2s;pointer-events:none;z-index:20}
  .toast.show{opacity:.95}
  /* 数据源面板 */
  .panel{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px 18px;margin-bottom:16px;box-shadow:var(--shadow)}
  .panel-head{display:flex;align-items:center;justify-content:space-between;font-weight:600;font-size:15px;margin-bottom:10px}
  .agent-row{display:flex;align-items:center;gap:10px;padding:8px 0;border-bottom:1px solid #f0f1f4;font-size:13px}
  .agent-row:last-child{border-bottom:0}
  .dot{width:9px;height:9px;border-radius:50%;flex:none}
  .aname{font-weight:600;min-width:96px}
  .atag{font-size:11px;border:1px solid var(--line);border-radius:4px;padding:1px 5px;color:var(--muted)}
  .astatus{color:var(--muted)}
  .astatus.ok{color:#16794a}
  .apath{color:#8a919c;font-size:12px;word-break:break-all;flex:1;text-align:right}
  .agent-row .link{flex:none}
  .add-form{margin-top:14px;border-top:1px dashed var(--line);padding-top:14px}
  .form-title{font-weight:600;font-size:14px;margin-bottom:8px}
  .form-row{display:flex;gap:8px;flex-wrap:wrap}
  .form-row input,.form-row select{border:1px solid var(--line);border-radius:8px;padding:8px 10px;font-size:13px;outline:0;background:#fff;color:var(--text)}
  .form-row input:focus{border-color:var(--accent)}
  #agName{width:170px}
  #agPath{flex:1;min-width:260px}
  .op-hints{margin-top:10px;font-size:12.5px;line-height:1.85;color:var(--muted);background:#fafbfc;border:1px solid #eef0f3;border-radius:8px;padding:10px 12px}
  .op-hints b{color:#3b4250}
  .op-hints code{background:#eceff3;padding:1px 5px;border-radius:4px;color:#333}
  @media (max-width:600px){.wrap{padding:16px 12px 60px} .meta{margin-left:0;width:100%} .apath{display:none}}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>AI Task Search Tool</h1>
      <div class="sub" id="stats">正在加载索引…</div>
    </div>
    <div class="head-actions">
      <button class="btn" id="agentsBtn">数据源</button>
      <button class="btn" id="reindex">刷新索引</button>
    </div>
  </header>

  <div class="panel" id="agentsPanel" hidden>
    <div class="panel-head"><span>数据源（自动发现的 Agent + 自定义路径）</span>
      <button class="link" id="agentsClose">收起</button></div>
    <div id="agentsList"></div>
    <div class="add-form">
      <div class="form-title">添加自定义 Agent 路径</div>
      <div class="form-row">
        <input id="agName" placeholder="名称，如：我的旧版 Cursor">
        <input id="agPath" placeholder="路径：文件 / 文件夹 / 通配符，如 D:\backup\sessions\*.jsonl">
        <select id="agFmt">
          <option value="auto">格式：自动识别</option>
          <option value="claude">Claude Code 格式</option>
          <option value="codex">Codex 格式</option>
          <option value="workbuddy">WorkBuddy 格式</option>
          <option value="dsh">DSH 格式</option>
          <option value="loomy">Loomy 数据库</option>
          <option value="trae">Trae 记忆摘要</option>
          <option value="kimi">Kimi 标题元数据</option>
          <option value="kimi_code">Kimi Code</option>
          <option value="text">纯文本（每个文件当一篇文档）</option>
        </select>
        <button class="btn primary" id="agAdd">添加并扫描</button>
      </div>
      <div class="op-hints">
        <b>操作提示</b><br>
        1. <b>路径在哪找</b>：多数工具的数据在 <code>C:\Users\你的用户名\.工具名\</code>（如 <code>.dsh</code>、<code>.loomy</code>、<code>.kimi-code</code>、<code>.workbuddy</code>），或在 <code>%APPDATA%\工具名\</code>；在资源管理器地址栏输入 <code>%APPDATA%</code> 回车即可打开。<br>
        2. <b>三种写法</b>：单个文件（<code>D:\backup\sessions\a.jsonl</code>）、整个文件夹（递归扫描其中的 .jsonl / .json / .sqlite / .zstd）、通配符（<code>D:\backup\*\*.jsonl</code>）。<br>
        3. <b>格式</b>：默认「自动识别」会按文件内容判断；识别不了再手动指定。普通文档/日志选「纯文本」。<br>
        4. 路径支持 <code>~</code>（用户目录）和 <code>%APPDATA%</code> 等环境变量；添加后立即扫描入库，可随时移除。<br>
        5. 命令行等价写法：<code>python agent_task_finder.py --add-agent "名称" "路径"</code>
      </div>
    </div>
  </div>

  <div class="searchbar">
    <div class="searchbox">
      <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><circle cx="11" cy="11" r="7"/><path d="M20 20l-3.5-3.5"/></svg>
      <input id="q" placeholder="搜一下：当时让 AI 做的那个任务……（支持多个关键词，空格分隔）" autocomplete="off" autofocus>
    </div>
    <div class="filters" id="toolChips"></div>
  </div>

  <div class="hint" id="hint"></div>
  <div id="warnBox"></div>
  <div id="results"></div>
</div>
<div class="toast" id="toast"></div>

<script>
const TOOL_META = {};
const state = {q:"", tool:"", days:"", openId:""};
let stats = null, timer = null, seq = 0;

const $ = s => document.querySelector(s);
const esc = s => String(s??"").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));

function highlight(text, terms){
  let out = esc(text);
  for(const t of terms||[]){
    if(!t) continue;
    const re = new RegExp(t.replace(/[.*+?^${}()|[\]\\]/g,"\\$&"), "gi");
    out = out.replace(re, m => "\u0001"+m+"\u0002");
  }
  return out.replace(/\u0001/g,"<mark>").replace(/\u0002/g,"</mark>");
}
function fmt(ts){
  if(!ts) return "";
  const d = new Date(ts*1000), p = n => String(n).padStart(2,"0");
  return `${d.getFullYear()}-${p(d.getMonth()+1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}`;
}
function toast(msg){
  const t = $("#toast"); t.textContent = msg; t.classList.add("show");
  clearTimeout(t._h); t._h = setTimeout(()=>t.classList.remove("show"), 2600);
}

async function loadStats(){
  const r = await fetch("/api/stats"); stats = await r.json();
  stats.by_tool.forEach(t => { TOOL_META[t.tool] = {label:t.label, color:t.color}; });
  $("#stats").innerHTML = `已索引 <b>${stats.sessions}</b> 个会话 · <b>${stats.messages}</b> 条消息 · 来自 ${stats.by_tool.length} 个工具`;
  const chips = [`<span class="chip ${state.tool===""?"active":""}" data-tool="">全部<span class="cnt">${stats.sessions}</span></span>`];
  for(const t of stats.by_tool){
    chips.push(`<span class="chip ${state.tool===t.tool?"active":""}" data-tool="${t.tool}">${esc(t.label)}<span class="cnt">${t.n}</span></span>`);
  }
  chips.push(`<select id="days">
      <option value="">全部时间</option>
      <option value="7">近 7 天</option>
      <option value="30">近 30 天</option>
      <option value="180">近半年</option>
      <option value="365">近一年</option>
    </select>`);
  $("#toolChips").innerHTML = chips.join("");
  $("#days").value = state.days;
  $("#toolChips").querySelectorAll(".chip").forEach(el=>{
    el.onclick = ()=>{ state.tool = el.dataset.tool; renderChips(); doSearch(); };
  });
  $("#days").onchange = e => { state.days = e.target.value; doSearch(); };
  if(stats.missing_deps && stats.missing_deps.length){
    $("#warnBox").innerHTML = `<div class="warn">缺少可选依赖：${stats.missing_deps.join(", ")}，部分工具（如 DSH）的会话暂未索引。可在程序目录运行 <code>python agent_task_finder.py --install-deps</code> 后点「刷新索引」。</div>`;
  } else { $("#warnBox").innerHTML = ""; }
}
function renderChips(){
  $("#toolChips").querySelectorAll(".chip").forEach(el=>{
    el.classList.toggle("active", el.dataset.tool === state.tool);
  });
}

async function doSearch(){
  const q = state.q.trim();
  const my = ++seq;
  if(!q){ renderEmpty(); return; }
  const params = new URLSearchParams({q, limit:"30"});
  if(state.tool) params.set("tool", state.tool);
  if(state.days) params.set("days", state.days);
  $("#hint").textContent = "搜索中…";
  const r = await fetch("/api/search?"+params.toString());
  const data = await r.json();
  if(my !== seq) return;
  renderResults(data.results||[], q);
  if(state.openId){
    const card = document.querySelector(`.card[data-id="${state.openId}"]`);
    if(card) card.querySelector('[data-act="toggle"]').click();
    state.openId = "";
  }
}

function renderEmpty(){
  $("#hint").textContent = "";
  $("#results").innerHTML = `<div class="empty">
      <div class="big">⌕</div>
      <div>输入关键词，找回你用任意 AI 工具做过的任务</div>
      <div class="tips">
        试试搜：<code>PPT</code> · <code>培训</code> · <code>报错信息</code> · <code>项目名</code> · <code>某个文件名</code><br>
        多个关键词用空格分隔，会同时匹配（比如 <code>PPT 培训</code>）。<br>
        搜索范围覆盖：用户说过的话 + AI 回复的正文 + 会话标题 + 工作目录。
      </div>
    </div>`;
}

function renderResults(list, q){
  const terms = q.split(/\s+/).filter(Boolean);
  if(!list.length){
    $("#hint").textContent = "";
    $("#results").innerHTML = `<div class="empty"><div class="big">∅</div>
      <div>没有找到相关会话，换个更短或更通用的关键词试试</div></div>`;
    return;
  }
  $("#hint").textContent = `找到 ${list.length} 个相关会话`;
  $("#results").innerHTML = list.map(r=>{
    const color = r.tool_color || "#888";
    const name = r.tool_label || r.tool;
    const noteTag = r.note ? `<span class="atag" title="${esc(r.note)}">仅标题/摘要</span>` : "";
    return `<div class="card" data-id="${r.id}">
      <div class="card-top">
        <span class="badge" style="background:${color}">${esc(name)}</span>
        <span class="time">${fmt(r.ended)}</span>
        ${noteTag}
        <span class="meta">用户 ${r.n_user} 条 · 命中 ${r.hits} 处</span>
      </div>
      <div class="title">${highlight(r.title, terms)}</div>
      ${r.cwd ? `<div class="cwd">${esc(r.cwd)}</div>` : ""}
      <div class="snippet">${highlight(r.snippet, terms)}</div>
      <div class="actions">
        <button class="link" data-act="toggle">查看对话</button>
        <button class="link" data-act="copy" data-path="${esc(r.path)}">复制源文件路径</button>
      </div>
      <div class="detail" hidden></div>
    </div>`;
  }).join("");

  $("#results").querySelectorAll(".card").forEach(card=>{
    const id = card.dataset.id;
    card.querySelector('[data-act="toggle"]').onclick = async (ev)=>{
      const box = card.querySelector(".detail");
      if(!box.hidden){ box.hidden = true; ev.target.textContent = "查看对话"; return; }
      ev.target.textContent = "收起对话";
      box.hidden = false;
      if(box.dataset.loaded) return;
      box.innerHTML = '<div class="hint">加载中…</div>';
      const r = await fetch("/api/session?id="+id);
      const d = await r.json();
      let html = "";
      if(d.note) html += `<div class="notebox">${esc(d.note)}</div>`;
      html += (d.messages||[]).map(m=>`<div class="msg ${m.role}">
          <span class="who">${m.role==="user"?"我":"AI"} · ${fmt(m.ts)}</span>${esc(m.text)}
        </div>`).join("");
      if(!html) html = '<div class="hint">暂无消息</div>';
      box.innerHTML = html;
      box.dataset.loaded = "1";
    };
    card.querySelector('[data-act="copy"]').onclick = (ev)=>{
      navigator.clipboard?.writeText(ev.target.dataset.path).then(()=>toast("已复制源文件路径"));
    };
  });
}

/* ---------- 数据源面板 ---------- */
async function loadAgents(){
  const r = await fetch("/api/agents"); const d = await r.json();
  const rows = d.agents.map(a=>{
    const status = a.found
      ? `<span class="astatus ok">已发现 ${a.file_count} 个文件 · ${a.sessions} 个会话</span>`
      : `<span class="astatus">未发现数据（未安装或路径不存在）</span>`;
    const path = a.builtin ? (a.hint||"") : (a.paths[0]||"");
    const tag = a.builtin ? `<span class="atag">内置</span>` : `<span class="atag">自定义${a.format&&a.format!=="auto"?" · "+a.format:""}</span>`;
    const rm = a.builtin ? "" : `<button class="link" data-remove="${a.key}">移除</button>`;
    return `<div class="agent-row">
        <span class="dot" style="background:${a.color}"></span>
        <span class="aname">${esc(a.label)}</span>${tag}
        ${status}
        <span class="apath" title="${esc(path)}">${esc(path)}</span>
        ${rm}
      </div>`;
  }).join("");
  $("#agentsList").innerHTML = rows;
  $("#agentsList").querySelectorAll("[data-remove]").forEach(el=>{
    el.onclick = async ()=>{
      if(!confirm("确定移除这个自定义 Agent 路径？对应会话会从索引中删除。")) return;
      const rr = await fetch("/api/agents/remove", {method:"POST", headers:{"Content-Type":"application/json"}, body: JSON.stringify({key: el.dataset.remove})});
      const dd = await rr.json();
      if(dd.ok){ toast("已移除"); await loadStats(); await loadAgents(); if(state.q.trim()) doSearch(); }
      else toast(dd.error || "移除失败");
    };
  });
}
$("#agentsBtn").onclick = async ()=>{
  const p = $("#agentsPanel");
  p.hidden = !p.hidden;
  if(!p.hidden) await loadAgents();
};
$("#agentsClose").onclick = ()=>{ $("#agentsPanel").hidden = true; };
$("#agAdd").onclick = async ()=>{
  const name = $("#agName").value.trim(), path = $("#agPath").value.trim(), format = $("#agFmt").value;
  if(!name || !path){ toast("请填写名称和路径"); return; }
  const b = $("#agAdd"); b.disabled = true; b.textContent = "扫描中…";
  try{
    const r = await fetch("/api/agents/add", {method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({name, path, format})});
    const d = await r.json();
    if(d.ok){
      toast(d.message || "已添加");
      $("#agName").value = ""; $("#agPath").value = "";
      await loadStats(); await loadAgents(); if(state.q.trim()) doSearch();
    } else { toast(d.error || "添加失败"); }
  }catch(e){ toast("添加失败：" + e); }
  b.disabled = false; b.textContent = "添加并扫描";
};

let lastCheck = 0;
$("#q").addEventListener("input", e=>{
  state.q = e.target.value;
  clearTimeout(timer);
  timer = setTimeout(doSearch, 220);
});
$("#q").addEventListener("keydown", e=>{ if(e.key==="Enter"){ clearTimeout(timer); doSearch(); }});
$("#reindex").onclick = async ()=>{
  const b = $("#reindex"); b.disabled = true; b.textContent = "索引中…";
  try{
    const r = await fetch("/api/reindex", {method:"POST"});
    const d = await r.json();
    toast(`索引完成：新增 ${d.added}，更新 ${d.updated}，未变 ${d.skipped}`);
    await loadStats();
    if(!$("#agentsPanel").hidden) await loadAgents();
    if(state.q.trim()) doSearch();
  }catch(err){ toast("索引失败：" + err); }
  b.disabled = false; b.textContent = "刷新索引";
};

const __sp = new URLSearchParams(location.search);
if(__sp.get("open")) state.openId = __sp.get("open");
if(__sp.get("tool")) state.tool = __sp.get("tool");
if(__sp.get("days")) state.days = __sp.get("days");
loadStats().then(()=>{
  if(__sp.get("agents")) $("#agentsBtn").click();
  if(__sp.get("q")){ state.q = __sp.get("q"); $("#q").value = state.q; doSearch(); }
  else renderEmpty();
});
</script>
</body>
</html>
"""


def make_handler(store: Store):
    from http.server import BaseHTTPRequestHandler
    from urllib.parse import urlparse, parse_qs

    state = {"last_check": 0.0}
    lock = threading.Lock()

    def maybe_refresh():
        now = time.time()
        if now - state["last_check"] < 60:
            return
        with lock:
            if time.time() - state["last_check"] < 60:
                return
            try:
                store.reindex(force=False)
            except Exception as e:
                print("[warn] 自动刷新索引失败:", e)
            state["last_check"] = time.time()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, fmt_, *args):
            pass

        def _send(self, code, body: bytes, ctype: str):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionAbortedError):
                pass

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                       "application/json; charset=utf-8")

        def _read_json(self):
            try:
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n) if n > 0 else b"{}"
                return json.loads(raw.decode("utf-8", "replace") or "{}")
            except Exception:
                return {}

        def do_GET(self):
            u = urlparse(self.path)
            path = u.path
            qs = parse_qs(u.query)
            if path in ("/", "/index.html"):
                self._send(200, PAGE_HTML.encode("utf-8"), "text/html; charset=utf-8")
                return
            if path == "/api/stats":
                self._json(store.stats())
                return
            if path == "/api/agents":
                self._json({"agents": agents_overview(store)})
                return
            if path == "/api/search":
                maybe_refresh()
                q = (qs.get("q") or [""])[0]
                tool = (qs.get("tool") or [""])[0] or None
                days = (qs.get("days") or [""])[0]
                limit = int((qs.get("limit") or ["30"])[0])
                try:
                    days_i = int(days) if days else None
                except ValueError:
                    days_i = None
                self._json({"results": store.search(q, tool=tool, days=days_i, limit=limit)})
                return
            if path == "/api/session":
                try:
                    sid = int((qs.get("id") or ["0"])[0])
                except ValueError:
                    self._json({"error": "bad id"}, 400)
                    return
                data = store.get_session(sid)
                if not data:
                    self._json({"error": "not found"}, 404)
                    return
                self._json(data)
                return
            self._send(404, b"not found", "text/plain; charset=utf-8")

        def do_POST(self):
            u = urlparse(self.path)
            if u.path == "/api/reindex":
                with lock:
                    info = store.reindex(force=False)
                    state["last_check"] = time.time()
                self._json(info)
                return
            if u.path == "/api/agents/add":
                body = self._read_json()
                name = str(body.get("name") or "").strip()
                path = str(body.get("path") or "").strip()
                fmt = str(body.get("format") or "auto").strip() or "auto"
                if not name or not path:
                    self._json({"ok": False, "error": "请填写名称和路径"}, 400)
                    return
                files = _custom_files(path, fmt)
                if not files and not any(c in _expand(path) for c in "*?["):
                    self._json({"ok": False, "error": f"路径不存在或没有匹配的文件：{path}"}, 400)
                    return
                entry = add_custom_agent(name, path, fmt)
                with lock:
                    info = store.reindex(force=False)
                    state["last_check"] = time.time()
                self._json({"ok": True, "key": entry["key"],
                            "message": f"已添加「{name}」：匹配 {len(files)} 个文件，新增 {info['added']} 个会话，更新 {info['updated']} 个"})
                return
            if u.path == "/api/agents/remove":
                body = self._read_json()
                key = str(body.get("key") or "")
                if not remove_custom_agent(key):
                    self._json({"ok": False, "error": "未找到该自定义 Agent"}, 404)
                    return
                with lock:
                    store.reindex(force=False)
                    state["last_check"] = time.time()
                self._json({"ok": True})
                return
            self._send(404, b"not found", "text/plain; charset=utf-8")

    return Handler


def cmd_ui(args, store: Store):
    from http.server import ThreadingHTTPServer

    print("正在更新索引…")
    info = store.reindex(force=False)
    print(f"索引完成: 共 {info['files']} 个来源文件，新增 {info['added']}，更新 {info['updated']}，未变 {info['skipped']}，耗时 {info['seconds']}s")
    if info.get("missing_deps"):
        print("提示: 缺少可选依赖 " + ", ".join(info["missing_deps"]) +
              "，DSH 会话暂未索引。运行 python agent_task_finder.py --install-deps 可安装。")

    handler = make_handler(store)
    port = args.port
    server = None
    for p in range(port, port + 20):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", p), handler)
            port = p
            break
        except OSError:
            continue
    if server is None:
        print("没有可用端口，启动失败")
        return 1
    url = f"http://127.0.0.1:{port}/"
    print(f"检索界面已启动: {url}")
    print("按 Ctrl+C 退出。")
    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已退出。")
    finally:
        server.server_close()
    return 0


# --------------------------------------------------------------------------
# 入口
# --------------------------------------------------------------------------
def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    ap = argparse.ArgumentParser(
        prog="agent_task_finder",
        description="跨 AI Agent 工具的本地任务检索器（自动发现常见 Agent，支持自定义路径）",
    )
    ap.add_argument("query", nargs="*", help="搜索关键词，多个词用空格分隔")
    ap.add_argument("--gui", action="store_true", help="启动桌面窗口程序（需要 PySide6，打包后的 exe 默认即此模式）")
    ap.add_argument("--ui", action="store_true", help="启动本地网页检索界面（浏览器打开，备用）")
    ap.add_argument("--port", type=int, default=8765, help="界面端口（默认 8765）")
    ap.add_argument("--no-browser", action="store_true", help="启动界面时不自动打开浏览器")
    ap.add_argument("--reindex", action="store_true", help="增量重建索引")
    ap.add_argument("--force", action="store_true", help="配合 --reindex 全量重建")
    ap.add_argument("--stats", action="store_true", help="查看索引统计")
    ap.add_argument("--show", type=int, metavar="ID", help="查看指定编号会话的全文")
    ap.add_argument("--tool", help="只搜某个工具，如 claude / codex / workbuddy / workbuddy_ai / qoder / dsh / loomy / trae / kimi / kimi_code")
    ap.add_argument("--days", type=int, help="只看最近 N 天")
    ap.add_argument("--limit", type=int, default=20, help="最多返回条数（默认 20）")
    ap.add_argument("--json", action="store_true", help="以 JSON 输出搜索结果")
    ap.add_argument("--agents", action="store_true", help="查看内置自动发现的 Agent 与自定义路径")
    ap.add_argument("--add-agent", nargs=2, metavar=("NAME", "PATH"), help="添加自定义 Agent 路径（文件/文件夹/通配符）")
    ap.add_argument("--remove-agent", metavar="NAME", help="移除自定义 Agent 路径（名称或 key）")
    ap.add_argument("--format", default="auto",
                    help="自定义路径的格式：auto/claude/codex/workbuddy/dsh/loomy/trae/kimi/kimi_code/text（默认 auto）")
    ap.add_argument("--install-deps", action="store_true", help="安装可选依赖 zstandard（解压 DSH 会话用）")
    args = ap.parse_args(argv)

    if args.install_deps:
        return cmd_install_deps()

    if args.gui:
        try:
            from gui_qt import run_gui
        except Exception as e:  # PySide6 未安装等
            print("无法启动桌面界面:", e)
            print("请先执行: python -m pip install PySide6-Essentials")
            return 1
        return run_gui()

    store = Store()

    if args.ui:
        return cmd_ui(args, store)
    if args.agents:
        return cmd_agents(store)
    if args.add_agent:
        return cmd_add_agent(args, store)
    if args.remove_agent:
        return cmd_remove_agent(args, store)
    if args.reindex:
        info = store.reindex(force=args.force)
        print(f"索引完成: 共 {info['files']} 个来源文件，新增 {info['added']}，更新 {info['updated']}，"
              f"未变 {info['skipped']}，清理 {info['removed']}，耗时 {info['seconds']}s")
        if info.get("missing_deps"):
            print("提示: 缺少可选依赖 " + ", ".join(info["missing_deps"]) +
                  "，DSH 会话暂未索引。运行 python agent_task_finder.py --install-deps 可安装。")
        return 0
    if args.stats:
        return cmd_stats(store)
    if args.show is not None:
        return cmd_show(args, store)
    if args.query:
        return cmd_search(args, store)

    ap.print_help()
    return 0


if __name__ == "__main__":
    sys.exit(main())
