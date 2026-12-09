"""界面冒烟测试：用真实的键盘/鼠标事件驱动界面，并截图。

运行方式：python tests/ui_smoke.py
"""

from __future__ import annotations

import json
import os
import sys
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


def type_key(app: CalculatorApp, char: str, keysym: str | None = None) -> None:
    # Tk 由 keysym 推导 event.char，不支持直接指定 char
    app.entry.event_generate("<KeyPress>", keysym=keysym or char)
    app.entry.event_generate("<KeyRelease>", keysym=keysym or char)
    app.root.update()


def press_return(app: CalculatorApp) -> None:
    app.entry.event_generate("<KeyPress-Return>")
    app.root.update()


def click(app: CalculatorApp, x: int) -> None:
    app.entry.event_generate("<Button-1>", x=x, y=10)
    app.entry.event_generate("<ButtonRelease-1>", x=x, y=10)
    app.root.update()


def screenshot(root: tk.Tk, name: str) -> str:
    import time

    from PIL import ImageGrab

    # 等窗口尺寸稳定后再截图
    for _ in range(5):
        root.update_idletasks()
        root.update()
        time.sleep(0.15)
    x, y = root.winfo_rootx(), root.winfo_rooty()
    width, height = root.winfo_width(), root.winfo_height()
    path = os.path.join(OUT_DIR, name)
    ImageGrab.grab(bbox=(x, y, x + width, y + height)).save(path)
    return path


def main() -> int:
    os.makedirs(OUT_DIR, exist_ok=True)
    _enable_dpi_awareness()  # 与正式入口保持一致，保证坐标与截图在同一像素空间
    root = tk.Tk()
    _apply_scaling(root)
    app = CalculatorApp(root)

    callback_errors: list[str] = []
    root.report_callback_exception = lambda exc, val, tb: callback_errors.append(
        "".join(traceback.format_exception(exc, val, tb))
    )
    root.lift()
    root.attributes("-topmost", True)
    root.update()

    # 1. 键盘输入 1/3，实时结果显示精确分数
    type_key(app, "1")
    type_key(app, "/", "slash")
    type_key(app, "3")
    check("expression after typing", app.entry.get(), "1÷3")
    check("live preview", app.result_label.cget("text"), "= 1/3")
    check("live approx", app.approx_label.cget("text"), "≈ 0.333333333333")

    # 2. 回车求值：结果保持 1/3，算式仍可编辑
    press_return(app)
    check("result after =", app.session.result_text, "1/3")
    check("expression kept", app.entry.get(), "1÷3")

    # 3. “=” 之后用精确结果继续计算
    type_key(app, "+")
    type_key(app, "1")
    type_key(app, "/", "slash")
    type_key(app, "3")
    press_return(app)
    check("chained exact result", app.session.result_text, "2/3")

    # 4. “=” 之后输入数字：开始新的计算
    type_key(app, "7")
    check("digit after =", app.entry.get(), "7")

    # 5. 鼠标点击定位光标 + 键盘修改已有算式
    type_key(app, "8")
    type_key(app, "+")
    type_key(app, "9")
    check("before click", app.entry.get(), "78+9")
    click(app, 12)
    caret_after_click = app.entry.index("insert")
    type_key(app, "5")
    check("caret moved by click", caret_after_click <= 2, True)
    check("edited by mouse+keyboard", app.entry.get(), app.session.expression)
    check("edit inserted at caret", app.session.caret, caret_after_click + 1)

    # 6. 键盘退格（走系统默认编辑行为）
    before = app.entry.get()
    app.entry.event_generate("<KeyPress-BackSpace>")
    app.entry.event_generate("<KeyRelease-BackSpace>")
    app.root.update()
    check("backspace synced", app.session.expression, app.entry.get())
    check("backspace removed char", len(app.entry.get()), len(before) - 1)

    # 7. 按钮：清除、括号、±
    app._on_action("clear")
    check("clear button", app.entry.get(), "")
    app._on_action("insert:(")
    app._on_action("insert:1")
    app._on_action("insert:+")
    app._on_action("insert:2")
    app._on_action("insert:)")
    app._on_action("insert:×")
    app._on_action("insert:3")
    app._on_action("evaluate")
    check("parentheses via buttons", app.session.result_text, "9")

    app._on_action("clear")
    app._on_action("insert:5")
    app._on_action("toggle_sign")
    check("toggle sign button", app.entry.get(), "−5")

    # 8. 除以零的错误提示
    app._on_action("clear")
    app._on_action("insert:5")
    app._on_action("insert:÷")
    app._on_action("insert:0")
    app._on_action("evaluate")
    check("divide by zero message", app.result_label.cget("text"), "除数不能为零")

    # 9. 复位到好看的状态并截图
    app._on_action("clear")
    for action in ["insert:1", "insert:÷", "insert:3", "insert:+", "insert:1", "insert:÷", "insert:3"]:
        app._on_action(action)
    app._on_action("evaluate")
    root.update()
    main_shot = screenshot(root, "main.png")

    app._toggle_history()
    root.update()
    history_shot = screenshot(root, "history.png")
    panel = app.history_frame
    zoom = os.path.join(OUT_DIR, "history_list.png")
    crop = Image.open(history_shot)
    origin_x, origin_y = root.winfo_rootx(), root.winfo_rooty()
    left = panel.winfo_rootx() - origin_x
    top = panel.winfo_rooty() - origin_y
    crop = crop.crop((left, top, left + panel.winfo_width(), top + panel.winfo_height()))
    crop.resize((crop.width * 2, crop.height * 2)).save(zoom)

    # 10. 点击历史记录：算式回到输入框并可继续编辑
    labels = [child for child in app.history_items.winfo_children() if child.cget("text")]
    labels[1].event_generate("<Button-1>")
    root.update()
    check("history click loads expression", app.entry.get(), "(1+2)×3")
    type_key(app, "+")
    type_key(app, "1")
    press_return(app)
    check("history expression editable", app.session.result_text, "10")

    # 11. 输入法改写字符时，按按键名兜底识别
    app._on_action("clear")
    for char in "12":
        type_key(app, char)
    app._on_key_press(SimpleNamespace(char="、", state=0, keysym="slash"))
    root.update()
    check("keysym fallback for slash", app.entry.get(), "12÷")

    # 12. 方向键移动光标后继续输入
    app._on_action("clear")
    for char in "12+34":
        type_key(app, char)
    for _ in range(2):
        app.entry.event_generate("<KeyPress-Left>")
        app.entry.event_generate("<KeyRelease-Left>")
    root.update()
    type_key(app, "9")
    check("arrow key editing", app.entry.get(), "12+934")

    failed = [c for c in checks if not c[1]]
    report = {
        "total": len(checks),
        "failed": [{"name": n, "detail": d} for n, ok, d in failed],
        "screenshots": [main_shot, history_shot, zoom],
        "geometry": {
            "window": root.winfo_geometry(),
            "rootx": root.winfo_rootx(),
            "rooty": root.winfo_rooty(),
            "screen": [root.winfo_screenwidth(), root.winfo_screenheight()],
            "scaling": float(root.tk.call("tk", "scaling")),
        },
        "history_items": [f"{e.expression} = {e.result}" for e in app.session.history],
        "callback_errors": callback_errors,
        "focus": str(root.focus_get()),
        "entry_bindings": bool(app.entry.bind("<KeyPress>")),
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    root.destroy()
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
