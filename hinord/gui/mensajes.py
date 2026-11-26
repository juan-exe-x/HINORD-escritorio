"""Cuadros de diálogo en un solo lugar (así las pruebas automáticas los pueden reemplazar sin que se bloqueen)."""
from PySide6.QtWidgets import QMessageBox


def info(padre, titulo: str, texto: str) -> None:
    QMessageBox.information(padre, titulo, texto)


def error(padre, titulo: str, texto: str) -> None:
    QMessageBox.warning(padre, titulo, texto)


def confirmar(padre, titulo: str, texto: str) -> bool:
    return QMessageBox.question(padre, titulo, texto) == QMessageBox.StandardButton.Yes
