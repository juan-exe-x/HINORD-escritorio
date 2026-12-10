"""Punto de entrada de la aplicación de escritorio:  python app.py"""
import logging
import os
import sys

if sys.version_info < (3, 10):     # antes de importar el programa, que con un Python viejo falla con un error confuso
    sys.exit(f"HINORD necesita Python 3.10 o superior; este es Python {sys.version.split()[0]}.")

from PySide6.QtWidgets import QApplication, QDialog  # noqa: E402

from hinord.gui.login import LoginDialog  # noqa: E402
from hinord.gui.tema import ESTILO, icono_hinord  # noqa: E402
from hinord.gui.ventana_principal import VentanaPrincipal  # noqa: E402


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    app = QApplication(sys.argv)
    app.setApplicationName("HINORD")
    app.setStyleSheet(ESTILO)
    app.setWindowIcon(icono_hinord())
    while True:
        login = LoginDialog()
        if login.exec() != QDialog.DialogCode.Accepted:
            return 0
        ventana = VentanaPrincipal(login.usuario)
        ventana.showMaximized()
        app.exec()
        cerrar = ventana.cerrar_sesion
        ventana.deleteLater()
        app.processEvents()
        if not cerrar:
            return 0


if __name__ == "__main__":
    codigo = main()
    # Salida inmediata: evita un cierre brusco ocasional de PySide al destruir los objetos de Qt al terminar Python.
    logging.shutdown()
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(codigo)
