# 架构说明

## 总览

```
┌──────────────────────────────────────────────────────────────────────┐
│                          入口层                                       │
│  gui_qt.py（PySide6 桌面窗口）   agent_task_finder.py --ui（网页）    │
│  agent_task_finder.py（CLI）     desktop_entry.py（打包入口）         │
└───────────────────────────────┬──────────────────────────────────────┘
                                │ 调用
┌───────────────────────────────▼──────────────────────────────────────┐
│                      核心 agent_task_finder.py                        │
│                                                                      │
│  KNOWN_AGENTS 注册表 + config.json 自定义路径                         │
│            │                                                         │
│            ▼                                                         │
│  discover_sources() ──► [(tool, fmt, path), ...]                     │
│            │                                                         │
│            ▼                                                         │
│  parse_source(tool, fmt, path) ──► [会话字典, ...]                    │
│    ├─ cc           Claude Code / Qoder 同源 jsonl                    │
│    ├─ codex        Codex rollout jsonl                               │
│    ├─ workbuddy    WorkBuddy / WorkBuddy AI jsonl                    │
│    ├─ dsh          DSH zstd 多帧压缩 jsonl                           │
│    ├─ loomy_sqlite Loomy sqlite（conversations/messages/parts）       │
│    ├─ trae_memory  Trae 本地记忆摘要 jsonl                            │
│    ├─ kimi_meta    Kimi 桌面端标题元数据                              │
│    ├─ kimi_code    Kimi Code 会话索引 sqlite / jsonl                  │
│    └─ text         任意纯文本（自定义路径用）                          │
│            │                                                         │
│            ▼                                                         │
│  Store（SQLite + FTS5 trigram）                                       │
│    ├─ files          来源文件清单（大小/修改时间/工具/格式）           │
│    ├─ sessions       会话元数据（工具/标题/目录/时间/备注/来源）        │
│    ├─ messages       用户与 AI 的文本消息                             │
│    └─ messages_fts   全文索引（trigram 分词，中文任意子串匹配）         │
└──────────────────────────────────────────────────────────────────────┘
```

## 模块职责

| 文件 | 职责 |
| --- | --- |
| `agent_task_finder.py` | 核心库 + 命令行 + 备用网页界面。包含 Agent 注册表、各格式解析器、格式自动识别、SQLite 索引与检索、自定义路径配置管理 |
| `gui_qt.py` | 桌面窗口：主窗口（搜索 / 筛选 / 结果卡片 / 内嵌对话）、数据源对话框、后台线程桥接（`Bridge` 信号） |
| `desktop_entry.py` | 打包入口：正常启动 GUI；`--selftest` 无界面自检；`--screenshot` 自动搜索并截图（用于验证打包产物） |
| `scripts/capture_screenshots.py` | 生成 README 截图 |
| `tests/test_smoke.py` | 冒烟测试（临时目录 + 假会话，不依赖本机真实数据） |

## 索引与增量更新

1. `discover_sources()` 展开内置 `patterns` 与自定义路径，得到 `(tool, fmt, path)` 列表
2. 每个来源文件与 `files` 表比对 `(tool, fmt, size, mtime)`，未变化则跳过
3. 变化的文件先删除其旧会话（含 FTS 行）再重新解析写入
4. 已不存在的文件从索引中清理
5. 界面启动时执行一次；搜索时若距上次超过 60 秒则后台静默增量更新

## 数据库结构

```sql
files(path PK, size, mtime, tool, fmt, n_sessions)

sessions(id PK, tool, fmt, session_id, title, cwd, started, ended,
         n_user, n_msg, first_user, last_assistant, note,
         source UNIQUE, path, size, mtime)

messages(id PK, sid → sessions.id, role, ts, text)

messages_fts  -- FTS5(text, tokenize='trigram')，rowid = messages.id
```

- `source` 为会话唯一键：单文件会话等于文件路径；sqlite / 标题元数据这类一文件多会话的容器为 `路径::会话ID`
- `note` 用于标注「仅标题/摘要」等说明，界面在结果卡片与详情里展示
- 检索策略：多个关键词（空格分隔）需全部命中；每个词在 `title`、`messages.text` 中查找。
  长度 ≥ 3 的词走 FTS5 trigram（`MATCH "词"`），更短的词（如两字中文）回退 `LIKE '%词%'`
- 打分：标题命中 +6、目录命中 +2、用户消息命中 +3/处、AI 消息命中 +1/处；同分按最近时间排序

## 界面线程模型

- Qt 主线程只做渲染；`Store.reindex()` 与 `Store.search()` 在工作线程中执行
- 工作线程通过 `Bridge`（`QObject` 的 `Signal`）把结果发回主线程（Qt 自动排队连接）
- 每次搜索带自增序号，过期结果直接丢弃，避免快速输入时结果乱序

## 打包（PyInstaller）

- `--onedir --windowed`：生成 `AI Task Search Tool.exe` + `_internal/` 单文件夹
- `--collect-all zstandard`：把 zstd 解压库一起打进去，DSH 会话在目标机无需额外安装
- `--exclude-module` 排除 tkinter 与未用到的 Qt 模块；`_internal/PySide6/opengl32sw.dll`（约 20MB 软件渲染库）
  对纯 Widgets 界面无用，可在打包后删除
- 冻结态（`sys.frozen`）下 `APP_DIR = exe 所在目录`，`index.db` / `config.json` 与 exe 同级，
  整个文件夹可随意拷贝迁移；`vendor/` 仅源码模式使用
