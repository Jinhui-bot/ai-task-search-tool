# 更新日志

本项目遵循 [语义化版本](https://semver.org/lang/zh-CN/) 与 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 格式。

## [1.0.0] - 2026-12-28

首个正式版本。

### 新增

- **跨 Agent 会话统一检索**：内置 10 类 Agent 的自动发现，一个搜索框搜遍所有工具的历史任务
  - 完整对话：Claude Code、Codex、WorkBuddy、WorkBuddy AI、Qoder、DSH（DeepSeek Harness，自动解压 zstd）、Loomy
  - 标题 / 摘要：Trae（本地记忆摘要）、Kimi 桌面端（仅标题）、Kimi Code（摘要 + 本地正文）
- **原生桌面窗口**（PySide6 / Qt6）：搜索框、工具筛选 chips、时间范围、结果卡片（命中片段高亮）、
  「查看对话」内嵌展开、复制源文件路径、「数据源」管理面板、底部状态栏
- **免安装打包**：PyInstaller `--onedir` 单文件夹，内置 Python 运行时 / Qt / zstd，
  Windows 10/11 x64 拷贝即用，无需安装 Python、无需联网
- **自定义 Agent 路径**：界面「数据源」面板或命令行 `--add-agent / --remove-agent`，
  支持文件 / 文件夹 / 通配符，支持 `~` 与 `%APPDATA%`，格式自动识别（`auto`）或手动指定
- **中文全文检索**：SQLite FTS5 trigram 分词，任意子串匹配，两字短词自动回退 `LIKE`
- **增量索引**：按文件大小 + 修改时间跳过未变化的来源，60 秒自动后台刷新；启动时自动重建缺失索引
- **多入口**：桌面窗口（`--gui` / exe）、命令行（搜索 / 统计 / 查看全文 / JSON 输出）、
  备用网页界面（`--ui`，本地 127.0.0.1）
- 单元测试（`tests/test_smoke.py`）与 GitHub Actions CI

### 说明

- Trae 与 Kimi 桌面端的完整对话保存在云端，本地只能索引到任务记忆摘要或会话标题，
  结果卡片会标注「仅标题/摘要」并说明原因
- 程序只读各工具的本地数据，不修改原文件、不联网、不上传任何内容
