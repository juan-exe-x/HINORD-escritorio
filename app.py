"""Punto de entrada de la aplicación de escritorio:  python app.py"""
import logging
import os
import sys

from PySide6.QtWidgets import QApplication, QDialog

from hinord.gui.login import LoginDialog
from hinord.gui.tema import ESTILO, icono_hinord
from hinord.gui.ventana_principal import VentanaPrincipal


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
