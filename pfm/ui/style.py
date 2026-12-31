STYLE = """
QWidget { font-family: 'Segoe UI', 'Microsoft YaHei UI'; font-size: 10pt; color: #1f2933; }
QMainWindow, QDialog, QStackedWidget, QMessageBox { background: #f5f7fa; }
QListWidget#nav { background: #17324d; border: none; outline: none; padding-top: 14px; }
QListWidget#nav::item { color: #d9e2ec; padding: 11px 18px; }
QListWidget#nav::item:selected { background: #1f7a6d; color: white; }
QPushButton#manual { background: #17324d; color: #d9e2ec; border: none; border-top: 1px solid #2c4a68; border-radius: 0;
    padding: 13px 18px; text-align: left; }
QPushButton#manual:hover, QPushButton#manual:focus { background: #21456a; }
QLabel#title { font-size: 18pt; font-weight: 600; }
QLabel#subtitle { font-size: 12pt; font-weight: 600; }
QLabel#figure { font-size: 22pt; font-weight: 600; color: #1f7a6d; }
QLabel#number { font-size: 17pt; font-weight: 600; }
QWidget#board, QScrollArea { background: transparent; }
QFrame#card QStackedWidget { background: transparent; }
QLabel#help { color: #52606d; }
QLabel#warning { background: #fff3cd; border: 1px solid #f0d58c; border-radius: 6px; padding: 10px; }
QFrame#card { background: white; border: 1px solid #dde3ea; border-radius: 8px; }
QGroupBox { background: white; border: 1px solid #dde3ea; border-radius: 8px; margin-top: 26px; padding: 12px; }
QGroupBox::title { subcontrol-origin: margin; font-weight: 600; padding: 0 2px 6px 0; }
QTabWidget::pane { border: none; }
QTabBar::tab { background: transparent; padding: 8px 18px; border-bottom: 3px solid transparent; }
QTabBar::tab:selected { border-bottom-color: #1f7a6d; font-weight: 600; }
QTableView, QTreeWidget, QListWidget#choices { background: white; alternate-background-color: #f8fafc;
    border: 1px solid #dde3ea; selection-background-color: #cfeae5; selection-color: #1f2933; }
QHeaderView::section { background: #eef2f6; border: none; padding: 7px; font-weight: 600; }
QPushButton { background: white; border: 1px solid #c3ccd6; border-radius: 6px; padding: 7px 14px; }
QPushButton:hover, QPushButton:focus { background: #eef2f6; border-color: #1f7a6d; }
QPushButton:disabled { color: #9aa5b1; border-color: #dde3ea; }
QPushButton[primary="true"] { background: #1f7a6d; border-color: #1f7a6d; color: white; }
QPushButton[primary="true"]:hover, QPushButton[primary="true"]:focus { background: #17625a; }
QPushButton[primary="true"]:disabled { background: #a9cdc8; border-color: #a9cdc8; }
QTableView::item { padding: 0 6px; }
QTreeWidget::item { padding: 4px 0; }
QLineEdit { background: white; border: 1px solid #c3ccd6; border-radius: 6px; padding: 6px; }
QPlainTextEdit { background: white; border: 1px solid #c3ccd6; border-radius: 6px; padding: 4px; }
QLineEdit:focus, QPlainTextEdit:focus { border-color: #1f7a6d; }
QTableView QLineEdit { border-radius: 0; padding: 0 4px; }
QPushButton::menu-indicator { subcontrol-position: right center; right: 6px; }
QComboBox QLineEdit { border: none; padding: 0; }
"""
