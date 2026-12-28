# 已支持的 Agent 与数据格式

## 自动发现规则

程序启动时按 `KNOWN_AGENTS` 里的 `patterns` 自动探测（支持 `~`、`%APPDATA%`、`*`、`**`），
**存在且非空即收录，不存在则跳过**，无需任何配置。跨平台路径示例：

- Windows：`C:\Users\<你>\.dsh\...`、`%APPDATA%\kimi-desktop\...`
- macOS：`~/Library/Application Support/kimi-desktop/...`
- Linux：`~/.config/kimi-desktop/...`

## 内置 Agent 一览

| key | 展示名 | 本地数据位置 | 解析格式 (`fmt`) | 索引内容 | 备注 |
| --- | --- | --- | --- | --- | --- |
| `claude` | Claude Code | `~/.claude/projects/<项目>/<会话>.jsonl` | `cc` | 完整对话 | 跳过 `isSidechain` 子代理记录 |
| `codex` | Codex | `~/.codex/sessions/年/月/日/rollout-*.jsonl` | `codex` | 完整对话 | 取 `response_item` 中的 `message`（user / assistant） |
| `workbuddy` | WorkBuddy | `~/.workbuddy/projects/<项目>/<会话>.jsonl` | `workbuddy` | 完整对话 | 旧版桌面端；标题在 `ai-title` 事件，用户输入包在 `<user_query>` 内 |
| `workbuddy_ai` | WorkBuddy AI | `~/.workbuddy-ai/projects/<项目>/<会话>.jsonl` | `workbuddy` | 完整对话 | 与 WorkBuddy 同格式 |
| `qoder` | Qoder | `~/.qoder-cn/projects/...`、`~/.qoder/projects/...` | `cc` | 完整对话 | 与 Claude Code 同源格式；去掉 `## Referenced chats` 注入前缀 |
| `dsh` | DSH | `~/.dsh/sessions/<项目>/session-*/session.v4.jsonl.zstd` | `dsh` | 完整对话 | zstd 多帧压缩流，需 `zstandard`；取 `user/message`(source.kind=user) 与 `assistant/message`，标题在 `session/title` |
| `loomy` | Loomy | `~/.loomy/data/loomy.sqlite` | `loomy_sqlite` | 完整对话 | 表 `conversations` / `messages` / `message_parts` / `projects`；只读打开 |
| `trae` | Trae | `~/.trae-cn/memory/projects/*/*/session_memory_*.jsonl` | `trae_memory` | 记忆摘要 | 每行含 `intent` / `actions` / `outcome` / `learned`；非逐条对话 |
| `kimi` | Kimi | `%APPDATA%/kimi-desktop/kimi-agent/conversation-titles.json` | `kimi_meta` | 仅标题 | 正文在云端；额外读取 `work-title-states.json` 与 `conversation-context-usage.json` 的更新时间 |
| `kimi_code` | Kimi Code | `~/.kimi-code/database/session-index-v5.sqlite`、`~/.kimi-code/sessions/**/*.jsonl` | `kimi_code` | 摘要 + 正文 | 表 `session_summary`；正文文件按 Claude 格式兼容解析 |

## 为什么 Trae / Kimi 只有标题或摘要？

- **Trae** 的完整对话不在本地落盘（云端同步），本地只保留 AI 生成的「任务记忆摘要」。
  能回答「这件事我在 Trae 里做过」，但看不到逐条原文
- **Kimi 桌面端** 的对话正文保存在云端，本地只有标题、模型、上下文用量等元数据
- 程序会在结果卡片标注「仅标题/摘要」，并在「查看对话」里给出说明，不会伪装成完整记录

## 格式自动识别（`detect_format`）

自定义路径选择「自动识别」时，按以下顺序判断文件类型：

1. 文件头为 zstd 魔数（`28 B5 2F FD`）或扩展名 `.zstd` → `dsh`
2. `.sqlite / .sqlite3 / .db` → 打开只读库看表名：`conversations + messages` → `loomy_sqlite`；`session_summary` → `kimi_code`
3. `.jsonl / .ndjson`（或内容以 `{` 开头的多行文本）→ 扫描前 80 行：
   - 出现 `response_item` / `session_meta` → `codex`
   - 出现 `type=message` 且带 `role` → `workbuddy`
   - 出现 `type=user|assistant` 且带 `message` 对象 → `cc`
   - 出现 `type=session` 且 `id` 以 `session-` 开头 → `dsh`（未压缩）
   - 出现 `intent` 且带 `outcome` / `actions` → `trae_memory`
4. `.json` 且键名都含 `conversation:` → `kimi_meta`
5. `.txt / .md / .log` → `text`（每个文件当一篇文档）

## 新增一个 Agent 适配

1. 在 `KNOWN_AGENTS` 增加定义（`key / label / color / fmt / patterns / hint`）
2. 仿照 `_parse_workbuddy` 写解析函数，返回 `_finalize(tool, sid, path, title, cwd, msgs)`
   - `msgs` 为 `[(role, ts, text), ...]`，`role` 只用 `"user"` / `"assistant"`
   - 用户文本先过 `clean_user_text()` 去掉注入的上下文块；AI 文本只取正文，忽略工具调用与思考
   - 一文件多会话的容器（如 sqlite）返回会话字典列表，并给每个会话设置 `source = f"{path}::{sid}"`
3. 在 `parse_source()` 加分支，在 `_detect_jsonl` / `_detect_sqlite` 加自动识别规则
4. 在界面 `TOOL_META` 之外无需改动（颜色与名称由服务端从注册表下发）
5. 用真实数据验证 `--reindex`、`--agents`、`--tool <key>` 搜索，并更新本文件
