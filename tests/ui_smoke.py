"""界面冒烟测试：用真实的键盘/鼠标事件驱动界面，并截图。

运行方式：python tests/ui_smoke.py
"""

from __future__ import annotations

import json
import os
import sys
import time
import tkinter as tk
import traceback
from types import SimpleNamespace

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ui.app import CalculatorApp, _apply_scaling, _enable_dpi_awareness  # noqa: E402

OUT_DIR = os.environ.get("SMOKE_OUT", os.path.join(os.environ.get("TEMP", "."), "calc_smoke"))
checks: list[tuple[str, bool, str]] = []


def check(name: str, actual, expected) -> None:
    checks.append((name, actual == expected, f"actual={actual!r} expected={expected!r}"))


def canvas_texts(canvas) -> list[str]:
    return [
        canvas.itemcget(item, "text")
        for item in canvas.find_all()
        if canvas.type(item) == "text"
    ]


def canvas_bars(canvas) -> int:
    """分数线数量（光标也画成线，用标签排除）。"""
    return len([
        item for item in canvas.find_all()
        if canvas.type(item) == "line" and "caret" not in canvas.gettags(item)
    ])


def keypad_signature(app: CalculatorApp):
    """键盘区每个按钮的文字与几何信息，用来验证键盘 UI 没有被改变。"""
    return [
        (
            child.cget("text"),
            child.winfo_x(),
            child.winfo_y(),
            child.winfo_width(),
            child.winfo_height(),
        )
        for child in app.pad.winfo_children()
    ]


def type_key(app: CalculatorApp, char: str, keysym: str | None = None) -> None:
    # 键盘事件由隐藏的输入框接收（输入法只对文本框生效）
    app.sink.event_generate("<KeyPress>", keysym=keysym or char)
    app.sink.event_generate("<KeyRelease>", keysym=keysym or char)
    app.root.update()


def type_text(app: CalculatorApp, text: str) -> None:
    for char in text:
        type_key(app, char)


def press_key(app: CalculatorApp, keysym: str) -> None:
    app.sink.event_generate("<KeyPress>", keysym=keysym)
    app.sink.event_generate("<KeyRelease>", keysym=keysym)
    app.root.update()


def screenshot(widget, name: str) -> str:
    from PIL import ImageGrab

    for _ in range(5):  # 等窗口尺寸稳定后再截图
        widget.update_idletasks()
        widget.update()
        time.sleep(0.15)
    x, y = widget.winfo_rootx(), widget.winfo_rooty()
    width, height = widget.winfo_width(), widget.winfo_height()
    path = os.path.join(OUT_DIR, name)
    ImageGrab.grab(bbox=(x, y, x + width, y + height)).save(path)
    return path


def main() -> int:
    os.makedirs(OUT_DIR, exist_ok=True)
    _enable_dpi_awareness()  # 与正式入口保持一致，保证坐标与截图在同一像素空间
    root = tk.Tk()
    _apply_scaling(root)
    app = CalculatorApp(root)
    root.lift()
    root.attributes("-topmost", True)
    root.update()

    callback_errors: list[str] = []
    root.report_callback_exception = lambda exc, val, tb: callback_errors.append(
        "".join(traceback.format_exception(exc, val, tb))
    )

    # 1. 键盘区是 7 行 5 列
    check("keypad rows", len(app.pad.grid_slaves()), 35)

    # 2. 分数键：直接输入分数，结果自动计算
    app._on_action("fraction")
    type_key(app, "1")
    press_key(app, "Down")
    type_key(app, "2")
    check("fraction document", app.session.document.to_expression(), "(1÷2)")
    check("fraction result", app.session.result_text, "1/2")
    check("fraction drawn", canvas_texts(app.input_canvas), ["1", "2"])

    # 3. 幂键：光标前的数字作为底数
    app._on_action("clear")
    type_key(app, "2")
    app._on_action("power")
    type_text(app, "10")
    check("power result", app.session.result_text, "1024")

    # 4. 幂结果超过十万：保留原表达式
    app._on_action("clear")
    type_key(app, "2")
    app._on_action("power")
    type_text(app, "20")
    check("large power kept", app.session.result_text, "(2)^(20)")

    # 5. 根号键
    app._on_action("clear")
    type_key(app, "4")
    app._on_action("sqrt")
    check("sqrt evaluates", app.session.result_text, "2")
    app._on_action("clear")
    type_key(app, "2")
    app._on_action("sqrt")
    check("sqrt kept", app.session.result_text, "(2)^(1/2)")
    sqrt_shot = screenshot(root, "sqrt.png")

    # 6. log 键：先底数后真值
    app._on_action("clear")
    app._on_action("log")
    type_key(app, "2")
    press_key(app, "Down")
    type_key(app, "8")
    check("log result", app.session.result_text, "3")
    log_shot = screenshot(root, "log.png")

    # 7. log 化不成有理数时输出 ln 形式
    app._on_action("clear")
    app._on_action("log")
    type_key(app, "2")
    press_key(app, "Down")
    type_key(app, "3")
    check("log ln form", app.session.result_text, "(ln(3)÷ln(2))")

    # 8. log2 键与 ln 键
    app._on_action("clear")
    app._on_action("log2")
    type_key(app, "8")
    check("log2 result", app.session.result_text, "3")
    app._on_action("clear")
    app._on_action("ln")
    type_key(app, "1")
    check("ln result", app.session.result_text, "0")

    # 9. a^(log_a c) → c
    app._on_action("clear")
    type_key(app, "2")
    app._on_action("power")
    app._on_action("log")
    type_key(app, "2")
    press_key(app, "Down")
    type_key(app, "8")
    check("power of log", app.session.result_text, "8")

    # 10. 不改写用户表达式
    app._on_action("clear")
    for char in "3*2":
        type_key(app, char, "asterisk" if char == "*" else None)
    check("auto result", app.session.result_text, "6")
    press_key(app, "Return")
    type_key(app, "-", "minus")
    type_key(app, "5")
    check("expression not rewritten", app.session.document.to_expression(), "3×2−5")
    check("result follows", app.session.result_text, "1")

    # 11. 暂未开发的键位给出提示
    app._on_action("clear")
    app._on_action("call:sin")
    type_key(app, "1")
    check("sin pending", app.session.error, "暂不支持 sin")
    app._on_action("clear")
    app._on_action("insert:i")
    check("i pending", app.session.error, "暂不支持虚数 i")

    # 12. 键盘区稳定性：历史面板、长算式、长结果都不得改变主窗口与键盘 UI
    app._on_action("clear")
    base_size = (root.winfo_width(), root.winfo_height())
    base_keypad = keypad_signature(app)

    app._toggle_history()
    root.update()
    check("main window size after history", (root.winfo_width(), root.winfo_height()), base_size)
    check("keypad unchanged after history", keypad_signature(app), base_keypad)

    for _ in range(60):
        app._on_action("insert:9")
    root.update()
    check("main window size after long input", (root.winfo_width(), root.winfo_height()), base_size)
    check("keypad unchanged after long input", keypad_signature(app), base_keypad)

    # 13. 历史面板：独立窗口、位于主窗口旁边、点击可还原结构
    app._on_action("clear")
    app._on_action("log")
    type_key(app, "2")
    press_key(app, "Down")
    type_key(app, "8")
    app._on_action("evaluate")
    root.update()
    main_shot = screenshot(root, "main.png")

    panel = app.history_panel
    check("panel is separate window", panel.window is not root, True)
    panel_left = panel.window.winfo_rootx()
    panel_right = panel_left + panel.window.winfo_width()
    main_left = root.winfo_rootx()
    main_right = main_left + root.winfo_width()
    check("panel beside main window", panel_right <= main_left or panel_left >= main_right, True)
    check("panel height matches main", panel.window.winfo_height(), root.winfo_height())
    history_shot = screenshot(panel.window, "history.png")

    labels = [child for child in panel.items.winfo_children() if child.cget("text")]
    labels[0].event_generate("<Button-1>")
    root.update()
    check("history restores log", app.session.document.to_expression(), "log(2;8)")
    check("history restores result", app.session.result_text, "3")

    app._toggle_history()
    root.update()
    check("panel hidden on second toggle", panel.visible, False)
    app._toggle_history()
    root.update()
    check("panel visible again", panel.visible, True)
    check("keypad unchanged after toggles", keypad_signature(app), base_keypad)

    # 14. 下划线键输入分数；隐式乘号
    app._on_action("clear")
    press_key(app, "underscore")
    check("underscore inserts fraction", len(app.session.document.root.items), 1)
    type_key(app, "1")
    press_key(app, "Down")
    type_key(app, "2")
    press_key(app, "Down")
    type_key(app, "3")
    check("fraction times number", app.session.result_text, "3/2")

    # 15. 全角符号自动转半角
    app._on_action("clear")
    for char, keysym in [("1", "1"), ("。", "period"), ("5", "5"), ("（", "parenleft"),
                         ("1", "1"), ("，", "comma"), ("2", "2"), ("）", "parenright"),
                         ("！", "exclam")]:
        app._on_key_press(SimpleNamespace(char=char, state=0, keysym=keysym))
    root.update()
    check("fullwidth converted", app.session.document.to_expression(), "1.5(1,2)!")
    check("pending symbol error", app.session.error, "暂不支持逗号")

    failed = [c for c in checks if not c[1]]
    report = {
        "total": len(checks),
        "failed": [{"name": n, "detail": d} for n, ok, d in failed],
        "screenshots": [sqrt_shot, log_shot, main_shot, history_shot],
        "geometry": {
            "main": root.winfo_geometry(),
            "panel": panel.window.winfo_geometry(),
        },
        "history_items": [f"{e.expression} = {e.result}" for e in app.session.history],
        "callback_errors": callback_errors,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    root.destroy()
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
