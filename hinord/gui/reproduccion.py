"""Pantallas de reproducción; las escrituras se delegan a los DAO transaccionales."""
from dataclasses import fields
from datetime import date

from PySide6.QtCore import QDate, QDateTime, Qt
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QPushButton,
    QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QDateEdit, QDateTimeEdit,
    QCheckBox, QScrollArea, QFrame, QSplitter, QHeaderView, QTabWidget, QTableWidget, QTableWidgetItem, QAbstractItemView, QLabel)

from . import mensajes
from .tema import estilizar_tabla, pintar_estado
from ..dao.lote_semen_dao import LoteSemenDAO
from ..dao.gestacion_dao import GestacionDAO
from ..dao.parto_dao import PartoDAO
from ..dao.historial_dao import HistorialDAO
from ..dao.registro_dao import RegistroDAO
from ..modelos.reproduccion import LoteSemen, Gestacion, CriaNueva, FilaHistorial
from ..reglas import TIPOS_FECUNDACION, TIPOS_PARTO, ReglaNegocioError


def combo(opciones):
    c = QComboBox()
    c.addItems(opciones)
    return c


def elegir(control, texto):
    """Selecciona `texto` en un combo de opciones fijas y devuelve lo que quedó elegido.

    Si no está tal cual, usa la opción que coincide sin distinguir mayúsculas; si tampoco existe, la agrega. Antes, un
    valor guardado que no estaba en la lista dejaba seleccionada la opción anterior, y al guardar se cambiaba sin aviso.
    """
    texto = '' if texto is None else str(texto)
    i = control.findText(texto, Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchCaseSensitive)
    if i < 0:
        i = control.findText(texto, Qt.MatchFlag.MatchFixedString)
    if i < 0:
        control.addItem(texto)
        i = control.count() - 1
    control.setCurrentIndex(i)
    return control.currentText()


def rellenar(control, opciones, vacio='Seleccione…', clave=None):
    """Vuelve a llenar un combo de registros con pares (texto, dato) sin perder lo que el usuario tenía elegido.

    Antes cada recarga (también la automática cuando llegan cambios de la web) vaciaba el combo y lo dejaba en
    «Seleccione…», y un formulario a medio llenar perdía la vaca, el producto o la gestación elegidos. Ahora, si lo
    elegido sigue en la lista, queda elegido (se compara clave(dato); por defecto, el dato mismo) y no se emite ninguna
    señal. Si desapareció, o el combo estaba vacío, queda `vacio` y se emite currentIndexChanged para que la pantalla
    actualice lo que dependa de él.
    """
    clave = clave or (lambda d: d)
    anterior = control.currentData()
    previo = None if anterior is None else clave(anterior)
    estaba_vacio = control.count() == 0
    elegido = None
    control.blockSignals(True)
    try:
        control.clear()
        if vacio is not None:
            control.addItem(vacio, None)
        for texto, dato in opciones:
            control.addItem(texto, dato)
            if elegido is None and previo is not None and dato is not None and clave(dato) == previo:
                elegido = control.count() - 1
        control.setCurrentIndex(elegido if elegido is not None else (0 if control.count() else -1))
    finally:
        control.blockSignals(False)
    if estaba_vacio or (previo is not None and elegido is None):
        control.currentIndexChanged.emit(control.currentIndex())


class FechaHastaHoy(QDateEdit):
    """Campo de fecha que no deja elegir días futuros, con el tope siempre en la fecha de hoy.

    Antes el tope era el día en que se abrió la pantalla: si el programa seguía abierto después de medianoche, no
    dejaba elegir la fecha de hoy y «Limpiar» ponía la de ayer. Ahora el tope se renueva al mostrar, enfocar o pulsar
    el campo y cada vez que el programa le asigna una fecha. Si el campo está vacío (en su fecha mínima, que se
    muestra con un texto como «Seleccione la fecha»), el calendario se abre en el mes actual y no en esa fecha."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.renovar_tope()

    def renovar_tope(self):
        hoy = QDate.currentDate()
        if self.maximumDate() != hoy:
            self.setMaximumDate(hoy)

    def setDate(self, d):
        self.renovar_tope()
        super().setDate(d)

    def showEvent(self, e):
        self.renovar_tope()
        super().showEvent(e)

    def focusInEvent(self, e):
        self.renovar_tope()
        super().focusInEvent(e)

    def mousePressEvent(self, e):
        self.renovar_tope()
        super().mousePressEvent(e)                                  # aquí Qt abre el calendario si se pulsó la flecha
        if self.calendarPopup() and self.specialValueText() and self.date() == self.minimumDate():
            hoy = QDate.currentDate()
            self.calendarWidget().setCurrentPage(hoy.year(), hoy.month())


def fecha():
    d = FechaHastaHoy(QDate.currentDate())
    d.setCalendarPopup(True)
    d.setDisplayFormat('dd/MM/yyyy')
    return d


CABECERAS = {
    'codigo_lote': 'Código de lote', 'nombre_toro': 'Toro', 'dosis_disponibles': 'Dosis disponibles',
    'idica_vaca': 'IDICA', 'nombre_vaca': 'Animal', 'tipo_fecundacion': 'Fecundación',
    'fecha_servicio': 'Fecha del servicio', 'fecha_parto_estimada': 'Parto estimado',
    'estado': 'Estado', 'alerta': 'Alerta', 'fecha_parto': 'Fecha del parto',
    'cantidad_crias': 'Crías', 'condicion_madre': 'Estado de la madre', 'nombre_madre': 'Madre',
    'estado_reproductivo': 'Estado reproductivo', 'ultimo_parto': 'Último parto', 'idica': 'IDICA',
    'fecha_hora_parto': 'Fecha y hora del parto', 'peso_nacimiento': 'Peso al nacer (kg)',
}

ESTILO_REPRODUCCION = """
QWidget { background: transparent; color: #263d2d; font-size: 13px; }
QDialog, QMessageBox, QInputDialog, QFileDialog { background: #eef5ef; }
QMenu, QCalendarWidget QWidget, QAbstractItemView, QCalendarWidget QAbstractItemView { background: white; }
QMenu { border: 1px solid #c3d8c7; padding: 4px; } QMenu::item { padding: 6px 18px; border-radius: 6px; } QMenu::item:selected { background: #e0f1e4; color: #18572b; }
QFrame#panelRepro { background: rgba(255,255,255,0.97); border: 1px solid #d5e6d8; border-radius: 16px; }
QWidget#contenidoRepro, QScrollArea#scrollForm, QScrollArea#scrollForm > QWidget > QWidget { background: transparent; }
QLabel { background: transparent; border: none; }
QLabel#tituloRepro { font-family: Georgia, 'Playfair Display', serif; font-size: 28px; font-weight: 700; color: #124d27; }
QLabel#subtituloRepro { color: #4f6f58; font-size: 13px; }
QLabel#seccionRepro { color: #18572b; font-size: 14px; font-weight: 700; }
QLineEdit, QComboBox, QDateEdit, QDateTimeEdit, QSpinBox, QDoubleSpinBox {
 background: white; color: #243e2e; border: 1px solid #c3d8c7; border-radius: 9px; padding: 8px 11px; min-height: 22px;
 selection-background-color: #ffec99; selection-color: #243e2e;
}
QLineEdit:hover, QComboBox:hover, QDateEdit:hover { border: 1px solid #8fbf96; }
QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus { border: 2px solid #2e7d32; padding: 7px 10px; }
QLineEdit:read-only { background: #f1f6f2; color: #2e7d32; font-weight: 600; }
QComboBox:disabled { background: #edf2ee; color: #7e8d83; }
QComboBox::drop-down, QDateEdit::drop-down { border: none; width: 24px; }
QComboBox QAbstractItemView { background: white; color: #263d2d; border: 1px solid #c3d8c7; selection-background-color: #e0f1e4; selection-color: #18572b; outline: 0; }
QCheckBox { background: transparent; color: #263d2d; spacing: 8px; }
QCheckBox::indicator { width: 18px; height: 18px; border: 1px solid #8fbf96; border-radius: 5px; background: white; }
QCheckBox::indicator:hover { border-color: #2e7d32; }
QCheckBox::indicator:checked { background: #2e7d32; border-color: #2e7d32; image: none; }
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button { width: 0; border: none; }
QPushButton { background: #2e7d32; color: white; padding: 10px 14px; border: none; border-radius: 10px; font-weight: 600; }
QPushButton:hover { background: #247028; }
QPushButton:pressed { background: #1b5e20; }
QPushButton:disabled { background: #cfdcd1; color: #f4f8f4; }
QPushButton#secundarioRepro { background: #e6f1e8; color: #1b6232; }
QPushButton#secundarioRepro:hover { background: #d3e8d7; }
QPushButton#avisoRepro { background: #fff1d3; color: #845309; }
QPushButton#avisoRepro:hover { background: #fde4b0; }
QTableWidget { background: white; alternate-background-color: #f6faf6; color: #263d2d; border: 1px solid #dbe9dd; border-radius: 12px; outline: 0; gridline-color: transparent;
  selection-background-color: #fdf3c7; selection-color: #1f3d28; }
QTableWidget::item { padding: 6px 10px; border: none; border-bottom: 1px solid #eef4ef; }
QTableWidget::item:hover { background: #eef7ef; }
QHeaderView { background: transparent; }
QHeaderView::section { background: white; color: #124d27; padding: 12px 6px; border: none; border-bottom: 2px solid #d4af37; font-weight: 700; }
QTableCornerButton::section { background: white; border: none; }
QScrollBar:vertical { background: transparent; width: 11px; margin: 2px; }
QScrollBar::handle:vertical { background: #b9d1bd; border-radius: 4px; min-height: 32px; }
QScrollBar::handle:vertical:hover { background: #8fbf96; }
QScrollBar:horizontal { background: transparent; height: 11px; margin: 2px; }
QScrollBar::handle:horizontal { background: #b9d1bd; border-radius: 4px; min-width: 32px; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }
QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QTabWidget::pane { background: transparent; border: none; top: 4px; }
QTabWidget::tab-bar { left: 22px; }
QTabBar { background: transparent; }
QTabBar::tab { background: rgba(255,255,255,0.75); color: #496c53; padding: 10px 18px; margin-right: 6px; border-radius: 10px; font-weight: 600; }
QTabBar::tab:hover { background: white; color: #1b6232; }
QTabBar::tab:selected { background: #1b5e20; color: white; }
QSplitter::handle { background: transparent; }
"""

class Pantalla(QWidget):
    def __init__(self, titulo, subtitulo='HINORD · Control y seguimiento reproductivo del hato'):
        super().__init__()
        self.setWindowTitle(titulo)
        self.setStyleSheet(ESTILO_REPRODUCCION)
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(22, 18, 22, 20)
        self.layout.setSpacing(16)
        titulo_label = QLabel(titulo)
        titulo_label.setObjectName('tituloRepro')
        self.layout.addWidget(titulo_label)
        subtitulo = QLabel(subtitulo)
        subtitulo.setObjectName('subtituloRepro')
        self.layout.addWidget(subtitulo)
        self.division = QSplitter(Qt.Horizontal)
        self.layout.addWidget(self.division, 1)
        self.panel = QFrame()
        self.panel.setObjectName('panelRepro')
        panel_layout = QVBoxLayout(self.panel)
        panel_layout.setContentsMargins(18, 18, 18, 18)
        panel_layout.setSpacing(14)
        self.titulo_form = QLabel('Datos del registro')
        self.titulo_form.setObjectName('seccionRepro')
        panel_layout.addWidget(self.titulo_form)
        self.contenido = QWidget()
        self.contenido.setObjectName('contenidoRepro')
        self.form = QFormLayout(self.contenido)
        self.form.setContentsMargins(0, 0, 18, 0)
        self.form.setVerticalSpacing(12)
        self.form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        self.form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        self.scroll = QScrollArea()
        self.scroll.setObjectName('scrollForm')
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll.setWidget(self.contenido)
        panel_layout.addWidget(self.scroll, 1)
        self.botones = QVBoxLayout()
        self.botones.setSpacing(8)
        panel_layout.addLayout(self.botones)
        self.division.addWidget(self.panel)
        listado = QFrame()
        listado.setObjectName('panelRepro')
        lista_layout = QVBoxLayout(listado)
        lista_layout.setContentsMargins(16, 18, 16, 16)
        self.resumen = QLabel('Registros')
        self.resumen.setObjectName('seccionRepro')
        lista_layout.addWidget(self.resumen)
        self.tabla = QTableWidget()
        self.tabla.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SingleSelection)
        self.tabla.setAlternatingRowColors(True)
        self.tabla.verticalHeader().hide()
        estilizar_tabla(self.tabla, 46)
        self.tabla.horizontalHeader().setMinimumSectionSize(100)
        self.tabla.horizontalHeader().setStretchLastSection(True)
        self.tabla.setWordWrap(False)
        lista_layout.addWidget(self.tabla, 1)
        self.division.addWidget(listado)
        self.division.setStretchFactor(0, 0)
        self.division.setStretchFactor(1, 1)
        self.panel.setMinimumWidth(310)
        self.panel.setMaximumWidth(430)
        self.division.setSizes([380, 850])
        self.filas = []

    def boton(self, texto, funcion):
        b = QPushButton(texto)
        if texto.startswith(('Actualizar', 'Nuevo', 'Buscar')): b.setObjectName('secundarioRepro')
        if texto.startswith('Desactivar'): b.setObjectName('avisoRepro')
        b.clicked.connect(lambda: self.ejecutar(funcion))
        self.botones.addWidget(b)
        return b

    def ejecutar(self, funcion):
        try:
            funcion()
        except (ValueError, ReglaNegocioError) as e:
            mensajes.error(self, 'Revisar datos', str(e))

    def mostrar(self, filas, columnas):
        self.filas = filas
        self.tabla.setRowCount(0)
        self.tabla.setColumnCount(len(columnas))
        self.tabla.setHorizontalHeaderLabels([CABECERAS.get(c, c.replace('_', ' ').capitalize()) for c in columnas])
        self.resumen.setText(f'{len(filas)} registro(s) · seleccione una fila para consultar o gestionar')
        for f in filas:
            i = self.tabla.rowCount()
            self.tabla.insertRow(i)
            for j, clave in enumerate(columnas):
                valor = f.get(clave) if isinstance(f, dict) else getattr(f, clave)
                item = QTableWidgetItem('' if valor is None else str(valor))
                pintar_estado(item)
                self.tabla.setItem(i, j, item)
        self.tabla.resizeColumnsToContents()
        for j, clave in enumerate(columnas):
            if clave.startswith('id_') and clave not in ('id_cria',):
                self.tabla.setColumnHidden(j, True)
            else:
                self.tabla.setColumnWidth(j, min(260, max(110, self.tabla.columnWidth(j))))

    def seleccionado(self):
        i = self.tabla.currentRow()
        if i < 0:
            raise ValueError('Seleccione una fila de la tabla.')
        return self.filas[i]

    def resultado(self, ok):
        if not ok:
            raise ValueError('No se pudo guardar. Revise la conexión, los datos y el registro de errores.')
        mensajes.info(self, 'HINORD', 'Operación guardada.')
        self.recargar()

    def animales(self, control, sexo):
        rellenar(control, [(f'{a.nombre} · {a.idica}', a.idregistro) for a in RegistroDAO().listar(limite=100000)
                           if a.sexo.upper() == sexo and a.estado_animal == 'Activo'])


class LotesSemen(Pantalla):
    def __init__(self):
        super().__init__('Lotes de semen')
        self.dao = LoteSemenDAO()
        self.id_lote = 0
        self.textos = {k: QLineEdit() for k in ('codigo_lote', 'raza_toro', 'nombre_toro', 'proveedor')}
        for k, w in self.textos.items():
            self.form.addRow(k.replace('_', ' ').capitalize(), w)
        self.ingreso = fecha()
        self.dosis = QSpinBox()
        self.dosis.setRange(0, 1000000)
        self.activo = QCheckBox('Activo')
        self.activo.setChecked(True)
        self.form.addRow('Fecha ingreso', self.ingreso)
        self.form.addRow('Dosis', self.dosis)
        self.form.addRow(self.activo)
        self.boton('Nuevo', self.nuevo)
        self.boton('Guardar lote', self.guardar)
        self.boton('Desactivar seleccionado', self.desactivar)
        self.boton('Actualizar lista', self.recargar)
        self.tabla.itemSelectionChanged.connect(self.cargar)
        self.recargar()

    def nuevo(self):
        self.id_lote = 0
        self.tabla.clearSelection()
        for w in self.textos.values(): w.clear()
        self.dosis.setValue(0)
        self.activo.setChecked(True)
        self.ingreso.setDate(QDate.currentDate())

    def cargar(self):
        if self.tabla.currentRow() < 0 or not self.tabla.selectedItems(): return
        l = self.seleccionado()
        self.id_lote = l.id_lote
        for k, w in self.textos.items(): w.setText(getattr(l, k))
        self.dosis.setValue(l.dosis_disponibles)
        self.activo.setChecked(l.activo)
        if l.fecha_ingreso: self.ingreso.setDate(QDate(l.fecha_ingreso.year, l.fecha_ingreso.month, l.fecha_ingreso.day))

    def guardar(self):
        datos = {k: w.text().strip() for k, w in self.textos.items()}
        if not datos['codigo_lote']: raise ValueError('Indique el código de lote.')
        l = LoteSemen(id_lote=self.id_lote, fecha_ingreso=self.ingreso.date().toPython(),
                      dosis_disponibles=self.dosis.value(), activo=self.activo.isChecked(), **datos)
        self.resultado(self.dao.actualizar(l) if self.id_lote else self.dao.insertar(l))
        self.nuevo()

    def desactivar(self):
        l = self.seleccionado()
        if mensajes.confirmar(self, 'Desactivar lote', f'¿Desactivar {l.codigo_lote}? Se conserva su historial.'):
            self.resultado(self.dao.desactivar(l.id_lote))

    def recargar(self):
        self.mostrar(self.dao.obtener_todos(), ['id_lote', 'codigo_lote', 'nombre_toro', 'proveedor', 'dosis_disponibles', 'activo'])


class Gestaciones(Pantalla):
    def __init__(self):
        super().__init__('Gestación e inseminación')
        self.dao = GestacionDAO()
        self.vaca, self.toro, self.donante, self.lote = (QComboBox() for _ in range(4))
        self.tipo = combo(TIPOS_FECUNDACION)
        self.servicio = fecha()
        self.observaciones = QLineEdit()
        self.examen = combo(['Palpación', 'Ecografía', 'No Gestante'])
        self.confirmacion = fecha()
        for texto, w in [('Vaca', self.vaca), ('Tipo de fecundación', self.tipo), ('Toro', self.toro),
                         ('Lote de semen', self.lote), ('Donante', self.donante), ('Fecha del servicio', self.servicio),
                         ('Observaciones', self.observaciones), ('Resultado del examen', self.examen), ('Fecha del examen', self.confirmacion)]:
            self.form.addRow(texto, w)
        self.pestanas = QTabWidget()
        self.pestanas.addTab(self.scroll, 'Nuevo servicio')
        self.panel.layout().insertWidget(1, self.pestanas, 1)
        examen_panel = QWidget()
        examen_panel.setObjectName('contenidoRepro')
        examen_layout = QFormLayout(examen_panel)
        examen_layout.setRowWrapPolicy(QFormLayout.WrapAllRows)
        for control in (self.examen, self.confirmacion):
            fila = self.form.takeRow(control)
            examen_layout.addRow(fila.labelItem.widget(), fila.fieldItem.widget())
        self.pestanas.addTab(examen_panel, 'Confirmación')
        self.tipo.currentTextChanged.connect(self.campos)
        self.boton('Registrar servicio', self.guardar)
        self.boton('Confirmar seleccionado', self.confirmar)
        self.boton('Actualizar listas', self.recargar)
        self.recargar()

    def campos(self):
        t = self.tipo.currentText()
        self.toro.setEnabled(t == TIPOS_FECUNDACION[0])
        self.lote.setEnabled(t == TIPOS_FECUNDACION[1])
        self.donante.setEnabled(t == TIPOS_FECUNDACION[2])
        for control in (self.toro, self.lote, self.donante):
            self.form.setRowVisible(control, control.isEnabled())

    def guardar(self):
        t = self.tipo.currentText()
        origen = [self.toro, self.lote, self.donante][TIPOS_FECUNDACION.index(t)].currentData()
        if not self.vaca.currentData() or not origen: raise ValueError('Seleccione la vaca y el origen genético.')
        if self.vaca.currentData() == (self.donante.currentData() if t == TIPOS_FECUNDACION[2] else None):
            raise ValueError('La donante debe ser distinta de la receptora.')
        g = Gestacion(id_vaca=self.vaca.currentData(), tipo_fecundacion=t,
                      id_toro=origen if t == TIPOS_FECUNDACION[0] else None,
                      id_lote_semen=origen if t == TIPOS_FECUNDACION[1] else None,
                      id_donante=origen if t == TIPOS_FECUNDACION[2] else None,
                      fecha_servicio=self.servicio.date().toPython(), observaciones=self.observaciones.text().strip())
        self.resultado(self.dao.insertar(g) > 0)
        for control in (self.vaca, self.toro, self.lote, self.donante):   # servicio guardado: el formulario queda listo para otro
            control.setCurrentIndex(0)

    def confirmar(self):
        g = self.seleccionado()
        if self.confirmacion.date().toPython() < g.fecha_servicio: raise ValueError('El examen no puede preceder al servicio.')
        self.resultado(self.dao.confirmar(g.id_gestacion, self.examen.currentText(), self.confirmacion.date().toPython()))

    def recargar(self):
        self.animales(self.vaca, 'HEMBRA')
        self.animales(self.toro, 'MACHO')
        self.animales(self.donante, 'HEMBRA')
        rellenar(self.lote, [(str(l), l.id_lote) for l in LoteSemenDAO().obtener_disponibles()])
        self.campos()
        self.mostrar(self.dao.obtener_activas(), ['id_gestacion', 'nombre_vaca', 'idica_vaca', 'tipo_fecundacion', 'fecha_servicio', 'fecha_parto_estimada', 'estado', 'alerta'])


class Partos(Pantalla):
    def __init__(self):
        super().__init__('Partos y crías')
        self.dao = PartoDAO()
        self.gestacion = QComboBox()
        self.fecha = QDateTimeEdit(QDateTime.currentDateTime())
        self.fecha.setCalendarPopup(True)
        self.tipo = combo(TIPOS_PARTO)
        self.duracion, self.estado, self.placenta, self.calostro, self.medicamentos, self.obs = (QLineEdit() for _ in range(6))
        self.asistencia = QCheckBox('Asistencia veterinaria')
        for etiqueta, w in [('Gestación', self.gestacion), ('Fecha y hora', self.fecha), ('Tipo de parto', self.tipo),
                            ('Duración del trabajo', self.duracion), ('Estado de la madre', self.estado), ('Expulsión placenta', self.placenta),
                            ('Calostro', self.calostro), ('Medicamentos', self.medicamentos), ('Observaciones', self.obs)]: self.form.addRow(etiqueta, w)
        self.form.addRow(self.asistencia)
        self.pestanas = QTabWidget()
        self.pestanas.addTab(self.scroll, 'Datos del parto')
        self.panel.layout().insertWidget(1, self.pestanas, 1)
        contenido_cria = QWidget()
        contenido_cria.setObjectName('contenidoRepro')
        self.form = QFormLayout(contenido_cria)
        self.form.setRowWrapPolicy(QFormLayout.WrapAllRows)
        self.form.setVerticalSpacing(12)
        scroll_cria = QScrollArea()
        scroll_cria.setWidgetResizable(True)
        scroll_cria.setFrameShape(QFrame.NoFrame)
        scroll_cria.setWidget(contenido_cria)
        self.pestanas.addTab(scroll_cria, 'Datos de la cría')
        self.incluir = QCheckBox('Registrar una cría junto con el parto')
        self.form.addRow(self.incluir)
        self.nombre, self.idica, self.raza, self.condicion = (QLineEdit() for _ in range(4))
        self.sexo = combo(['HEMBRA', 'MACHO'])
        self.peso = QDoubleSpinBox()
        self.peso.setRange(0, 1000)
        for etiqueta, w in [('Nombre cría', self.nombre), ('IDICA cría', self.idica), ('Raza cría', self.raza),
                            ('Sexo cría', self.sexo), ('Peso al nacer', self.peso), ('Condición nacimiento', self.condicion)]: self.form.addRow(etiqueta, w)
        self.boton('Registrar parto', self.guardar)
        self.boton('Agregar cría al parto seleccionado', self.agregar)
        self.boton('Actualizar listas', self.recargar)
        self.recargar()

    def cria(self):
        if not self.nombre.text().strip() or not self.raza.text().strip() or not self.idica.text().isdigit() or int(self.idica.text()) <= 0 or self.peso.value() <= 0:
            raise ValueError('Complete nombre, raza, IDICA positivo y peso positivo de la cría.')
        return CriaNueva(self.nombre.text().strip(), int(self.idica.text()), self.raza.text().strip(), self.sexo.currentText(), self.peso.value(), self.condicion.text().strip())

    def guardar(self):
        if not self.gestacion.currentData(): raise ValueError('Seleccione una gestación activa.')
        momento = self.fecha.dateTime().toPython()
        g = GestacionDAO().obtener_por_id(self.gestacion.currentData())
        if not g or momento.date() < g.fecha_servicio or momento > QDateTime.currentDateTime().toPython():
            raise ValueError('La fecha del parto debe estar entre el servicio y el momento actual.')
        crias = [self.cria()] if self.incluir.isChecked() else []
        self.resultado(self.dao.registrar(g.id_gestacion, momento, self.tipo.currentText(), self.duracion.text(), self.estado.text(),
            self.placenta.text(), self.calostro.text(), self.asistencia.isChecked(), self.medicamentos.text(), self.obs.text(), crias) > 0)
        self.nombre.clear()
        self.idica.clear()

    def agregar(self):
        p = self.seleccionado()
        self.resultado(self.dao.agregar_cria(p['id_parto'], self.cria()) > 0)
        self.nombre.clear()
        self.idica.clear()

    def recargar(self):
        rellenar(self.gestacion, [(f'{g.nombre_vaca} · servicio {g.id_gestacion}', g.id_gestacion) for g in GestacionDAO().obtener_activas()])
        self.mostrar(self.dao.buscar_madre_y_crias(), ['id_parto', 'nombre_madre', 'fecha_parto', 'tipo_parto', 'cantidad_crias', 'condicion_madre', 'observaciones'])


class HistorialReproductivo(Pantalla):
    def __init__(self):
        super().__init__('Historial reproductivo')
        self.dao = HistorialDAO()
        self.titulo_form.setText('Consultar animales')
        self.filtro = QLineEdit()
        self.filtro.setPlaceholderText('Nombre o número IDICA')
        self.filtro.returnPressed.connect(lambda: self.ejecutar(self.recargar))
        self.form.addRow('Buscar nombre o IDICA', self.filtro)
        self.boton('Buscar / estado actual', self.recargar)
        self.boton('Ver historial seleccionado', self.historial)
        self.recargar()

    def recargar(self):
        self.modo_historial = False
        self.mostrar(self.dao.buscar_estado_actual(self.filtro.text()), ['id_vaca', 'idica', 'nombre', 'estado_reproductivo', 'ultimo_parto'])

    def historial(self):
        if self.modo_historial: raise ValueError('Vuelva al estado actual para seleccionar otro animal.')
        animal = self.seleccionado()
        self.mostrar(self.dao.obtener_historial_por_animal(animal.id_vaca), [f.name for f in fields(FilaHistorial)])
        self.modo_historial = True
