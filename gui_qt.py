#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
桌面窗口界面（PySide6 / Qt）
============================
不依赖浏览器，双击即可使用的原生窗口程序。
核心逻辑全部复用 agent_task_finder.py（索引、搜索、数据源发现、自定义路径）。
"""
from __future__ import annotations

import html
import re
import sys
import threading
import time

from PySide6.QtCore import Qt, QObject, Signal, QTimer, QSize
from PySide6.QtGui import QFont, QGuiApplication, QColor, QPixmap, QPainter, QPainterPath, QIcon, QPen, QBrush
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QComboBox, QScrollArea, QFrame, QTextBrowser, QDialog, QFileDialog,
    QMessageBox, QSizePolicy, QButtonGroup, QGridLayout,
)

import agent_task_finder as core

QSS = r"""
* { font-family: "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif; }
QMainWindow, QDialog, QWidget#root { background: #f5f6f8; }
QWidget { color: #1c1f23; font-size: 13px; }
QLabel#appTitle { font-size: 22px; font-weight: 700; color: #1c1f23; }
QLabel#statsLabel { color: #6b7280; font-size: 12px; }
QLabel#hintLabel { color: #6b7280; font-size: 12px; }
QLabel#warnLabel { background: #fff7e6; border: 1px solid #ffe2a8; color: #8a5a00; border-radius: 8px; padding: 8px 12px; font-size: 12px; }
QLineEdit { background: #ffffff; border: 1px solid #e6e8ec; border-radius: 8px; padding: 8px 10px; font-size: 13px; selection-background-color: #cfe0ff; }
QLineEdit:focus { border: 1px solid #2f6bff; }
QLineEdit#searchInput { border-radius: 12px; padding: 11px 16px; font-size: 15px; }
QPushButton { background: #ffffff; border: 1px solid #e6e8ec; border-radius: 8px; padding: 7px 14px; font-size: 13px; color: #1c1f23; }
QPushButton:hover { border-color: #c9ced6; background: #fbfcfd; }
QPushButton:pressed { background: #f0f2f5; }
QPushButton:disabled { color: #9aa1ab; background: #f3f4f6; }
QPushButton#primaryBtn { background: #2f6bff; border: 1px solid #2f6bff; color: #ffffff; font-weight: 600; }
QPushButton#primaryBtn:hover { background: #2459dd; border-color: #2459dd; }
QPushButton[class="chip"] { border-radius: 14px; padding: 4px 10px; background: #ffffff; border: 1px solid #e6e8ec; color: #3b4250; font-size: 12px; }
QPushButton[class="chip"]:hover { border-color: #c9ced6; }
QPushButton[class="chip"]:checked { background: #1c1f23; border-color: #1c1f23; color: #ffffff; font-weight: 600; }
QPushButton[class="link"] { border: 0; background: transparent; color: #2f6bff; padding: 0; font-size: 12px; text-align: left; }
QPushButton[class="link"]:hover { color: #1b4fd0; background: transparent; }
QPushButton[class="danger"] { border: 0; background: transparent; color: #d14343; padding: 0; font-size: 12px; }
QPushButton[class="danger"]:hover { color: #a82f2f; background: transparent; }
QFrame#card { background: #ffffff; border: 1px solid #e6e8ec; border-radius: 12px; }
QFrame#card:hover { border-color: #cfd6e2; }
QFrame#panel { background: #ffffff; border: 1px solid #e6e8ec; border-radius: 12px; }
QComboBox { background: #ffffff; border: 1px solid #e6e8ec; border-radius: 15px; padding: 5px 12px; font-size: 12px; color: #3b4250; }
QComboBox::drop-down { border: 0; width: 22px; }
QComboBox QAbstractItemView { background: #ffffff; border: 1px solid #e6e8ec; selection-background-color: #eef3ff; selection-color: #1c1f23; outline: 0; }
QScrollArea { border: 0; background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 2px; }
QScrollBar::handle:vertical { background: #cfd4dc; border-radius: 5px; min-height: 30px; }
QScrollBar::handle:vertical:hover { background: #b4bcc8; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QTextBrowser { border: 0; background: transparent; }
QScrollBar:horizontal { height: 0; }
"""

MUTED = "#6b7280"


def _hl(text: str, terms) -> str:
    """HTML 转义 + 关键词高亮。"""
    out = html.escape(text or "")
    for t in terms or []:
        if not t:
            continue
        pat = re.escape(html.escape(t))
        out = re.sub(pat, lambda m: f'<span style="background-color:#ffe58a;">{m.group(0)}</span>', out, flags=re.I)
    return out


def _fmt(ts) -> str:
    if not ts:
        return ""
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts))


def _plain(ts) -> str:
    return _fmt(ts)


def make_app_icon() -> QIcon:
    """程序图标：蓝色圆角方块 + 白色放大镜。"""
    icon = QIcon()
    for size in (256, 128, 64, 48, 32, 16):
        pm = QPixmap(size, size)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        r = size * 0.22
        p.setBrush(QBrush(QColor("#2f6bff")))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(0, 0, size, size, r, r)
        # 放大镜圆环
        cx, cy, cr = size * 0.44, size * 0.44, size * 0.20
        pen = QPen(QColor("#ffffff"))
        pen.setWidthF(max(1.5, size * 0.085))
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(int(cx - cr), int(cy - cr), int(cr * 2), int(cr * 2))
        # 手柄
        p.drawLine(int(cx + cr * 0.72), int(cy + cr * 0.72), int(size * 0.77), int(size * 0.77))
        p.end()
        icon.addPixmap(pm)
    return icon


# --------------------------------------------------------------------------
# 结果卡片
# --------------------------------------------------------------------------
class ResultCard(QFrame):
    def __init__(self, r: dict, terms, main):
        super().__init__()
        self.setObjectName("card")
        self.main = main
        self.rid = r["id"]
        self.loaded = False
        outer = QVBoxLayout(self)
        outer.setContentsMargins(16, 13, 16, 13)
        outer.setSpacing(5)

        top = QHBoxLayout()
        top.setSpacing(8)
        badge = QLabel(r.get("tool_label") or r["tool"])
        badge.setStyleSheet(
            f"background:{r.get('tool_color','#888')};color:#ffffff;border-radius:6px;"
            f"padding:2px 8px;font-size:11px;font-weight:600;"
        )
        badge.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        top.addWidget(badge)
        tlabel = QLabel(_fmt(r.get("ended")))
        tlabel.setStyleSheet(f"color:{MUTED};font-size:12px;")
        top.addWidget(tlabel)
        if r.get("note"):
            tag = QLabel("仅标题/摘要")
            tag.setToolTip(r["note"])
            tag.setStyleSheet("color:#6b7280;border:1px solid #e6e8ec;border-radius:4px;padding:1px 5px;font-size:11px;")
            tag.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            top.addWidget(tag)
        top.addStretch(1)
        meta = QLabel(f"用户 {r.get('n_user',0)} 条 · 命中 {r.get('hits',0)} 处")
        meta.setStyleSheet(f"color:{MUTED};font-size:12px;")
        top.addWidget(meta)
        outer.addLayout(top)

        title = QLabel(f'<span style="font-size:15px;font-weight:600;color:#1c1f23;">{_hl(r.get("title",""), terms)}</span>')
        title.setTextFormat(Qt.RichText)
        title.setWordWrap(True)
        title.setTextInteractionFlags(Qt.TextSelectableByMouse)
        outer.addWidget(title)

        if r.get("cwd"):
            cwd = QLabel(r["cwd"])
            cwd.setStyleSheet(f"color:{MUTED};font-size:12px;")
            cwd.setWordWrap(True)
            cwd.setTextInteractionFlags(Qt.TextSelectableByMouse)
            outer.addWidget(cwd)

        snip = QLabel(f'<span style="font-size:13px;color:#39404a;">{_hl(r.get("snippet",""), terms)}</span>')
        snip.setTextFormat(Qt.RichText)
        snip.setWordWrap(True)
        snip.setTextInteractionFlags(Qt.TextSelectableByMouse)
        outer.addWidget(snip)

        actions = QHBoxLayout()
        actions.setSpacing(14)
        self.btn_toggle = QPushButton("查看对话")
        self.btn_toggle.setProperty("class", "link")
        self.btn_toggle.setCursor(Qt.PointingHandCursor)
        self.btn_toggle.clicked.connect(self.toggle_detail)
        actions.addWidget(self.btn_toggle)
        btn_copy = QPushButton("复制源文件路径")
        btn_copy.setProperty("class", "link")
        btn_copy.setCursor(Qt.PointingHandCursor)
        btn_copy.clicked.connect(self.copy_path)
        actions.addWidget(btn_copy)
        actions.addStretch(1)
        outer.addLayout(actions)

        self.detail = QTextBrowser()
        self.detail.setOpenExternalLinks(False)
        self.detail.setMinimumHeight(140)
        self.detail.setMaximumHeight(420)
        self.detail.setStyleSheet("QTextBrowser{background:#ffffff;border:0;margin-top:4px;}")
        self.detail.setVisible(False)
        outer.addWidget(self.detail)

    def copy_path(self):
        QGuiApplication.clipboard().setText(self.main.store_path_for(self.rid))
        self.main.show_toast("已复制源文件路径")

    def toggle_detail(self):
        if self.detail.isVisible():
            self.detail.setVisible(False)
            self.btn_toggle.setText("查看对话")
            return
        self.btn_toggle.setText("收起对话")
        self.detail.setVisible(True)
        if not self.loaded:
            self.loaded = True
            data = self.main.store.get_session(self.rid)
            self.detail.setHtml(self.main.session_html(data))
            self.detail.verticalScrollBar().setValue(0)


# --------------------------------------------------------------------------
# 数据源对话框
# --------------------------------------------------------------------------
class AgentsDialog(QDialog):
    def __init__(self, parent, main):
        super().__init__(parent)
        self.main = main
        self.setWindowTitle("数据源")
        self.resize(920, 700)
        self.setModal(True)
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(10)

        head = QHBoxLayout()
        t = QLabel("数据源（自动发现的 Agent + 自定义路径）")
        t.setStyleSheet("font-size:15px;font-weight:600;")
        head.addWidget(t)
        head.addStretch(1)
        root.addLayout(head)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.host = QWidget()
        self.host.setStyleSheet("background:transparent;")
        self.list_lay = QVBoxLayout(self.host)
        self.list_lay.setContentsMargins(0, 0, 6, 0)
        self.list_lay.setSpacing(0)
        self.scroll.setWidget(self.host)
        self.scroll.setMinimumHeight(260)
        root.addWidget(self.scroll, 1)

        # 添加表单
        form_title = QLabel("添加自定义 Agent 路径")
        form_title.setStyleSheet("font-size:14px;font-weight:600;margin-top:6px;")
        root.addWidget(form_title)

        row = QHBoxLayout()
        row.setSpacing(8)
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("名称，如：我的旧版 Cursor")
        self.name_edit.setFixedWidth(170)
        row.addWidget(self.name_edit)
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("路径：文件 / 文件夹 / 通配符，如 D:\\backup\\sessions\\*.jsonl")
        row.addWidget(self.path_edit, 1)
        btn_dir = QPushButton("选文件夹…")
        btn_dir.clicked.connect(self.pick_dir)
        row.addWidget(btn_dir)
        btn_file = QPushButton("选文件…")
        btn_file.clicked.connect(self.pick_file)
        row.addWidget(btn_file)
        self.fmt_combo = QComboBox()
        for label, val in [("格式：自动识别", "auto"), ("Claude Code 格式", "claude"), ("Codex 格式", "codex"),
                           ("WorkBuddy 格式", "workbuddy"), ("DSH 格式", "dsh"), ("Loomy 数据库", "loomy"),
                           ("Trae 记忆摘要", "trae"), ("Kimi 标题元数据", "kimi"), ("Kimi Code", "kimi_code"),
                           ("纯文本（每个文件当一篇文档）", "text")]:
            self.fmt_combo.addItem(label, val)
        row.addWidget(self.fmt_combo)
        self.add_btn = QPushButton("添加并扫描")
        self.add_btn.setObjectName("primaryBtn")
        self.add_btn.clicked.connect(self.add_agent)
        row.addWidget(self.add_btn)
        root.addLayout(row)

        hints = QLabel(
            "<div style='background:#fafbfc;border:1px solid #eef0f3;border-radius:8px;padding:10px 12px;"
            "color:#6b7280;font-size:12px;line-height:1.75;'>"
            "<b style='color:#3b4250;'>操作提示</b><br>"
            "1. <b style='color:#3b4250;'>路径在哪找</b>：多数工具的数据在 "
            "<code>C:\\Users\\你的用户名\\.工具名\\</code>（如 <code>.dsh</code>、<code>.loomy</code>、"
            "<code>.kimi-code</code>、<code>.workbuddy</code>），或在 <code>%APPDATA%\\工具名\\</code>；"
            "在资源管理器地址栏输入 <code>%APPDATA%</code> 回车即可打开。<br>"
            "2. <b style='color:#3b4250;'>三种写法</b>：单个文件（<code>D:\\backup\\sessions\\a.jsonl</code>）、"
            "整个文件夹（递归扫描其中的 .jsonl / .json / .sqlite / .zstd）、通配符（<code>D:\\backup\\*\\*.jsonl</code>）。<br>"
            "3. <b style='color:#3b4250;'>格式</b>：默认「自动识别」按文件内容判断；识别不了再手动指定。"
            "普通文档/日志选「纯文本」。<br>"
            "4. 路径支持 <code>~</code>（用户目录）和 <code>%APPDATA%</code> 等环境变量；"
            "添加后立即扫描入库，可随时移除。<br>"
            "5. 命令行等价写法：<code>python agent_task_finder.py --add-agent \"名称\" \"路径\"</code>"
            "</div>"
        )
        hints.setTextFormat(Qt.RichText)
        hints.setWordWrap(True)
        hints.setTextInteractionFlags(Qt.TextSelectableByMouse)
        root.addWidget(hints)

        self.refresh_list()

    # ---------- 列表 ----------
    def refresh_list(self):
        while self.list_lay.count():
            item = self.list_lay.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        agents = core.agents_overview(self.main.store)
        for a in agents:
            row = QWidget()
            row.setStyleSheet("background:transparent;")
            h = QHBoxLayout(row)
            h.setContentsMargins(2, 7, 2, 7)
            h.setSpacing(8)
            dot = QLabel("●")
            dot.setStyleSheet(f"color:{a['color']};font-size:12px;")
            h.addWidget(dot)
            name = QLabel(a["label"])
            name.setStyleSheet("font-weight:600;font-size:13px;")
            name.setMinimumWidth(96)
            h.addWidget(name)
            tag_text = "内置" if a["builtin"] else ("自定义" + (f" · {a.get('format')}" if a.get("format") and a.get("format") != "auto" else ""))
            tag = QLabel(tag_text)
            tag.setStyleSheet("color:#6b7280;border:1px solid #e6e8ec;border-radius:4px;padding:1px 5px;font-size:11px;")
            tag.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            h.addWidget(tag)
            if a["found"]:
                status = QLabel(f"已发现 {a['file_count']} 个文件 · {a['sessions']} 个会话")
                status.setStyleSheet("color:#16794a;font-size:12px;")
            else:
                status = QLabel("未发现数据（未安装或路径不存在）")
                status.setStyleSheet("color:#6b7280;font-size:12px;")
            h.addWidget(status)
            h.addStretch(1)
            path = a["hint"] if a["builtin"] else (a["paths"][0] if a["paths"] else "")
            p = QLabel()
            p.setStyleSheet("color:#8a919c;font-size:12px;")
            p.setToolTip(path)
            p.setText(p.fontMetrics().elidedText(path, Qt.ElideMiddle, 250))
            h.addWidget(p)
            if not a["builtin"]:
                rm = QPushButton("移除")
                rm.setProperty("class", "danger")
                rm.setCursor(Qt.PointingHandCursor)
                rm.clicked.connect(lambda _=False, k=a["key"], n=a["label"]: self.remove_agent(k, n))
                h.addWidget(rm)
            self.list_lay.addWidget(row)
            line = QFrame()
            line.setFixedHeight(1)
            line.setStyleSheet("background:#f0f1f4;border:0;")
            self.list_lay.addWidget(line)
        self.list_lay.addStretch(1)

    # ---------- 操作 ----------
    def pick_dir(self):
        d = QFileDialog.getExistingDirectory(self, "选择文件夹")
        if d:
            self.path_edit.setText(d.replace("/", "\\"))

    def pick_file(self):
        f, _ = QFileDialog.getOpenFileName(self, "选择会话文件", "",
                                           "会话文件 (*.jsonl *.json *.sqlite *.db *.zstd *.txt *.md *.log);;所有文件 (*.*)")
        if f:
            self.path_edit.setText(f.replace("/", "\\"))

    def add_agent(self):
        name = self.name_edit.text().strip()
        path = self.path_edit.text().strip()
        fmt = self.fmt_combo.currentData() or "auto"
        if not name or not path:
            QMessageBox.information(self, "提示", "请填写名称和路径")
            return
        files = core._custom_files(path, fmt)
        if not files and not any(c in core._expand(path) for c in "*?["):
            QMessageBox.warning(self, "路径无效", f"路径不存在或没有匹配的文件：\n{path}")
            return
        self.add_btn.setEnabled(False)
        self.add_btn.setText("扫描中…")
        QApplication.processEvents()
        try:
            core.add_custom_agent(name, path, fmt)
            info = self.main.store.reindex()
            self.name_edit.setText("")
            self.path_edit.setText("")
            self.refresh_list()
            self.main.after_data_changed()
            QMessageBox.information(
                self, "已添加",
                f"已添加「{name}」：匹配 {len(files)} 个文件，新增 {info['added']} 个会话，更新 {info['updated']} 个。")
        except Exception as e:
            QMessageBox.warning(self, "添加失败", str(e))
        self.add_btn.setEnabled(True)
        self.add_btn.setText("添加并扫描")

    def remove_agent(self, key, name):
        ret = QMessageBox.question(self, "确认移除", f"确定移除自定义 Agent「{name}」？\n对应会话会从索引中删除。")
        if ret != QMessageBox.Yes:
            return
        if core.remove_custom_agent(key):
            self.main.store.reindex()
            self.refresh_list()
            self.main.after_data_changed()


# --------------------------------------------------------------------------
# 主窗口
# --------------------------------------------------------------------------
class Bridge(QObject):
    index_done = Signal(dict)
    search_done = Signal(int, list)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AI Task Search Tool")
        self.setWindowIcon(make_app_icon())
        self.resize(1060, 780)
        self.setMinimumSize(900, 620)

        self.store = core.Store()
        self.store_path_cache = {}
        self.bridge = Bridge()
        self.bridge.index_done.connect(self.on_index_done)
        self.bridge.search_done.connect(self.on_search_done)
        self.state = {"tool": "", "days": None, "q": "", "seq": 0, "pending": False, "indexed": False, "last_check": time.time()}
        self.cards = []

        root = QWidget()
        root.setObjectName("root")
        self.setCentralWidget(root)
        lay = QVBoxLayout(root)
        lay.setContentsMargins(22, 18, 22, 10)
        lay.setSpacing(10)

        # ---- 头部 ----
        head = QHBoxLayout()
        left = QVBoxLayout()
        left.setSpacing(2)
        title = QLabel("AI Task Search Tool")
        title.setObjectName("appTitle")
        left.addWidget(title)
        self.stats_label = QLabel("正在加载索引…")
        self.stats_label.setObjectName("statsLabel")
        left.addWidget(self.stats_label)
        head.addLayout(left)
        head.addStretch(1)
        self.btn_agents = QPushButton("数据源")
        self.btn_agents.clicked.connect(self.open_agents)
        head.addWidget(self.btn_agents)
        self.btn_refresh = QPushButton("刷新索引")
        self.btn_refresh.clicked.connect(self.on_refresh)
        head.addWidget(self.btn_refresh)
        lay.addLayout(head)

        # ---- 搜索框 + 时间筛选 ----
        srow = QHBoxLayout()
        srow.setSpacing(8)
        self.search_edit = QLineEdit()
        self.search_edit.setObjectName("searchInput")
        self.search_edit.setPlaceholderText("搜一下：当时让 AI 做的那个任务……（支持多个关键词，空格分隔）")
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setMinimumHeight(42)
        self.search_edit.returnPressed.connect(self.do_search_now)
        srow.addWidget(self.search_edit, 1)
        self.days_combo = QComboBox()
        self.days_combo.setFixedHeight(40)
        self.days_combo.setMinimumWidth(104)
        for label, val in [("全部时间", None), ("近 7 天", 7), ("近 30 天", 30), ("近半年", 180), ("近一年", 365)]:
            self.days_combo.addItem(label, val)
        self.days_combo.currentIndexChanged.connect(self.on_days_changed)
        srow.addWidget(self.days_combo)
        lay.addLayout(srow)
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(260)
        self.search_timer.timeout.connect(self.do_search_now)
        self.search_edit.textChanged.connect(lambda _: self.search_timer.start())

        # ---- 工具筛选 chips ----
        frow = QHBoxLayout()
        frow.setSpacing(8)
        self.chips_host = QWidget()
        self.chips_host.setStyleSheet("background:transparent;")
        self.chips_lay = QHBoxLayout(self.chips_host)
        self.chips_lay.setContentsMargins(0, 0, 0, 0)
        self.chips_lay.setSpacing(7)
        frow.addWidget(self.chips_host, 1)
        lay.addLayout(frow)

        self.hint_label = QLabel("")
        self.hint_label.setObjectName("hintLabel")
        lay.addWidget(self.hint_label)

        self.warn_label = QLabel("")
        self.warn_label.setObjectName("warnLabel")
        self.warn_label.setWordWrap(True)
        self.warn_label.setVisible(False)
        lay.addWidget(self.warn_label)

        # ---- 结果区 ----
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setStyleSheet("QScrollArea{background:transparent;} QScrollArea > QWidget > QWidget{background:transparent;}")
        self.host = QWidget()
        self.host.setStyleSheet("background:transparent;")
        self.results_lay = QVBoxLayout(self.host)
        self.results_lay.setContentsMargins(0, 0, 8, 12)
        self.results_lay.setSpacing(12)
        self.scroll.setWidget(self.host)
        lay.addWidget(self.scroll, 1)

        # ---- 底部状态栏 ----
        self.status_label = QLabel("就绪")
        self.status_label.setStyleSheet("color:#9aa1ab;font-size:12px;")
        lay.addWidget(self.status_label)

        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)

        self._build_chips(None)
        self.render_empty()
        self.start_index(initial=True)

    # ------------------------------------------------------------------ 索引
    def start_index(self, initial=False):
        self.status_label.setText("正在更新索引（首次运行需要十几秒，之后很快）…" if initial else "正在更新索引…")
        self.btn_refresh.setEnabled(False)

        def work():
            try:
                info = self.store.reindex(force=False)
            except Exception as e:
                info = {"error": str(e), "files": 0, "added": 0, "updated": 0, "skipped": 0,
                        "removed": 0, "seconds": 0, "missing_deps": []}
            self.bridge.index_done.emit(info)

        threading.Thread(target=work, daemon=True).start()

    def on_index_done(self, info: dict):
        self.state["indexed"] = True
        self.state["last_check"] = time.time()
        self.btn_refresh.setEnabled(True)
        if info.get("error"):
            self.status_label.setText(f"索引失败：{info['error']}")
        else:
            self.status_label.setText(
                f"索引已更新：{info.get('files',0)} 个来源文件 · 新增 {info.get('added',0)} · 更新 {info.get('updated',0)} · 耗时 {info.get('seconds',0)}s")
        self.refresh_stats()
        if self.state["pending"]:
            self.state["pending"] = False
            self.do_search_now()

    def on_refresh(self):
        self.start_index()

    def after_data_changed(self):
        """数据源增删后：刷新统计与当前搜索结果。"""
        self.refresh_stats()
        if self.state["q"].strip():
            self.do_search_now()

    # ------------------------------------------------------------------ 统计 / 工具筛选
    def refresh_stats(self):
        st = self.store.stats()
        self.stats_label.setText(
            f"已索引 {st['sessions']} 个会话 · {st['messages']} 条消息 · 来自 {len(st['by_tool'])} 个工具")
        self._build_chips(st)
        if st.get("missing_deps"):
            self.warn_label.setText(
                "缺少可选依赖：" + ", ".join(st["missing_deps"]) +
                "，部分工具（如 DSH）的会话暂未索引。可在命令行执行 python agent_task_finder.py --install-deps 后点「刷新索引」。")
            self.warn_label.setVisible(True)
        else:
            self.warn_label.setVisible(False)

    def _build_chips(self, st):
        while self.chips_lay.count():
            item = self.chips_lay.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        self.chip_group = QButtonGroup(self)
        self.chip_group.setExclusive(True)
        self.chip_buttons = []
        items = [("全部", "", st["sessions"] if st else 0)]
        if st:
            for t in st["by_tool"]:
                items.append((t["label"], t["tool"], t["n"]))
        for label, key, n in items:
            btn = QPushButton(f"{label}  {n}")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            btn.clicked.connect(lambda _=False, k=key: self.on_chip(k))
            self.chip_group.addButton(btn)
            self.chip_buttons.append((btn, key))
            self.chips_lay.addWidget(btn)
        self._restyle_chips()
        self.chips_lay.addStretch(1)

    def _restyle_chips(self):
        for btn, key in self.chip_buttons:
            if key == self.state["tool"]:
                btn.setStyleSheet(
                    "QPushButton{border-radius:14px;padding:4px 11px;background:#1c1f23;"
                    "border:1px solid #1c1f23;color:#ffffff;font-size:12px;font-weight:600;}")
            else:
                btn.setStyleSheet(
                    "QPushButton{border-radius:14px;padding:4px 11px;background:#ffffff;"
                    "border:1px solid #e6e8ec;color:#3b4250;font-size:12px;}"
                    "QPushButton:hover{border-color:#c9ced6;}")
            btn.ensurePolished()
            btn.setMinimumWidth(btn.sizeHint().width() + 2)

    def on_chip(self, key):
        self.state["tool"] = key
        self._restyle_chips()
        self.do_search_now()

    def on_days_changed(self):
        self.state["days"] = self.days_combo.currentData()
        if self.state["q"].strip():
            self.do_search_now()

    # ------------------------------------------------------------------ 搜索
    def do_search_now(self):
        self.search_timer.stop()
        q = self.search_edit.text().strip()
        self.state["q"] = q
        if not q:
            self.hint_label.setText("")
            self.render_empty()
            return
        if not self.state["indexed"]:
            self.state["pending"] = True
            self.hint_label.setText("索引准备中，马上开始搜索…")
            return
        self.state["seq"] += 1
        seq = self.state["seq"]
        self.hint_label.setText("搜索中…")
        tool = self.state["tool"] or None
        days = self.state["days"]
        self._maybe_refresh()

        def work():
            try:
                res = self.store.search(q, tool=tool, days=days, limit=30)
            except Exception:
                res = []
            self.bridge.search_done.emit(seq, res)

        threading.Thread(target=work, daemon=True).start()

    def _maybe_refresh(self):
        """距上次索引超过 60 秒时，后台静默增量更新，保证新任务能被搜到。"""
        if time.time() - self.state["last_check"] < 60:
            return
        self.state["last_check"] = time.time()

        def work():
            try:
                self.store.reindex(force=False)
            except Exception:
                pass

        threading.Thread(target=work, daemon=True).start()

    def on_search_done(self, seq, results):
        if seq != self.state["seq"]:
            return
        self.render_results(results, self.state["q"])

    # ------------------------------------------------------------------ 渲染
    def _clear_results(self):
        while self.results_lay.count():
            item = self.results_lay.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        self.cards = []
        self.store_path_cache = {}

    def render_empty(self):
        self._clear_results()
        box = QWidget()
        box.setStyleSheet("background:transparent;")
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 70, 0, 0)
        v.setSpacing(8)
        icon = QLabel("⌕")
        icon.setAlignment(Qt.AlignCenter)
        icon.setStyleSheet("font-size:44px;color:#c2c8d2;")
        v.addWidget(icon)
        t1 = QLabel("输入关键词，找回你用任意 AI 工具做过的任务")
        t1.setAlignment(Qt.AlignCenter)
        t1.setStyleSheet("font-size:14px;color:#6b7280;")
        v.addWidget(t1)
        tips = QLabel(
            "试试搜：<code>PPT</code> · <code>培训</code> · <code>报错信息</code> · <code>项目名</code> · <code>某个文件名</code><br>"
            "多个关键词用空格分隔，会同时匹配（比如 <code>PPT 培训</code>）。<br>"
            "搜索范围覆盖：用户说过的话 + AI 回复的正文 + 会话标题 + 工作目录。"
        )
        tips.setAlignment(Qt.AlignCenter)
        tips.setTextFormat(Qt.RichText)
        tips.setStyleSheet("font-size:12px;color:#8a919c;line-height:1.7;")
        v.addWidget(tips)
        self.results_lay.addWidget(box)
        self.results_lay.addStretch(1)

    def render_results(self, results, q):
        terms = [t for t in q.split() if t]
        self._clear_results()
        if not results:
            self.hint_label.setText("")
            box = QWidget()
            box.setStyleSheet("background:transparent;")
            v = QVBoxLayout(box)
            v.setContentsMargins(0, 70, 0, 0)
            t1 = QLabel("∅")
            t1.setAlignment(Qt.AlignCenter)
            t1.setStyleSheet("font-size:40px;color:#c2c8d2;")
            v.addWidget(t1)
            t2 = QLabel("没有找到相关会话，换个更短或更通用的关键词试试")
            t2.setAlignment(Qt.AlignCenter)
            t2.setStyleSheet("font-size:13px;color:#6b7280;")
            v.addWidget(t2)
            self.results_lay.addWidget(box)
            self.results_lay.addStretch(1)
            return
        self.hint_label.setText(f"找到 {len(results)} 个相关会话")
        for r in results:
            self.store_path_cache[r["id"]] = r.get("path", "")
            card = ResultCard(r, terms, self)
            self.cards.append(card)
            self.results_lay.addWidget(card)
        self.results_lay.addStretch(1)
        self.scroll.verticalScrollBar().setValue(0)

    def store_path_for(self, rid):
        return self.store_path_cache.get(rid, "")

    def session_html(self, data) -> str:
        if not data:
            return "<div style='color:#6b7280;'>未找到会话</div>"
        parts = []
        if data.get("note"):
            parts.append(
                f'<div style="background:#f1f5ff;border:1px solid #dbe5ff;color:#33508f;padding:8px 10px;'
                f'border-radius:8px;margin-bottom:8px;font-size:12px;">{html.escape(data["note"])}</div>')
        msgs = data.get("messages") or []
        if not msgs:
            parts.append('<div style="color:#6b7280;padding:8px 0;">本地没有可展示的消息正文</div>')
        for m in msgs:
            is_user = m["role"] == "user"
            who = "我" if is_user else "AI"
            bg = "#eef3ff" if is_user else "#f7f8fa"
            body = html.escape(m["text"] or "").replace("\n", "<br>")
            parts.append(
                f'<table width="100%" cellspacing="0" cellpadding="7" bgcolor="{bg}" style="margin-bottom:6px;">'
                f'<tr><td><div style="color:#6b7280;font-size:11px;">{who} · {_fmt(m["ts"])}</div>'
                f'<div style="font-size:13px;color:#1c1f23;">{body}</div></td></tr></table>')
        return "".join(parts)

    def show_toast(self, msg: str):
        self.status_label.setText(msg)
        self.status_label.setStyleSheet("color:#1c1f23;font-size:12px;")
        self._toast_timer.stop()
        self._toast_timer.timeout.connect(lambda: self.status_label.setStyleSheet("color:#9aa1ab;font-size:12px;"))
        self._toast_timer.start(2500)

    def open_agents(self):
        dlg = AgentsDialog(self, self)
        dlg.exec()
        self.refresh_stats()


def run_gui():
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("AI Task Search Tool")
    app.setStyle("Fusion")
    app.setStyleSheet(QSS)
    app.setWindowIcon(make_app_icon())
    w = MainWindow()
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(run_gui())
