"""Imagen de los gráficos del informe, hecha por el Excel instalado: python docs/manual/excel.py

Va aparte de capturas.py porque necesita Excel. Usa su propia ventana, oculta, y la cierra al acabar.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ["QT_QPA_PLATFORM"] = "offscreen"

sys.path[:0] = [str(Path(__file__).resolve().parents[2])]

import ejemplo  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402

from pfm.services.reports import FILES  # noqa: E402

HERE = Path(__file__).resolve().parent
SCRIPT = """
$x = New-Object -ComObject Excel.Application
$x.Visible = $false; $x.DisplayAlerts = $false
try {
  foreach ($file in Get-ChildItem $env:PFM_FOLDER -Filter *.xlsx) {
    $w = $x.Workbooks.Open($file.FullName, 0, $true); $i = 0
    foreach ($c in $w.Sheets.Item(1).ChartObjects()) { $i++; [void]$c.Activate(); [void]$c.Chart.Export("$($file.FullName).$i.png", "PNG") }
    $w.Close($false)
  }
} finally { $x.Quit(); [void][Runtime.InteropServices.Marshal]::ReleaseComObject($x) }
"""


def main() -> None:
    qt = QGuiApplication([])
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        app, _ = ejemplo.build(Path(folder) / "datos", "es")
        app.reports.update()
        reports = app.reports.folder
        app.close()
        subprocess.run(["powershell", "-NoProfile", "-Command", SCRIPT], env=os.environ | {"PFM_FOLDER": str(reports)}, check=True, timeout=120)
        for language, name in FILES.items():
            images = [QImage(str(p)) for p in sorted(reports.glob(f"{name}.*.png"))]
            width, height = max(i.width() for i in images), max(i.height() for i in images)
            sheet = QImage(width * 2, height * ((len(images) + 1) // 2), QImage.Format.Format_RGB32)
            sheet.fill(0xFFFFFFFF)
            painter = QPainter(sheet)
            for n, image in enumerate(images):
                painter.drawImage(n % 2 * width, n // 2 * height, image)
            painter.end()
            sheet.save(str(HERE / "img" / language / "excel.png"))
    del qt


if __name__ == "__main__":
    main()
