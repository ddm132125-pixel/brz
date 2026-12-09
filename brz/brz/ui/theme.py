ACCENT = "#2f7bff"
QSS = f"""
* {{ font-family: 'Segoe UI', sans-serif; color: #e6e9f0; font-size: 13px; }}
QMainWindow, QWidget#root {{ background: #0b0e14; }}
QWidget#side {{ background: #0f131b; border-right: 1px solid #1b2230; }}
QPushButton#nav {{ background: transparent; border: none; text-align: left; padding: 12px 18px; color: #8b95a8; font-size: 14px; }}
QPushButton#nav:hover {{ color: #fff; background: #151b27; }}
QPushButton#nav:checked {{ color: #fff; background: #151b27; border-left: 3px solid {ACCENT}; }}
QFrame#card {{ background: #121722; border: 1px solid #1b2230; border-radius: 10px; }}
QLabel#cardTitle {{ color: #8b95a8; font-size: 11px; letter-spacing: 1px; }}
QLabel#cardValue {{ font-size: 26px; font-weight: 600; }}
QLabel#h1 {{ font-size: 20px; font-weight: 600; }}
QLabel#state {{ font-size: 13px; color: #8b95a8; }}
QPushButton {{ background: #1a2231; border: 1px solid #263046; border-radius: 6px; padding: 8px 14px; }}
QPushButton:hover {{ border-color: {ACCENT}; }}
QPushButton#boost {{ background: {ACCENT}; border: none; border-radius: 12px; font-size: 22px; font-weight: 700; color: white; min-height: 76px; }}
QPushButton#boost:hover {{ background: #4b8dff; }}
QPushButton#boost[active="true"] {{ background: #1f9d55; }}
QPushButton#boost[armed="true"] {{ background: #b7791f; }}
QPushButton#restore {{ background: #2a1519; border: 1px solid #5a2630; color: #ff8895; min-height: 40px; font-weight: 600; }}
QPushButton#restore:hover {{ border-color: #ff5c70; }}
QTableWidget, QPlainTextEdit, QSpinBox, QLineEdit {{ background: #0f131b; border: 1px solid #1b2230; border-radius: 6px; gridline-color: #1b2230; }}
QHeaderView::section {{ background: #121722; border: none; padding: 6px; color: #8b95a8; }}
QCheckBox::indicator {{ width: 16px; height: 16px; }}
"""
