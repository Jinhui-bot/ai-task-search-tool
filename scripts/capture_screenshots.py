# -*- coding: utf-8 -*-
"""生成 README 用的界面截图（开发辅助脚本，需要本机有可用的会话数据）。

用法:
    python scripts/capture_screenshots.py [关键词] [输出目录]

默认关键词 "鹈鹕"，默认输出到 docs/images/。
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from PySide6.QtWidgets import QApplication  # noqa: E402

import gui_qt  # noqa: E402


def main():
    query = sys.argv[1] if len(sys.argv) > 1 else "鹈鹕"
    out_dir = sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "docs", "images")
    os.makedirs(out_dir, exist_ok=True)

    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setStyleSheet(gui_qt.QSS)

    w = gui_qt.MainWindow()
    w.resize(1060, 800)
    w.show()

    def pump(sec=0.2):
        t0 = time.time()
        while time.time() - t0 < sec:
            app.processEvents()
            time.sleep(0.02)

    t0 = time.time()
    while not w.state["indexed"] and time.time() - t0 < 60:
        pump(0.05)
    pump(0.4)
    w.grab().save(os.path.join(out_dir, "empty.png"))

    w.search_edit.setText(query)
    w.do_search_now()
    pump(1.0)
    w.grab().save(os.path.join(out_dir, "main.png"))

    if w.cards:
        w.cards[0].toggle_detail()
        pump(0.6)
        w.grab().save(os.path.join(out_dir, "detail.png"))

    dlg = gui_qt.AgentsDialog(w, w)
    dlg.resize(920, 700)
    dlg.show()
    pump(0.5)
    dlg.grab().save(os.path.join(out_dir, "agents.png"))
    dlg.close()

    print("saved to", out_dir, "cards:", len(w.cards))


if __name__ == "__main__":
    main()
