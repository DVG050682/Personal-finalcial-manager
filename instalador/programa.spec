# Receta de PyInstaller. No se usa a mano: la llama construir.py.
import sys
from pathlib import Path

from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct,
                                                 VSVersionInfo)

ROOT = Path(SPECPATH).parent
sys.path.insert(0, str(ROOT))
from pfm import __version__  # noqa: E402

NAME = "PersonalFinanceManager"
numbers = tuple(int(n) for n in __version__.split("."))
version = VSVersionInfo(
    ffi=FixedFileInfo(filevers=numbers, prodvers=numbers),
    kids=[StringFileInfo([StringTable("0C0A04B0", [
              StringStruct("FileDescription", "Personal Finance Manager"), StringStruct("ProductName", "Personal Finance Manager"),
              StringStruct("FileVersion", __version__), StringStruct("ProductVersion", __version__),
              StringStruct("OriginalFilename", f"{NAME}.exe")])]),
          VarFileInfo([VarStruct("Translation", [0x0C0A, 1200])])])

a = Analysis(
    [str(ROOT / "main.py")], pathex=[str(ROOT)],
    # Se leen como archivos, en el mismo sitio relativo que en el código fuente.
    datas=[(str(ROOT / "docs" / "manual" / "*.html"), "docs/manual"), (str(ROOT / "docs" / "manual" / "img"), "docs/manual/img"),
           (str(ROOT / "pfm" / "i18n" / "locales"), "pfm/i18n/locales"),
           (str(ROOT / "pfm" / "db" / "migrations" / "*.py"), "pfm/db/migrations"),
           (str(ROOT / "pfm" / "db" / "migrations" / "versions" / "*.py"), "pfm/db/migrations/versions")],
    # Se cargan por su nombre y PyInstaller no los ve.
    hiddenimports=["keyring.backends.Windows", "logging.config", "sqlalchemy.dialects.sqlite", "alembic.op", "alembic.context", "pfm.selfcheck"],
    excludes=["tkinter", "PIL", "pytest", "markdown", "numpy", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtNetwork", "PySide6.QtOpenGL"])

EXTRA = ("opengl32sw", "Qt6Quick", "Qt6Qml", "Qt6Pdf", "Qt6OpenGL", "Qt6VirtualKeyboard", "Qt6Network")
QT_LANGUAGES = ("qtbase_es", "qtbase_en", "qtbase_zh_CN")


def needed(target: str) -> bool:
    path = Path(target)
    if "translations" in path.parts and path.suffix == ".qm":
        return path.stem in QT_LANGUAGES
    return not path.name.startswith(EXTRA)


a.binaries = [x for x in a.binaries if needed(x[0])]
a.datas = [x for x in a.datas if needed(x[0])]
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name=NAME, console=False, upx=False, version=version,
          icon=str(ROOT / "build" / "icono.ico"))
COLLECT(exe, a.binaries, a.datas, name=NAME, upx=False)
