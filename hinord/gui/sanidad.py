"""Sanidad: vacunación y prevención (equivale a interfaz/mdiPrevenciones.java)."""
from datetime import date
from decimal import Decimal
from PySide6.QtCore import QDate
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QComboBox, QDoubleSpinBox, QLabel, QLineEdit, QSpinBox
from . import mensajes
from .reproduccion import Pantalla, combo, elegir, fecha, rellenar
from ..dao.prevencion_dao import DOSIS_MAXIMA, PrevencionDAO
from ..dao.registro_dao import RegistroDAO
from ..reglas import INTERVALOS_VACUNA, NOTAS_VACUNA, VIAS_ADMINISTRACION, proxima_aplicacion

COLUMNAS = ['nombre', 'idica', 'enfermedadpreviene', 'vacunaaplicada', 'dosis', 'fechaapli', 'fechaproxima', 'estado', 'veteresponsable']
ETIQUETAS = {'nombre': 'Animal', 'idica': 'IDICA', 'enfermedadpreviene': 'Enfermedad', 'vacunaaplicada': 'Vacuna',
             'dosis': 'Dosis', 'fechaapli': 'Aplicada', 'fechaproxima': 'Próxima', 'estado': 'Estado', 'veteresponsable': 'Veterinario'}
COLORES = {'Vencida': '#b42e2e', 'Próxima': '#a55910'}


def a_qdate(d):
    return QDate(d.year, d.month, d.day)


class Sanidad(Pantalla):
    def __init__(self):
        super().__init__('Sanidad y vacunación', 'HINORD · Calendario sanitario del hato')
        self.dao = PrevencionDAO()
        self.id_prevencion = None
        self.vista = 'historial'
        self.buscar = QLineEdit()
        self.buscar.setPlaceholderText('Animal, IDICA, vacuna o enfermedad')
        self.animal = QComboBox()
        self.enfermedad = combo(list(INTERVALOS_VACUNA))
        self.nota = QLabel('')
        self.nota.setWordWrap(True)
        self.vacuna = QLineEdit(); self.vacuna.setMaxLength(80)
        self.via = combo(VIAS_ADMINISTRACION)
        self.dosis = QDoubleSpinBox(); self.dosis.setDecimals(2); self.dosis.setRange(0, float(DOSIS_MAXIMA)); self.dosis.setSingleStep(0.5)
        self.aplicacion = fecha()
        self.dias = QSpinBox(); self.dias.setRange(0, 3650); self.dias.setSuffix(' días')
        self.proxima = QLabel('')
        self.veterinario = QLineEdit(); self.veterinario.setMaxLength(80)
        self.insumo = QComboBox()
        for etiqueta, w in [('Buscar', self.buscar), ('Animal', self.animal), ('Enfermedad que previene', self.enfermedad), ('', self.nota),
                            ('Vacuna aplicada', self.vacuna), ('Vía de administración', self.via), ('Dosis (ml / unidades)', self.dosis),
                            ('Fecha de aplicación', self.aplicacion), ('Días hasta la próxima', self.dias), ('Próxima vacunación', self.proxima),
                            ('Veterinario responsable', self.veterinario), ('Descontar del inventario', self.insumo)]:
            self.form.addRow(etiqueta, w)
        self.boton('Nuevo', self.nuevo)
        self.boton('Registrar vacunación', self.registrar)
        self.boton('Guardar cambios', self.guardar_cambios)
        self.boton('Eliminar seleccionada', self.eliminar)
        self.boton('Buscar en historial', self.ver_historial)
        self.boton('Ver pendientes (30 días)', self.ver_pendientes)
        self.enfermedad.currentTextChanged.connect(self.cambio_enfermedad)
        self.dias.valueChanged.connect(self.actualizar_proxima)
        self.aplicacion.dateChanged.connect(self.actualizar_proxima)
        self.tabla.itemSelectionChanged.connect(self.cargar)
        self.cambio_enfermedad(self.enfermedad.currentText())
        self.recargar()

    def cambio_enfermedad(self, texto):
        self.nota.setText(NOTAS_VACUNA.get(texto, ''))
        self.dias.setValue(INTERVALOS_VACUNA.get(texto, 0))
        self.actualizar_proxima()

    def fecha_proxima(self):
        return proxima_aplicacion(self.enfermedad.currentText(), self.aplicacion.date().toPython(), self.dias.value())

    def actualizar_proxima(self, *_):
        f = self.fecha_proxima()
        self.proxima.setText(f.strftime('%d/%m/%Y') if f else 'Sin programar')

    def llenar_combos(self):
        """Conserva el animal y el insumo elegidos (la recarga automática por sincronización no borra el formulario)."""
        rellenar(self.animal, [(f'{a.nombre} · {a.idica}', a.idregistro) for a in RegistroDAO().listar(limite=100000)
                               if a.estado_animal == 'Activo'])
        rellenar(self.insumo, [(f"{i['nombre']} · disponible {i['stock_actual']} {i['unidad_medida'] or ''}".strip(), i['id_insumo'])
                               for i in self.dao.insumos_disponibles()], vacio='No descontar de inventario')

    def nuevo(self):
        self.id_prevencion = None
        self.tabla.clearSelection()
        self.animal.setEnabled(True); self.insumo.setEnabled(True)
        self.animal.setCurrentIndex(0); self.insumo.setCurrentIndex(0)
        self.vacuna.clear(); self.veterinario.clear(); self.dosis.setValue(0)
        self.aplicacion.setDate(QDate.currentDate())
        self.cambio_enfermedad(self.enfermedad.currentText())

    def cargar(self):
        if self.tabla.currentRow() < 0 or not self.tabla.selectedItems():
            return
        f = self.seleccionado()
        self.id_prevencion = f['idprevenciones']
        i = self.animal.findData(f['idregistro'])
        self.animal.setCurrentIndex(max(i, 0))
        self.animal.setEnabled(False); self.insumo.setEnabled(False)
        self.enfermedad.blockSignals(True); self.dias.blockSignals(True)
        # Enfermedad y vía pueden venir del sistema anterior con textos que no están en las listas: se conservan.
        elegir(self.enfermedad, f['enfermedadpreviene'] or 'Otra')
        self.vacuna.setText(f['vacunaaplicada'] or '')
        if f.get('viaadministracion'):
            elegir(self.via, f['viaadministracion'])
        self.dosis.setValue(float(f['dosis'] or 0))
        self.veterinario.setText(f['veteresponsable'] or '')
        if f['fechaapli']: self.aplicacion.setDate(a_qdate(f['fechaapli']))
        prox = f['fechaproxima']
        self.dias.setValue((prox - f['fechaapli']).days if prox and f['fechaapli'] else 0)
        self.enfermedad.blockSignals(False); self.dias.blockSignals(False)
        self.nota.setText(NOTAS_VACUNA.get(self.enfermedad.currentText(), ''))
        self.actualizar_proxima()

    def datos(self):
        return dict(id_animal=self.animal.currentData(), enfermedad=self.enfermedad.currentText(), vacuna=self.vacuna.text(),
                    via=self.via.currentText(), dosis=Decimal(str(round(self.dosis.value(), 2))), fecha_aplicacion=self.aplicacion.date().toPython(),
                    fecha_proxima=self.fecha_proxima(), veterinario=self.veterinario.text(), id_insumo=self.insumo.currentData())

    def registrar(self):
        if self.id_prevencion:
            raise ValueError('Hay una vacunación seleccionada: pulse «Nuevo» para registrar otra o «Guardar cambios» para corregirla.')
        nuevo = self.dao.registrar(self.datos())
        extra = ' El stock del inventario se descontó.' if self.insumo.currentData() else ''
        mensajes.info(self, 'Sanidad', f'Vacunación registrada (n.º {nuevo}).{extra}')
        self.nuevo(); self.recargar()

    def guardar_cambios(self):
        if not self.id_prevencion:
            raise ValueError('Seleccione una vacunación de la tabla.')
        self.dao.actualizar(self.id_prevencion, self.datos())
        mensajes.info(self, 'Sanidad', 'Vacunación actualizada.')
        self.nuevo(); self.recargar()

    def eliminar(self):
        f = self.seleccionado()
        if not mensajes.confirmar(self, 'Eliminar vacunación', f"¿Eliminar la vacunación de {f['nombre']} ({f['enfermedadpreviene']})?\n"
                                  'Si descontó un insumo del inventario, ese consumo se anulará y el stock se devolverá.'):
            return
        anulados = self.dao.eliminar(f['idprevenciones'])
        aviso = '\nSe anuló su consumo de inventario y el stock se devolvió (queda en el historial de Consumos).' if anulados else ''
        mensajes.info(self, 'Sanidad', 'Vacunación eliminada.' + aviso)
        self.nuevo(); self.recargar()

    def ver_historial(self):
        self.vista = 'historial'
        self.recargar()

    def ver_pendientes(self):
        self.vista = 'pendientes'
        self.recargar()

    def recargar(self):
        self.llenar_combos()
        if self.vista == 'pendientes':
            filas = self.dao.pendientes(30)
        else:
            filas = self.dao.listar(self.buscar.text())
        self.tabla.blockSignals(True)
        try:
            self.mostrar(filas, COLUMNAS)
            self.tabla.setHorizontalHeaderLabels([ETIQUETAS[c] for c in COLUMNAS])
            for i, f in enumerate(filas):
                for j, c in enumerate(COLUMNAS):
                    v = f.get(c)
                    item = self.tabla.item(i, j)
                    if isinstance(v, date): item.setText(v.strftime('%d/%m/%Y'))
                    elif isinstance(v, Decimal): item.setText(f'{v:,.2f}')
                    if c == 'estado' and v in COLORES: item.setForeground(QColor(COLORES[v]))
            self.tabla.clearSelection(); self.tabla.setCurrentCell(-1, -1)
        finally:
            self.tabla.blockSignals(False)
        titulo = 'Vacunas vencidas o por vencer' if self.vista == 'pendientes' else 'Historial sanitario'
        self.resumen.setText(f'{titulo}: {len(filas)} registro(s)')
