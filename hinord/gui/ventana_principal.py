"""Ventana principal: barra lateral de navegación + área de trabajo con fondo e imágenes animadas."""
from PySide6.QtCore import QEasingCurve, QPoint, QPropertyAnimation, QRect, QSize, Qt, QTimer, QUrl, QVariantAnimation
from PySide6.QtGui import QAction, QColor, QDesktopServices, QKeySequence, QLinearGradient, QPainter, QPixmap
from PySide6.QtWidgets import (QButtonGroup, QFrame, QHBoxLayout, QLabel, QMainWindow, QMdiArea, QPushButton,
                               QVBoxLayout, QWidget)

from ..config import sync_activo, url_web
from .dashboard import Dashboard
from .insumos import Insumos
from .leche import Leche
from .registro_animales import RegistroAnimales
from .reproduccion import Gestaciones, HistorialReproductivo, LotesSemen, Partos
from .reportes import Reportes
from .sanidad import Sanidad
from .tema import DORADO, RECURSOS, fade_in, icono_hinord
from .venta_animal import VentaAnimal


class BotonNav(QPushButton):
    """Botón del menú lateral: el texto se corre suavemente a la derecha al pasar el mouse."""

    def __init__(self, texto):
        super().__init__(texto, objectName="nav")
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(160)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(lambda v: self.setStyleSheet(f"QPushButton#nav {{ padding-left: {int(v)}px; }}"))

    def _a(self, destino):
        self._anim.stop()
        self._anim.setStartValue(self._anim.currentValue() if self._anim.currentValue() is not None else 20)
        self._anim.setEndValue(destino)
        self._anim.start()

    def enterEvent(self, ev):
        self._a(28)
        super().enterEvent(ev)

    def leaveEvent(self, ev):
        self._a(20)
        super().leaveEvent(ev)


class AreaFondo(QMdiArea):
    """Área de trabajo con la foto de la finca suavizada de fondo."""

    def __init__(self):
        super().__init__()
        self._foto = QPixmap(str(RECURSOS / "app_fondo.jpg"))
        self._cache = (None, None)

    def paintEvent(self, ev):
        p = QPainter(self.viewport())
        r = self.viewport().rect()
        if not self._foto.isNull():
            if self._cache[0] != r.size():
                self._cache = (r.size(), self._foto.scaled(r.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                           Qt.TransformationMode.SmoothTransformation))
            img = self._cache[1]
            p.drawPixmap(r.topLeft() - QPoint((img.width() - r.width()) // 2, (img.height() - r.height()) // 2), img)
        veladura = QLinearGradient(0, 0, 0, r.height())
        veladura.setColorAt(0, QColor(241, 248, 242, 226))
        veladura.setColorAt(1, QColor(232, 244, 234, 238))
        p.fillRect(r, veladura)
        p.end()


ESTILO_LATERAL = f"""
QFrame#lateral {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 #1a2e1a, stop:1 #2d4a2d); }}
QFrame#lateral QLabel {{ background: transparent; }}
QLabel#marcaLateral {{ font-family: Georgia, 'Playfair Display', serif; font-size: 25px; font-weight: 700; color: white; }}
QLabel#subMarca {{ color: #a9c9ad; font-size: 11px; }}
QLabel#seccionLateral {{ color: #7fa585; font-size: 10px; font-weight: 700; letter-spacing: 1.5px; padding: 12px 0 2px 18px; }}
QPushButton#nav {{ text-align: left; background: transparent; color: #dcebdd; padding: 10px 14px 10px 20px; border: 0; border-radius: 10px;
  margin: 1px 10px; font-size: 13px; font-weight: 500; }}
QPushButton#nav:hover {{ background: rgba(255,255,255,0.09); color: white; }}
QPushButton#nav:checked {{ background: rgba(212,175,55,0.18); color: {DORADO}; font-weight: 700; }}
QPushButton#web {{ text-align: left; background: rgba(212,175,55,0.14); color: {DORADO}; padding: 10px 14px 10px 20px; border: 1px solid rgba(212,175,55,0.45);
  border-radius: 10px; margin: 4px 10px 10px 10px; font-size: 13px; font-weight: 600; }}
QPushButton#web:hover {{ background: {DORADO}; color: #1a2e1a; }}
QLabel#usuarioLateral {{ color: white; font-weight: 600; }}
QLabel#estadoSync {{ color: #a9c9ad; font-size: 11px; }}
QPushButton#salir {{ background: transparent; border: 1px solid {DORADO}; color: {DORADO}; padding: 7px 10px; border-radius: 10px; margin: 0 10px; }}
QPushButton#salir:hover {{ background: {DORADO}; color: #1a2e1a; }}
"""


class VentanaPrincipal(QMainWindow):
    def __init__(self, usuario: str):
        super().__init__()
        self.usuario = usuario
        self.cerrar_sesion = False
        self.setWindowTitle("HINORD · Gestión Integral de Ganadería")
        self.setWindowIcon(icono_hinord())
        self.resize(1360, 800)

        self.mdi = AreaFondo()
        self._construir_lateral()
        centro = QWidget()
        capa = QHBoxLayout(centro)
        capa.setContentsMargins(0, 0, 0, 0)
        capa.setSpacing(0)
        capa.addWidget(self.lateral)
        capa.addWidget(self.mdi, 1)
        self.setCentralWidget(centro)
        self.mdi.subWindowActivated.connect(self._marcar_activa)

        Dashboard.usuario_sesion = usuario
        menu_dashboard = self.menuBar().addMenu("Dashboard")
        accion_dashboard = QAction("Dashboard general", self, shortcut=QKeySequence("Ctrl+D"))
        accion_dashboard.triggered.connect(lambda: self.abrir_reproduccion(Dashboard))
        menu_dashboard.addAction(accion_dashboard)
        menu_animales = self.menuBar().addMenu("Animales")
        accion = QAction("Registro de animales", self, shortcut=QKeySequence("Ctrl+R"))
        accion.triggered.connect(self.abrir_registro)
        menu_animales.addAction(accion)
        reproduccion = self.menuBar().addMenu("Reproducción")
        for titulo, clase in [("Lotes de semen", LotesSemen), ("Gestación e inseminación", Gestaciones),
                              ("Partos y crías", Partos), ("Historial reproductivo", HistorialReproductivo)]:
            accion = QAction(titulo, self)
            accion.triggered.connect(lambda checked=False, c=clase: self.abrir_reproduccion(c))
            reproduccion.addAction(accion)
        menu_insumos = self.menuBar().addMenu("Insumos")
        accion_insumos = QAction("Gestión de insumos", self)
        accion_insumos.triggered.connect(lambda: self.abrir_reproduccion(Insumos))
        menu_insumos.addAction(accion_insumos)
        menu_leche = self.menuBar().addMenu("Producción de leche")
        accion_leche = QAction("Producción y ventas de leche", self)
        accion_leche.triggered.connect(lambda: self.abrir_reproduccion(Leche))
        menu_leche.addAction(accion_leche)
        for menu, titulo, clase in [("Sanidad", "Vacunación y prevención", Sanidad), ("Ventas", "Venta de animales", VentaAnimal),
                                    ("Reportes", "Reportes de gestión", Reportes)]:
            accion = QAction(titulo, self)
            accion.triggered.connect(lambda checked=False, c=clase: self.abrir_reproduccion(c))
            self.menuBar().addMenu(menu).addAction(accion)

        self.hilo_sync = None
        menu_sync = self.menuBar().addMenu("Sincronización")
        accion_sync = QAction("Sincronizar ahora", self, shortcut=QKeySequence("Ctrl+Shift+S"))
        accion_sync.triggered.connect(lambda: self.hilo_sync and self.hilo_sync.sincronizar_ahora())
        menu_sync.addAction(accion_sync)
        accion_web = QAction("Abrir página web", self, shortcut=QKeySequence("Ctrl+Shift+W"))
        accion_web.triggered.connect(self.abrir_web)
        menu_sync.addAction(accion_web)
        if sync_activo():
            from ..sync.hilo import HiloSync
            self.hilo_sync = HiloSync(self)
            self.hilo_sync.estado.connect(self._estado_sync)
            self.hilo_sync.cambios_bajados.connect(self._refrescar_abiertas)
            self.hilo_sync.start()
        else:
            self.etiqueta_sync.setText("Sincronización desactivada")
        self.abrir_registro()

    # ------------------------------------------------------------ barra lateral
    def _construir_lateral(self) -> None:
        self.lateral = QFrame(objectName="lateral")
        self.lateral.setFixedWidth(244)
        self.lateral.setStyleSheet(ESTILO_LATERAL)
        col = QVBoxLayout(self.lateral)
        col.setContentsMargins(0, 0, 0, 14)
        col.setSpacing(0)

        marca = QLabel("HIN<span style='color:#D4AF37'>ORD</span>", objectName="marcaLateral")
        marca.setContentsMargins(22, 24, 0, 0)
        sub = QLabel("Gestión Integral de Ganadería", objectName="subMarca")
        sub.setContentsMargins(22, 0, 0, 10)
        col.addWidget(marca)
        col.addWidget(sub)

        self._botones = {}
        self._grupo = QButtonGroup(self)
        self._grupo.setExclusive(True)
        entradas = [
            ("GENERAL", None),
            ("📊  Dashboard", ("dash", lambda: self.abrir_reproduccion(Dashboard), Dashboard)),
            ("🐄  Animales", ("animales", self.abrir_registro, RegistroAnimales)),
            ("REPRODUCCIÓN", None),
            ("🧬  Lotes de semen", ("semen", lambda: self.abrir_reproduccion(LotesSemen), LotesSemen)),
            ("🌱  Gestación e inseminación", ("gest", lambda: self.abrir_reproduccion(Gestaciones), Gestaciones)),
            ("🐮  Partos y crías", ("partos", lambda: self.abrir_reproduccion(Partos), Partos)),
            ("📖  Historial reproductivo", ("hist", lambda: self.abrir_reproduccion(HistorialReproductivo), HistorialReproductivo)),
            ("GESTIÓN", None),
            ("📦  Insumos", ("insumos", lambda: self.abrir_reproduccion(Insumos), Insumos)),
            ("🥛  Producción de leche", ("leche", lambda: self.abrir_reproduccion(Leche), Leche)),
            ("💉  Sanidad", ("sanidad", lambda: self.abrir_reproduccion(Sanidad), Sanidad)),
            ("💰  Venta de animales", ("ventas", lambda: self.abrir_reproduccion(VentaAnimal), VentaAnimal)),
            ("📑  Reportes", ("reportes", lambda: self.abrir_reproduccion(Reportes), Reportes)),
        ]
        for texto, dato in entradas:
            if dato is None:
                col.addWidget(QLabel(texto, objectName="seccionLateral"))
                continue
            clave, accion, clase = dato
            b = BotonNav(texto)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, f=accion: f())
            self._grupo.addButton(b)
            self._botones[clase] = b
            col.addWidget(b)
        col.addStretch(1)

        boton_web = QPushButton("🌐  Abrir página web", objectName="web")
        boton_web.setCursor(Qt.CursorShape.PointingHandCursor)
        boton_web.setToolTip(url_web())
        boton_web.clicked.connect(self.abrir_web)
        col.addWidget(boton_web)

        self.etiqueta_sync = QLabel("", objectName="estadoSync")
        self.etiqueta_sync.setWordWrap(True)
        self.etiqueta_sync.setContentsMargins(22, 0, 14, 4)
        col.addWidget(self.etiqueta_sync)
        quien = QLabel(f"👤  {self.usuario}", objectName="usuarioLateral")
        quien.setContentsMargins(22, 6, 0, 8)
        col.addWidget(quien)
        salir = QPushButton("Cerrar sesión", objectName="salir")
        salir.setCursor(Qt.CursorShape.PointingHandCursor)
        salir.clicked.connect(self._cerrar_sesion)
        col.addWidget(salir)

        # Barrita dorada que se desliza hasta la opción activa
        self._indicador = QFrame(self.lateral)
        self._indicador.setStyleSheet(f"background:{DORADO}; border-radius:2px;")
        self._indicador.setGeometry(0, 0, 4, 0)
        self._indicador.hide()
        self._anim_ind = None

    def _marcar_activa(self, sub) -> None:
        if sub is not None:
            # Las pantallas son transparentes: ocultamos las demás para que no se vean encimadas.
            for otra in self.mdi.subWindowList():
                if otra is not sub:
                    otra.hide()
            if not sub.isVisible():
                sub.showMaximized()
        w = sub.widget() if sub else None
        boton = self._botones.get(type(w)) if w is not None else None
        if boton is None:
            return
        boton.setChecked(True)
        QTimer.singleShot(0, lambda: self._mover_indicador(boton))

    def _mover_indicador(self, boton) -> None:
        arriba = boton.mapTo(self.lateral, QPoint(0, 0)).y() + 8
        destino = QRect(0, arriba, 4, boton.height() - 16)
        if not self._indicador.isVisible():
            self._indicador.setGeometry(destino)
            self._indicador.show()
            return
        self._anim_ind = QPropertyAnimation(self._indicador, b"geometry", self)
        self._anim_ind.setDuration(260)
        self._anim_ind.setEndValue(destino)
        self._anim_ind.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim_ind.start()

    def showEvent(self, ev) -> None:
        super().showEvent(ev)
        sub = self.mdi.activeSubWindow()
        if sub:
            self._marcar_activa(sub)

    def abrir_web(self) -> None:
        """Abre la página web de HINORD en el navegador del equipo."""
        QDesktopServices.openUrl(QUrl(url_web()))

    def _estado_sync(self, texto: str, ok: bool) -> None:
        self.etiqueta_sync.setText(texto)
        self.etiqueta_sync.setStyleSheet("color:#8fe08f; font-size:11px;" if ok else "color:#f3be5b; font-size:11px;")

    def _refrescar_abiertas(self, n: int) -> None:
        """Llegaron cambios de la web: recarga todas las ventanas abiertas (no solo la activa: si el programa está
        en segundo plano Qt no marca ninguna como activa)."""
        for sub in self.mdi.subWindowList():
            w = sub.widget()
            try:
                if isinstance(w, RegistroAnimales):
                    w.buscar()
                elif hasattr(w, "recargar") and hasattr(w, "ejecutar"):
                    w.ejecutar(w.recargar)
            except Exception:
                pass  # un fallo al refrescar una ventana no debe afectar a las demás

    def closeEvent(self, ev) -> None:
        if self.hilo_sync:
            self.hilo_sync.detener()
        super().closeEvent(ev)

    def _mostrar(self, sub) -> None:
        """Muestra el módulo a pantalla completa, sin barra de título, apareciendo con un fundido suave."""
        sub.setWindowFlags(Qt.WindowType.SubWindow | Qt.WindowType.FramelessWindowHint)
        sub.setWindowIcon(icono_hinord())
        sub.showMaximized()
        fade_in(sub.widget(), 300)

    def _reactivar(self, sub) -> None:
        """Vuelve a mostrar una pantalla ya abierta (estaba oculta detrás de otra)."""
        sub.showMaximized()
        self.mdi.setActiveSubWindow(sub)
        self._marcar_activa(sub)
        fade_in(sub.widget(), 220)

    def abrir_registro(self) -> None:
        for sub in self.mdi.subWindowList():
            if isinstance(sub.widget(), RegistroAnimales):
                self._reactivar(sub)
                return
        sub = self.mdi.addSubWindow(RegistroAnimales())
        self._mostrar(sub)

    def abrir_reproduccion(self, clase) -> None:
        for sub in self.mdi.subWindowList():
            if isinstance(sub.widget(), clase):
                self._reactivar(sub)
                sub.widget().ejecutar(sub.widget().recargar)
                return
        try:
            widget = clase()
        except Exception as e:
            from . import mensajes
            mensajes.error(self, "Abrir módulo", f"No se pudo abrir el módulo: {e}")
            return
        sub = self.mdi.addSubWindow(widget)
        self._mostrar(sub)

    def _cerrar_sesion(self) -> None:
        self.cerrar_sesion = True
        self.close()
