"""Crea el instalador de Windows: python instalador/construir.py

1. Empaqueta el programa con PyInstaller. 2. Lo prueba ya empaquetado, con datos inventados. 3. Crea el instalador con Inno Setup.
Si algo falla se detiene, así que nunca deja un instalador sin comprobar.

Necesita `pip install -r requirements-dev.txt` e Inno Setup (https://jrsoftware.org/isdl.php). Si no está en su carpeta
habitual, la variable ISCC indica dónde.
"""
import hashlib
import importlib.metadata
import os
import shutil
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD, DIST, NAME = ROOT / "build", ROOT / "dist", "PersonalFinanceManager"
PROGRAM = BUILD / "programa" / NAME
sys.path.insert(0, str(ROOT))

from main import SELF_CHECK  # noqa: E402
from pfm import __version__  # noqa: E402


def find_iscc() -> Path:
    options = [os.environ.get("ISCC"), shutil.which("iscc")]
    for base in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        if os.environ.get(base):
            options += [Path(os.environ[base]) / sub / f"Inno Setup {n}" / "ISCC.exe" for sub in ("", "Programs") for n in (7, 6)]
    for option in options:
        if option and Path(option).is_file():
            return Path(option)
    sys.exit("No se encuentra Inno Setup. Descárgalo de https://jrsoftware.org/isdl.php")


def make_icon(target: Path) -> None:
    """El mismo dibujo de la ventana, en los tamaños que usa Windows."""
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QGuiApplication

    from pfm.ui.icon import draw_icon
    qt = QGuiApplication.instance() or QGuiApplication([])
    images = []
    for size in (16, 24, 32, 48, 64, 128, 256):
        memory = QBuffer()
        memory.open(QIODevice.OpenModeFlag.WriteOnly)
        draw_icon(size).save(memory, "PNG")
        images.append((size, bytes(memory.data())))
    header, position = struct.pack("<HHH", 0, 1, len(images)), 6 + 16 * len(images)
    for size, data in images:
        header += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), position)
        position += len(data)
    target.parent.mkdir(exist_ok=True)
    target.write_bytes(header + b"".join(data for _, data in images))
    del qt


def check(program: Path) -> None:
    report = BUILD / "comprobacion.txt"
    report.unlink(missing_ok=True)
    # Sin las variables de este entorno: el programa tiene que valerse solo.
    clean = {k: v for k, v in os.environ.items() if not k.upper().startswith(("PYTHON", "QT_", "VIRTUAL_ENV", "PFM_"))}
    clean["PATH"] = os.path.join(os.environ["SystemRoot"], "System32")
    r = subprocess.run([program, SELF_CHECK, report], env=clean, timeout=300)
    print(report.read_text("utf-8") if report.exists() else "El programa no ha dejado informe.")
    if r.returncode or not report.exists():
        sys.exit("El programa empaquetado no funciona: no se crea el instalador.")


def collect_licenses(target: Path) -> None:
    """Las de los componentes tienen que acompañar al instalador."""
    shutil.rmtree(target, ignore_errors=True)
    shutil.copytree(ROOT / "instalador" / "licencias", target)  # PySide6 no trae el texto de la LGPL
    for package in importlib.metadata.distributions():
        for file in package.files or []:
            if ".dist-info" in str(file) and file.name.upper().startswith(("LICEN", "COPYING", "NOTICE")):
                folder = target / f"{package.name}-{package.version}"
                folder.mkdir(exist_ok=True)
                shutil.copy(file.locate(), folder / file.name)


def main() -> None:
    iscc = find_iscc()
    make_icon(BUILD / "icono.ico")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN", "--distpath", BUILD / "programa",
                    "--workpath", BUILD / "trabajo", ROOT / "instalador" / "programa.spec"], cwd=ROOT, check=True)
    check(PROGRAM / f"{NAME}.exe")
    collect_licenses(PROGRAM / "licencias")
    subprocess.run([iscc, "/Qp", f"/DVersion={__version__}", ROOT / "instalador" / "instalador.iss"], check=True)
    installer = DIST / f"{NAME}-{__version__}-instalador.exe"
    with open(installer, "rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    installed = sum(p.stat().st_size for p in PROGRAM.rglob("*") if p.is_file())
    print(f"{installer}\n{installer.stat().st_size / 1e6:.0f} MB; instalado, {installed / 1e6:.0f} MB\nSHA-256: {digest}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    main()
