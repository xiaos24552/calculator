"""计算器会话：管理可编辑文档、自动计算结果与历史记录。

界面层只调用这里的方法并读取状态；文档结构、编辑规则与化简逻辑都在
calc_core 内部，界面层不包含任何计算代码，因此更换界面不会影响计算模块。

重要约定：会话从不改写用户输入的内容。
  * 不会把计算结果代入算式；
  * 不会替换用户刚输入的运算符；
  * 每次改动后自动计算，结果与错误提示随输入实时更新。
"""

from __future__ import annotations

from dataclasses import dataclass

from .ast import Node
from .document import Document, Row, document_from_expression
from .errors import CalcError, IncompleteExpressionError
from .formatter import format_node
from .simplify import evaluate_expression

#: 历史记录条数上限
MAX_HISTORY = 100


@dataclass(frozen=True)
class HistoryEntry:
    """一条历史记录：算式与它的结果文本。"""

    expression: str
    result: str


class CalculatorSession:
    """一次计算会话的全部状态与操作。"""

    def __init__(self) -> None:
        self.document = Document()
        #: 化简后的结果节点：Number 表示有理数，其余为符号表达式
        self.result: Node | None = None
        self.error: str | None = None
        #: empty（空）/ incomplete（还没输完）/ ok（已算出结果）/ error（算式有误）
        self.status: str = "empty"
        self.history: list[HistoryEntry] = []
        self.update()

    # ---------------------------------------------------------------- 编辑与光标

    def insert_text(self, text: str) -> None:
        self.document.insert_text(text)
        self.update()

    def insert_fraction(self) -> None:
        self.document.insert_fraction()
        self.update()

    def insert_power(self) -> None:
        self.document.insert_power()
        self.update()

    def insert_sqrt(self) -> None:
        self.document.insert_sqrt()
        self.update()

    def insert_log(self) -> None:
        self.document.insert_log()
        self.update()

    def insert_log2(self) -> None:
        self.document.insert_log2()
        self.update()

    def insert_call(self, name: str) -> None:
        self.document.insert_call(name)
        self.update()

    def backspace(self) -> None:
        self.document.backspace()
        self.update()

    def delete_forward(self) -> None:
        self.document.delete_forward()
        self.update()

    def clear(self) -> None:
        self.document.clear()
        self.update()

    def clear_entry(self) -> None:
        self.document.clear_entry()
        self.update()

    def toggle_sign(self) -> None:
        self.document.toggle_sign()
        self.update()

    def move(self, direction: str) -> None:
        """移动光标：left / right / up / down / home / end。"""
        document = self.document
        if direction == "left":
            document.move_left()
        elif direction == "right":
            document.move_right()
        elif direction == "up":
            document.move_up()
        elif direction == "down":
            document.move_down()
        elif direction == "home":
            document.move_home()
        elif direction == "end":
            document.move_end()

    def set_cursor(self, row: Row, index: int) -> None:
        self.document.set_cursor(row, index)

    # ---------------------------------------------------------------- 自动计算

    def update(self) -> None:
        """根据当前文档自动计算结果与错误提示（不修改文档本身）。"""
        document = self.document
        if document.is_empty():
            self._set(None, None, "empty")
            return
        if not document.is_complete():
            self._set(None, None, "incomplete")
            return
        try:
            value = evaluate_expression(document.to_expression())
        except IncompleteExpressionError:
            self._set(None, None, "incomplete")
            return
        except CalcError as exc:
            self._set(None, exc.message, "error")
            return
        self._set(value, None, "ok")

    def evaluate(self) -> bool:
        """等号：重新计算，并把当前算式与结果记入历史（不修改文档）。"""
        self.update()
        if self.status != "ok":
            return False
        entry = HistoryEntry(self.document.to_expression(), format_node(self.result))
        if not self.history or self.history[0] != entry:
            self.history.insert(0, entry)
            del self.history[MAX_HISTORY:]
        return True

    @property
    def result_text(self) -> str:
        """当前结果的文本形式（可再次解析）。"""
        return "" if self.result is None else format_node(self.result)

    # ---------------------------------------------------------------- 历史记录

    def load_history(self, index: int) -> None:
        """把历史记录中的算式还原成文档继续编辑。"""
        if not 0 <= index < len(self.history):
            return
        try:
            self.document = document_from_expression(self.history[index].expression)
        except CalcError:
            return
        self.update()

    def clear_history(self) -> None:
        self.history.clear()

    # ---------------------------------------------------------------- 内部工具

    def _set(self, result, error, status: str) -> None:
        self.result = result
        self.error = error
        self.status = status
