"""计算器界面层（tkinter，仿 Windows 计算器布局）。

本模块只负责显示与输入事件转发：
  * 把键盘、鼠标、粘贴的输入交给 calc_core.CalculatorSession；
  * 把会话状态渲染到输入框、结果栏与历史记录。

这里不包含任何求值或算式编辑规则，更换界面不会影响计算模块。
"""

from __future__ import annotations

import os
import sys
import tkinter as tk
from fractions import Fraction

from calc_core import CalculatorSession, decimal_info, format_exact
from calc_core.tokenizer import ALLOWED_CHARS, CHAR_ALIASES

# ---------------------------------------------------------------- 外观常量

BG = "#F3F3F3"
DISPLAY_BG = "#FFFFFF"
BORDER = "#E3E3E3"
TEXT = "#1B1B1B"
SUBTLE_TEXT = "#6E6E6E"
ERROR_TEXT = "#C42B1C"

NUMBER_BG, NUMBER_HOVER, NUMBER_ACTIVE = "#FFFFFF", "#F7F7F7", "#E9E9E9"
FUNCTION_BG, FUNCTION_HOVER, FUNCTION_ACTIVE = "#F6F6F6", "#ECECEC", "#E0E0E0"
ACCENT, ACCENT_HOVER, ACCENT_ACTIVE = "#0067C0", "#005BA8", "#004E92"
HISTORY_HOVER = "#F0F6FC"

FONT_TITLE = ("Segoe UI", 13, "bold")
FONT_DISPLAY = ("Segoe UI", 26)
FONT_RESULT = ("Segoe UI", 15)
FONT_APPROX = ("Segoe UI", 11)
FONT_BUTTON = ("Segoe UI", 14)
FONT_HISTORY = ("Segoe UI", 11)

#: 键盘区布局：(文字, 动作, 样式, 占用列数)
KEYPAD = [
    [("CE", "clear_entry", "function", 1), ("C", "clear", "function", 1),
     ("⌫", "backspace", "function", 1), ("÷", "insert:÷", "operator", 1)],
    [("7", "insert:7", "number", 1), ("8", "insert:8", "number", 1),
     ("9", "insert:9", "number", 1), ("×", "insert:×", "operator", 1)],
    [("4", "insert:4", "number", 1), ("5", "insert:5", "number", 1),
     ("6", "insert:6", "number", 1), ("−", "insert:−", "operator", 1)],
    [("1", "insert:1", "number", 1), ("2", "insert:2", "number", 1),
     ("3", "insert:3", "number", 1), ("+", "insert:+", "operator", 1)],
    [("(", "insert:(", "number", 1), (")", "insert:)", "number", 1),
     ("±", "toggle_sign", "number", 1), (".", "insert:.", "number", 1)],
    [("0", "insert:0", "number", 2), ("=", "evaluate", "accent", 2)],
]

_STYLES = {
    "number": (NUMBER_BG, NUMBER_HOVER, NUMBER_ACTIVE, TEXT),
    "operator": (FUNCTION_BG, FUNCTION_HOVER, FUNCTION_ACTIVE, TEXT),
    "function": (FUNCTION_BG, FUNCTION_HOVER, FUNCTION_ACTIVE, TEXT),
    "accent": (ACCENT, ACCENT_HOVER, ACCENT_ACTIVE, "#FFFFFF"),
}

#: 按键名（keysym）-> 算式字符。输入法或键盘布局可能改变 event.char，
#: 因此同时按按键名识别，保证物理按键始终可用。
KEYSYM_ALIASES = {
    "slash": "÷",
    "asterisk": "×",
    "minus": "−",
    "plus": "+",
    "parenleft": "(",
    "parenright": ")",
    "period": ".",
    "KP_Divide": "÷",
    "KP_Multiply": "×",
    "KP_Subtract": "−",
    "KP_Add": "+",
    "KP_Decimal": ".",
}
for _digit in range(10):
    KEYSYM_ALIASES[str(_digit)] = str(_digit)
    KEYSYM_ALIASES[f"KP_{_digit}"] = str(_digit)

_CONTROL_MASK = 0x0004  # Ctrl
_ALT_MASK = 0x0008  # Alt


def _resource_path(relative: str) -> str:
    """定位随程序打包的资源文件（兼容 PyInstaller 单文件模式）。"""
    base = getattr(
        sys,
        "_MEIPASS",
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
    )
    return os.path.join(base, relative)


def _enable_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    try:
        import ctypes

        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def _apply_scaling(root: tk.Tk) -> None:
    """按屏幕实际 DPI 缩放界面，避免高分屏下字体过小。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        user32 = ctypes.windll.user32
        hdc = user32.GetDC(0)
        try:
            dpi = ctypes.windll.gdi32.GetDeviceCaps(hdc, 88)  # LOGPIXELSX
        finally:
            user32.ReleaseDC(0, hdc)
        if dpi and dpi > 0:
            root.tk.call("tk", "scaling", dpi / 72.0)
    except Exception:
        pass


class CalculatorApp:
    """计算器主窗口。"""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.session = CalculatorSession()
        self._history_visible = False
        self._build()
        self._refresh_history()
        self._render()

    # ---------------------------------------------------------------- 界面搭建

    def _build(self) -> None:
        root = self.root
        root.title("计算器")
        root.configure(bg=BG)
        root.minsize(340, 520)
        try:
            root.iconbitmap(_resource_path(os.path.join("assets", "calculator.ico")))
        except Exception:
            pass

        header = tk.Frame(root, bg=BG)
        header.pack(fill="x", padx=14, pady=(12, 4))
        tk.Label(
            header, text="标准", bg=BG, fg=TEXT, font=FONT_TITLE, anchor="w"
        ).pack(side="left")
        self.history_button = tk.Button(
            header, text="历史记录", font=FONT_APPROX, bd=0, relief="flat",
            bg=BG, fg=TEXT, activebackground=BG, activeforeground=TEXT,
            highlightthickness=0, takefocus=False, cursor="hand2",
            command=self._toggle_history,
        )
        self.history_button.pack(side="right")

        display = tk.Frame(
            root, bg=DISPLAY_BG, highlightthickness=1, highlightbackground=BORDER
        )
        display.pack(fill="x", padx=12, pady=4)
        self.entry = tk.Entry(
            display, font=FONT_DISPLAY, justify="right", bd=0, relief="flat",
            bg=DISPLAY_BG, fg=TEXT, insertbackground=TEXT, highlightthickness=0,
        )
        self.entry.pack(fill="x", padx=12, pady=(14, 0))

        result_row = tk.Frame(display, bg=DISPLAY_BG)
        result_row.pack(fill="x", padx=12, pady=(2, 12))
        self.approx_label = tk.Label(
            result_row, text="", bg=DISPLAY_BG, fg=SUBTLE_TEXT, font=FONT_APPROX,
            anchor="e",
        )
        self.approx_label.pack(side="right", padx=(8, 0))
        self.result_label = tk.Label(
            result_row, text="", bg=DISPLAY_BG, fg=TEXT, font=FONT_RESULT, anchor="e"
        )
        self.result_label.pack(side="right")

        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", expand=True, padx=8, pady=(4, 10))
        self.pad = tk.Frame(body, bg=BG)
        self.pad.pack(side="left", fill="both", expand=True)
        self._build_keypad()

        self.history_frame = tk.Frame(
            body, bg=DISPLAY_BG, width=230, highlightthickness=1,
            highlightbackground=BORDER,
        )
        self.history_frame.pack_propagate(False)
        self._build_history()

        self._bind_events()

    def _build_keypad(self) -> None:
        for column in range(4):
            self.pad.grid_columnconfigure(column, weight=1, uniform="key")
        for row in range(len(KEYPAD)):
            self.pad.grid_rowconfigure(row, weight=1, uniform="key")

        for row, buttons in enumerate(KEYPAD):
            column = 0
            for text, action, kind, span in buttons:
                self._make_button(self.pad, text, action, kind, row, column, span)
                column += span

    def _make_button(self, parent, text, action, kind, row, column, span) -> None:
        bg, hover, active, fg = _STYLES[kind]
        button = tk.Button(
            parent, text=text, font=FONT_BUTTON, bd=0, relief="flat",
            bg=bg, fg=fg, activebackground=active, activeforeground=fg,
            highlightthickness=0, takefocus=False, cursor="hand2",
            command=lambda a=action: self._on_action(a),
        )
        button.grid(
            row=row, column=column, columnspan=span, sticky="nsew", padx=2, pady=2
        )
        button.bind("<Enter>", lambda _e, b=button, c=hover: b.configure(bg=c))
        button.bind("<Leave>", lambda _e, b=button, c=bg: b.configure(bg=c))

    def _build_history(self) -> None:
        frame = self.history_frame
        top = tk.Frame(frame, bg=DISPLAY_BG)
        top.pack(fill="x", padx=10, pady=(10, 6))
        tk.Label(
            top, text="历史记录", bg=DISPLAY_BG, fg=TEXT, font=FONT_APPROX, anchor="w"
        ).pack(side="left")
        tk.Button(
            top, text="清空", font=FONT_APPROX, bd=0, relief="flat", bg=DISPLAY_BG,
            fg=SUBTLE_TEXT, activebackground=DISPLAY_BG, activeforeground=TEXT,
            highlightthickness=0, takefocus=False, cursor="hand2",
            command=self._on_clear_history,
        ).pack(side="right")

        list_frame = tk.Frame(frame, bg=DISPLAY_BG)
        list_frame.pack(fill="both", expand=True, padx=(10, 0), pady=(0, 10))
        self.history_canvas = tk.Canvas(
            list_frame, bg=DISPLAY_BG, bd=0, highlightthickness=0,
        )
        self.history_canvas.pack(side="left", fill="both", expand=True)
        scrollbar = tk.Scrollbar(
            list_frame, orient="vertical", command=self.history_canvas.yview,
            bd=0, relief="flat", highlightthickness=0, width=10,
        )
        scrollbar.pack(side="right", fill="y")
        self.history_canvas.configure(yscrollcommand=scrollbar.set)

        self.history_items = tk.Frame(self.history_canvas, bg=DISPLAY_BG)
        self._history_window = self.history_canvas.create_window(
            (0, 0), window=self.history_items, anchor="nw"
        )
        self.history_items.bind(
            "<Configure>",
            lambda _e: self.history_canvas.configure(
                scrollregion=self.history_canvas.bbox("all")
            ),
        )
        self.history_canvas.bind(
            "<Configure>",
            lambda event: self.history_canvas.itemconfigure(
                self._history_window, width=event.width
            ),
        )
        self.history_canvas.bind("<MouseWheel>", self._on_history_wheel)

    def _bind_events(self) -> None:
        entry = self.entry
        entry.bind("<KeyPress>", self._on_key_press)
        entry.bind("<KeyRelease>", self._on_key_release)
        entry.bind("<<Paste>>", self._on_paste)
        entry.bind("<ButtonRelease>", self._on_pointer)
        entry.focus_set()

        self.root.bind("<Return>", self._on_return)
        self.root.bind("<KP_Enter>", self._on_return)
        self.root.bind("<Escape>", self._on_escape)

    # ---------------------------------------------------------------- 事件处理

    def _on_key_press(self, event):
        if event.state & (_CONTROL_MASK | _ALT_MASK):
            return None  # 复制、粘贴、全选等交给系统默认行为
        char = event.char
        if char and (char in ALLOWED_CHARS or char in CHAR_ALIASES):
            text = char
        else:
            text = KEYSYM_ALIASES.get(event.keysym)  # 字符被输入法改写时按按键名兜底
        if text is not None:
            self._sync_from_widget()
            self.session.insert(text)
            self._render()
            return "break"
        if char and char.isprintable() and char not in (" ", "\t"):
            return "break"  # 屏蔽字母等无效输入
        return None

    def _on_key_release(self, _event):
        # 等默认编辑行为（退格、方向键等）生效后再同步
        self.root.after_idle(self._sync_from_widget)
        return None

    def _on_pointer(self, _event):
        self.root.after_idle(self._sync_from_widget)
        return None

    def _on_paste(self, _event):
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            return "break"
        self._sync_from_widget()
        self.session.insert(text)  # 会话内部会清洗非法字符
        self._render()
        return "break"

    def _on_return(self, _event):
        self._evaluate()
        return "break"

    def _on_escape(self, _event):
        self._sync_from_widget()
        self.session.clear()
        self._render()
        return "break"

    def _on_action(self, action: str) -> None:
        self._sync_from_widget()
        if action.startswith("insert:"):
            self.session.insert(action.split(":", 1)[1])
        elif action == "backspace":
            self.session.backspace()
        elif action == "clear":
            self.session.clear()
        elif action == "clear_entry":
            self.session.clear_entry()
        elif action == "toggle_sign":
            self.session.toggle_sign()
        elif action == "evaluate":
            self.session.evaluate()
            self._refresh_history()
        self._render()

    def _evaluate(self) -> None:
        self._sync_from_widget()
        self.session.evaluate()
        self._refresh_history()
        self._render()

    def _on_history_click(self, index: int) -> None:
        """点击某条历史记录：把算式放回输入框继续编辑。"""
        self.session.load_history(index)
        self._render()

    def _on_history_wheel(self, event) -> None:
        self.history_canvas.yview_scroll(-int(event.delta / 120), "units")

    def _on_clear_history(self) -> None:
        self.session.clear_history()
        self._refresh_history()
        self.entry.focus_set()

    def _toggle_history(self) -> None:
        if self._history_visible:
            self.history_frame.pack_forget()
        else:
            self.history_frame.pack(side="right", fill="y", padx=(6, 0))
            self._refresh_history()
        self._history_visible = not self._history_visible
        self.entry.focus_set()

    # ---------------------------------------------------------------- 渲染

    def _sync_from_widget(self) -> None:
        """把输入框的实际内容、光标与选区同步给会话。"""
        text = self.entry.get()
        caret = self.entry.index("insert")
        try:
            selection = (self.entry.index("sel.first"), self.entry.index("sel.last"))
        except tk.TclError:
            selection = (caret, caret)
        self.session.sync(text, caret, selection)
        if self.session.expression != text:
            self._render()  # 输入框里有非法字符时，用清洗后的内容重写
        else:
            self._update_labels()

    def _render(self) -> None:
        expression = self.session.expression
        if self.entry.get() != expression:
            self.entry.delete(0, "end")
            self.entry.insert(0, expression)
        self.entry.icursor(self.session.caret)
        lo, hi = self.session.selection
        if lo != hi:
            self.entry.selection_range(lo, hi)
        else:
            self.entry.selection_clear()
        self._update_labels()
        self.entry.focus_set()

    def _update_labels(self) -> None:
        if self.session.error:
            self.result_label.configure(text=self.session.error, fg=ERROR_TEXT)
            self.approx_label.configure(text="")
            return

        value = self._preview_value()
        if value is None:
            self.result_label.configure(text="", fg=TEXT)
            self.approx_label.configure(text="")
            return

        self.result_label.configure(text="= " + format_exact(value), fg=TEXT)
        info = decimal_info(value)
        if info is None:
            self.approx_label.configure(text="")
        else:
            text, exact = info
            self.approx_label.configure(text=text if exact else "≈ " + text)

    def _preview_value(self) -> Fraction | None:
        """只有算式里出现运算符或括号时才显示即时结果，避免单个数字下方重复显示。"""
        expression = self.session.expression
        if not any(ch in "+−×÷(" for ch in expression[1:]):
            return None
        return self.session.preview()

    def _refresh_history(self) -> None:
        for child in self.history_items.winfo_children():
            child.destroy()

        if not self.session.history:
            tk.Label(
                self.history_items, text="暂无历史记录", bg=DISPLAY_BG,
                fg=SUBTLE_TEXT, font=FONT_HISTORY, anchor="e", padx=8, pady=6,
            ).pack(fill="x")
            return

        for index, entry in enumerate(self.session.history):
            label = tk.Label(
                self.history_items, text=f"{entry.expression} = {entry.result}",
                bg=DISPLAY_BG, fg=TEXT, font=FONT_HISTORY, anchor="e",
                justify="right", padx=8, pady=6, cursor="hand2",
            )
            label.pack(fill="x")
            label.bind("<Button-1>", lambda _e, i=index: self._on_history_click(i))
            label.bind("<Enter>", lambda _e, l=label: l.configure(bg=HISTORY_HOVER))
            label.bind("<Leave>", lambda _e, l=label: l.configure(bg=DISPLAY_BG))


def run() -> None:
    _enable_dpi_awareness()
    root = tk.Tk()
    _apply_scaling(root)
    CalculatorApp(root)
    root.mainloop()
