# 贡献指南

感谢你愿意改进 **AI Task Search Tool**！无论是新增一个 Agent 适配、修 Bug 还是改文档，都非常欢迎。

## 开始之前

- 先搜索 [Issues](../../issues)，确认没有人提过同样的问题或需求
- 新功能 / 新 Agent 适配建议先开 Issue 讨论（有对应的 Issue 模板），再动手写代码
- 提交 PR 前请跑一遍单元测试：

```bash
python -m unittest discover -s tests -v
```

## 开发环境

```bash
git clone https://github.com/Jinhui-bot/ai-task-search-tool.git
cd ai-task-search-tool

# 源码方式运行桌面界面（需要 PySide6）
python -m pip install -r requirements.txt
python agent_task_finder.py --gui

# 纯命令行不需要 PySide6；DSH 会话解压需要 zstandard
python agent_task_finder.py --stats
python agent_task_finder.py "关键词"
```

## 项目约定

- **依赖克制**：核心（`agent_task_finder.py`）只用 Python 标准库；`PySide6-Essentials` 仅界面需要，
  `zstandard` 仅解压 DSH 会话需要。新增依赖请在 PR 中说明理由
- **数据安全**：`index.db`、`config.json`、`release/`、`vendor/` 已在 `.gitignore` 中，**不要提交**
  （`index.db` 含个人会话内容）。测试数据请写在临时目录或用脱敏样例
- **只读原则**：任何解析器都不得修改来源文件
- **容错优先**：解析器遇到坏行、未知字段、缺失文件时应跳过而不是抛异常（参考现有 `iter_jsonl` / `parse_source` 的写法）
- **代码风格**：PEP 8、类型标注按需使用、注释用中文；界面文案与现有风格保持一致（中文、简洁）

## 如何新增一个 Agent 适配

以某个把会话存成 jsonl 的工具为例，三步即可：

1. 在 `agent_task_finder.py` 的 `KNOWN_AGENTS` 里加一条定义：

```python
{
    "key": "myagent", "label": "MyAgent", "color": "#22C55E", "fmt": "myagent",
    "patterns": ["~/.myagent/sessions/*.jsonl"],
    "hint": "~/.myagent/sessions/<会话>.jsonl",
},
```

2. 写解析函数，返回 `_finalize(...)` 的结果（参考 `_parse_workbuddy`）：

```python
def _parse_myagent(path: Path, tool: str):
    sid = cwd = None
    msgs = []
    for obj in iter_jsonl(path):
        role = obj.get("role")
        if role not in ("user", "assistant"):
            continue
        text = extract_text(obj.get("content"))
        text = clean_user_text(text) if role == "user" else text.strip()
        if not text:
            continue
        msgs.append((role, to_ts(obj.get("timestamp")), text[:MAX_MSG_CHARS]))
        sid = sid or obj.get("sessionId")
        cwd = cwd or obj.get("cwd")
    return _finalize(tool, sid, path, None, cwd, msgs)
```

3. 在 `parse_source()` 里加一个分支，并在 `detect_format()`（`_detect_jsonl`）里加上自动识别规则；
   最后在 `docs/AGENTS.md` 的表格里补一行说明。

验证方式：

```bash
python agent_task_finder.py --reindex     # 应看到新工具被计入
python agent_task_finder.py --agents      # 确认已发现文件
python agent_task_finder.py "某个只有该工具才有的词" --tool myagent
```

## 提交 PR

- 一个 PR 只做一件事，标题建议：`feat: 新增 XXX 适配` / `fix: 修复 XXX` / `docs: ...`
- 填写 PR 模板中的变更说明与验证方式
- 涉及界面的改动请附一张截图（可用 `python scripts/capture_screenshots.py` 生成）
- 保持提交历史清晰即可，不强制 squash

## 行为准则

参与本项目即表示同意：保持尊重、对事不对人；不发布他人隐私数据（包括脱敏不彻底的会话截图或样例）。
