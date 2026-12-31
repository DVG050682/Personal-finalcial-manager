"""La misma comprobación que pasa el programa empaquetado, y el arranque de verdad."""
import os
import subprocess
import sys

import main
from pfm.core.paths import PROGRAM


def test_self_check(tmp_path):
    environment = os.environ | {"QT_QPA_PLATFORM": "offscreen", "PFM_DATA_DIR": str(tmp_path / "no se usa")}
    r = subprocess.run([sys.executable, PROGRAM / "main.py", main.SELF_CHECK, tmp_path / "informe.txt"], env=environment, timeout=300)
    text = (tmp_path / "informe.txt").read_text("utf-8")
    assert r.returncode == 0 and text.count("[bien]") == 6, text
    assert not (tmp_path / "no se usa").exists()


def test_start_and_close(tmp_path):
    """main() entero: carpeta nueva, ventana, cierre y segundo arranque con los mismos datos."""
    code = ("import sys, main; from PySide6.QtCore import QTimer; from PySide6.QtWidgets import QApplication; "
            "from pfm.ui.main_window import MainWindow; old = MainWindow.show\n"
            "def show(self): old(self); QTimer.singleShot(300, self.close)\n"
            "MainWindow.show = show; sys.exit(main.main())")
    environment = os.environ | {"QT_QPA_PLATFORM": "offscreen", "PFM_DATA_DIR": str(tmp_path / "datos")}
    for _ in range(2):
        r = subprocess.run([sys.executable, "-c", code], cwd=PROGRAM, env=environment, timeout=120, capture_output=True, text=True)
        assert r.returncode == 0 and not r.stderr, r.stderr
    assert (tmp_path / "datos" / "finance.sqlite").exists() and "ERROR" not in (tmp_path / "datos" / "logs" / "app.log").read_text("utf-8")
