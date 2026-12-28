<div align="center">

# AI Task Search Tool

**一个搜索框，找回「那个任务当时是用哪个工具做的」**

跨 AI Agent 的本地会话检索工具 · 原生桌面窗口 · 免安装 · 100% 本地运行

[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11%20x64-0078D6?logo=windows&logoColor=white)](#快速开始)
[![Python](https://img.shields.io/badge/python-3.9%2B-3776AB?logo=python&logoColor=white)](#从源码运行)
[![UI](https://img.shields.io/badge/UI-PySide6%20(Qt6)-41CD52?logo=qt&logoColor=white)](https://doc.qt.io/qtforpython-6/)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)
[![Local Only](https://img.shields.io/badge/privacy-100%25%20local-success)](#隐私与安全)

[功能特性](#功能特性) · [界面预览](#界面预览) · [快速开始](#快速开始) · [支持的-Agent](#自动发现的-agent10-类) · [自定义路径](#自定义-agent-路径) · [常见问题](#常见问题)

</div>

> **English** — AI Task Search Tool is a 100% local desktop app that indexes conversation histories from 10 popular AI coding / agent tools (Claude Code, Codex, WorkBuddy, WorkBuddy AI, Qoder, DSH, Loomy, Trae, Kimi, Kimi Code) into one SQLite full-text index. Search in one place to find *which tool handled a given task*, view the original conversation, and jump to the source file. Ships as a portable Windows exe (no Python / no network required) and never uploads or modifies your data.

---

## 项目简介

同时使用多个 AI Agent 工具（Claude Code、Codex、WorkBuddy、Qoder、DSH、Loomy、Trae、Kimi……）之后，一个很常见的困扰是：

> 「上个月那个任务……我到底是用哪个工具做的来着？」

每个工具都把会话记录存在自己目录下的 jsonl / sqlite 里，彼此不互通，想找只能逐个翻。

**AI Task Search Tool** 把这些本地会话记录抽取到统一的索引里：

- 自动发现本机已安装的 Agent，**无需配置**；新电脑拷贝即用
- 一个搜索框搜遍所有工具：用户说过的话 + AI 回复的正文 + 会话标题 + 工作目录
- 结果显示工具徽标、时间、标题、目录、命中片段；点一下即可展开当时的完整对话
- 找不到的工具或非默认路径，可以**自定义添加**（文件 / 文件夹 / 通配符，格式自动识别）
- 全程只读、纯本地：**不联网、不上传、不修改任何原始记录**

## 界面预览

| 搜索与结果 | 展开对话原文 |
| --- | --- |
| ![搜索与结果](docs/images/main.png) | ![展开对话](docs/images/detail.png) |

| 数据源管理（自动发现 + 自定义路径） | 空状态 |
| --- | --- |
| ![数据源](docs/images/agents.png) | ![空状态](docs/images/empty.png) |

## 功能特性

- 🔍 **统一全文检索**：SQLite FTS5 trigram 分词，中文任意子串匹配，两字短词自动回退 `LIKE`；多关键词空格分隔（需同时命中）
- 🧭 **结果可追溯**：工具徽标、会话时间、标题、工作目录、命中片段高亮；「查看对话」内嵌展开原文；「复制源文件路径」一键定位
- 🎯 **筛选**：按工具（chips，带各工具会话数）、按时间范围（近 7 天 / 30 天 / 半年 / 一年）过滤
- 🪄 **内置 10 类 Agent 自动发现**：换一台新电脑直接运行即可自动找出已安装的工具
- 🧩 **自定义 Agent 路径**：界面「数据源」面板或命令行添加；支持单文件 / 文件夹（递归）/ 通配符，支持 `~`、`%APPDATA%`；格式自动识别或手动指定
- 🖥️ **原生桌面窗口**：PySide6（Qt6）实现，不打开浏览器；后台线程索引与搜索，界面不卡顿
- 📦 **免安装**：PyInstaller 打包为单文件夹 exe，内置 Python / Qt / zstd 运行时；拷到任意 Windows 10/11 x64 电脑双击即用
- ⚡ **增量索引**：按文件大小 + 修改时间跳过未变化文件；启动时建索引，搜索时距上次超过 60 秒自动后台刷新
- 🧪 **可测试**：冒烟测试（临时目录假数据）+ GitHub Actions CI；`AI Task Search Tool.exe --selftest` 可无界面自检
- 🔒 **隐私友好**：只读本地文件，不监听端口（备用网页界面仅绑定 `127.0.0.1`），不联网、无遥测

## 自动发现的 Agent（10 类）

程序启动时按下列位置自动探测，**存在且非空即自动收录，不存在则跳过**，无需任何配置：

| 工具 | 本地数据位置 | 索引内容 |
| --- | --- | --- |
| **Claude Code** | `~/.claude/projects/<项目>/*.jsonl` | 完整对话 |
| **Codex** | `~/.codex/sessions/年/月/日/rollout-*.jsonl` | 完整对话 |
| **WorkBuddy** | `~/.workbuddy/projects/<项目>/*.jsonl` | 完整对话 |
| **WorkBuddy AI** | `~/.workbuddy-ai/projects/<项目>/*.jsonl` | 完整对话 |
| **Qoder** | `~/.qoder-cn/projects/...`、`~/.qoder/projects/...` | 完整对话 |
| **DSH** (DeepSeek Harness) | `~/.dsh/sessions/<项目>/session-*/session.v4.jsonl.zstd` | 完整对话（自动解压 zstd） |
| **Loomy** | `~/.loomy/data/loomy.sqlite` | 完整对话 |
| **Trae** | `~/.trae-cn/memory/projects/*/*/session_memory_*.jsonl` | 任务记忆摘要（intent / actions / outcome） |
| **Kimi**（桌面端） | `%APPDATA%/kimi-desktop/kimi-agent/conversation-titles.json` | 仅会话标题（正文在云端） |
| **Kimi Code** | `~/.kimi-code/database/session-index-v5.sqlite`、`~/.kimi-code/sessions/**/*.jsonl` | 摘要 + 本地正文 |

> **说明**：Trae 与 Kimi 桌面端的完整对话保存在云端，本地只能索引到任务记忆摘要或会话标题。
> 这类结果会标注「仅标题/摘要」并在展开时说明原因，不会伪装成完整记录。更多细节见 [docs/AGENTS.md](docs/AGENTS.md)。

## 快速开始

### 方式一：免安装版（Windows，推荐）

1. 前往 [Releases](../../releases/latest) 下载 `AI-Task-Search-Tool-*-win-x64-portable.zip`
2. 解压到任意目录，双击 `AI Task Search Tool.exe`
3. 首次启动会自动查找本机已安装的 Agent 并建立索引（约 10~30 秒，取决于记录数量），之后秒开
4. 在搜索框输入关键词，回车

> 不需要安装 Python、不需要联网、不需要管理员权限；整个文件夹拷走即可迁移。
> 运行时生成的 `index.db`（索引）与 `config.json`（自定义路径）保存在 exe 同级目录。

### 方式二：从源码运行

需要 Python 3.9+（Windows / macOS / Linux 通用）：

```bash
git clone https://github.com/Jinhui-bot/ai-task-search-tool.git
cd ai-task-search-tool

# 桌面窗口（需要 PySide6）
python -m pip install -r requirements.txt
python agent_task_finder.py --gui

# 纯命令行不需要 PySide6
python agent_task_finder.py "培训 PPT"
```

> 也可以直接双击 `start_ui.bat`：优先启动 `release/` 下的免安装版；没有则自动补齐依赖后用 `pythonw` 启动窗口。

### 方式三：自行打包

```bash
python -m pip install -r requirements-dev.txt
build.bat            # Windows 一键打包，产物在 dist\AI Task Search Tool\
```

或手动执行（macOS / Linux 把 `^` 换成 `\`）：

```bash
python -m PyInstaller --noconfirm --clean --onedir --windowed --name "AI Task Search Tool" ^
  --icon app.ico --collect-all zstandard --exclude-module tkinter ^
  --exclude-module PySide6.QtNetwork --exclude-module PySide6.QtQml --exclude-module PySide6.QtQuick ^
  --distpath dist --workpath build --specpath build desktop_entry.py
```

打包后删除 `_internal\PySide6\opengl32sw.dll`（约 20MB 的软件 OpenGL 渲染库，纯 Widgets 界面用不到）可进一步减小体积。

## 使用说明

- **搜索**：输入关键词，多个词用空格分隔（需同时命中，如 `PPT 培训`）。搜索范围：用户消息、AI 回复正文、会话标题、工作目录
- **筛选**：点击工具 chips 只看某个 Agent；右侧下拉选择时间范围
- **查看对话**：点击卡片上的「查看对话」内嵌展开当时的对话（我 / AI 气泡，可滚动）；「复制源文件路径」可定位到原始会话文件
- **数据源**：右上角「数据源」查看每个内置 Agent 的发现情况（文件数 / 会话数 / 路径），并管理自定义路径
- **刷新索引**：右上角「刷新索引」立即增量扫描；平时在搜索时也会自动检测更新

## 自定义 Agent 路径

适用于：工具不在内置列表里、数据在非默认位置、或想索引备份 / 导出的会话文件。

**界面操作**：右上角「数据源」→ 填写名称和路径 → 格式保持「自动识别」→ 点「添加并扫描」；自定义项右侧可「移除」。

**命令行操作**：

```bash
python agent_task_finder.py --add-agent "我的旧版 Cursor" "D:\backup\cursor-sessions"
python agent_task_finder.py --add-agent "某工具导出" "D:\exports\*\*.jsonl" --format auto
python agent_task_finder.py --add-agent "会议纪要" "D:\notes" --format text
python agent_task_finder.py --remove-agent "我的旧版 Cursor"
python agent_task_finder.py --agents          # 查看所有数据源发现情况
```

**路径写法**（支持 `~` 与 `%APPDATA%` 等环境变量）：

| 写法 | 示例 | 说明 |
| --- | --- | --- |
| 单个文件 | `D:\backup\sessions\a.jsonl` | 直接索引该文件 |
| 文件夹 | `D:\backup\sessions` | 递归扫描其中的 `.jsonl .json .sqlite .db .zstd .txt .md .log` |
| 通配符 | `D:\backup\*\*.jsonl` | 支持 `*` 与 `**` |

**`--format` 可选值**：`auto`（默认，按内容自动识别）、`claude`、`codex`、`workbuddy`、`dsh`、`loomy`、`trae`、`kimi`、`kimi_code`、`text`（每个文件当一篇文档）。

配置保存在程序目录的 `config.json`，换电脑时随文件夹一起拷贝即可：

```json
{
  "custom_agents": [
    {
      "key": "custom_8452d066",
      "label": "我的旧版 Cursor",
      "path": "D:\\backup\\cursor-sessions",
      "format": "auto",
      "color": "#F59E0B"
    }
  ],
  "disabled": []
}
```

## 命令行用法

```bash
python agent_task_finder.py "培训 PPT"                 # 多关键词搜索
python agent_task_finder.py "动画" --tool workbuddy_ai --days 30
python agent_task_finder.py "监控" --json              # JSON 输出（便于脚本处理）
python agent_task_finder.py --stats                    # 索引统计
python agent_task_finder.py --agents                   # 数据源发现情况
python agent_task_finder.py --show 14                  # 查看编号 14 的会话全文
python agent_task_finder.py --reindex                  # 增量更新索引（--force 全量重建）
python agent_task_finder.py --gui                      # 桌面窗口
python agent_task_finder.py --ui                       # 备用网页界面（http://127.0.0.1:8765）
python agent_task_finder.py --install-deps             # 安装可选依赖 zstandard（仅源码模式需要）
```

`--tool` 可选值：`claude` / `codex` / `workbuddy` / `workbuddy_ai` / `qoder` / `dsh` / `loomy` / `trae` / `kimi` / `kimi_code`。

## 工作原理

```mermaid
flowchart LR
    subgraph 本地数据源
        A1[Claude Code / Qoder<br/>jsonl]
        A2[Codex<br/>rollout jsonl]
        A3[WorkBuddy / WorkBuddy AI<br/>jsonl]
        A4[DSH<br/>zstd jsonl]
        A5[Loomy<br/>sqlite]
        A6[Trae / Kimi / Kimi Code<br/>摘要 / 标题 / sqlite]
        A7[自定义路径<br/>文件 / 文件夹 / 通配符]
    end

    A1 & A2 & A3 & A4 & A5 & A6 & A7 --> B[discover_sources<br/>自动发现 + 格式识别]
    B --> C[parse_source<br/>各格式解析器 → 用户/AI 文本]
    C --> D[(index.db<br/>SQLite + FTS5 trigram)]
    D --> E[搜索 / 筛选 / 高亮]
    E --> F[桌面窗口 GUI]
    E --> G[命令行 CLI / 备用网页 UI]
```

- 索引包含 `files`（来源文件清单）、`sessions`（会话元数据）、`messages`（文本消息）、`messages_fts`（全文索引）
- 增量更新：按 `(tool, fmt, size, mtime)` 跳过未变化文件；删除来源时自动清理对应会话
- 更多设计细节见 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)

## 隐私与安全

- **纯本地**：不发起网络请求、无遥测、不上传任何内容
- **只读**：只读取各 Agent 的本地会话文件，不修改 / 不移动 / 不删除
- **本地存储**：`index.db` 含被索引会话的文本，保存在程序目录，可随时删除（会自动重建）；**请勿提交到 Git 或分享给他人**
- 备用网页界面仅绑定 `127.0.0.1`，局域网其他机器无法访问
- 详见 [SECURITY.md](SECURITY.md)

## 目录结构

```
ai-task-search-tool/
├─ agent_task_finder.py     核心：Agent 注册表 / 解析器 / SQLite 索引与检索 / 自定义路径 / CLI / 备用网页界面
├─ gui_qt.py                桌面窗口（PySide6）
├─ desktop_entry.py         打包入口（GUI / --selftest / --screenshot）
├─ app.ico                  程序图标
├─ start_ui.bat             Windows 一键启动
├─ build.bat                Windows 一键打包
├─ requirements.txt         运行依赖（PySide6-Essentials、zstandard）
├─ requirements-dev.txt     额外构建依赖（pyinstaller）
├─ scripts/
│  └─ capture_screenshots.py  生成 README 截图
├─ tests/
│  └─ test_smoke.py         冒烟测试（临时目录假数据）
├─ docs/
│  ├─ ARCHITECTURE.md       架构 / 数据流 / 数据库结构
│  ├─ AGENTS.md             已支持 Agent 的数据格式与适配指南
│  └─ images/               README 截图
├─ .github/                 CI、Issue 模板、PR 模板
├─ CHANGELOG.md
├─ CONTRIBUTING.md
├─ SECURITY.md
└─ LICENSE                  MIT
```

## 开发与测试

```bash
python -m unittest discover -s tests -v      # 单元测试（无需真实 Agent 数据）
python -m py_compile agent_task_finder.py gui_qt.py desktop_entry.py
```

- 新增 Agent 适配、代码约定与 PR 流程见 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [docs/AGENTS.md](docs/AGENTS.md)
- CI（GitHub Actions）在 Windows 上执行语法检查、单元测试与空环境 CLI 冒烟

## 常见问题

<details>
<summary><b>首次打开为什么显示「正在更新索引」？</b></summary>

首次运行需要对全部历史会话建立全文索引，记录多时约 10~30 秒；之后启动只做增量扫描，通常 1 秒内完成。
</details>

<details>
<summary><b>某个工具搜不到内容？</b></summary>

1. 点「数据源」看该工具是否显示「已发现 N 个文件」；
2. 若工具装在非默认位置或数据被迁移过，用「添加自定义 Agent 路径」补充；
3. DSH 会话需要 `zstandard`：免安装版已内置；源码模式缺少时界面顶部会提示，执行
   `python agent_task_finder.py --install-deps` 后点「刷新索引」；
4. Trae / Kimi 桌面端正文在云端，本地只能搜到摘要或标题。
</details>

<details>
<summary><b>为什么 Trae 和 Kimi 的结果只有标题或摘要？</b></summary>

这两个工具的完整对话不在本地落盘（云端同步），本地仅保留任务记忆摘要 / 会话标题。详见 [docs/AGENTS.md](docs/AGENTS.md)。
</details>

<details>
<summary><b>杀毒软件报风险怎么办？</b></summary>

免安装版由 PyInstaller 打包，个别杀软会误报。可核对源码后添加信任，或按「方式三」从源码自行打包。
</details>

<details>
<summary><b>换电脑 / 迁移数据？</b></summary>

把整个程序文件夹（含 `index.db`、`config.json`）拷过去即可；若不想带走索引，只拷 exe 与 `_internal`，
首次启动会自动重建。自定义路径若在新电脑仍有效会自动生效，失效则在「数据源」里移除后重新添加。
</details>

<details>
<summary><b>界面支持高 DPI / 缩放吗？</b></summary>

支持。Windows 显示缩放设为 100% / 125% / 150% 均可正常显示。
</details>

## 参与贡献

欢迎 Issue 与 PR：新增 Agent 适配、修复解析问题、改进界面体验都很需要。
请先阅读 [CONTRIBUTING.md](CONTRIBUTING.md)，Issue 可使用仓库内置模板（Bug 反馈 / 功能建议 / 新增 Agent 适配）。

## 更新日志

见 [CHANGELOG.md](CHANGELOG.md)。当前版本 **v1.0.0**。

## 许可证

[MIT](LICENSE) © 2026 Jinhui-bot

## 致谢

- 界面基于 [PySide6](https://doc.qt.io/qtforpython-6/)（Qt for Python）
- DSH 会话解压使用 [zstandard](https://github.com/indygreg/python-zstandard)
- 打包使用 [PyInstaller](https://pyinstaller.org/)
