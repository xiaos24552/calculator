"""计算器会话：管理算式文本、光标、求值结果与历史记录。

界面层只调用这里的方法并读取状态；所有算式编辑规则与求值逻辑都在本模块
及其依赖中，界面层不包含任何计算代码，因此更换界面不会影响计算模块。
"""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction

from .errors import CalcError
from .formatter import MINUS, format_exact
from .parser import evaluate_expression
from .tokenizer import OPERATOR_CHARS, sanitize

#: 算式最大长度，防止异常粘贴
MAX_EXPRESSION_LENGTH = 500
#: 单个数字的最大长度
MAX_NUMBER_LENGTH = 40
#: 历史记录条数上限
MAX_HISTORY = 100

_NUMBER_CHARS = frozenset("0123456789.")


@dataclass(frozen=True)
class HistoryEntry:
    """一条历史记录：算式与它的精确结果。"""

    expression: str
    result: str


class CalculatorSession:
    """一次计算会话的全部状态与操作。"""

    def __init__(self) -> None:
        self.expression: str = ""
        self.caret: int = 0
        self.selection: tuple[int, int] = (0, 0)
        self.result: Fraction | None = None
        self.error: str | None = None
        self.just_evaluated: bool = False
        self.history: list[HistoryEntry] = []

    # ------------------------------------------------------------------ 状态同步

    def sync(
        self, expression: str, caret: int, selection: tuple[int, int] | None = None
    ) -> None:
        """把界面输入框的实际状态同步进来（用户用鼠标或键盘直接编辑后调用）。"""
        text = sanitize(expression)
        caret = max(0, min(int(caret), len(text)))
        if selection is None:
            selection = (caret, caret)
        lo, hi = sorted(
            (
                max(0, min(int(selection[0]), len(text))),
                max(0, min(int(selection[1]), len(text))),
            )
        )
        text_changed = text != self.expression
        moved = caret != self.caret or (lo, hi) != self.selection
        self.expression = text
        self.caret = caret
        self.selection = (lo, hi)
        if text_changed:
            self.error = None
        if text_changed or moved:
            # 用户动了输入框，说明是在编辑算式，而不是在“=”之后继续计算
            self.just_evaluated = False

    # ------------------------------------------------------------------ 编辑操作

    def insert(self, text: str) -> None:
        """在光标处插入内容（按键、按钮、粘贴都走这里）。"""
        text = sanitize(text)
        if not text:
            return

        if self.just_evaluated:
            self.just_evaluated = False
            if text[0] in _NUMBER_CHARS:
                self._reset_expression()  # “=” 后输入数字：开始新的计算
            else:
                self._continue_from_result()  # “=” 后输入运算符：用精确结果继续

        self._delete_selection()
        self.error = None

        if len(text) == 1:
            if text in OPERATOR_CHARS:
                if self._apply_operator(text):
                    self._write(text)
                return
            if text == ")":
                if self._can_close_paren():
                    self._write(text)
                return
            if text == ".":
                start, end = self._number_span()
                if start is not None and "." in self.expression[start:end]:
                    return  # 同一个数里只允许一个小数点
                if start is None:
                    text = "0."

        self._write(text)

    def backspace(self) -> None:
        """删除选区，或删除光标前的一个字符。"""
        self.just_evaluated = False
        self.error = None
        if self._delete_selection():
            return
        if self.caret == 0:
            return
        self.expression = (
            self.expression[: self.caret - 1] + self.expression[self.caret :]
        )
        self.caret -= 1
        self.selection = (self.caret, self.caret)

    def delete_forward(self) -> None:
        """删除选区，或删除光标后的一个字符。"""
        self.just_evaluated = False
        self.error = None
        if self._delete_selection():
            return
        if self.caret >= len(self.expression):
            return
        self.expression = (
            self.expression[: self.caret] + self.expression[self.caret + 1 :]
        )
        self.selection = (self.caret, self.caret)

    def clear(self) -> None:
        """全部清除（C）。"""
        self._reset_expression()
        self.result = None
        self.error = None
        self.just_evaluated = False

    def clear_entry(self) -> None:
        """清除当前输入的数字（CE）。"""
        self.just_evaluated = False
        self.error = None
        if self._delete_selection():
            return
        start, end = self._number_span()
        if start is None:
            return
        self.expression = self.expression[:start] + self.expression[end:]
        self.caret = start
        self.selection = (start, start)

    def toggle_sign(self) -> None:
        """切换光标所在数字的正负号（±）。"""
        self.just_evaluated = False
        self.error = None
        self.selection = (self.caret, self.caret)
        start, end = self._number_span()
        if start is None:
            return
        text = self.expression
        if start > 0 and text[start - 1] == MINUS:
            before = text[start - 2] if start >= 2 else ""
            if before == "" or before in OPERATOR_CHARS or before == "(":
                # 前面是一元负号：去掉它
                self.expression = text[: start - 1] + text[start:]
                self.caret = max(start - 1, self.caret - 1)
                self.selection = (self.caret, self.caret)
                return
        self.expression = text[:start] + MINUS + text[start:]
        self.caret += 1
        self.selection = (self.caret, self.caret)

    # ------------------------------------------------------------------ 求值

    def evaluate(self) -> bool:
        """计算当前算式（=）。算式本身保持可编辑，结果以精确有理数保存。"""
        source = self.expression.strip()
        if not source:
            self.error = "请输入算式"
            self.just_evaluated = False
            return False
        try:
            value = evaluate_expression(source)
        except CalcError as exc:
            self.error = exc.message
            self.result = None
            self.just_evaluated = False
            return False

        self.error = None
        self.result = value
        self.just_evaluated = True
        entry = HistoryEntry(source, format_exact(value))
        if not self.history or self.history[0] != entry:
            self.history.insert(0, entry)
            del self.history[MAX_HISTORY:]
        return True

    def preview(self) -> Fraction | None:
        """当前算式的即时结果；算式不完整或非法时返回 None。"""
        if not self.expression.strip():
            return None
        try:
            return evaluate_expression(self.expression)
        except CalcError:
            return None

    @property
    def result_text(self) -> str:
        """最近一次“=”得到的精确结果文本。"""
        return "" if self.result is None else format_exact(self.result)

    # ------------------------------------------------------------------ 历史记录

    def load_history(self, index: int) -> None:
        """把历史记录中的算式放回输入框继续编辑。"""
        if not 0 <= index < len(self.history):
            return
        self.expression = self.history[index].expression
        self.caret = len(self.expression)
        self.selection = (self.caret, self.caret)
        self.error = None
        self.just_evaluated = False

    def clear_history(self) -> None:
        self.history.clear()

    # ------------------------------------------------------------------ 内部工具

    def _reset_expression(self) -> None:
        self.expression = ""
        self.caret = 0
        self.selection = (0, 0)

    def _continue_from_result(self) -> None:
        if self.result is None:
            return
        text = sanitize(format_exact(self.result))  # 分数里的 "/" 归一化为 "÷"
        if text.startswith(MINUS):
            text = f"({text})"
        self.expression = text
        self.caret = len(text)
        self.selection = (self.caret, self.caret)

    def _delete_selection(self) -> bool:
        lo, hi = self.selection
        if lo == hi:
            return False
        self.expression = self.expression[:lo] + self.expression[hi:]
        self.caret = lo
        self.selection = (lo, lo)
        return True

    def _write(self, text: str) -> None:
        """在光标处写入，并自动补上隐式乘号（如 2(3+4) -> 2×(3+4)）。"""
        prev = self.expression[self.caret - 1] if self.caret > 0 else ""
        prefix = ""
        if text[0] == "(" and (prev in _NUMBER_CHARS or prev == ")"):
            prefix = "×"
        elif text[0] in _NUMBER_CHARS and prev == ")":
            prefix = "×"
        chunk = prefix + text
        if len(self.expression) + len(chunk) > MAX_EXPRESSION_LENGTH:
            return
        self.expression = (
            self.expression[: self.caret] + chunk + self.expression[self.caret :]
        )
        self.caret += len(chunk)
        self.selection = (self.caret, self.caret)
        self._truncate_overlong_numbers()

    def _truncate_overlong_numbers(self) -> None:
        """把超过长度上限的数字截断到 MAX_NUMBER_LENGTH 位。

        逐键输入时相当于拒绝第 41 位；粘贴超长数字时保留前 40 位。
        """
        text = self.expression
        index = 0
        length = len(text)
        while index < length:
            if text[index] not in _NUMBER_CHARS:
                index += 1
                continue
            start = index
            while index < length and text[index] in _NUMBER_CHARS:
                index += 1
            if index - start <= MAX_NUMBER_LENGTH:
                continue
            keep = start + MAX_NUMBER_LENGTH
            removed = index - keep
            if self.caret >= index:
                self.caret -= removed
            elif self.caret > keep:
                self.caret = keep
            self.expression = text[:keep] + text[index:]
            self.selection = (self.caret, self.caret)
            return

    def _number_span(self) -> tuple[int | None, int | None]:
        """光标所在（或紧邻）的数字的起止位置；没有数字时返回 (None, None)。"""
        text = self.expression
        start = self.caret
        while start > 0 and text[start - 1] in _NUMBER_CHARS:
            start -= 1
        end = self.caret
        while end < len(text) and text[end] in _NUMBER_CHARS:
            end += 1
        if start == end:
            return None, None
        return start, end

    def _apply_operator(self, op: str) -> bool:
        """处理运算符输入；返回 True 表示按普通插入处理。"""
        text = self.expression
        prev = text[self.caret - 1] if self.caret > 0 else ""
        if prev == "":
            return op in ("+", MINUS)  # 开头只允许正负号
        if prev == "(":
            return op == MINUS
        if prev in OPERATOR_CHARS:
            if op == MINUS and prev in ("×", "÷"):
                return True  # 允许 5×−3
            if op == prev == MINUS:
                return False  # 不叠加两个负号
            # 其余情况：替换已有运算符
            self.expression = text[: self.caret - 1] + op + text[self.caret :]
            self.selection = (self.caret, self.caret)
            return False
        return True

    def _can_close_paren(self) -> bool:
        head = self.expression[: self.caret]
        if head.count("(") <= head.count(")"):
            return False
        prev = head[-1] if head else ""
        return prev not in ("", "(") and prev not in OPERATOR_CHARS
