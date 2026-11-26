"""Colores y estilo (los mismos de TemaGanadero.java) en forma de hoja de estilos de Qt."""
from pathlib import Path

VERDE_OSCURO, VERDE_MEDIO, VERDE_CLARO = "#1B5E20", "#2E7D32", "#E8F5E9"
DORADO, DORADO_CLARO, GRIS_TEXTO = "#D4AF37", "#FFEC99", "#373737"
BTN_GUARDAR, BTN_ACTUALIZAR, BTN_ELIMINAR = "#28A745", "#007BFF", "#DC3545"

ESTILO = f"""
QWidget {{ font-family: 'Helvetica Neue', 'Segoe UI', Arial, sans-serif; font-size: 13px; color: {GRIS_TEXTO}; }}
QMainWindow, QDialog {{ background: #eef5ef; }}
QMdiArea {{ background: transparent; border: none; }}
QMdiSubWindow {{ background: transparent; border: none; }}
QToolTip {{ background: {VERDE_OSCURO}; color: white; border: 1px solid {DORADO}; padding: 4px 8px; }}
QLabel {{ background: transparent; }}
QLabel#titulo {{ font-family: Georgia, 'Playfair Display', serif; font-size: 24px; font-weight: 700; color: {VERDE_OSCURO}; }}
QLabel#subtitulo {{ color: {VERDE_MEDIO}; }}
QLabel#error {{ color: {BTN_ELIMINAR}; }}
QFrame#tarjeta {{ background: rgba(255,255,255,0.96); border: 1px solid #d5e6d8; border-radius: 16px; }}
QFrame#tarjeta QLabel {{ background: transparent; }}
QLineEdit, QComboBox, QDateEdit, QDoubleSpinBox, QSpinBox {{ padding: 8px 11px; border: 1px solid #c3d8c7; border-radius: 9px; background: white; min-height: 20px; selection-background-color: {DORADO_CLARO}; selection-color: {GRIS_TEXTO}; }}
QLineEdit:hover, QComboBox:hover, QDateEdit:hover {{ border: 1px solid #8fbf96; }}
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QDoubleSpinBox:focus, QSpinBox:focus {{ border: 2px solid {VERDE_MEDIO}; padding: 7px 10px; }}
QLineEdit[readOnly="true"] {{ background: #f1f6f2; color: {VERDE_MEDIO}; font-weight: 600; }}
QComboBox::drop-down, QDateEdit::drop-down {{ border: 0; width: 24px; }}
QComboBox QAbstractItemView {{ background: white; border: 1px solid #c3d8c7; selection-background-color: #e0f1e4; selection-color: {VERDE_OSCURO}; outline: 0; }}
QPushButton {{ padding: 9px 20px; border: 0; border-radius: 10px; color: white; font-weight: 600; background: {VERDE_MEDIO}; }}
QPushButton:hover {{ background: #247028; }}
QPushButton:pressed {{ background: {VERDE_OSCURO}; padding-top: 10px; }}
QPushButton:disabled {{ background: #cfdcd1; color: #f4f8f4; }}
QPushButton#guardar {{ background: {BTN_GUARDAR}; }} QPushButton#guardar:hover {{ background: #218838; }}
QPushButton#actualizar {{ background: {BTN_ACTUALIZAR}; }} QPushButton#actualizar:hover {{ background: #0069d9; }}
QPushButton#eliminar {{ background: {BTN_ELIMINAR}; }} QPushButton#eliminar:hover {{ background: #c82333; }}
QPushButton#neutro {{ background: #e6efe7; color: {GRIS_TEXTO}; }}
QPushButton#neutro:hover {{ background: #d6e4d8; }}
QPushButton#principalDorado {{ background: {DORADO}; color: #2b2300; }} QPushButton#principalDorado:hover {{ background: #bf9c2f; }}
QTableWidget {{ background: white; alternate-background-color: #f6faf6; border: 1px solid #dbe9dd; border-radius: 12px; outline: 0; gridline-color: transparent;
  selection-background-color: #fdf3c7; selection-color: {GRIS_TEXTO}; }}
QTableWidget::item {{ padding: 6px 10px; border: 0; border-bottom: 1px solid #eef4ef; }}
QTableWidget::item:hover {{ background: #eef7ef; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{ background: white; color: {VERDE_OSCURO}; padding: 11px 6px; border: 0; border-bottom: 2px solid {DORADO}; font-weight: 700; }}
QTableCornerButton::section {{ background: white; border: 0; }}
QScrollBar:vertical {{ background: transparent; width: 11px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #b9d1bd; border-radius: 4px; min-height: 32px; }}
QScrollBar::handle:vertical:hover {{ background: #8fbf96; }}
QScrollBar:horizontal {{ background: transparent; height: 11px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: #b9d1bd; border-radius: 4px; min-width: 32px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}
QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
QMenuBar {{ background: white; }} QMenuBar::item:selected {{ background: #eef5ef; }}
"""

COLORES_ESTADO = {
    "activo": "#1b7f3b", "al día": "#1b7f3b", "confirmada": "#1b7f3b", "vigente": "#1b7f3b", "disponible": "#1b7f3b",
    "vendido": "#a07d12", "vendida": "#a07d12",
    "muerto": "#b42e2e", "vencida": "#b42e2e", "agotado": "#b42e2e", "anulada": "#b42e2e", "anulado": "#b42e2e",
    "enfermo": "#b4690e", "próxima": "#b4690e", "bajo": "#b4690e", "pendiente": "#b4690e", "en gestación": "#6a4c93",
    "inactivo": "#7e8d83",
}


def color_estado(texto):
    """Color para palabras de estado (Activo, Vendido, Muerto…). None si no es un estado conocido."""
    return COLORES_ESTADO.get(str(texto).strip().lower())


def estilizar_tabla(tabla, alto_fila: int = 46) -> None:
    """Tabla limpia (sin rejilla de hoja de cálculo): filas altas, encabezado a la izquierda, sin recuadro de foco."""
    from PySide6.QtCore import Qt
    tabla.setShowGrid(False)
    tabla.setAlternatingRowColors(True)
    tabla.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    tabla.verticalHeader().setVisible(False)
    tabla.verticalHeader().setDefaultSectionSize(alto_fila)
    tabla.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    tabla.horizontalHeader().setHighlightSections(False)


def pintar_estado(item) -> None:
    """Si el texto de la celda es un estado conocido, lo pone en negrita y de su color."""
    from PySide6.QtGui import QBrush, QColor
    c = color_estado(item.text())
    if c:
        f = item.font()
        f.setBold(True)
        item.setFont(f)
        item.setForeground(QBrush(QColor(c)))


RECURSOS = Path(__file__).resolve().parent / "recursos"


def fade_in(widget, ms: int = 280):
    """Aparece suavemente (opacidad 0 -> 1). Al terminar quita el efecto para no frenar el dibujo."""
    from PySide6.QtCore import QEasingCurve, QPropertyAnimation
    from PySide6.QtWidgets import QGraphicsOpacityEffect
    efecto = QGraphicsOpacityEffect(widget)
    efecto.setOpacity(0.0)
    widget.setGraphicsEffect(efecto)
    anim = QPropertyAnimation(efecto, b"opacity", widget)
    anim.setDuration(ms)
    anim.setStartValue(0.0)
    anim.setEndValue(1.0)
    anim.setEasingCurve(QEasingCurve.Type.OutCubic)
    anim.finished.connect(lambda: widget.setGraphicsEffect(None))
    anim.start()
    widget._anim_fade = anim  # evita que Python la recoja antes de terminar
    return anim


def icono_hinord():
    """Icono de la aplicación (cuadro verde con una H dorada), dibujado en código para no depender de archivos."""
    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QBrush, QColor, QFont, QIcon, QPainter, QPixmap
    pm = QPixmap(64, 64)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setBrush(QBrush(QColor(VERDE_OSCURO)))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(QRectF(2, 2, 60, 60), 14, 14)
    p.setPen(QColor(DORADO))
    fuente = QFont("Helvetica Neue", 34)
    fuente.setBold(True)
    p.setFont(fuente)
    p.drawText(QRectF(0, 0, 64, 64), Qt.AlignmentFlag.AlignCenter, "H")
    p.end()
    return QIcon(pm)
