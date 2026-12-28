# -*- coding: utf-8 -*-
"""打包入口：启动桌面窗口程序（PyInstaller 用）。

用法：
    AI Task Search Tool.exe                     启动桌面窗口
    AI Task Search Tool.exe --selftest          无界面自检（建索引 + 搜一条，结果写到 exe 同级 _selftest.txt）
    AI Task Search Tool.exe --screenshot 路径   启动窗口、自动搜索并截图后退出（用于验证打包产物）
"""
import sys
import time


def _selftest():
    import agent_task_finder as core

    info = core.Store().reindex(force=False)
    st = core.Store().stats()
    res = core.Store().search("PPT", limit=3)
    lines = [
        f"app_dir={core.APP_DIR}",
        f"reindex={info}",
        f"stats={st}",
        f"search_results={len(res)}",
    ]
    for r in res:
        lines.append(f"  - [{r['tool_label']}] {r['title']} | {r['path']}")
    out = core.APP_DIR / "_selftest.txt"
    with open(out, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    return 0


def _screenshot(out_path):
    from PySide6.QtWidgets import QApplication
    from PySide6.QtCore import QTimer
    import gui_qt

    app = QApplication(sys.argv[:1])
    app.setStyle("Fusion")
    app.setStyleSheet(gui_qt.QSS)
    w = gui_qt.MainWindow()
    w.resize(1060, 800)
    w.show()
    state = {"searched": False, "t0": time.time()}

    def tick():
        if not state["searched"]:
            if w.state["indexed"] or time.time() - state["t0"] > 40:
                state["searched"] = True
                state["t1"] = time.time()
                if w.state.get("stats_ready", True) and w.store.stats()["sessions"] > 0:
                    w.search_edit.setText("鹈鹕")
                    w.do_search_now()
            return
        if time.time() - state["t1"] > 1.2:
            try:
                ok = w.grab().save(out_path)
                log = f"grab_saved={ok} out={out_path} indexed={w.state['indexed']} cards={len(w.cards)}"
                if not ok:
                    ok2 = w.grab().save("_shot_fallback.png")
                    log += f" fallback={ok2}"
            except Exception as e:  # pragma: no cover
                log = f"grab_error={e!r}"
            try:
                with open("_screenshot_log.txt", "w", encoding="utf-8") as f:
                    f.write(log)
            except Exception:
                pass
            app.quit()

    timer = QTimer()
    timer.timeout.connect(tick)
    timer.start(100)
    app.exec()
    return 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(_selftest())
    if "--screenshot" in sys.argv:
        i = sys.argv.index("--screenshot")
        out = sys.argv[i + 1] if len(sys.argv) > i + 1 else "_shot.png"
        sys.exit(_screenshot(out))
    from gui_qt import run_gui
    sys.exit(run_gui())
