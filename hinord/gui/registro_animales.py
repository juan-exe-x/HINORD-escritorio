"""Pantalla «Registro de control bovino» (equivale a MDIregistronuevo.java): formulario + tabla de animales."""
from datetime import date

from PySide6.QtCore import QDate, QRegularExpression, Qt, Signal
from PySide6.QtGui import QRegularExpressionValidator
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QFormLayout, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from ..dao.registro_dao import RegistroDAO
from ..reglas import calcular_edad_y_clasificacion
from . import mensajes
from .reproduccion import FechaHastaHoy, elegir
from .tema import estilizar_tabla, pintar_estado

COLUMNAS = ["IDICA", "Nombre", "Sexo", "Raza", "Clasificación", "Edad", "Peso (kg)", "Estado"]
ESTADOS = ["Activo", "Vendido", "Enfermo", "Muerto", "Inactivo"]
# La fecha mínima se muestra vacía y significa «sin fecha». Antes era 1990-01-01: un animal nacido antes de esa fecha
# (o ese mismo día) aparecía sin fecha y no se podía actualizar sin inventarle otra.
SIN_FECHA = QDate(1900, 1, 1)
LARGO_TEXTO = 60                       # nombre y raza son VARCHAR(60) en la tabla registro


class RegistroAnimales(QWidget):
    animales_cambiados = Signal()      # para que el panel principal se actualice (como actualizarDashboard() en Java)

    def __init__(self, dao: RegistroDAO | None = None):
        super().__init__()
        self.dao = dao or RegistroDAO()
        self._registros = []
        self._id_actual: int | None = None
        self._anios = 0
        self.setWindowTitle("Registro de control bovino")
        self._construir()
        self.limpiar()
        self.cargar_tabla()

    # ---------------------------------------------------------------- interfaz
    def _construir(self) -> None:
        titulo = QLabel("REGISTRO DE CONTROL BOVINO", objectName="titulo")
        sub = QLabel("HINORD - Gestión Integral de Ganadería", objectName="subtitulo")

        self.txt_buscar = QLineEdit(placeholderText="Buscar por IDICA o nombre")
        self.txt_buscar.returnPressed.connect(self.buscar)
        btn_buscar = QPushButton("Buscar")
        btn_buscar.clicked.connect(self.buscar)
        btn_todos = QPushButton("Mostrar todos", objectName="neutro")
        btn_todos.clicked.connect(lambda: (self.txt_buscar.clear(), self.cargar_tabla()))
        fila_busqueda = QHBoxLayout()
        for w in (self.txt_buscar, btn_buscar, btn_todos):
            fila_busqueda.addWidget(w)

        self.txt_nombre = QLineEdit(maxLength=LARGO_TEXTO)
        self.txt_idica = QLineEdit(placeholderText="Solo números")
        self.txt_idica.setValidator(QRegularExpressionValidator(QRegularExpression(r"\d{0,15}")))
        self.dt_fecnac = FechaHastaHoy(calendarPopup=True)
        self.dt_fecnac.setDisplayFormat("yyyy-MM-dd")
        self.dt_fecnac.setMinimumDate(SIN_FECHA)
        self.dt_fecnac.setSpecialValueText("Seleccione la fecha")
        self.txt_raza = QLineEdit(maxLength=LARGO_TEXTO)
        self.cbo_sexo = QComboBox()
        self.cbo_sexo.addItems(["Seleccione", "MACHO", "HEMBRA"])
        self.txt_edad = QLineEdit(readOnly=True)
        self.txt_clasificacion = QLineEdit(readOnly=True)
        self.txt_peso = QLineEdit(placeholderText="En kilogramos, ej. 480.5")
        self.txt_peso.setValidator(QRegularExpressionValidator(QRegularExpression(r"\d{0,4}([.,]\d{0,2})?")))
        self.cbo_estado = QComboBox()
        self.cbo_estado.addItems(ESTADOS)
        self.dt_fecnac.dateChanged.connect(self._recalcular)
        self.cbo_sexo.currentIndexChanged.connect(self._recalcular)

        form = QFormLayout()
        form.setVerticalSpacing(9)
        for etiqueta, campo in [("Nombre", self.txt_nombre), ("IDICA", self.txt_idica), ("Fecha de nacimiento", self.dt_fecnac),
                                ("Raza", self.txt_raza), ("Sexo", self.cbo_sexo), ("Edad", self.txt_edad),
                                ("Clasificación", self.txt_clasificacion), ("Peso (kg)", self.txt_peso), ("Estado del bovino", self.cbo_estado)]:
            form.addRow(etiqueta, campo)

        self.btn_guardar = QPushButton("Guardar", objectName="guardar")
        self.btn_actualizar = QPushButton("Actualizar", objectName="actualizar")
        self.btn_eliminar = QPushButton("Eliminar", objectName="eliminar")
        btn_limpiar = QPushButton("Limpiar", objectName="neutro")
        self.btn_guardar.clicked.connect(self.guardar)
        self.btn_actualizar.clicked.connect(self.actualizar)
        self.btn_eliminar.clicked.connect(self.eliminar)
        btn_limpiar.clicked.connect(self.limpiar)
        botones = QGridLayout()
        botones.setHorizontalSpacing(10)
        botones.setVerticalSpacing(10)
        for pos, b in enumerate((self.btn_guardar, self.btn_actualizar, self.btn_eliminar, btn_limpiar)):
            botones.addWidget(b, pos // 2, pos % 2)

        tarjeta = QFrame(objectName="tarjeta")
        tarjeta.setFixedWidth(400)
        lado = QVBoxLayout(tarjeta)
        lado.setContentsMargins(18, 16, 18, 16)
        lado.addLayout(form)
        lado.addSpacing(6)
        lado.addLayout(botones)
        lado.addStretch()

        self.tabla = QTableWidget(0, len(COLUMNAS))
        self.tabla.setHorizontalHeaderLabels(COLUMNAS)
        self.tabla.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tabla.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tabla.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tabla.setAlternatingRowColors(True)
        self.tabla.verticalHeader().setVisible(False)
        estilizar_tabla(self.tabla)
        cab = self.tabla.horizontalHeader()
        cab.setMinimumSectionSize(70)
        for i, nombre in enumerate(COLUMNAS):
            ancho = nombre in ("Nombre", "Raza")
            cab.setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch if ancho else QHeaderView.ResizeMode.ResizeToContents)
        self.tabla.itemSelectionChanged.connect(self._seleccionar)
        self.lbl_total = QLabel("")
        derecha = QVBoxLayout()
        derecha.addLayout(fila_busqueda)
        derecha.addWidget(self.tabla)
        derecha.addWidget(self.lbl_total)

        cuerpo = QHBoxLayout()
        cuerpo.addWidget(tarjeta)
        cuerpo.addLayout(derecha, 1)
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(18, 14, 18, 14)
        raiz.addWidget(titulo)
        raiz.addWidget(sub)
        raiz.addSpacing(8)
        raiz.addLayout(cuerpo, 1)

    # ------------------------------------------------------------------ lógica
    def _fecha(self) -> date | None:
        q = self.dt_fecnac.date()
        return None if q == SIN_FECHA else q.toPython()

    def _peso(self) -> float:
        try:
            return float(self.txt_peso.text().replace(",", "."))
        except ValueError:
            return 0.0

    def _recalcular(self) -> None:
        """Edad y clasificación automáticas (calcularEdadYClasificacionAutomatica en Java)."""
        fecha = self._fecha()
        if fecha is None:
            self.txt_edad.clear()
            self.txt_clasificacion.clear()
            self._anios = 0
            return
        try:
            texto, self._anios, clasificacion = calcular_edad_y_clasificacion(fecha, self.cbo_sexo.currentText())
        except ValueError as e:
            mensajes.error(self, "Fecha inválida", str(e))
            self.dt_fecnac.setDate(SIN_FECHA)
            return
        self.txt_edad.setText(texto)
        self.txt_clasificacion.setText(clasificacion)

    def _leer_formulario(self) -> dict | None:
        nombre, idica, raza = self.txt_nombre.text().strip(), self.txt_idica.text().strip(), self.txt_raza.text().strip()
        fecha, sexo = self._fecha(), self.cbo_sexo.currentText()
        if not (nombre and idica and raza and fecha and sexo != "Seleccione"):
            mensajes.error(self, "Datos incompletos", "Por favor complete todos los campos obligatorios.")
            return None
        if self._peso() <= 0:
            mensajes.error(self, "Peso inválido", "El peso debe ser mayor a cero.")
            return None
        return dict(nombre=nombre, idica=int(idica), fecnac=fecha, raza=raza, sexo=sexo, edad=self._anios,
                    peso=self._peso(), clasificacion=self.txt_clasificacion.text(), estado_animal=self.cbo_estado.currentText())

    def _idica_ocupado(self, idica: int, propio: int | None = None) -> str | None:
        """Si el guardado falló porque otro animal ya tiene ese IDICA, devuelve el aviso que lo nombra; si no, None."""
        for r in self.dao.buscar_idica(idica):
            if r.idregistro != propio:
                return f"El IDICA {idica} ya pertenece a {r.nombre}. Cada animal debe tener un IDICA distinto."
        return None

    def guardar(self) -> None:
        datos = self._leer_formulario()
        if datos is None:
            return
        if self.dao.guardar(**datos) > 0:
            mensajes.info(self, "Registro guardado", f"{datos['nombre']} se registró correctamente.")
            self.limpiar()
            self.buscar()
            self.animales_cambiados.emit()
        else:
            mensajes.error(self, "No se pudo guardar", self._idica_ocupado(datos["idica"])
                           or "No se pudo guardar el animal. Revisa la conexión con la base de datos e inténtalo de nuevo.")

    def actualizar(self) -> None:
        if self._id_actual is None:
            mensajes.error(self, "Sin selección", "Selecciona un animal de la tabla para actualizarlo.")
            return
        datos = self._leer_formulario()
        if datos is None:
            return
        if self.dao.actualizar(self._id_actual, **datos):
            mensajes.info(self, "Registro actualizado", f"{datos['nombre']} se actualizó correctamente.")
            self.limpiar()
            self.buscar()
            self.animales_cambiados.emit()
        else:
            mensajes.error(self, "No se pudo actualizar", self._idica_ocupado(datos["idica"], self._id_actual)
                           or "No se guardó ningún cambio: los datos son iguales a los que ya estaban o la base de datos no respondió.")

    def eliminar(self) -> None:
        if self._id_actual is None:
            mensajes.error(self, "Sin selección", "Selecciona un animal de la tabla para eliminarlo.")
            return
        if not mensajes.confirmar(self, "Confirmar eliminación", f"¿Eliminar a {self.txt_nombre.text()}? Esta acción no se puede deshacer."):
            return
        resultado = self.dao.eliminar(self._id_actual)
        if resultado.startswith("ERROR"):
            mensajes.error(self, "No se pudo eliminar", resultado)
        else:
            mensajes.info(self, "Registro eliminado", resultado)
            self.limpiar()
            self.buscar()
            self.animales_cambiados.emit()

    def buscar(self) -> None:
        self.cargar_tabla(self.txt_buscar.text())

    def limpiar(self) -> None:
        self._id_actual = None
        self.tabla.clearSelection()
        for campo in (self.txt_nombre, self.txt_idica, self.txt_raza, self.txt_edad, self.txt_clasificacion):
            campo.clear()
        self.dt_fecnac.setDate(SIN_FECHA)
        self.cbo_sexo.setCurrentIndex(0)
        self.cbo_estado.setCurrentIndex(0)
        self.txt_peso.clear()
        self._anios = 0
        self._estado_botones()

    def _estado_botones(self) -> None:
        seleccionado = self._id_actual is not None
        self.btn_guardar.setEnabled(not seleccionado)
        self.btn_actualizar.setEnabled(seleccionado)
        self.btn_eliminar.setEnabled(seleccionado)

    # ------------------------------------------------------------------- tabla
    def cargar_tabla(self, texto: str = "") -> None:
        self._registros = self.dao.listar(texto)
        self.tabla.blockSignals(True)
        self.tabla.setRowCount(len(self._registros))
        for fila, r in enumerate(self._registros):
            valores = [r.idica, r.nombre, r.sexo.capitalize(), r.raza, r.clasificacion, r.edad, f"{r.peso:g}", r.estado_animal]
            for col, v in enumerate(valores):
                item = QTableWidgetItem(str(v))
                if col == 7:
                    pintar_estado(item)
                self.tabla.setItem(fila, col, item)
        self.tabla.blockSignals(False)
        self.lbl_total.setText(f"{len(self._registros)} animal(es)")

    def _seleccionar(self) -> None:
        filas = self.tabla.selectionModel().selectedRows()
        if not filas:
            return
        r = self._registros[filas[0].row()]
        self._id_actual = r.idregistro
        self.txt_nombre.setText(r.nombre)
        self.txt_idica.setText(str(r.idica))
        self.txt_raza.setText(r.raza)
        # Un sexo desconocido deja «Seleccione» (hay que elegirlo); un estado que no está en la lista se conserva.
        self.cbo_sexo.setCurrentIndex(max(0, self.cbo_sexo.findText(r.sexo.strip().upper())))
        elegir(self.cbo_estado, r.estado_animal)
        self.txt_peso.setText(f"{r.peso:g}")
        self.dt_fecnac.setDate(QDate(r.fecnac.year, r.fecnac.month, r.fecnac.day) if r.fecnac else SIN_FECHA)
        self._recalcular()
        self._estado_botones()
