"""Cuadros de diálogo en un solo lugar (así las pruebas automáticas los pueden reemplazar sin que se bloqueen)."""
from PySide6.QtWidgets import QMessageBox


def info(padre, titulo: str, texto: str) -> None:
    QMessageBox.information(padre, titulo, texto)


def error(padre, titulo: str, texto: str) -> None:
    QMessageBox.warning(padre, titulo, texto)


def confirmar(padre, titulo: str, texto: str) -> bool:
    return QMessageBox.question(padre, titulo, texto) == QMessageBox.StandardButton.Yes


def no_se_pudo_guardar(ruta: str, e: OSError) -> str:
    """Texto para cuando un archivo no se puede escribir (abierto en Excel, carpeta sin permiso, disco lleno…)."""
    if isinstance(e, PermissionError):
        return (f"No se pudo guardar «{ruta}»: el archivo está abierto en otro programa (¿Excel?) o la carpeta no permite "
                "escribir. Ciérrelo o elija otra ubicación.")
    return f"No se pudo guardar «{ruta}»: {e.strerror or e}."
