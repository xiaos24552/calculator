"""计算器界面层（tkinter，仿 Windows 计算器布局）。

本模块只负责显示与输入事件转发：
  * 把键盘、鼠标、粘贴的输入交给 calc_core.CalculatorSession；
  * 把可编辑文档与自动计算结果用数学排版（ui.mathview）画到显示区。

这里不包含任何求值或算式编辑规则，更换界面不会影响计算模块。

显示区只有两行：
  * 输入行：可直接输入分数、幂、对数、根号的可编辑算式；
  * 结果行：自动计算并化简后的结果（有理数或符号表达式）。

布局约束：
  * 主窗口尺寸固定，键盘区由按钮自身尺寸决定；
  * 两行都是固定尺寸的画布，排版放不下时自动缩小字号，不会撑大窗口；
  * 历史记录是贴在主窗口右侧的独立窗口，打开或关闭都不影响主窗口与键盘区。
"""

from __future__ import annotations

import os
import sys
import tkinter as tk
from tkinter import font as tkfont

from calc_core import CalculatorSession, Number, decimal_info
from calc_core.tokenizer import ALLOWED_CHARS, CHAR_ALIASES

from .mathview import EditorView, MathView, TextBox, build_box, result_box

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

FONT_FAMILY = "Segoe UI"
FONT_TITLE = (FONT_FAMILY, 13, "bold")
FONT_APPROX = (FONT_FAMILY, 11)
FONT_BUTTON = (FONT_FAMILY, 13)
FONT_HISTORY = (FONT_FAMILY, 11)

#: 输入行与结果行的排版字号，以及画布高度（以行高为单位，已含上下标预留空间）
INPUT_SIZE = 18
RESULT_SIZE = 18
INPUT_HEIGHT_LINES = 4.6
RESULT_HEIGHT_LINES = 3.2

#: 历史面板与主窗口的间距，以及面板宽度（按字符宽度换算）
PANEL_GAP = 8
PANEL_CHARS = 26
#: 键盘区每列最小宽度、每行最小高度（按按钮字体换算，单位为字符宽度/行高）
KEYPAD_MIN_COLUMNS = 7
KEYPAD_MIN_ROWS = 2.2

#: 键盘区布局：7 行 5 列，(文字, 动作, 样式, 占用列数)
KEYPAD = [
    [("C", "clear", "function", 1), ("回车", "evaluate", "function", 1),
     ("←", "left", "function", 1), ("→", "right", "function", 1),
     ("删除", "backspace", "function", 1)],
    [("log_a b", "log", "function", 1), ("a^b", "power", "function", 1),
     ("√", "sqrt", "function", 1), ("分数", "fraction", "function", 1),
     ("÷", "insert:÷", "operator", 1)],
    [("π", "insert:π", "number", 1), ("7", "insert:7", "number", 1),
     ("8", "insert:8", "number", 1), ("9", "insert:9", "number", 1),
     ("×", "insert:×", "operator", 1)],
    [("e", "insert:e", "number", 1), ("4", "insert:4", "number", 1),
     ("5", "insert:5", "number", 1), ("6", "insert:6", "number", 1),
     ("−", "insert:−", "operator", 1)],
    [("i", "insert:i", "number", 1), ("1", "insert:1", "number", 1),
     ("2", "insert:2", "number", 1), ("3", "insert:3", "number", 1),
     ("+", "insert:+", "operator", 1)],
    [("（", "insert:(", "number", 1), ("）", "insert:)", "number", 1),
     ("0", "insert:0", "number", 1), (".", "insert:.", "number", 1),
     ("=", "evaluate", "accent", 1)],
    [("log2", "log2", "function", 1), ("ln", "ln", "function", 1),
     ("sin", "call:sin", "function", 1), ("cos", "call:cos", "function", 1),
     ("tan", "call:tan", "function", 1)],
]

_STYLES = {
    "number": (NUMBER_BG, NUMBER_HOVER, NUMBER_ACTIVE, TEXT),
    "operator": (FUNCTION_BG, FUNCTION_HOVER, FUNCTION_ACTIVE, TEXT),
    "function": (FUNCTION_BG, FUNCTION_HOVER, FUNCTION_ACTIVE, TEXT),
    "accent": (ACCENT, ACCENT_HOVER, ACCENT_ACTIVE, "#FFFFFF"),
}

#: 按键名（keysym）-> 编辑动作。方向键在分子、分母、底数、指数之间移动光标。
KEY_ACTIONS = {
    "Left": "left",
    "Right": "right",
    "Up": "up",
    "Down": "down",
    "Home": "home",
    "End": "end",
    "BackSpace": "backspace",
    "Delete": "delete",
    "Escape": "clear",
    "Return": "evaluate",
    "KP_Enter": "evaluate",
    "underscore": "fraction",  # 下划线键与分数键等效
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
# 注意：部分输入法/键盘布局会让每个按键都带上 Alt 状态位，
# 因此按键处理不能依赖 Alt 位判断组合键。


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
        self._fonts: dict[tuple[int, str], tkfont.Font] = {}
        self.history_panel: HistoryPanel | None = None
        self._last_root_pos: tuple[int, int] | None = None
        self._build()
        self._render()

    # ---------------------------------------------------------------- 字体

    def font(self, size: int, weight: str = "normal") -> tkfont.Font:
        """按字号取字体对象（带缓存），用于换算与 DPI 相关的尺寸。"""
        key = (size, weight)
        if key not in self._fonts:
            self._fonts[key] = tkfont.Font(
                root=self.root, family=FONT_FAMILY, size=size, weight=weight
            )
        return self._fonts[key]

    def _canvas_height(self, size: int, lines: float) -> int:
        """按字号换算画布高度（随 DPI 缩放）。"""
        return int(self.font(size).metrics("linespace") * lines)

    # ---------------------------------------------------------------- 界面搭建

    def _build(self) -> None:
        root = self.root
        root.title("计算器")
        root.configure(bg=BG)
        root.resizable(False, False)  # 键盘区尺寸固定，任何操作都不会改变它
        try:
            root.iconbitmap(_resource_path(os.path.join("assets", "calculator.ico")))
        except Exception:
            pass

        root.grid_columnconfigure(0, weight=1)
        root.grid_rowconfigure(2, weight=1)

        header = tk.Frame(root, bg=BG)
        header.grid(row=0, column=0, sticky="ew", padx=14, pady=(12, 4))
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

        # 显示区：自身请求宽度很小，窗口宽度完全由键盘区决定
        display = tk.Frame(
            root, bg=DISPLAY_BG, highlightthickness=1, highlightbackground=BORDER
        )
        display.grid(row=1, column=0, sticky="ew", padx=12, pady=4)

        # 第一行：输入行，可直接输入分数、幂、对数、根号
        self.input_canvas = tk.Canvas(
            display, bg=DISPLAY_BG, bd=0, highlightthickness=0, width=8,
            height=self._canvas_height(INPUT_SIZE, INPUT_HEIGHT_LINES),
            takefocus=True,
        )
        self.input_canvas.pack(fill="x", padx=12, pady=(12, 2))
        self.input_canvas.bind("<Configure>", lambda _e: self._draw_input())
        self.input_canvas.bind("<Button-1>", self._on_input_click)
        self.input_view = EditorView(self.input_canvas, FONT_FAMILY, INPUT_SIZE)

        # 键盘输入的落点：藏在输入行画布后面的输入框。
        # 输入法只对文本框生效，焦点停在画布上时按键会被输入法吞掉，
        # 所以键盘事件统一由这个输入框接收，再转成文档操作。
        self.sink = tk.Entry(
            display, width=1, bd=0, relief="flat", bg=DISPLAY_BG, fg=DISPLAY_BG,
            highlightthickness=0, insertwidth=0,
        )
        self.sink.place(x=0, y=0, width=8, height=8)
        self.sink.lower(self.input_canvas)  # 藏在画布后面，不遮挡任何内容

        # 第二行：结果行，自动计算并化简后的结果
        self.result_canvas = tk.Canvas(
            display, bg=DISPLAY_BG, bd=0, highlightthickness=0, width=8,
            height=self._canvas_height(RESULT_SIZE, RESULT_HEIGHT_LINES),
        )
        self.result_canvas.pack(fill="x", padx=12, pady=(2, 12))
        self.result_canvas.bind("<Configure>", lambda _e: self._draw_result())
        self.result_view = MathView(self.result_canvas, FONT_FAMILY, RESULT_SIZE)

        self.pad = tk.Frame(root, bg=BG)
        self.pad.grid(row=2, column=0, sticky="nsew", padx=8, pady=(4, 10))
        self._build_keypad()
        self._bind_events()

    def _build_keypad(self) -> None:
        # 键盘区决定主窗口尺寸：按按钮字体换算出每列、每行的最小尺寸，
        # 窗口大小因此固定，不随任何操作变化。
        button_font = self.font(FONT_BUTTON[1])
        min_width = int(button_font.measure("0") * KEYPAD_MIN_COLUMNS)
        min_height = int(button_font.metrics("linespace") * KEYPAD_MIN_ROWS)
        columns = max(sum(span for _text, _action, _kind, span in row) for row in KEYPAD)

        for column in range(columns):
            self.pad.grid_columnconfigure(
                column, weight=1, uniform="key", minsize=min_width
            )
        for row in range(len(KEYPAD)):
            self.pad.grid_rowconfigure(
                row, weight=1, uniform="key", minsize=min_height
            )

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

    def _bind_events(self) -> None:
        self.sink.bind("<KeyPress>", self._on_key_press)
        self.sink.bind("<<Paste>>", self._on_paste)
        self.root.bind("<Configure>", self._on_root_configure)
        self.sink.focus_set()

    # ---------------------------------------------------------------- 事件处理

    def _on_key_press(self, event):
        keysym = event.keysym
        if keysym in ("Tab", "ISO_Left_Tab"):
            return "break"  # 不让焦点离开键盘输入框
        # Ctrl+V 交给输入框自己的粘贴处理（下面的 <<Paste>> 绑定）
        if keysym in ("v", "V") and event.state & _CONTROL_MASK:
            return None
        action = KEY_ACTIONS.get(keysym)
        if action is not None:
            self._perform(action)
            return "break"
        char = event.char
        if char and (char in ALLOWED_CHARS or char in CHAR_ALIASES):
            text = char
        else:
            text = KEYSYM_ALIASES.get(keysym)  # 字符被输入法改写时按按键名兜底
        if text is None and char and char.isprintable():
            text = char  # 不拦截、不改写：原样进入算式，由自动计算给出提示
        if text is None:
            return "break"
        self.session.insert_text(text)
        self._render()
        return "break"

    def _on_paste(self, _event):
        try:
            text = self.root.clipboard_get()
        except tk.TclError:
            return "break"
        self.session.insert_text(text)  # 会话内部只做全角/别名归一化，不删字符
        self.sink.delete(0, "end")
        self._render()
        return "break"

    def _on_input_click(self, event) -> None:
        """点击输入行：把光标放到离点击位置最近的位置。"""
        hit = self.input_view.hit_test(event.x, event.y)
        if hit is not None:
            row, index = hit
            self.session.set_cursor(row, index)
            self._draw_input()
        self.sink.focus_set()

    def _on_action(self, action: str) -> None:
        if action.startswith("insert:"):
            self.session.insert_text(action.split(":", 1)[1])
            self._render()
            return
        if action.startswith("call:"):
            self.session.insert_call(action.split(":", 1)[1])
            self._render()
            return
        self._perform(action)

    def _perform(self, action: str) -> None:
        session = self.session
        if action == "fraction":
            session.insert_fraction()
        elif action == "power":
            session.insert_power()
        elif action == "sqrt":
            session.insert_sqrt()
        elif action == "log":
            session.insert_log()
        elif action == "log2":
            session.insert_log2()
        elif action == "ln":
            session.insert_call("ln")
        elif action == "evaluate":
            session.evaluate()
            self._refresh_history()
        elif action in ("left", "right", "up", "down", "home", "end"):
            session.move(action)
        elif action == "backspace":
            session.backspace()
        elif action == "delete":
            session.delete_forward()
        elif action == "clear":
            session.clear()
        elif action == "clear_entry":
            session.clear_entry()
        elif action == "toggle_sign":
            session.toggle_sign()
        self._render()

    # ---------------------------------------------------------------- 历史记录

    def _toggle_history(self) -> None:
        if self.history_panel is None:
            self.history_panel = HistoryPanel(self)
            self.history_panel.show()
        elif self.history_panel.visible:
            self.history_panel.hide()
        else:
            self.history_panel.show()
        self.sink.focus_set()

    def _refresh_history(self) -> None:
        if self.history_panel is not None:
            self.history_panel.refresh()

    def _on_history_click(self, index: int) -> None:
        """点击某条历史记录：把算式还原成文档继续编辑。"""
        self.session.load_history(index)
        self._render()

    def _on_clear_history(self) -> None:
        self.session.clear_history()
        self._refresh_history()
        self.sink.focus_set()

    def _on_root_configure(self, _event=None) -> None:
        """主窗口移动时，让历史面板跟随在右侧。"""
        if self.history_panel is None or not self.history_panel.visible:
            return
        position = (self.root.winfo_rootx(), self.root.winfo_rooty())
        if position != self._last_root_pos:
            self._last_root_pos = position
            self.history_panel.place()

    # ---------------------------------------------------------------- 渲染

    def _render(self) -> None:
        self.sink.delete(0, "end")  # 清掉输入框里可能残留的输入法组合串
        self._draw_all()
        self.root.after_idle(self._draw_all)  # 布局完成后按实际宽度重画
        self.sink.focus_set()

    def _draw_all(self) -> None:
        self._draw_input()
        self._draw_result()

    def _draw_input(self) -> None:
        """输入行：把可编辑文档画成分式、幂、对数、根号结构，并画出光标。"""
        self.input_view.render(self.session.document)

    def _draw_result(self) -> None:
        """结果行：有理数显示为最简分数，符号表达式按原结构显示。"""
        session = self.session
        if session.error:
            self.result_view.render(TextBox(session.error, color=ERROR_TEXT))
            return
        result = session.result
        if result is None:
            self.result_view.render(None)
            return
        if isinstance(result, Number):
            info = decimal_info(result.value)
            approx = None
            if info is not None:
                text, exact = info
                approx = text if exact else "≈ " + text
            self.result_view.render(result_box(result.value, approx, SUBTLE_TEXT))
            return
        self.result_view.render(build_box(result))


class HistoryPanel:
    """历史记录面板：独立窗口，贴在主窗口右侧。

    打开或关闭都不会改变主窗口尺寸与键盘区布局。
    """

    def __init__(self, app: CalculatorApp) -> None:
        self.app = app
        self.window = tk.Toplevel(app.root)
        self.window.title("历史记录")
        self.window.configure(bg=DISPLAY_BG)
        self.window.transient(app.root)  # 跟随主窗口，不单独占用任务栏
        self.window.protocol("WM_DELETE_WINDOW", self.hide)
        self._build()

    @property
    def visible(self) -> bool:
        return self.window.state() != "withdrawn"

    def show(self) -> None:
        self.window.deiconify()
        self.refresh()
        self.place()
        self.window.after_idle(self.place)  # 面板完成映射后再按实际边框偏移定位一次
        self.window.lift()

    def hide(self) -> None:
        self.window.withdraw()

    def place(self) -> None:
        """把面板贴到主窗口旁边：优先右侧，放不下则放左侧，始终不遮挡主窗口。"""
        root = self.app.root
        char_width = self.app.font(FONT_HISTORY[1]).measure("0")
        width = int(char_width * PANEL_CHARS) + 44
        height = root.winfo_height()
        main_x, main_y = root.winfo_rootx(), root.winfo_rooty()  # 主窗口客户区左上角
        main_width = root.winfo_width()
        screen_width = root.winfo_screenwidth()

        target_x = main_x + main_width + PANEL_GAP
        if target_x + width > screen_width:  # 右侧放不下：改放左侧
            left = main_x - PANEL_GAP - width
            target_x = left if left >= 0 else max(0, screen_width - width)
        target_y = main_y

        # geometry 的 +X+Y 定位的是窗口边框：先按目标设置，再按实际客户区位置修正一次
        self.window.geometry(f"{width}x{height}+{int(target_x)}+{int(target_y)}")
        self.window.update_idletasks()
        if not self.window.winfo_viewable():
            return  # 尚未映射，等 after_idle 的再次定位
        error_x = target_x - self.window.winfo_rootx()
        error_y = target_y - self.window.winfo_rooty()
        if error_x or error_y:
            self.window.geometry(
                f"+{int(target_x + error_x)}+{int(target_y + error_y)}"
            )
            self.window.update_idletasks()

    def refresh(self) -> None:
        for child in self.items.winfo_children():
            child.destroy()

        history = self.app.session.history
        if not history:
            tk.Label(
                self.items, text="暂无历史记录", bg=DISPLAY_BG, fg=SUBTLE_TEXT,
                font=FONT_HISTORY, anchor="e", padx=8, pady=6,
            ).pack(fill="x")
            return

        for index, entry in enumerate(history):
            label = tk.Label(
                self.items, text=f"{entry.expression} = {entry.result}",
                bg=DISPLAY_BG, fg=TEXT, font=FONT_HISTORY, anchor="e",
                justify="right", padx=8, pady=6, cursor="hand2",
            )
            label.pack(fill="x")
            label.bind("<Button-1>", lambda _e, i=index: self.app._on_history_click(i))
            label.bind("<Enter>", lambda _e, l=label: l.configure(bg=HISTORY_HOVER))
            label.bind("<Leave>", lambda _e, l=label: l.configure(bg=DISPLAY_BG))

    def _build(self) -> None:
        window = self.window
        top = tk.Frame(window, bg=DISPLAY_BG)
        top.pack(fill="x", padx=10, pady=(10, 6))
        tk.Label(
            top, text="历史记录", bg=DISPLAY_BG, fg=TEXT, font=FONT_HISTORY, anchor="w"
        ).pack(side="left")
        tk.Button(
            top, text="清空", font=FONT_HISTORY, bd=0, relief="flat", bg=DISPLAY_BG,
            fg=SUBTLE_TEXT, activebackground=DISPLAY_BG, activeforeground=TEXT,
            highlightthickness=0, takefocus=False, cursor="hand2",
            command=self.app._on_clear_history,
        ).pack(side="right")

        list_frame = tk.Frame(window, bg=DISPLAY_BG)
        list_frame.pack(fill="both", expand=True, padx=(10, 0), pady=(0, 10))
        self.canvas = tk.Canvas(
            list_frame, bg=DISPLAY_BG, bd=0, highlightthickness=0, width=8
        )
        self.canvas.pack(side="left", fill="both", expand=True)
        scrollbar = tk.Scrollbar(
            list_frame, orient="vertical", command=self.canvas.yview,
            bd=0, relief="flat", highlightthickness=0, width=10,
        )
        scrollbar.pack(side="right", fill="y")
        self.canvas.configure(yscrollcommand=scrollbar.set)

        self.items = tk.Frame(self.canvas, bg=DISPLAY_BG)
        self._items_window = self.canvas.create_window(
            (0, 0), window=self.items, anchor="nw"
        )
        self.items.bind(
            "<Configure>",
            lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas.bind(
            "<Configure>",
            lambda event: self.canvas.itemconfigure(
                self._items_window, width=event.width
            ),
        )
        self.canvas.bind("<MouseWheel>", self._on_wheel)

    def _on_wheel(self, event) -> None:
        self.canvas.yview_scroll(-int(event.delta / 120), "units")


def run() -> None:
    _enable_dpi_awareness()
    root = tk.Tk()
    _apply_scaling(root)
    CalculatorApp(root)
    root.mainloop()
