# main window aplikasi ocr

import sys
import json
from pathlib import Path

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QPushButton,
    QFileDialog, QTableWidget, QTableWidgetItem, QLabel, QProgressBar,
    QStatusBar, QMessageBox, QHeaderView, QGroupBox,
    QStyledItemDelegate, QLineEdit, QListWidget, QListWidgetItem, QAbstractItemView,
    QStyle, QSizePolicy, QDialog
)
from PyQt5.QtCore import Qt, QEvent, QRect, QSize, QTimer
from PyQt5.QtGui import QColor, QFont, QPainter, QFontMetrics, QLinearGradient, QPen

import qtawesome as qta

sys.path.insert(0, str(Path(__file__).parent.parent))

from gui.workers.ocr_worker import OCRWorker
from utils.logging_config import get_logger
from config.settings import gui_settings
from config.constants import DEFAULT_MIN_COLUMN_WIDTHS

logger = get_logger(__name__)


class HeaderDelegate(QStyledItemDelegate):
    # delegate untuk header tabel dengan word wrap

    def paint(self, painter, option, index):
        # gambar header dengan word wrapping
        painter.save()

        text = index.data(Qt.DisplayRole) or ""

        font = QFont()
        font.setPointSize(8)
        font.setBold(True)
        painter.setFont(font)

        if option.state & QStyle.State_MouseOver:
            painter.fillRect(option.rect, QColor("#F1F5F9"))
        else:
            painter.fillRect(option.rect, QColor("#F8FAFC"))

        painter.setPen(QColor("#E2E8F0"))
        painter.drawLine(option.rect.topRight(), option.rect.bottomRight())
        painter.drawLine(option.rect.bottomLeft(), option.rect.bottomRight())

        painter.setPen(QColor("#475569"))
        text_rect = option.rect.adjusted(8, 4, -8, -4)
        painter.drawText(
            text_rect,
            Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap,
            text
        )

        painter.restore()

    def sizeHint(self, option, index):
        # hitung ukuran untuk text yg di-wrap
        text = index.data(Qt.DisplayRole)
        if not text:
            return QSize(100, 50)

        font = QFont()
        font.setPointSize(8)
        font.setBold(True)

        fm = QFontMetrics(font)
        text_rect = fm.boundingRect(
            QRect(0, 0, option.rect.width() - 16, 1000),
            Qt.AlignLeft | Qt.AlignVCenter | Qt.TextWordWrap,
            text
        )

        return QSize(option.rect.width(), max(50, text_rect.height() + 8))


class CellDelegate(QStyledItemDelegate):
    # delegate untuk cell tabel, handle enter key untuk navigasi

    def createEditor(self, parent, option, index):
        # buat editor untuk cell
        editor = QLineEdit(parent)
        editor.setFrame(False)
        return editor

    def setEditorData(self, editor, index):
        # set data awal di editor
        value = index.model().data(index, Qt.EditRole)
        editor.setText(str(value) if value else "")

    def setModelData(self, editor, model, index):
        # simpan data dari editor ke model
        model.setData(index, editor.text(), Qt.EditRole)

    def updateEditorGeometry(self, editor, option, index):
        # atur ukuran editor sesuai cell
        editor.setGeometry(option.rect)

    def eventFilter(self, editor, event):
        # handle enter key untuk commit dan pindah ke cell berikutnya
        if event.type() == QEvent.KeyPress:
            if event.key() in (Qt.Key_Return, Qt.Key_Enter):
                self.commitData.emit(editor)
                self.closeEditor.emit(editor, QStyledItemDelegate.NoHint)
                return True
        return super().eventFilter(editor, event)


class CustomTableWidget(QTableWidget):
    # table widget dengan navigasi keyboard dan kontrol row

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._moving_after_edit = False
        self.hovered_row = -1
        self.parent_window = None

        # Floating buttons (akan dibuat oleh parent window)
        self.add_row_floating_btn = None
        self.remove_row_floating_btn = None

        # Set focus policy agar table bisa menerima keyboard input
        self.setFocusPolicy(Qt.StrongFocus)

        # aktifkan tracking mouse untuk header vertikal
        self.verticalHeader().setMouseTracking(True)
        self.verticalHeader().viewport().setMouseTracking(True)

        # Install event filter on vertical header
        self.verticalHeader().viewport().installEventFilter(self)

    def eventFilter(self, obj, event):
        # handle event hover header vertikal
        if obj == self.verticalHeader().viewport():
            if event.type() == event.MouseMove:
                pos = event.pos()
                row = self.verticalHeader().logicalIndexAt(pos)

                if row >= 0 and row < self.rowCount():
                    if self.hovered_row != row:
                        self.hovered_row = row
                        self.show_floating_buttons(row)
                else:
                    self.hide_floating_buttons()

            elif event.type() == event.Leave:
                self.hide_floating_buttons()

        return super().eventFilter(obj, event)

    def show_floating_buttons(self, row):
        # tampilkan tombol floating untuk baris yang di-hover
        if self.add_row_floating_btn and self.remove_row_floating_btn:
            header_rect = self.verticalHeader().sectionViewportPosition(row)
            header_height = self.verticalHeader().sectionSize(row)
            x = 2
            y = header_rect + (header_height - 24) // 2
            self.add_row_floating_btn.setParent(
                self.verticalHeader().viewport()
            )
            self.remove_row_floating_btn.setParent(
                self.verticalHeader().viewport()
            )

            self.add_row_floating_btn.setGeometry(x, y, 12, 24)
            self.remove_row_floating_btn.setGeometry(x + 12, y, 12, 24)

            self.add_row_floating_btn.show()
            self.remove_row_floating_btn.show()

    def hide_floating_buttons(self):
        # sembunyikan floating buttons
        self.hovered_row = -1
        if self.add_row_floating_btn:
            self.add_row_floating_btn.hide()
        if self.remove_row_floating_btn:
            self.remove_row_floating_btn.hide()

    def resizeEvent(self, event):
        # handle resize event untuk auto-resize kolom
        super().resizeEvent(event)

        if self.parent_window and hasattr(self.parent_window, '_table_header'):
            header = self.parent_window._table_header
            total_width = self.viewport().width()

            if total_width > 0 and header:
                from config.constants import DEFAULT_MIN_COLUMN_WIDTHS
                total_min_width = sum(DEFAULT_MIN_COLUMN_WIDTHS)

                if total_width > total_min_width:
                    excess_width = total_width - total_min_width
                    for i in range(self.columnCount()):
                        if i < len(DEFAULT_MIN_COLUMN_WIDTHS):
                            min_width = DEFAULT_MIN_COLUMN_WIDTHS[i]
                            proportion = min_width / total_min_width
                            new_width = min_width + (excess_width * proportion)
                            header.resizeSection(i, int(new_width))

    def keyPressEvent(self, event):
        # handle keyboard untuk navigasi cell
        key = event.key()
        current_row = self.currentRow()
        current_col = self.currentColumn()
        is_editing = self.state() == QTableWidget.EditingState

        if is_editing:
            if key == Qt.Key_Escape:
                self.setCurrentCell(current_row, current_col)
                event.accept()
                return

            if key == Qt.Key_Up:
                if current_row > 0:
                    self.setCurrentCell(current_row - 1, current_col)
                    self._ensure_cell_visible(current_row - 1, current_col)
                event.accept()
                return

            elif key == Qt.Key_Down:
                total_rows = self.rowCount()
                if current_row < total_rows - 1:
                    self.setCurrentCell(current_row + 1, current_col)
                    self._ensure_cell_visible(current_row + 1, current_col)
                event.accept()
                return

            elif key in (Qt.Key_Return, Qt.Key_Enter):
                total_cols = self.columnCount()
                total_rows = self.rowCount()
                if current_col < total_cols - 1:
                    self.setCurrentCell(current_row, current_col + 1)
                    self._ensure_cell_visible(current_row, current_col + 1)
                elif current_row < total_rows - 1:
                    self.setCurrentCell(current_row + 1, 0)
                    self._ensure_cell_visible(current_row + 1, 0)
                event.accept()
                return

            elif key == Qt.Key_Tab:
                total_cols = self.columnCount()
                total_rows = self.rowCount()
                if event.modifiers() & Qt.ShiftModifier:
                    if current_col > 0:
                        self.setCurrentCell(current_row, current_col - 1)
                    elif current_row > 0:
                        self.setCurrentCell(current_row - 1, total_cols - 1)
                else:
                    if current_col < total_cols - 1:
                        self.setCurrentCell(current_row, current_col + 1)
                    elif current_row < total_rows - 1:
                        self.setCurrentCell(current_row + 1, 0)
                event.accept()
                return

            super().keyPressEvent(event)
            return

        if key == Qt.Key_Up:
            if current_row > 0:
                self.setCurrentCell(current_row - 1, current_col)
                self._ensure_cell_visible(current_row - 1, current_col)
            event.accept()
            return

        elif key == Qt.Key_Down:
            total_rows = self.rowCount()
            if current_row < total_rows - 1:
                self.setCurrentCell(current_row + 1, current_col)
                self._ensure_cell_visible(current_row + 1, current_col)
            event.accept()
            return

        elif key == Qt.Key_Left:
            if current_col > 0:
                self.setCurrentCell(current_row, current_col - 1)
                self._ensure_cell_visible(current_row, current_col - 1)
            event.accept()
            return

        elif key == Qt.Key_Right:
            total_cols = self.columnCount()
            if current_col < total_cols - 1:
                self.setCurrentCell(current_row, current_col + 1)
                self._ensure_cell_visible(current_row, current_col + 1)
            event.accept()
            return

        elif key == Qt.Key_Return:
            if current_row >= 0 and current_col >= 0:
                if not self.item(current_row, current_col):
                    item = QTableWidgetItem("")
                    self.setItem(current_row, current_col, item)
                self.editItem(self.item(current_row, current_col))
            event.accept()
            return

        elif key == Qt.Key_Tab:
            total_cols = self.columnCount()
            total_rows = self.rowCount()

            if event.modifiers() & Qt.ShiftModifier:
                if current_col > 0:
                    self.setCurrentCell(current_row, current_col - 1)
                elif current_row > 0:
                    self.setCurrentCell(current_row - 1, total_cols - 1)
            else:
                if current_col < total_cols - 1:
                    self.setCurrentCell(current_row, current_col + 1)
                elif current_row < total_rows - 1:
                    self.setCurrentCell(current_row + 1, 0)

            event.accept()
            return

        super().keyPressEvent(event)

    def _ensure_cell_visible(self, row, col):
        # helper untuk memastikan cell terlihat dengan scrolling
        try:
            index = self.model().index(row, col)
            if index.isValid():
                self.scrollTo(index, QAbstractItemView.EnsureVisible)
        except Exception:
            pass

    def mousePressEvent(self, event):
        # override mouse press untuk memastikan table mendapatkan focus
        super().mousePressEvent(event)
        if not self.hasFocus():
            self.setFocus()

    def sizeHint(self):
        return super().sizeHint()


class ResetConfirmDialog(QDialog):
    # Modern Professional Reset Confirmation Dialog

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Konfirmasi Reset")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setModal(True)
        self.setFixedSize(520, 360)
        self.result = False
        self.parent_window = parent

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        header = QWidget()
        header.setFixedHeight(60)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(24, 0, 24, 0)
        header_layout.setSpacing(12)

        icon_label = QLabel()
        icon_label.setFixedSize(32, 32)
        icon_pixmap = qta.icon(
            'fa5s.exclamation-triangle', color='#F59E0B'
        ).pixmap(32, 32)
        icon_label.setPixmap(icon_pixmap)
        header_layout.addWidget(icon_label)

        title_label = QLabel("Konfirmasi Reset")
        title_font = QFont("Segoe UI", 14, QFont.Bold)
        title_label.setFont(title_font)
        title_label.setStyleSheet("color: #0F172A;")
        header_layout.addWidget(title_label)
        header_layout.addStretch()

        close_btn = QPushButton()
        close_btn.setFixedSize(32, 32)
        close_btn.setIcon(qta.icon('fa5s.times', color='#64748B'))
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
                border-radius: 4px;
            }
            QPushButton:hover { background-color: #F1F5F9; }
            QPushButton:pressed { background-color: #E2E8F0; }
        """)
        close_btn.clicked.connect(self.reject)
        header_layout.addWidget(close_btn)

        header.setStyleSheet("""
            QWidget {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #F8FAFC, stop:1 #FFFFFF);
                border-bottom: 1px solid #E2E8F0;
            }
        """)
        main_layout.addWidget(header)

        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(32, 32, 32, 28)
        content_layout.setSpacing(20)

        question_label = QLabel(
            "Apakah Anda yakin ingin mereset semua data?"
        )
        question_font = QFont("Segoe UI", 11, QFont.Medium)
        question_label.setFont(question_font)
        question_label.setStyleSheet("color: #1E293B;")
        question_label.setWordWrap(True)
        content_layout.addWidget(question_label)

        warning_label = QLabel("Tindakan ini akan menghapus:")
        warning_font = QFont("Segoe UI", 9, QFont.Normal)
        warning_label.setFont(warning_font)
        warning_label.setStyleSheet("color: #64748B; margin-top: 8px;")
        warning_label.setWordWrap(True)
        content_layout.addWidget(warning_label)

        items_widget = QWidget()
        items_layout = QVBoxLayout(items_widget)
        items_layout.setContentsMargins(20, 4, 0, 8)
        items_layout.setSpacing(10)

        items = [
            "File yang dipilih",
            "Hasil ekstraksi OCR",
            "Data tabel",
            "Semua editan yang telah dilakukan"
        ]

        for item in items:
            item_label = QLabel(f"• {item}")
            item_font = QFont("Segoe UI", 9, QFont.Normal)
            item_label.setFont(item_font)
            item_label.setStyleSheet("color: #475569;")
            item_label.setWordWrap(True)
            item_label.setMinimumHeight(22)
            items_layout.addWidget(item_label)

        content_layout.addWidget(items_widget)
        content_layout.addStretch()

        button_layout = QHBoxLayout()
        button_layout.setSpacing(12)
        button_layout.addStretch()

        cancel_btn = QPushButton("Batal")
        cancel_btn.setFixedSize(100, 36)
        cancel_btn.setFont(QFont("Segoe UI", 9, QFont.Medium))
        cancel_btn.setStyleSheet("""
            QPushButton {
                background-color: #FFFFFF;
                color: #475569;
                border: 1.5px solid #E2E8F0;
                border-radius: 6px;
            }
            QPushButton:hover {
                background-color: #F8FAFC;
                border: 1.5px solid #2563EB;
                color: #2563EB;
            }
            QPushButton:pressed {
                background-color: #F1F5F9;
                border: 1.5px solid #1D4ED8;
            }
        """)
        cancel_btn.clicked.connect(self.reject)
        button_layout.addWidget(cancel_btn)

        reset_btn = QPushButton("Reset")
        reset_btn.setFixedSize(100, 36)
        reset_btn.setFont(QFont("Segoe UI", 9, QFont.Medium))
        reset_btn.setStyleSheet("""
            QPushButton {
                background-color: #DC2626;
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
            }
            QPushButton:hover { background-color: #B91C1C; }
            QPushButton:pressed { background-color: #991B1B; }
        """)
        reset_btn.clicked.connect(self.accept)
        button_layout.addWidget(reset_btn)

        content_layout.addLayout(button_layout)
        content_widget.setStyleSheet("background-color: #FFFFFF;")
        main_layout.addWidget(content_widget)

        self.setStyleSheet("""
            QDialog {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 8px;
            }
        """)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        shadow_rect = QRect(2, 2, self.width() - 4, self.height() - 4)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 15))
        painter.drawRoundedRect(shadow_rect, 8, 8)

        bg_rect = QRect(0, 0, self.width() - 2, self.height() - 2)
        painter.setBrush(QColor("#FFFFFF"))
        pen = QPen(QColor("#E2E8F0"))
        pen.setWidth(1)
        painter.setPen(pen)
        painter.drawRoundedRect(bg_rect, 8, 8)

        super().paintEvent(event)

    def showEvent(self, event):
        if self.parent_window:
            parent_rect = self.parent_window.geometry()
            x = parent_rect.x() + (parent_rect.width() - self.width()) // 2
            y = parent_rect.y() + (parent_rect.height() - self.height()) // 2
            self.move(x, y)
        super().showEvent(event)


class ExportSuccessDialog(QDialog):
    # Modern Professional Export Success Dialog

    def __init__(self, parent=None, file_path=None):
        super().__init__(parent)
        self.setWindowTitle("Ekspor Berhasil")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setModal(True)
        self.setFixedSize(500, 280)
        self.file_path = file_path or ""
        self.parent_window = parent

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        header = QWidget()
        header.setFixedHeight(60)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(24, 0, 24, 0)
        header_layout.setSpacing(12)

        icon_label = QLabel()
        icon_label.setFixedSize(32, 32)
        icon_pixmap = qta.icon(
            'fa5s.check-circle', color='#10B981'
        ).pixmap(32, 32)
        icon_label.setPixmap(icon_pixmap)
        header_layout.addWidget(icon_label)

        title_label = QLabel("Ekspor Berhasil")
        title_font = QFont("Segoe UI", 14, QFont.Bold)
        title_label.setFont(title_font)
        title_label.setStyleSheet("color: #0F172A;")
        header_layout.addWidget(title_label)
        header_layout.addStretch()

        close_btn = QPushButton()
        close_btn.setFixedSize(32, 32)
        close_btn.setIcon(qta.icon('fa5s.times', color='#64748B'))
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
                border-radius: 4px;
            }
            QPushButton:hover { background-color: #F1F5F9; }
            QPushButton:pressed { background-color: #E2E8F0; }
        """)
        close_btn.clicked.connect(self.accept)
        header_layout.addWidget(close_btn)

        header.setStyleSheet("""
            QWidget {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #F8FAFC, stop:1 #FFFFFF);
                border-bottom: 1px solid #E2E8F0;
            }
        """)
        main_layout.addWidget(header)

        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(32, 32, 32, 24)
        content_layout.setSpacing(20)

        message_label = QLabel("Data berhasil diekspor ke file berikut:")
        message_font = QFont("Segoe UI", 10, QFont.Normal)
        message_label.setFont(message_font)
        message_label.setStyleSheet("color: #475569;")
        content_layout.addWidget(message_label)

        file_widget = QWidget()
        file_widget.setStyleSheet("""
            QWidget {
                background-color: #F8FAFC;
                border: 1px solid #E2E8F0;
                border-radius: 6px;
            }
        """)
        file_layout = QVBoxLayout(file_widget)
        file_layout.setContentsMargins(16, 12, 16, 12)
        file_layout.setSpacing(4)

        file_name_label = QLabel(
            Path(self.file_path).name if self.file_path else ""
        )
        file_name_font = QFont("Segoe UI", 10, QFont.Medium)
        file_name_label.setFont(file_name_font)
        file_name_label.setStyleSheet("color: #1E293B;")
        file_name_label.setWordWrap(True)
        file_layout.addWidget(file_name_label)

        if self.file_path:
            file_path_label = QLabel(str(self.file_path))
            file_path_font = QFont("Segoe UI", 8, QFont.Normal)
            file_path_label.setFont(file_path_font)
            file_path_label.setStyleSheet("color: #64748B;")
            file_path_label.setWordWrap(True)
            file_layout.addWidget(file_path_label)

        content_layout.addWidget(file_widget)
        content_layout.addStretch()

        button_layout = QHBoxLayout()
        button_layout.setSpacing(12)
        button_layout.addStretch()

        ok_btn = QPushButton("Baik")
        ok_btn.setFixedSize(100, 36)
        ok_btn.setFont(QFont("Segoe UI", 9, QFont.Medium))
        ok_btn.setStyleSheet("""
            QPushButton {
                background-color: #2563EB;
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
            }
            QPushButton:hover { background-color: #1D4ED8; }
            QPushButton:pressed { background-color: #1E40AF; }
        """)
        ok_btn.clicked.connect(self.accept)
        button_layout.addWidget(ok_btn)

        content_layout.addLayout(button_layout)
        content_widget.setStyleSheet("background-color: #FFFFFF;")
        main_layout.addWidget(content_widget)

        self.setStyleSheet("""
            QDialog {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 8px;
            }
        """)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        shadow_rect = QRect(2, 2, self.width() - 4, self.height() - 4)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 15))
        painter.drawRoundedRect(shadow_rect, 8, 8)

        bg_rect = QRect(0, 0, self.width() - 2, self.height() - 2)
        painter.setBrush(QColor("#FFFFFF"))
        pen = QPen(QColor("#E2E8F0"))
        pen.setWidth(1)
        painter.setPen(pen)
        painter.drawRoundedRect(bg_rect, 8, 8)

        super().paintEvent(event)

    def showEvent(self, event):
        if self.parent_window:
            parent_rect = self.parent_window.geometry()
            x = parent_rect.x() + (parent_rect.width() - self.width()) // 2
            y = parent_rect.y() + (parent_rect.height() - self.height()) // 2
            self.move(x, y)
        super().showEvent(event)


class ExportErrorDialog(QDialog):
    # Modern Professional Export Error Dialog

    def __init__(self, parent=None, error_message=None):
        super().__init__(parent)
        self.setWindowTitle("Kesalahan Ekspor")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setModal(True)
        self.setFixedSize(500, 280)
        self.error_message = (
            error_message or "Terjadi kesalahan saat mengekspor data."
        )
        self.parent_window = parent

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        header = QWidget()
        header.setFixedHeight(60)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(24, 0, 24, 0)
        header_layout.setSpacing(12)

        icon_label = QLabel()
        icon_label.setFixedSize(32, 32)
        icon_pixmap = qta.icon(
            'fa5s.exclamation-circle', color='#EF4444'
        ).pixmap(32, 32)
        icon_label.setPixmap(icon_pixmap)
        header_layout.addWidget(icon_label)

        title_label = QLabel("Kesalahan Ekspor")
        title_font = QFont("Segoe UI", 14, QFont.Bold)
        title_label.setFont(title_font)
        title_label.setStyleSheet("color: #0F172A;")
        header_layout.addWidget(title_label)
        header_layout.addStretch()

        close_btn = QPushButton()
        close_btn.setFixedSize(32, 32)
        close_btn.setIcon(qta.icon('fa5s.times', color='#64748B'))
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
                border-radius: 4px;
            }
            QPushButton:hover { background-color: #F1F5F9; }
            QPushButton:pressed { background-color: #E2E8F0; }
        """)
        close_btn.clicked.connect(self.reject)
        header_layout.addWidget(close_btn)

        header.setStyleSheet("""
            QWidget {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #F8FAFC, stop:1 #FFFFFF);
                border-bottom: 1px solid #E2E8F0;
            }
        """)
        main_layout.addWidget(header)

        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(32, 32, 32, 24)
        content_layout.setSpacing(20)

        message_label = QLabel(
            "Gagal mengekspor data. Detail kesalahan:"
        )
        message_font = QFont("Segoe UI", 10, QFont.Normal)
        message_label.setFont(message_font)
        message_label.setStyleSheet("color: #475569;")
        content_layout.addWidget(message_label)

        error_widget = QWidget()
        error_widget.setStyleSheet("""
            QWidget {
                background-color: #FEF2F2;
                border: 1px solid #FECACA;
                border-radius: 6px;
            }
        """)
        error_layout = QVBoxLayout(error_widget)
        error_layout.setContentsMargins(16, 12, 16, 12)
        error_layout.setSpacing(4)

        error_label = QLabel(self.error_message)
        error_font = QFont("Segoe UI", 9, QFont.Normal)
        error_label.setFont(error_font)
        error_label.setStyleSheet("color: #991B1B;")
        error_label.setWordWrap(True)
        error_layout.addWidget(error_label)

        content_layout.addWidget(error_widget)
        content_layout.addStretch()

        button_layout = QHBoxLayout()
        button_layout.setSpacing(12)
        button_layout.addStretch()

        ok_btn = QPushButton("Baik")
        ok_btn.setFixedSize(100, 36)
        ok_btn.setFont(QFont("Segoe UI", 9, QFont.Medium))
        ok_btn.setStyleSheet("""
            QPushButton {
                background-color: #DC2626;
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
            }
            QPushButton:hover { background-color: #B91C1C; }
            QPushButton:pressed { background-color: #991B1B; }
        """)
        ok_btn.clicked.connect(self.reject)
        button_layout.addWidget(ok_btn)

        content_layout.addLayout(button_layout)
        content_widget.setStyleSheet("background-color: #FFFFFF;")
        main_layout.addWidget(content_widget)

        self.setStyleSheet("""
            QDialog {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 8px;
            }
        """)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        shadow_rect = QRect(2, 2, self.width() - 4, self.height() - 4)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 15))
        painter.drawRoundedRect(shadow_rect, 8, 8)

        bg_rect = QRect(0, 0, self.width() - 2, self.height() - 2)
        painter.setBrush(QColor("#FFFFFF"))
        pen = QPen(QColor("#E2E8F0"))
        pen.setWidth(1)
        painter.setPen(pen)
        painter.drawRoundedRect(bg_rect, 8, 8)

        super().paintEvent(event)

    def showEvent(self, event):
        if self.parent_window:
            parent_rect = self.parent_window.geometry()
            x = parent_rect.x() + (parent_rect.width() - self.width()) // 2
            y = parent_rect.y() + (parent_rect.height() - self.height()) // 2
            self.move(x, y)
        super().showEvent(event)


class OCRCompleteDialog(QDialog):
    # ✅ MODIFIKASI 4D: tambahkan parameter num_invalid_rows

    def __init__(
        self,
        parent=None,
        is_append_mode=False,
        num_rows=None,
        total_rows=None,
        num_files=None,
        processing_time=None,
        num_invalid_rows=0      # ← parameter baru untuk info validasi
    ):
        super().__init__(parent)
        self.setWindowTitle("OCR Selesai")
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint)
        self.setModal(True)

        # ✅ MODIFIKASI 4E: sesuaikan tinggi dialog jika ada peringatan
        # dialog lebih tinggi kalau ada baris invalid supaya teks muat
        dialog_height = 280 if num_invalid_rows and num_invalid_rows > 0 else 240
        self.setFixedSize(480, dialog_height)

        self.is_append_mode = is_append_mode
        self.num_rows = num_rows or 0
        self.total_rows = total_rows or 0
        self.num_files = num_files or 1
        self.processing_time = processing_time or 0.0
        self.num_invalid_rows = num_invalid_rows or 0   # ← simpan nilai

        self.parent_window = parent

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        header = QWidget()
        header.setFixedHeight(60)
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(24, 0, 24, 0)
        header_layout.setSpacing(12)

        icon_label = QLabel()
        icon_label.setFixedSize(32, 32)
        icon_pixmap = qta.icon(
            'fa5s.check-circle', color='#10B981'
        ).pixmap(32, 32)
        icon_label.setPixmap(icon_pixmap)
        header_layout.addWidget(icon_label)

        title_label = QLabel("OCR Selesai")
        title_font = QFont("Segoe UI", 14, QFont.Bold)
        title_label.setFont(title_font)
        title_label.setStyleSheet("color: #0F172A;")
        header_layout.addWidget(title_label)
        header_layout.addStretch()

        close_btn = QPushButton()
        close_btn.setFixedSize(32, 32)
        close_btn.setIcon(qta.icon('fa5s.times', color='#64748B'))
        close_btn.setStyleSheet("""
            QPushButton {
                background-color: transparent;
                border: none;
                border-radius: 4px;
            }
            QPushButton:hover { background-color: #F1F5F9; }
            QPushButton:pressed { background-color: #E2E8F0; }
        """)
        close_btn.clicked.connect(self.accept)
        header_layout.addWidget(close_btn)

        header.setStyleSheet("""
            QWidget {
                background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                    stop:0 #F8FAFC, stop:1 #FFFFFF);
                border-bottom: 1px solid #E2E8F0;
            }
        """)
        main_layout.addWidget(header)

        content_widget = QWidget()
        content_layout = QVBoxLayout(content_widget)
        content_layout.setContentsMargins(32, 32, 32, 24)
        content_layout.setSpacing(16)

        # hitung nilai aman untuk ditampilkan
        num_rows_val = num_rows if num_rows and num_rows > 0 else 0
        num_files_val = num_files if num_files and num_files > 0 else 1
        time_value = (
            processing_time if processing_time and processing_time > 0
            else 0.0
        )
        num_invalid_val = num_invalid_rows or 0

        # ✅ MODIFIKASI 4E: teks dialog menyesuaikan hasil validasi
        if is_append_mode:
            rows_count = num_rows_val
            total_count = (
                total_rows if total_rows and total_rows > 0 else rows_count
            )
            success_text = (
                f"Berhasil menambahkan {rows_count} baris baru dari "
                f"{num_files_val} berkas.\n"
                f"Total data: {total_count} baris. "
                f"Waktu proses: {time_value:.1f} detik."
            )
        else:
            if num_invalid_val > 0:
                # ada baris yang tidak lolos validasi, tampilkan peringatan
                success_text = (
                    f"Berhasil mengekstrak {num_rows_val} baris dari "
                    f"{num_files_val} berkas.\n"
                    f"Waktu proses: {time_value:.1f} detik."
                )
            else:
                # semua baris lolos validasi
                success_text = (
                    f"Berhasil mengekstrak {num_rows_val} baris dari "
                    f"{num_files_val} berkas.\n"
                    f"Waktu proses: {time_value:.1f} detik.\n"
                    f"✓ Semua data lolos validasi."
                )

        message_label = QLabel(success_text)
        message_font = QFont("Segoe UI", 10, QFont.Normal)
        message_label.setFont(message_font)
        message_label.setStyleSheet(
            "color: #475569; background-color: transparent;"
        )
        message_label.setWordWrap(True)
        content_layout.addWidget(message_label)

        # ✅ MODIFIKASI 4E: tampilkan kotak peringatan merah jika ada baris invalid
        if num_invalid_val > 0 and not is_append_mode:
            warning_widget = QWidget()
            warning_widget.setStyleSheet("""
                QWidget {
                    background-color: #FEF2F2;
                    border: 1px solid #FECACA;
                    border-radius: 6px;
                }
            """)
            warning_layout = QVBoxLayout(warning_widget)
            warning_layout.setContentsMargins(16, 10, 16, 10)

            warning_label = QLabel(
                f"⚠  {num_invalid_val} baris ditandai merah karena "
                f"inkonsistensi data (misalnya Total Muatan tidak sesuai "
                f"dengan penjumlahan kolom). Harap periksa dan perbaiki "
                f"sebelum mengekspor."
            )
            warning_font = QFont("Segoe UI", 9, QFont.Normal)
            warning_label.setFont(warning_font)
            warning_label.setStyleSheet("color: #991B1B;")
            warning_label.setWordWrap(True)
            warning_layout.addWidget(warning_label)

            content_layout.addWidget(warning_widget)

        content_layout.addStretch()

        button_layout = QHBoxLayout()
        button_layout.setSpacing(12)
        button_layout.addStretch()

        ok_btn = QPushButton("Baik")
        ok_btn.setFixedSize(100, 36)
        ok_btn.setFont(QFont("Segoe UI", 9, QFont.Medium))
        ok_btn.setStyleSheet("""
            QPushButton {
                background-color: #2563EB;
                color: #FFFFFF;
                border: none;
                border-radius: 6px;
            }
            QPushButton:hover { background-color: #1D4ED8; }
            QPushButton:pressed { background-color: #1E40AF; }
        """)
        ok_btn.clicked.connect(self.accept)
        button_layout.addWidget(ok_btn)

        content_layout.addLayout(button_layout)
        content_widget.setStyleSheet("background-color: #FFFFFF;")
        main_layout.addWidget(content_widget)

        self.setStyleSheet("""
            QDialog {
                background-color: #FFFFFF;
                border: 1px solid #E2E8F0;
                border-radius: 8px;
            }
        """)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        shadow_rect = QRect(2, 2, self.width() - 4, self.height() - 4)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 15))
        painter.drawRoundedRect(shadow_rect, 8, 8)

        bg_rect = QRect(0, 0, self.width() - 2, self.height() - 2)
        painter.setBrush(QColor("#FFFFFF"))
        pen = QPen(QColor("#E2E8F0"))
        pen.setWidth(1)
        painter.setPen(pen)
        painter.drawRoundedRect(bg_rect, 8, 8)

        super().paintEvent(event)

    def showEvent(self, event):
        if self.parent_window:
            parent_rect = self.parent_window.geometry()
            x = parent_rect.x() + (parent_rect.width() - self.width()) // 2
            y = parent_rect.y() + (parent_rect.height() - self.height()) // 2
            self.move(x, y)
        super().showEvent(event)


class MainWindow(QMainWindow):
    # window utama aplikasi

    def __init__(self):
        super().__init__()
        self.current_file = None
        self.ocr_results = None
        self.ocr_worker = None
        self.edited_cells = {}
        self.existing_table_data = []

        self.init_ui()

    def _get_icon(self, name: str, **kwargs):
        return qta.icon(name, **kwargs)

    def load_stylesheet(self):
        style_path = Path(__file__).parent / 'styles.qss'
        if style_path.exists():
            with open(style_path, 'r', encoding='utf-8') as f:
                self.setStyleSheet(f.read())

    def init_ui(self):
        self.setWindowTitle("OCR Sistem Informasi Pencatat Wilayah")
        self.setMinimumSize(1400, 900)
        self.setWindowIcon(self._get_icon('fa5s.table', color='#2563EB'))

        self.load_stylesheet()

        central_widget = QWidget()
        self.setCentralWidget(central_widget)

        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(20, 20, 20, 16)
        main_layout.setSpacing(16)

        file_group = self.create_file_selection_group()
        main_layout.addWidget(file_group)

        table_group = self.create_table_group()
        main_layout.addWidget(table_group)

        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_bar.setTextVisible(True)
        self.progress_bar.setMinimumHeight(30)
        self.progress_bar.setMaximumHeight(30)
        main_layout.addWidget(self.progress_bar)

        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.update_status("Siap - Pilih file untuk memulai")

    def create_file_selection_group(self):
        group = QGroupBox("Opsi")
        main_layout = QHBoxLayout()
        main_layout.setSpacing(20)
        main_layout.setContentsMargins(20, 16, 20, 16)
        main_layout.setAlignment(Qt.AlignTop)

        left_column = QVBoxLayout()
        left_column.setSpacing(0)
        left_column.setContentsMargins(0, 0, 0, 0)
        left_column.setAlignment(Qt.AlignTop)

        browse_btn = QPushButton(" Pilih File Gambar")
        browse_btn.setIcon(self._get_icon('fa5s.folder-open', color='#64748B'))
        browse_btn.setObjectName("browse_btn")
        browse_btn.clicked.connect(self.browse_file)
        browse_btn.setMinimumWidth(200)
        browse_btn.setMinimumHeight(110)
        browse_btn.setMaximumWidth(200)
        browse_btn.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)
        browse_btn.setStyleSheet("""
            QPushButton {
                font-size: 9pt;
                font-weight: 600;
                padding: 0px 12px;
            }
        """)
        left_column.addWidget(browse_btn, stretch=1)

        left_widget = QWidget()
        left_widget.setLayout(left_column)
        left_widget.setFixedWidth(200)
        left_widget.setFixedHeight(110)
        left_widget.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        main_layout.addWidget(left_widget)

        self.file_list = QListWidget()
        self.file_list.setMinimumHeight(110)
        self.file_list.setMaximumHeight(110)
        self.file_list.setDragDropMode(QAbstractItemView.InternalMove)
        self.file_list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.file_list.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.file_list.setStyleSheet("""
            QListWidget {
                border: 2px dashed #CBD5E1;
                border-radius: 6px;
                padding: 6px;
            }
        """)
        self.file_list.setVisible(False)

        placeholder_label = QLabel(
            "📁 Pilih file gambar\n"
            "Gunakan drag & drop untuk mengubah urutan"
        )
        placeholder_label.setAlignment(Qt.AlignCenter)
        placeholder_label.setStyleSheet("""
            font-size: 8.5pt;
            color: #64748B;
            padding: 24px 20px;
            background-color: #FAFBFC;
            border: 2px dashed #CBD5E1;
            border-radius: 6px;
            line-height: 1.6;
        """)
        placeholder_label.setWordWrap(True)
        placeholder_label.setMinimumHeight(110)
        placeholder_label.setMaximumHeight(110)
        placeholder_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        placeholder_label.setVisible(True)
        self.file_list_placeholder = placeholder_label

        file_area_container = QWidget()
        file_area_layout = QVBoxLayout(file_area_container)
        file_area_layout.setContentsMargins(0, 0, 0, 0)
        file_area_layout.setSpacing(0)
        file_area_layout.setAlignment(Qt.AlignTop)
        file_area_layout.addWidget(placeholder_label)
        file_area_layout.addWidget(self.file_list)
        file_area_container.setSizePolicy(
            QSizePolicy.Expanding, QSizePolicy.Fixed
        )
        file_area_container.setFixedHeight(110)
        self.file_list.setParent(file_area_container)
        placeholder_label.setParent(file_area_container)
        main_layout.addWidget(file_area_container, stretch=1)

        right_grid = QGridLayout()
        right_grid.setSpacing(8)
        right_grid.setContentsMargins(0, 0, 0, 0)

        self.start_btn = QPushButton(" Mulai OCR")
        self.start_btn.setIcon(self._get_icon('fa5s.play', color='white'))
        self.start_btn.setObjectName("start_btn")
        self.start_btn.clicked.connect(self.start_ocr)
        self.start_btn.setEnabled(False)
        self.start_btn.setMinimumHeight(41)
        self.start_btn.setMaximumHeight(41)
        self.start_btn.setStyleSheet("""
            QPushButton {
                font-size: 9pt;
                font-weight: 600;
                padding: 0px 12px;
            }
        """)
        right_grid.addWidget(self.start_btn, 0, 0)

        self.sort_btn = QPushButton(" Urutkan")
        self.sort_btn.setIcon(
            self._get_icon('fa5s.sort-amount-down', color='#2563EB')
        )
        self.sort_btn.setObjectName("sort_btn")
        self.sort_btn.clicked.connect(self.sort_table)
        self.sort_btn.setEnabled(False)
        self.sort_btn.setMinimumHeight(41)
        self.sort_btn.setMaximumHeight(41)
        self.sort_btn.setToolTip(
            "Urutkan tabel berdasarkan Kode SLS (↑) dan Sub-SLS (↓)"
        )
        self.sort_btn.setStyleSheet("""
            QPushButton {
                font-size: 9pt;
                font-weight: 600;
                padding: 0px 12px;
            }
        """)
        right_grid.addWidget(self.sort_btn, 0, 1)

        self.reset_btn = QPushButton(" Reset")
        self.reset_btn.setIcon(
            self._get_icon('fa5s.redo', color='#64748B')
        )
        self.reset_btn.setObjectName("reset_btn")
        self.reset_btn.clicked.connect(self.reset_all)
        self.reset_btn.setEnabled(False)
        self.reset_btn.setMinimumHeight(41)
        self.reset_btn.setMaximumHeight(41)
        self.reset_btn.setStyleSheet("""
            QPushButton {
                font-size: 9pt;
                font-weight: 600;
                padding: 0px 12px;
            }
        """)
        right_grid.addWidget(self.reset_btn, 1, 0)

        export_btn = QPushButton(" Ekspor")
        export_btn.setIcon(
            self._get_icon('fa5s.file-export', color='white')
        )
        export_btn.setObjectName("exportButton")
        export_btn.clicked.connect(self.export_results)
        export_btn.setEnabled(False)
        export_btn.setMinimumHeight(41)
        export_btn.setMaximumHeight(41)
        export_btn.setStyleSheet("""
            QPushButton {
                font-size: 9pt;
                font-weight: 600;
                padding: 0px 12px;
            }
        """)
        self.export_button = export_btn
        right_grid.addWidget(export_btn, 1, 1)

        right_widget = QWidget()
        right_widget.setLayout(right_grid)
        right_widget.setFixedWidth(250)
        right_widget.setFixedHeight(110)
        right_widget.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        main_layout.addWidget(right_widget)

        group.setLayout(main_layout)
        group.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        return group

    def create_table_group(self):
        group = QGroupBox("Tabel")
        layout = QVBoxLayout()
        layout.setContentsMargins(20, 20, 20, 16)
        layout.setSpacing(12)

        self.table = CustomTableWidget()
        self.table.parent_window = self
        self.table.setColumnCount(16)
        self.table.setRowCount(10)

        self.table.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.table.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.table.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.table.setMinimumWidth(600)

        row_height = 35
        self.table.verticalHeader().setDefaultSectionSize(row_height)
        self.table.verticalHeader().setMinimumSectionSize(30)
        self.table.setAlternatingRowColors(True)

        self._table_row_height = row_height
        self._table_border_height = 4

        def calculate_table_height():
            self.update_table_height()

        QTimer.singleShot(50, calculate_table_height)

        self.table.setItemDelegate(CellDelegate())

        headers = [
            "Kode\nSLS/Non-SLS",
            "Kode\nSub-SLS",
            "Nama\nSLS/Non-SLS",
            "Perkiraan\nJumlah Muatan\nKK (Keluarga)",
            "Bangunan\nTempat Tinggal\n(BTT)",
            "Bangunan\nTempat Tinggal\nKosong\n(BTT Kosong)",
            "Bangunan\nKhusus Usaha\n(BKU)",
            "Bangunan\nBukan Tempat\nTinggal\nnon Usaha",
            "Perkiraan\nJumlah Muatan\nUsaha",
            "Total\nMuatan",
            "Nama Wilayah\nKonsentrasi\nEkonomi",
            "Jumlah Shift\nPola Kerja\nKonsentrasi\nEkonomi",
            "Jam\nOperasional",
            "Contact Person\nTelepon/Email",
            "Muatan\nDominan",
            "Perubahan\nbatas (reko)?\n1 = Ya\n2 = Tidak"
        ]
        self.table.setHorizontalHeaderLabels(headers)

        header_delegate = HeaderDelegate(self.table)
        self.table.horizontalHeader().setItemDelegate(header_delegate)

        for i in range(10):
            self.table.setVerticalHeaderItem(
                i, QTableWidgetItem(str(i + 1))
            )

        self.table.verticalHeader().setFixedWidth(40)

        header = self.table.horizontalHeader()
        header.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)

        for i, min_width in enumerate(DEFAULT_MIN_COLUMN_WIDTHS):
            header.setMinimumSectionSize(min_width)

        header.setSectionResizeMode(QHeaderView.Interactive)
        header.setStretchLastSection(True)

        for i in range(16):
            if i < len(DEFAULT_MIN_COLUMN_WIDTHS):
                header.resizeSection(i, DEFAULT_MIN_COLUMN_WIDTHS[i])
            else:
                header.resizeSection(i, 120)

        self._table_header = header

        def initial_resize():
            total_width = self.table.viewport().width()
            if total_width > 0:
                total_min_width = sum(DEFAULT_MIN_COLUMN_WIDTHS)
                if total_width > total_min_width:
                    excess_width = total_width - total_min_width
                    for i in range(16):
                        if i < len(DEFAULT_MIN_COLUMN_WIDTHS):
                            min_width = DEFAULT_MIN_COLUMN_WIDTHS[i]
                            proportion = min_width / total_min_width
                            new_width = min_width + (
                                excess_width * proportion
                            )
                            header.resizeSection(i, int(new_width))

        QTimer.singleShot(100, initial_resize)

        self.table.setWordWrap(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectItems)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.setCornerButtonEnabled(True)
        self.table.setFocusPolicy(Qt.StrongFocus)

        if self.table.rowCount() > 0 and self.table.columnCount() > 0:
            self.table.setCurrentCell(0, 0)
            self.table.setFocus()

        self.table.setEditTriggers(
            QTableWidget.SelectedClicked |
            QTableWidget.EditKeyPressed |
            QTableWidget.DoubleClicked |
            QTableWidget.AnyKeyPressed
        )
        self.table.itemChanged.connect(self.on_cell_edited)

        self.create_floating_row_buttons()

        layout.addWidget(self.table)
        group.setLayout(layout)
        return group

    def create_floating_row_buttons(self):
        add_btn = QPushButton()
        add_btn.setIcon(
            self._get_icon('fa5s.plus', color='#10B981', scale_factor=0.6)
        )
        add_btn.setToolTip("Tambah baris di bawah")
        add_btn.setObjectName("floating_btn")
        add_btn.clicked.connect(self.add_row_at_hover)
        add_btn.hide()

        remove_btn = QPushButton()
        remove_btn.setIcon(
            self._get_icon('fa5s.minus', color='#EF4444', scale_factor=0.6)
        )
        remove_btn.setToolTip("Hapus baris ini")
        remove_btn.setObjectName("floating_btn")
        remove_btn.clicked.connect(self.remove_row_at_hover)
        remove_btn.hide()

        self.table.add_row_floating_btn = add_btn
        self.table.remove_row_floating_btn = remove_btn

    def browse_file(self):
        file_paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Pilih File Gambar (Multi-select untuk batch)",
            str(Path.home()),
            "File Gambar (*.png *.jpg *.jpeg);;Semua File (*.*)"
        )

        if file_paths:
            self.current_files = file_paths
            self.populate_file_list(file_paths)
            self.file_list.setVisible(True)
            self.file_list_placeholder.setVisible(False)

            if len(file_paths) == 1:
                self.update_status(
                    "✓ 1 file dimuat - Klik 'Mulai OCR' untuk memproses"
                )
            else:
                self.update_status(
                    f"✓ {len(file_paths)} file dimuat - "
                    f"Drag & drop untuk mengubah urutan"
                )

            self.start_btn.setEnabled(True)
            self.reset_btn.setEnabled(True)

    def populate_file_list(self, file_paths):
        self.file_list.clear()

        for file_path in file_paths:
            file_name = Path(file_path).name
            item = QListWidgetItem()

            ext = Path(file_path).suffix.lower()
            if ext in ['.png']:
                icon = self._get_icon(
                    'fa5s.file-image', color='#8B5CF6'
                )
            elif ext in ['.jpg', '.jpeg']:
                icon = self._get_icon(
                    'fa5s.file-image', color='#3B82F6'
                )
            else:
                icon = self._get_icon('fa5s.file', color='#64748B')

            item.setIcon(icon)
            item.setText(file_name)
            item.setData(Qt.UserRole, file_path)
            item.setToolTip(file_path)
            self.file_list.addItem(item)

    def get_ordered_file_paths(self):
        file_paths = []
        for i in range(self.file_list.count()):
            item = self.file_list.item(i)
            file_path = item.data(Qt.UserRole)
            file_paths.append(file_path)
        return file_paths

    def start_ocr(self):
        if not hasattr(self, 'current_files') or not self.current_files:
            return

        ordered_files = self.get_ordered_file_paths()

        self.start_btn.setEnabled(False)
        self.enable_export_buttons(False)

        self.progress_bar.setVisible(True)
        self.progress_bar.setValue(0)
        self.progress_bar.setFormat("Menginisialisasi...")

        self._save_existing_table_data()

        self.ocr_worker = OCRWorker(ordered_files)
        self.ocr_worker.progress.connect(self.on_progress)
        self.ocr_worker.finished.connect(self.on_ocr_finished)
        self.ocr_worker.error.connect(self.on_ocr_error)
        self.ocr_worker.start()

        self.update_status("Memproses...")

    def on_progress(self, percentage: int, stage: str):
        self.progress_bar.setValue(percentage)
        self.progress_bar.setFormat(f"{percentage}% - {stage}")
        self.update_status(stage)

    def on_ocr_finished(self, results: dict):
        # handle penyelesaian OCR dengan append mode
        new_table_data = results['table']

        # ✅ MODIFIKASI 4B: ambil info validasi dari metadata
        num_invalid = results['metadata'].get('num_invalid_rows', 0)

        if self.existing_table_data:
            combined_data = self.existing_table_data + new_table_data

            new_rows = len(new_table_data)
            existing_rows = len(self.existing_table_data)
            total_rows = len(combined_data)

            results['metadata']['new_rows'] = new_rows
            results['metadata']['existing_rows'] = existing_rows
            results['metadata']['total_rows'] = total_rows
            results['metadata']['num_rows'] = total_rows

            self.existing_table_data = combined_data
            results['table'] = combined_data

            # ✅ MODIFIKASI 4B: status bar dengan info validasi
            if num_invalid > 0:
                status_msg = (
                    f"✓ Ditambahkan {new_rows} baris baru! "
                    f"Total: {total_rows} baris "
                    f"(existing: {existing_rows} + baru: {new_rows}) | "
                    f"⚠ {num_invalid} baris perlu diperiksa | Siap ekspor"
                )
            else:
                status_msg = (
                    f"✓ Ditambahkan {new_rows} baris baru! "
                    f"Total: {total_rows} baris "
                    f"(existing: {existing_rows} + baru: {new_rows}) | "
                    f"✓ Semua data valid | Siap ekspor"
                )
        else:
            self.existing_table_data = new_table_data

            # ✅ MODIFIKASI 4B: status bar dengan info validasi untuk first scan
            num_rows = results['metadata']['num_rows']
            total_time = results['metadata']['total_time']

            if num_invalid > 0:
                status_msg = (
                    f"✓ Selesai! {num_rows} baris diekstrak dalam "
                    f"{total_time:.1f} detik | "
                    f"⚠ {num_invalid} baris perlu diperiksa | Siap ekspor"
                )
            else:
                status_msg = (
                    f"✓ Selesai! {num_rows} baris diekstrak dalam "
                    f"{total_time:.1f} detik | "
                    f"✓ Semua data valid | Siap ekspor"
                )

        self.ocr_results = results
        self.progress_bar.setVisible(False)
        self.populate_table(results['table'])

        self.start_btn.setEnabled(True)
        self.sort_btn.setEnabled(True)
        self.enable_export_buttons(True)
        self.update_status(status_msg)

        num_files = results['metadata'].get('num_files', 1)

        if self.existing_table_data and len(
            self.existing_table_data
        ) > len(new_table_data):
            # append mode
            dialog = OCRCompleteDialog(
                self,
                is_append_mode=True,
                num_rows=len(new_table_data),
                total_rows=len(self.existing_table_data),
                num_files=num_files,
                processing_time=results['metadata']['total_time'],
                num_invalid_rows=num_invalid   # ← tambahan
            )
            dialog.exec_()
        else:
            # ✅ MODIFIKASI 4C: kirim num_invalid_rows ke dialog
            dialog = OCRCompleteDialog(
                self,
                is_append_mode=False,
                num_rows=results['metadata']['num_rows'],
                total_rows=results['metadata']['num_rows'],
                num_files=num_files,
                processing_time=results['metadata']['total_time'],
                num_invalid_rows=num_invalid   # ← tambahan
            )
            dialog.exec_()

    def on_ocr_error(self, error_msg: str):
        self.progress_bar.setVisible(False)
        self.start_btn.setEnabled(True)
        self.update_status(f"✗ Error: {error_msg}")

        QMessageBox.critical(
            self,
            "Kesalahan OCR",
            f"Terjadi kesalahan saat memproses OCR:\n\n{error_msg}"
        )

    def populate_table(self, table_data, append_mode=False):
        # isi tabel dengan hasil OCR (support append mode dan validasi)
        self.table.blockSignals(True)

        if append_mode:
            current_row_count = 0
            for row_idx in range(self.table.rowCount()):
                has_data = False
                for col_idx in range(16):
                    item = self.table.item(row_idx, col_idx)
                    if item and item.text().strip():
                        has_data = True
                        break
                if has_data:
                    current_row_count += 1

            num_new_rows = len(table_data)
            total_rows = current_row_count + num_new_rows
            self.table.setRowCount(total_rows)
            start_row = current_row_count
        else:
            self.table.clearContents()
            num_rows = len(table_data)
            self.table.setRowCount(num_rows)
            start_row = 0

        total_rows = self.table.rowCount()
        for i in range(total_rows):
            self.table.setVerticalHeaderItem(
                i, QTableWidgetItem(str(i + 1))
            )

        self.update_table_height()

        for data_idx, row_data in enumerate(table_data):
            row_idx = start_row + data_idx

            # ✅ MODIFIKASI 4A: ambil status validasi dari row_data
            is_valid = row_data.get('is_valid', True)
            errors = row_data.get('errors', [])

            for ocr_col_idx in range(1, 17):
                gui_col_idx = ocr_col_idx - 1

                cell_data = row_data['cells'].get(ocr_col_idx, {})
                text = cell_data.get(
                    'text_final', cell_data.get('text', '')
                )
                confidence = cell_data.get('confidence', 0.0)

                item = QTableWidgetItem(text)

                # ✅ MODIFIKASI 4A: warna dan tooltip berdasarkan validasi
                if not is_valid:
                    # baris ini punya inkonsistensi data → merah terang
                    # override warna confidence dengan merah validasi
                    item.setBackground(QColor(255, 180, 180))

                    # tooltip berisi detail error dari validator
                    error_detail = (
                        '\n'.join(errors)
                        if errors else 'Data tidak konsisten'
                    )
                    item.setToolTip(
                        f"⚠ Validasi gagal:\n{error_detail}\n"
                        f"Confidence: {confidence*100:.1f}%"
                    )
                else:
                    # baris valid, warna berdasarkan confidence OCR
                    if text.strip():
                        if confidence >= 0.8:
                            item.setBackground(
                                QColor(200, 255, 200)  # Hijau
                            )
                        elif confidence >= 0.5:
                            item.setBackground(
                                QColor(255, 255, 200)  # Kuning
                            )
                        else:
                            item.setBackground(
                                QColor(255, 200, 200)  # Merah muda
                            )
                    else:
                        item.setBackground(
                            QColor(240, 240, 240)  # Abu-abu (kosong)
                        )

                    item.setToolTip(
                        f"Confidence: {confidence*100:.1f}%"
                    )

                self.table.setItem(row_idx, gui_col_idx, item)

        self.table.blockSignals(False)
        self.table.updateGeometry()

    def update_table_height(self):
        # update tinggi tabel berdasarkan jumlah baris
        row_height = getattr(self, '_table_row_height', 35)
        border_height = getattr(self, '_table_border_height', 4)

        total_rows = self.table.rowCount()
        header_height = self.table.horizontalHeader().height()
        if header_height == 0:
            header_height = 60

        if total_rows <= 10:
            display_rows = 10
            calculated_height = (
                header_height + (display_rows * row_height) + border_height
            )

            self.table.setSizePolicy(
                QSizePolicy.Expanding, QSizePolicy.Fixed
            )
            self.table.setFixedHeight(calculated_height)
            self.table.setMinimumHeight(calculated_height)
            self.table.setMaximumHeight(calculated_height)
        else:
            current_width = self.table.width()
            if current_width > 0:
                self.table.resize(current_width, self.table.height())

            self.table.setSizePolicy(
                QSizePolicy.Expanding, QSizePolicy.Expanding
            )

            min_height = header_height + (10 * row_height) + border_height
            self.table.setMinimumHeight(min_height)
            self.table.setMaximumHeight(16777215)
            self.table.updateGeometry()

    def _save_existing_table_data(self):
        # simpan data tabel yang ada sebelum scan baru (append mode)
        if self.table.rowCount() == 0:
            self.existing_table_data = []
            return

        existing_data = []
        num_rows = self.table.rowCount()

        for row_idx in range(num_rows):
            has_data = False
            row_data = {
                'row_index': len(existing_data),
                'cells': {}
            }

            for gui_col_idx in range(16):
                ocr_col_idx = gui_col_idx + 1
                item = self.table.item(row_idx, gui_col_idx)

                if item:
                    text = item.text().strip()
                    if text:
                        has_data = True
                        tooltip = item.toolTip()
                        confidence = 0.0

                        # ambil confidence dari tooltip
                        if 'Confidence:' in tooltip:
                            try:
                                conf_text = tooltip.split(
                                    'Confidence:'
                                )[1].split('%')[0].strip()
                                confidence = float(conf_text) / 100.0
                            except Exception:
                                pass

                        row_data['cells'][ocr_col_idx] = {
                            'text': text,
                            'text_final': text,
                            'confidence': confidence
                        }

            if has_data:
                existing_data.append(row_data)

        self.existing_table_data = existing_data

    def on_cell_edited(self, item: QTableWidgetItem):
        row = item.row()
        col = item.column()
        self.edited_cells[(row, col)] = item.text()

        # tandai cell yang diedit dengan warna biru muda
        item.setBackground(QColor(220, 220, 255))

        self.update_status(
            f"Sel diedit ({row+1}, {col+1}) | "
            f"Total edit: {len(self.edited_cells)}"
        )

    def add_row_at_hover(self):
        hovered_row = self.table.hovered_row
        if hovered_row < 0:
            return

        insert_pos = hovered_row + 1
        self.table.insertRow(insert_pos)

        for col in range(self.table.columnCount()):
            item = QTableWidgetItem("")
            item.setBackground(QColor(255, 255, 255))
            self.table.setItem(insert_pos, col, item)

        for i in range(self.table.rowCount()):
            self.table.setVerticalHeaderItem(
                i, QTableWidgetItem(str(i + 1))
            )

        self.update_table_height()
        self.update_status(
            f"✓ Baris ditambahkan di posisi {insert_pos + 1} "
            f"(Total: {self.table.rowCount()} baris)"
        )
        self.table.scrollToItem(self.table.item(insert_pos, 0))
        self.table.hide_floating_buttons()

    def remove_row_at_hover(self):
        hovered_row = self.table.hovered_row
        if hovered_row < 0:
            return

        self.table.hide_floating_buttons()
        self.table.removeRow(hovered_row)

        for i in range(self.table.rowCount()):
            self.table.setVerticalHeaderItem(
                i, QTableWidgetItem(str(i + 1))
            )

        self.update_table_height()
        self.update_status(
            f"✓ Baris {hovered_row + 1} dihapus "
            f"(Total: {self.table.rowCount()} baris)"
        )

    def sort_table(self):
        # urutkan berdasarkan Kode SLS (ASC) dan Sub-SLS (DESC)
        self.table.blockSignals(True)

        rows_data = []
        num_rows = self.table.rowCount()
        num_cols = self.table.columnCount()

        for row in range(num_rows):
            row_data = []
            for col in range(num_cols):
                item = self.table.item(row, col)
                row_data.append({
                    'text': item.text() if item else '',
                    'background': (
                        item.background() if item
                        else QColor(255, 255, 255)
                    ),
                    'tooltip': item.toolTip() if item else ''
                })
            rows_data.append(row_data)

        def sort_key(row):
            col0_text = row[0]['text']
            col0_val = int(
                ''.join(c for c in col0_text if c.isdigit()) or '0'
            )
            col1_text = row[1]['text']
            col1_val = int(
                ''.join(c for c in col1_text if c.isdigit()) or '0'
            )
            return (col0_val, -col1_val)

        rows_data.sort(key=sort_key)

        for row_idx, row_data in enumerate(rows_data):
            self.table.setVerticalHeaderItem(
                row_idx, QTableWidgetItem(str(row_idx + 1))
            )
            for col_idx, cell_data in enumerate(row_data):
                item = QTableWidgetItem(cell_data['text'])
                item.setBackground(cell_data['background'])
                item.setToolTip(cell_data['tooltip'])
                self.table.setItem(row_idx, col_idx, item)

        self.table.blockSignals(False)
        self.update_status(
            "✓ Tabel diurutkan otomatis (Kode SLS ↑, Sub-SLS ↓)"
        )

    def enable_export_buttons(self, enabled: bool):
        self.export_button.setEnabled(enabled)

    def export_results(self):
        if not self.ocr_results:
            QMessageBox.warning(
                self,
                "Tidak Ada Data",
                "Silakan jalankan OCR terlebih dahulu sebelum mengekspor."
            )
            return

        from PyQt5.QtWidgets import (
            QDialog, QVBoxLayout, QRadioButton,
            QDialogButtonBox, QLabel
        )

        dialog = QDialog(self)
        dialog.setWindowTitle("Pilih Format Ekspor")
        dialog.setMinimumWidth(350)

        layout = QVBoxLayout()
        layout.addWidget(QLabel("Pilih format ekspor:"))
        layout.addSpacing(8)

        excel_radio = QRadioButton("Excel (.xlsx) - Disarankan")
        excel_radio.setChecked(True)
        csv_radio = QRadioButton("CSV (.csv) - Teks biasa")
        json_radio = QRadioButton("JSON (.json) - Dengan metadata")
        html_radio = QRadioButton("HTML (.html) - Tampilan interaktif")

        layout.addWidget(excel_radio)
        layout.addWidget(csv_radio)
        layout.addWidget(json_radio)
        layout.addWidget(html_radio)

        buttons = QDialogButtonBox(
            QDialogButtonBox.Ok | QDialogButtonBox.Cancel
        )
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        dialog.setLayout(layout)

        if dialog.exec_() != QDialog.Accepted:
            return

        if excel_radio.isChecked():
            format_name = "excel"
            ext = "xlsx"
        elif csv_radio.isChecked():
            format_name = "csv"
            ext = "csv"
        elif json_radio.isChecked():
            format_name = "json"
            ext = "json"
        else:
            format_name = "html"
            ext = "html"

        format_label = (
            "Excel" if format_name == "excel"
            else "CSV" if format_name == "csv"
            else "JSON"
        )
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            f"Ekspor Hasil {format_label}",
            str(Path.home() / f"blok3_results.{ext}"),
            f"File {format_label} (*.{ext});;Semua File (*.*)"
        )

        if not file_path:
            return

        try:
            if format_name == 'excel':
                self.export_to_excel(file_path)
            elif format_name == 'csv':
                self.export_to_csv(file_path)
            elif format_name == 'json':
                self.export_to_json(file_path)
            elif format_name == 'html':
                self.export_to_html(file_path)

            self.update_status(f"✓ Diekspor ke {Path(file_path).name}")
            success_dialog = ExportSuccessDialog(self, file_path)
            success_dialog.exec_()

        except Exception as e:
            error_dialog = ExportErrorDialog(self, str(e))
            error_dialog.exec_()

    def export_to_excel(self, file_path: str):
        from openpyxl import Workbook
        from openpyxl.styles import PatternFill, Font, Alignment

        wb = Workbook()
        ws = wb.active
        ws.title = "BLOK III"

        headers = ["No"] + [
            self.table.horizontalHeaderItem(i).text()
            for i in range(16)
        ]

        for col, header in enumerate(headers, 1):
            cell = ws.cell(1, col, header)
            cell.font = Font(bold=True)
            cell.fill = PatternFill(
                start_color="4472C4",
                end_color="4472C4",
                fill_type="solid"
            )
            cell.alignment = Alignment(horizontal="center")

        num_rows = self.table.rowCount()
        for row in range(num_rows):
            ws.cell(row + 2, 1, row + 1)
            for col in range(16):
                item = self.table.item(row, col)
                if item:
                    ws.cell(row + 2, col + 2, item.text())

        wb.save(file_path)

    def export_to_csv(self, file_path: str):
        import csv

        with open(file_path, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)

            headers = ["No"] + [
                self.table.horizontalHeaderItem(i).text()
                for i in range(16)
            ]
            writer.writerow(headers)

            num_rows = self.table.rowCount()
            for row in range(num_rows):
                row_data = [row + 1]
                for col in range(16):
                    item = self.table.item(row, col)
                    row_data.append(item.text() if item else '')
                writer.writerow(row_data)

    def export_to_json(self, file_path: str):
        data = {
            'metadata': self.ocr_results['metadata'],
            'table': []
        }

        num_rows = self.table.rowCount()
        for row in range(num_rows):
            row_data = {'row_number': row + 1, 'cells': {}}

            row_data['cells'][0] = {
                'text': str(row + 1),
                'edited': False
            }

            for col in range(16):
                item = self.table.item(row, col)
                if item and item.text().strip():
                    row_data['cells'][col + 1] = {
                        'text': item.text(),
                        'edited': (row, col) in self.edited_cells
                    }
            data['table'].append(row_data)

        with open(file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False)

    def export_to_html(self, file_path: str):
        html = """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <title>BLOK III Results</title>
    <style>
        body { font-family: Arial, sans-serif; margin: 20px; }
        h1 { color: #2c3e50; }
        table { border-collapse: collapse; width: 100%; margin-top: 20px; }
        th, td { border: 1px solid #ddd; padding: 8px; text-align: left; }
        th { background-color: #4472C4; color: white; font-weight: bold; }
        tr:nth-child(even) { background-color: #f2f2f2; }
        .metadata {
            background: #f0f0f0;
            padding: 10px;
            border-radius: 5px;
            margin-bottom: 20px;
        }
    </style>
</head>
<body>
    <h1>BLOK III Table - Extraction Results</h1>
    <div class="metadata">
"""

        metadata = self.ocr_results['metadata']
        html += (
            f"        <p><strong>Processing Time:</strong> "
            f"{metadata['total_time']:.1f}s</p>\n"
        )
        html += (
            f"        <p><strong>Total Files:</strong> "
            f"{metadata.get('num_files', 1)}</p>\n"
        )
        html += (
            f"        <p><strong>Total Rows:</strong> "
            f"{metadata['num_rows']}</p>\n"
        )
        html += "    </div>\n"
        html += "    <table>\n        <tr>\n"

        headers = ["No"] + [
            self.table.horizontalHeaderItem(i).text()
            for i in range(16)
        ]
        for header in headers:
            html += f"            <th>{header}</th>\n"
        html += "        </tr>\n"

        num_rows = self.table.rowCount()
        for row in range(num_rows):
            html += "        <tr>\n"
            html += f"            <td>{row + 1}</td>\n"
            for col in range(16):
                item = self.table.item(row, col)
                text = item.text() if item else ''
                html += f"            <td>{text}</td>\n"
            html += "        </tr>\n"

        html += """    </table>
</body>
</html>"""

        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(html)

    def update_status(self, message: str):
        self.status_bar.showMessage(message)

    def reset_all(self):
        dialog = ResetConfirmDialog(self)
        if dialog.exec_() != QDialog.Accepted:
            return

        if self.ocr_worker and self.ocr_worker.isRunning():
            self.ocr_worker.cancel()
            self.ocr_worker.wait()

        self.current_files = []
        self.file_list.clear()
        self.file_list.setVisible(False)
        self.file_list_placeholder.setVisible(True)

        self.ocr_results = None
        self.edited_cells.clear()
        self.existing_table_data = []

        self.table.clearContents()
        self.table.setRowCount(10)
        for i in range(10):
            self.table.setVerticalHeaderItem(
                i, QTableWidgetItem(str(i + 1))
            )

        self.update_table_height()

        self.progress_bar.setVisible(False)
        self.progress_bar.setValue(0)

        self.start_btn.setEnabled(False)
        self.sort_btn.setEnabled(False)
        self.reset_btn.setEnabled(False)
        self.enable_export_buttons(False)

        self.update_status("Siap - Pilih file untuk memulai")

        QMessageBox.information(
            self,
            "Reset Selesai",
            "Semua data telah dihapus.\n\n"
            "Anda dapat memilih file baru untuk diproses."
        )

    def closeEvent(self, event):
        if self.ocr_worker and self.ocr_worker.isRunning():
            reply = QMessageBox.question(
                self,
                "OCR Sedang Berjalan",
                "Proses OCR masih berjalan. Apakah Anda yakin ingin keluar?",
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.No
            )

            if reply == QMessageBox.Yes:
                self.ocr_worker.cancel()
                self.ocr_worker.wait()
                event.accept()
            else:
                event.ignore()
        else:
            event.accept()