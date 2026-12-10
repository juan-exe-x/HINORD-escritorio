"""Reportes de gestión: ingresos, gastos, producción, ventas y sanidad (reemplaza los Panel* de Swing)."""
from datetime import date, datetime
from decimal import Decimal
from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import QFileDialog, QLabel
from . import mensajes
from .reproduccion import Pantalla, combo, fecha
from ..dao.reporte_dao import ReporteDAO, exportar_csv, rango_valido

REPORTES = {
    'Resumen mensual (ingresos, gastos y balance)': ('por_mes', ['mes', 'ingresos_leche', 'ingresos_animales', 'gastos', 'balance']),
    'Ventas (leche y animales)': ('ventas', ['fecha', 'concepto', 'tercero', 'detalle', 'valor']),
    'Gastos por categoría de insumo': ('gastos_por_categoria', ['categoria', 'compras', 'total']),
    'Gastos por producto': ('gastos_por_producto', ['producto', 'unidad_medida', 'cantidad', 'total']),
    'Producción de leche por día': ('produccion_diaria', ['fecha', 'litros', 'vacas']),
    'Producción de leche por vaca': ('produccion_por_vaca', ['animal', 'idica', 'litros', 'dias', 'promedio_dia']),
}
ETIQUETAS = {'mes': 'Mes', 'ingresos_leche': 'Ingresos leche ($)', 'ingresos_animales': 'Ingresos animales ($)', 'gastos': 'Gastos insumos ($)',
             'balance': 'Balance ($)', 'valor': 'Valor ($)', 'total': 'Total ($)', 'unidad_medida': 'Unidad', 'promedio_dia': 'Promedio por día (L)',
             'idica': 'IDICA', 'dias': 'Días con ordeño'}


def pesos(v):
    return '$ ' + format(Decimal(str(v)), ',.2f').replace(',', 'X').replace('.', ',').replace('X', '.')


class Reportes(Pantalla):
    def __init__(self):
        super().__init__('Reportes', 'HINORD · Ingresos, gastos, producción y sanidad')
        self.dao = ReporteDAO()
        self.desde = fecha(); self.hasta = fecha()
        hoy = QDate.currentDate()
        self.desde.setDate(QDate(hoy.year(), 1, 1))
        self.reporte = combo(list(REPORTES))
        self.tarjetas = QLabel('')
        self.tarjetas.setWordWrap(True)
        self.tarjetas.setTextFormat(Qt.RichText)
        self.columnas = []
        for t, w in [('Desde', self.desde), ('Hasta', self.hasta), ('Reporte', self.reporte), ('', self.tarjetas)]:
            self.form.addRow(t, w)
        self.boton('Generar reporte', self.recargar)
        self.boton('Exportar a CSV (Excel)', self.exportar)
        self.recargar()

    def fechas(self):
        return rango_valido(self.desde.date().toPython(), self.hasta.date().toPython())

    def texto_tarjetas(self, r):
        return (f"<b>Ingresos:</b> {pesos(r['ingresos'])}<br>&nbsp;&nbsp;Leche {pesos(r['ingresos_leche'])} · Animales {pesos(r['ingresos_animales'])}<br>"
                f"<b>Gastos en insumos:</b> {pesos(r['gastos'])}<br><b>Balance:</b> {pesos(r['balance'])}<br>"
                f"<b>Leche producida:</b> {r['litros']:,.2f} L<br>"
                f"<b>Hato activo:</b> {r['animales']} ({r['hembras']} hembras, {r['machos']} machos) · {r['gestantes']} gestación(es)<br>"
                f"<b>Sanidad:</b> {r['vacunas_vencidas']} vacuna(s) vencida(s), {r['vacunas_proximas']} próxima(s) en 15 días")

    def recargar(self):
        desde, hasta = self.fechas()
        self.tarjetas.setText(self.texto_tarjetas(self.dao.resumen(desde, hasta)))
        metodo, self.columnas = REPORTES[self.reporte.currentText()]
        filas = getattr(self.dao, metodo)(desde, hasta)
        self.mostrar(filas, self.columnas)
        self.tabla.setHorizontalHeaderLabels([ETIQUETAS.get(c, c.replace('_', ' ').capitalize()) for c in self.columnas])
        for i, f in enumerate(filas):
            for j, c in enumerate(self.columnas):
                v, item = f.get(c), self.tabla.item(i, j)
                if isinstance(v, date): item.setText(v.strftime('%d/%m/%Y'))
                elif isinstance(v, Decimal): item.setText(f'{v:,.2f}')
        self.resumen.setText(f'{self.reporte.currentText()}: {len(filas)} fila(s) del {desde:%d/%m/%Y} al {hasta:%d/%m/%Y}')

    def exportar(self):
        if not self.filas:
            raise ValueError('No hay filas para exportar. Genere un reporte primero.')
        sugerido = f'hinord_reporte_{datetime.now():%Y%m%d_%H%M}.csv'
        ruta, _ = QFileDialog.getSaveFileName(self, 'Guardar reporte', sugerido, 'CSV (*.csv)')
        if not ruta:
            return
        try:
            n = exportar_csv(self.filas, self.columnas, ruta)
        except OSError as e:   # antes el error no se mostraba: el botón parecía no hacer nada
            raise ValueError(mensajes.no_se_pudo_guardar(ruta, e)) from e
        mensajes.info(self, 'Reportes', f'Se guardaron {n} fila(s) en:\n{ruta}')
