"""Venta de animales (equivale a interfaz/mdiVentaAnimal.java)."""
from datetime import date, datetime
from decimal import Decimal
from PySide6.QtCore import QDate
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QCheckBox, QComboBox, QDoubleSpinBox, QInputDialog, QLabel, QLineEdit
from . import mensajes
from .reproduccion import Pantalla, combo, fecha, rellenar
from ..dao.venta_animal_dao import VentaAnimalDAO
from ..reglas import DESTINOS_VENTA, MODALIDADES_CARNE, TIPOS_COMPRADOR, TIPOS_VENTA, precio_por_peso, rendimiento_canal

COLUMNAS = ['fecha_venta', 'nombre', 'IDICA', 'tipo_venta', 'destino', 'comprador_nombre', 'precio_total', 'rendimiento_canal', 'num_partos_finca', 'estado']
ETIQUETAS = {'fecha_venta': 'Fecha', 'nombre': 'Animal', 'IDICA': 'IDICA', 'tipo_venta': 'Tipo', 'destino': 'Destino', 'comprador_nombre': 'Comprador',
             'precio_total': 'Total ($)', 'rendimiento_canal': 'Rend. canal (%)', 'num_partos_finca': 'Partos', 'estado': 'Estado'}


def kilos():
    w = QDoubleSpinBox(); w.setDecimals(2); w.setRange(0, 10000); w.setSuffix(' kg')
    return w


def dinero():
    w = QDoubleSpinBox(); w.setDecimals(2); w.setRange(0, 9999999999.99); w.setGroupSeparatorShown(True); w.setPrefix('$ ')
    return w


class VentaAnimal(Pantalla):
    def __init__(self):
        super().__init__('Venta de animales', 'HINORD · Ventas en pie y de carne')
        self.dao = VentaAnimalDAO()
        self.animal = QComboBox()
        self.info = QLabel('')
        self.info.setWordWrap(True)
        self.fecha = fecha()
        self.tipo = combo(TIPOS_VENTA)
        self.destino = combo(DESTINOS_VENTA)
        self.comp_tipo = combo(TIPOS_COMPRADOR)
        self.comprador = QLineEdit(); self.comprador.setMaxLength(100)
        self.tel = QLineEdit(); self.tel.setMaxLength(30)
        self.nit = QLineEdit(); self.nit.setMaxLength(30)
        self.modalidad = combo(MODALIDADES_CARNE)
        self.vivo, self.canal, self.precio_kg = kilos(), kilos(), dinero()
        self.rend = QLabel('—')
        self.precio = dinero()
        self.tenia_cria = QCheckBox('Tenía cría')
        self.cria_vendida = QCheckBox('La cría se vende con ella')
        self.obs = QLineEdit(); self.obs.setMaxLength(255)
        self.carne = [self.modalidad, self.vivo, self.canal, self.precio_kg, self.rend]
        filas = [('Animal', self.animal), ('', self.info), ('Fecha de venta', self.fecha), ('Tipo de venta', self.tipo), ('Destino', self.destino),
                 ('Tipo de comprador', self.comp_tipo), ('Comprador', self.comprador), ('Teléfono', self.tel), ('NIT / documento', self.nit),
                 ('Modalidad (carne)', self.modalidad), ('Peso vivo', self.vivo), ('Peso en canal', self.canal), ('Precio por kg', self.precio_kg),
                 ('Rendimiento canal', self.rend), ('Precio total', self.precio), ('', self.tenia_cria), ('', self.cria_vendida), ('Observaciones', self.obs)]
        self.etiquetas = {}
        for texto, w in filas:
            self.form.addRow(texto, w)
            if w in self.carne:
                self.etiquetas[w] = self.form.labelForField(w)
        self.boton('Nuevo', self.nuevo)
        self.boton('Registrar venta', self.registrar)
        self.boton('Anular venta seleccionada', self.anular)
        self.boton('Actualizar lista', self.recargar)
        self.animal.currentIndexChanged.connect(self.cambio_animal)
        self.tipo.currentTextChanged.connect(self.cambio_tipo)
        for w in (self.vivo, self.canal, self.precio_kg):
            w.valueChanged.connect(self.recalcular)
        self.modalidad.currentTextChanged.connect(self.recalcular)
        self.cambio_tipo(self.tipo.currentText())
        self.recargar()

    def cambio_tipo(self, texto):
        for w in self.carne:
            w.setVisible(texto == 'carne')
            self.etiquetas[w].setVisible(texto == 'carne')
        if texto == 'carne':
            self.destino.setCurrentText('carne')
        self.recalcular()

    def recalcular(self, *_):
        if self.tipo.currentText() != 'carne':
            return
        try:
            r = rendimiento_canal(self.vivo.value(), self.canal.value())
            self.rend.setText(f'{r} %' if r is not None else '—')
        except ValueError:
            self.rend.setText('Canal mayor que peso vivo')
        self.precio.setReadOnly(self.modalidad.currentText() == 'por_peso')
        if self.modalidad.currentText() == 'por_peso':
            try:
                self.precio.setValue(float(precio_por_peso(self.vivo.value(), self.canal.value(), self.precio_kg.value())))
            except ValueError:
                self.precio.setValue(0)
        else:
            self.precio.setReadOnly(False)

    def cambio_animal(self, _):
        id_animal = self.animal.currentData()
        if not id_animal:
            self.info.setText('')
            return
        a = next((x for x in self.animales if x['idregistro'] == id_animal), None)
        partos = self.dao.partos_en_finca(id_animal)
        if a:
            self.info.setText(f"{a['raza'] or 'Sin raza'} · {a['clasificacion'] or 'Sin clasificar'} · {partos} parto(s) en la finca")

    def llenar_animales(self):
        """Conserva el animal elegido y su resumen; si ya no está disponible (por ejemplo, se vendió desde la web),
        el combo vuelve a «Seleccione…» y cambio_animal borra el resumen."""
        self.animales = self.dao.animales_disponibles()
        rellenar(self.animal, [(f"{a['nombre']} · {a['IDICA']}", a['idregistro']) for a in self.animales])

    def datos(self):
        d = dict(id_animal=self.animal.currentData(), fecha_venta=self.fecha.date().toPython(), tipo_venta=self.tipo.currentText(),
                 destino=self.destino.currentText(), comprador_tipo=self.comp_tipo.currentText(), comprador_nombre=self.comprador.text(),
                 comprador_tel=self.tel.text(), comprador_nit=self.nit.text(), precio_total=Decimal(str(round(self.precio.value(), 2))),
                 tenia_cria=self.tenia_cria.isChecked(), cria_vendida=self.cria_vendida.isChecked(), observaciones=self.obs.text())
        if d['tipo_venta'] == 'carne':
            d.update(modalidad_carne=self.modalidad.currentText(), peso_vivo_kg=Decimal(str(round(self.vivo.value(), 2))),
                     peso_canal_kg=Decimal(str(round(self.canal.value(), 2))), precio_por_kg=Decimal(str(round(self.precio_kg.value(), 2))))
        return d

    def registrar(self):
        d = self.datos()
        if not d['id_animal']:
            raise ValueError('Seleccione un animal.')
        if not mensajes.confirmar(self, 'Confirmar venta', f"¿Vender a {self.animal.currentText()} por $ {d['precio_total']:,.2f}?\nEl animal quedará en estado «Vendido»."):
            return
        self.dao.registrar(d)
        mensajes.info(self, 'Venta de animales', 'Venta registrada. El animal quedó como Vendido.')
        self.nuevo(); self.recargar()

    def anular(self):
        v = self.seleccionado()
        if v['estado'] == 'Anulada':
            raise ValueError('Esa venta ya está anulada.')
        motivo, ok = QInputDialog.getText(self, 'Anular venta', f"Motivo de anulación de la venta de {v['nombre']}:")
        if not ok:
            return
        self.dao.anular(v['id_venta'], motivo)
        mensajes.info(self, 'Venta de animales', 'Venta anulada. El animal volvió a estar Activo.')
        self.recargar()

    def nuevo(self):
        self.tabla.clearSelection()
        self.animal.setCurrentIndex(0)
        for w in (self.comprador, self.tel, self.nit, self.obs):
            w.clear()
        for w in (self.vivo, self.canal, self.precio_kg, self.precio):
            w.setValue(0)
        self.tenia_cria.setChecked(False); self.cria_vendida.setChecked(False)
        self.tipo.setCurrentIndex(0)
        self.fecha.setDate(QDate.currentDate())

    def recargar(self):
        self.llenar_animales()
        filas = self.dao.listar()
        self.tabla.blockSignals(True)
        try:
            self.mostrar(filas, COLUMNAS)
            self.tabla.setHorizontalHeaderLabels([ETIQUETAS[c] for c in COLUMNAS])
            for i, f in enumerate(filas):
                for j, c in enumerate(COLUMNAS):
                    v, item = f.get(c), self.tabla.item(i, j)
                    if isinstance(v, date): item.setText(v.strftime('%d/%m/%Y'))
                    elif isinstance(v, Decimal): item.setText(f'{v:,.2f}')
                    if f['estado'] == 'Anulada': item.setForeground(QColor('#8a8a8a'))
            self.tabla.clearSelection(); self.tabla.setCurrentCell(-1, -1)
        finally:
            self.tabla.blockSignals(False)
        total = sum((f['precio_total'] for f in filas if f['estado'] == 'Vigente'), Decimal('0'))
        self.resumen.setText(f'{len(filas)} venta(s) · vendido (vigentes): $ {total:,.2f}')
