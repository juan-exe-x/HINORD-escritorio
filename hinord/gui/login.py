"""Pantalla de inicio de sesión (equivale a fmrLoginnuevo.java), con la foto de la finca de fondo."""
from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import (QDialog, QFormLayout, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QLineEdit,
                               QPushButton, QVBoxLayout)

from ..conexion import ErrorConexion
from ..dao.usuario_dao import UsuarioDAO
from .tema import RECURSOS, fade_in, icono_hinord

ESTILO_LOGIN = """
QFrame#tarjetaLogin { background: rgba(255,255,255,0.93); border: 1px solid rgba(255,255,255,0.7); border-radius: 22px; }
QFrame#tarjetaLogin QLabel { background: transparent; }
QLabel#marcaLogin { font-family: Georgia, 'Playfair Display', serif; font-size: 38px; font-weight: 700; color: #1a2e1a; }
QLabel#subLogin { color: #4a7c4a; font-size: 13px; }
QLabel#etiquetaLogin { color: #2d4a2d; font-weight: 600; font-size: 12px; }
QLabel#error { color: #c0392b; font-weight: 600; }
QPushButton#ingresar { background: #2d4a2d; color: white; padding: 12px; border-radius: 12px; font-size: 14px; font-weight: 700; }
QPushButton#ingresar:hover { background: #1a2e1a; }
QPushButton#ingresar:pressed { background: #D4AF37; color: #1a2e1a; }
"""


class LoginDialog(QDialog):
    def __init__(self, dao: UsuarioDAO | None = None):
        super().__init__()
        self.dao = dao or UsuarioDAO()
        self.usuario: str | None = None
        self.setWindowTitle("HINORD · Iniciar sesión")
        self.setWindowIcon(icono_hinord())
        self.setFixedSize(920, 560)
        self.setStyleSheet(ESTILO_LOGIN)
        self._foto = QPixmap(str(RECURSOS / "login_fondo.jpg"))

        tarjeta = QFrame(objectName="tarjetaLogin")
        tarjeta.setFixedWidth(380)
        sombra = QGraphicsDropShadowEffect(tarjeta)
        sombra.setBlurRadius(40)
        sombra.setOffset(0, 12)
        sombra.setColor(QColor(0, 30, 0, 110))
        tarjeta.setGraphicsEffect(sombra)

        marca = QLabel("HIN<span style='color:#D4AF37'>ORD</span>", objectName="marcaLogin", alignment=Qt.AlignmentFlag.AlignCenter)
        sub = QLabel("Gestión Integral de Ganadería", objectName="subLogin", alignment=Qt.AlignmentFlag.AlignCenter)
        self.txt_usuario = QLineEdit(placeholderText="Usuario")
        self.txt_password = QLineEdit(placeholderText="Contraseña", echoMode=QLineEdit.EchoMode.Password)
        self.lbl_error = QLabel("", objectName="error", alignment=Qt.AlignmentFlag.AlignCenter)
        self.lbl_error.setWordWrap(True)   # el aviso de conexión ocupa varias líneas
        self.btn = QPushButton("Ingresar al sistema", objectName="ingresar")
        self.btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn.setDefault(True)
        self.btn.clicked.connect(self.ingresar)
        self.txt_password.returnPressed.connect(self.ingresar)

        interior = QVBoxLayout(tarjeta)
        interior.setContentsMargins(34, 32, 34, 30)
        interior.setSpacing(6)
        interior.addWidget(marca)
        interior.addWidget(sub)
        interior.addSpacing(16)
        interior.addWidget(QLabel("USUARIO", objectName="etiquetaLogin"))
        interior.addWidget(self.txt_usuario)
        interior.addSpacing(6)
        interior.addWidget(QLabel("CONTRASEÑA", objectName="etiquetaLogin"))
        interior.addWidget(self.txt_password)
        interior.addWidget(self.lbl_error)
        interior.addSpacing(4)
        interior.addWidget(self.btn)
        raiz = QHBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.addStretch(1)
        columna = QVBoxLayout()
        columna.addStretch(1)
        columna.addWidget(tarjeta)
        columna.addStretch(1)
        raiz.addLayout(columna)
        raiz.addSpacing(60)
        self._tarjeta = tarjeta

    def showEvent(self, ev) -> None:
        super().showEvent(ev)
        fade_in(self._tarjeta, 600)

    def paintEvent(self, _) -> None:
        p = QPainter(self)
        if not self._foto.isNull():
            img = self._foto.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap(-(img.width() - self.width()) // 2, -(img.height() - self.height()) // 2, img)
        velo = QLinearGradient(0, 0, self.width(), 0)
        velo.setColorAt(0, QColor(10, 35, 12, 40))
        velo.setColorAt(1, QColor(10, 35, 12, 150))
        p.fillRect(self.rect(), velo)
        p.setPen(QColor(255, 255, 255, 230))
        f = p.font(); f.setPointSize(12); p.setFont(f)
        p.drawText(36, self.height() - 34, "Tecnología al servicio del campo colombiano")
        p.end()

    def _temblar(self) -> None:
        """Sacudida horizontal de la ventana, como un 'no' con la cabeza."""
        base = self.pos()
        a = QPropertyAnimation(self, b"pos", self)
        a.setDuration(380)
        for t, dx in ((0, 0), (0.15, -14), (0.3, 14), (0.45, -10), (0.6, 10), (0.8, -4), (1, 0)):
            a.setKeyValueAt(t, base + QPoint(dx, 0))
        a.setEasingCurve(QEasingCurve.Type.Linear)
        a.start()
        self._anim_temblor = a

    def ingresar(self) -> None:
        try:
            usuario = self.dao.autenticar(self.txt_usuario.text().strip(), self.txt_password.text())
        except ErrorConexion as e:   # la base no respondió: la contraseña no se llegó a revisar, así que no se borra
            self.lbl_error.setText(str(e))
            return
        if usuario:
            self.usuario = usuario
            self.accept()
        else:
            self._temblar()
            self.lbl_error.setText("Usuario o contraseña incorrectos.")
            self.txt_password.clear()
            self.txt_password.setFocus()
