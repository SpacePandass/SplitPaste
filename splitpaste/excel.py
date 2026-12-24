"""Excel range capture and non-activating selection view."""

import csv
import re
from dataclasses import dataclass
from io import StringIO
from pathlib import PureWindowsPath

from PySide6.QtCore import QAbstractTableModel, QEvent, QItemSelectionModel, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QTableView

from splitpaste import win_input
from splitpaste.i18n import tr

OVERWRITE_NOTICE = tr("excel_notice_overwrite", "zh_CN")
PREVIEW_NOTICE = tr("excel_notice_preview", "zh_CN")
COPY_NOTICE = tr("excel_notice_copy", "zh_CN")


MAX_GRID_CELLS = 25000
MAX_GRID_ROWS = 2000
MAX_GRID_COLUMNS = 256

_NUMBER = re.compile(r"[+-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?%?")


def is_excel_copy() -> bool:
    if not win_input.IS_WINDOWS:
        return False
    api = win_input.user32
    return any(api.IsClipboardFormatAvailable(api.RegisterClipboardFormatW(name))
               for name in ("Biff12", "Biff8"))


def parse_cells(text: str) -> list[list[str]]:
    # Excel quotes embedded tabs/newlines, doubles quotes and terminates the last row.
    rows = []
    width = 1
    try:
        for row in csv.reader(StringIO(text, newline=""), delimiter="\t"):
            width = max(width, len(row))
            if (width > MAX_GRID_COLUMNS or len(rows) >= MAX_GRID_ROWS
                    or (len(rows) + 1) * width > MAX_GRID_CELLS):
                return []
            rows.append(row)
    except csv.Error:
        return []
    for row in rows:
        row.extend([""] * (width - len(row)))
    return rows


def format_cells_tsv(rows: list[list[str]]) -> str:
    """Serialize selected Excel cells for clipboard copy (raw for 1x1, Excel TSV for ranges)."""
    if not rows or not rows[0]:
        return ""
    if len(rows) == 1 and len(rows[0]) == 1:
        return rows[0][0]
    buf = StringIO()
    writer = csv.writer(buf, delimiter="\t", lineterminator="\n")
    writer.writerows(rows)
    text = buf.getvalue()
    return text[:-1] if text.endswith("\n") else text


def column_name(number: int) -> str:
    name = ""
    while number:
        number, digit = divmod(number - 1, 26)
        name = chr(65 + digit) + name
    return name


class CellModel(QAbstractTableModel):
    def __init__(self, rows, parent):
        super().__init__(parent)
        self.rows = rows

    def rowCount(self, parent=None):
        return len(self.rows)

    def columnCount(self, parent=None):
        return len(self.rows[0]) if self.rows else 0

    def data(self, index, role=Qt.DisplayRole):
        if index.isValid() and role in (Qt.DisplayRole, Qt.ToolTipRole):
            return self.rows[index.row()][index.column()]
        if role == Qt.TextAlignmentRole and index.isValid():
            if _NUMBER.fullmatch(self.rows[index.row()][index.column()]):
                return Qt.AlignRight | Qt.AlignVCenter

    def headerData(self, section, orientation, role):
        if role == Qt.DisplayRole:
            return column_name(section + 1) if orientation == Qt.Horizontal else str(section + 1)


class GridHeader(QHeaderView):
    """Highlight the row and column labels crossed by the selection."""

    def __init__(self, orientation, colors, parent):
        super().__init__(orientation, parent)
        self._fill = QColor(colors["mint"])
        self._ink = QColor(colors["done"])
        self.setSectionsClickable(False)
        self.setDefaultAlignment(Qt.AlignCenter)

    def paintSection(self, painter, rect, index):
        super().paintSection(painter, rect, index)
        selection = self.selectionModel()
        horizontal = self.orientation() == Qt.Horizontal
        intersects = selection.columnIntersectsSelection if horizontal else selection.rowIntersectsSelection
        if intersects(index, self.rootIndex()):
            painter.save()
            painter.fillRect(rect.adjusted(0, 0, -1, -1), self._fill)
            painter.setPen(self._ink)
            painter.setFont(self.font())
            painter.drawText(rect, Qt.AlignCenter, self.model().headerData(index, self.orientation(), Qt.DisplayRole))
            painter.restore()


class ExcelGrid(QTableView):
    selected_cells = Signal(object)
    copy_cells = Signal(object)
    selection_hint = Signal(str)

    def __init__(self, rows, colors, parent, *, preview=False, language="zh_CN"):
        super().__init__(parent)
        self.setModel(CellModel(rows, self))
        self.setFocusPolicy(Qt.NoFocus)
        self.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.ContiguousSelection)
        self.setWordWrap(False)
        self._notice = tr("excel_notice_preview" if preview else "excel_notice_overwrite", language)
        self._copy_notice = tr("excel_notice_copy", language)
        self.setToolTip(tr("excel_grid_tip_prefix", language) + self._notice)
        self.setMouseTracking(True)
        self.setAlternatingRowColors(True)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.viewport().setCursor(Qt.CrossCursor)
        self._outline = QColor(colors["done"])
        self.setHorizontalHeader(GridHeader(Qt.Horizontal, colors, self))
        self.setVerticalHeader(GridHeader(Qt.Vertical, colors, self))
        self.horizontalHeader().setFixedHeight(26)
        self.horizontalHeader().setMinimumSectionSize(72)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.verticalHeader().setMinimumWidth(28)
        self.verticalHeader().setDefaultSectionSize(32)
        self.verticalHeader().setSectionResizeMode(QHeaderView.Fixed)
        self._body_height = 26 + min(len(rows), 7) * 32 + 2
        self.setFixedHeight(self._body_height)
        self.setStyleSheet("""
            QTableView {{ background: {panel}; alternate-background-color: {canvas};
                color: {ink}; gridline-color: {edge}; border: 1px solid {edge};
                selection-background-color: {mint}; selection-color: {ink}; }}
            QTableView::item {{ padding: 0 5px; }}
            QTableView::item:hover:!selected {{ background: {hover}; }}
            QHeaderView::section, QTableCornerButton::section {{
                background: {canvas}; color: {muted}; border: none;
                border-right: 1px solid {edge}; border-bottom: 1px solid {edge};
                font: 600 11px "Segoe UI"; }}
            QHeaderView {{ font: 600 11px "Segoe UI"; }}
            QScrollBar:horizontal {{ background: {panel}; height: 9px; margin: 2px; }}
            QScrollBar::handle:horizontal {{ background: {scroll}; min-width: 28px; border-radius: 2px; }}
            QScrollBar::handle:horizontal:hover {{ background: {muted}; }}
            QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {{ width: 0; }}
            QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {{ background: transparent; }}
        """.format(**colors))
        self._anchor = None
        self._copy_mode = False

    def selectionCommand(self, index, event=None):
        if (
            event is not None
            and event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease)
            and bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        ):
            return QItemSelectionModel.SelectionFlag.ClearAndSelect
        return super().selectionCommand(index, event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        header = self.horizontalHeader()
        fits = self.viewport().width() >= header.count() * header.minimumSectionSize()
        height = self._body_height + (0 if fits else self.horizontalScrollBar().sizeHint().height())
        if height != self.height():
            self.setFixedHeight(height)

    def selectionChanged(self, selected, deselected):
        super().selectionChanged(selected, deselected)
        # The old outline can run through cells that are still selected.
        self.viewport().update()
        self.horizontalHeader().viewport().update()
        self.verticalHeader().viewport().update()

    def paintEvent(self, event):
        super().paintEvent(event)
        selection = self.selectionModel().selection()
        if selection:
            painter = QPainter(self.viewport())
            painter.setPen(QPen(self._outline, 2))
            for block in selection:
                rect = self.visualRect(block.topLeft()).united(self.visualRect(block.bottomRight()))
                painter.drawRect(rect.adjusted(1, 1, 0, 0))
            painter.end()

    def mousePressEvent(self, event):
        self._anchor = None
        self._copy_mode = False
        if event.button() == Qt.LeftButton:
            index = self.indexAt(event.position().toPoint())
            if index.isValid():
                self._anchor = index
                self._copy_mode = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
                self._target = win_input.foreground_window()
                self.clearSelection()
                self.selection_hint.emit(self._copy_notice if self._copy_mode else self._notice)
                super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        start, self._anchor = self._anchor, None
        copy_mode, self._copy_mode = self._copy_mode, False
        if start is None or event.button() != Qt.LeftButton:
            return
        copy_mode = copy_mode or bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        super().mouseReleaseEvent(event)
        if not copy_mode and self._target != win_input.foreground_window():
            self.clearSelection()
            return
        end = self.indexAt(event.position().toPoint())
        if not end.isValid() or not self.viewport().rect().contains(event.position().toPoint()):
            self.clearSelection()
            return
        top, bottom = sorted((start.row(), end.row()))
        left, right = sorted((start.column(), end.column()))
        selected = [row[left:right + 1] for row in self.model().rows[top:bottom + 1]]
        if copy_mode:
            self.copy_cells.emit(selected)
        else:
            self.selected_cells.emit(selected)


def _excel_window(hwnd):
    """Resolve the workbook under this exact XLMAIN, including multiple instances."""
    import ctypes
    import pythoncom
    import win32gui
    from win32com.client import Dispatch

    if win32gui.GetClassName(hwnd) != "XLMAIN":
        return None
    desktop = win32gui.FindWindowEx(hwnd, 0, "XLDESK", None)
    if not desktop:
        return None
    sheet = win32gui.FindWindowEx(desktop, 0, "EXCEL7", None)
    if not sheet:
        return None

    # OBJID_NATIVEOM on EXCEL7 returns an Excel.Window IDispatch.
    ptr = ctypes.c_void_p()
    iid = (ctypes.c_byte * 16).from_buffer_copy(bytes(pythoncom.IID_IDispatch))
    result = ctypes.oledll.oleacc.AccessibleObjectFromWindow(
        ctypes.c_void_p(sheet), -16, ctypes.byref(iid), ctypes.byref(ptr))
    if result or not ptr.value:
        return None
    try:
        return Dispatch(pythoncom.ObjectFromAddress(ptr.value, pythoncom.IID_IDispatch))
    finally:
        # ObjectFromAddress takes its own reference. Release the one from oleacc.
        vtable = ctypes.cast(ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        ctypes.WINFUNCTYPE(ctypes.c_ulong, ctypes.c_void_p)(vtable[2])(ptr)


@dataclass(frozen=True)
class PastePreview:
    hwnd: int
    workbook: str
    sheet: str
    first: str
    last: str
    empty_count: int

    @property
    def label(self) -> str:
        book = PureWindowsPath(self.workbook).name or self.workbook
        return (f"工作簿「{book}」· 工作表「{self.sheet}」· {self.first}:{self.last}"
                f" · {self.empty_count} 个空单元格将清空目标")


class _ExcelRangeOutOfBounds(ValueError):
    pass


_EXCEL_BOUNDS_MESSAGE = "目标区域超出 Excel 工作表边界，请重选起始单元格"


def _target_range(window, rows):
    cell = window.ActiveCell
    height, width = len(rows), len(rows[0])
    first_row, first_col = cell.Row, cell.Column
    last_row, last_col = first_row + height - 1, first_col + width - 1
    if not (1 <= first_row <= last_row <= 1_048_576 and 1 <= first_col <= last_col <= 16_384):
        raise _ExcelRangeOutOfBounds
    last = f"{column_name(last_col)}{last_row}"
    return cell, cell.Worksheet.Range(cell.Address, last), last


def _preview_details(hwnd, cell, last, rows) -> PastePreview:
    sheet = cell.Worksheet
    return PastePreview(hwnd, str(sheet.Parent.FullName), str(sheet.Name), str(cell.Address), last,
                        sum(not value for row in rows for value in row))


def preview_cells(rows: list[list[str]], hwnd: int) -> PastePreview | str:
    if not rows or not rows[0] or not hwnd or not win_input.IS_WINDOWS:
        return "请先在 Excel 中选择目标单元格"
    try:
        if hwnd != win_input.foreground_window():
            return "目标窗口已改变，已取消"
        window = _excel_window(hwnd)
        if window is None:
            return "请先在 Excel 中选择目标单元格"
        cell, target, last = _target_range(window, rows)
        if target.MergeCells is not False:
            return "目标包含合并单元格，已取消"
        return _preview_details(hwnd, cell, last, rows)
    except _ExcelRangeOutOfBounds:
        return _EXCEL_BOUNDS_MESSAGE
    except Exception:
        return "无法预览 Excel 目标，请检查编辑状态和选区"


def paste_cells(rows: list[list[str]], hwnd: int, *, expected: PastePreview | None = None) -> str:
    if not rows or not rows[0] or not hwnd or not win_input.IS_WINDOWS:
        return "请先在 Excel 中选择目标单元格"
    try:
        window = _excel_window(hwnd)
        if window is None:
            return "请先在 Excel 中选择目标单元格"
        cell, target, last = _target_range(window, rows)
        if expected is not None and _preview_details(hwnd, cell, last, rows) != expected:
            return "工作簿、工作表或目标单元格已改变，未写入"
        if target.MergeCells is not False:
            return "目标包含合并单元格，已取消"
        # Format target cells as Text first so raw strings keep leading zeroes,
        # formula-like prefixes, and literal apostrophes without adding a "'" prefix.
        values = tuple(tuple(value if value else None for value in row) for row in rows)
        if hwnd != win_input.foreground_window():
            return "目标窗口已改变，已取消"
        target.NumberFormat = "@"
        target.Value2 = values
        return f"已写入 Excel · {len(rows)} 行 × {len(rows[0])} 列"
    except _ExcelRangeOutOfBounds:
        return _EXCEL_BOUNDS_MESSAGE
    except Exception:
        return "Excel 写入失败，请检查编辑状态、保护和选区"
