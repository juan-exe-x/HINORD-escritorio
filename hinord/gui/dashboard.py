"""Dashboard general de HINORD: indicadores, gráficos, alertas y reporte de Excel."""
from datetime import date, datetime
from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QScrollArea,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)
from . import mensajes
from .graficos import BarrasAgrupadas, BarrasHorizontales, Dona, Linea, Tarjeta, compacto
from .reproduccion import ESTILO_REPRODUCCION, fecha
from .tema import estilizar_tabla
from ..dao.dashboard_dao import DashboardDAO
from ..exportar_excel import generar_excel
from ..reglas import ReglaNegocioError


def pesos(v):
    return '$ ' + format(float(v), ',.0f').replace(',', '.')


class Panel(QFrame):
    def __init__(self, titulo, contenido, alto=None):
        super().__init__()
        self.setObjectName('panelRepro')
        lay = QVBoxLayout(self); lay.setContentsMargins(14, 12, 14, 12); lay.setSpacing(6)
        t = QLabel(titulo); t.setObjectName('seccionRepro'); lay.addWidget(t)
        lay.addWidget(contenido, 1)
        if alto:
            self.setMinimumHeight(alto)


def lista(cabeceras):
    t = QTableWidget(0, len(cabeceras))
    t.setHorizontalHeaderLabels(cabeceras)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers); t.setSelectionMode(QAbstractItemView.NoSelection)
    t.verticalHeader().hide(); t.setAlternatingRowColors(True); t.setWordWrap(False)
    estilizar_tabla(t, 38); t.horizontalHeader().setStretchLastSection(True); t.horizontalHeader().setMinimumSectionSize(60)
    t.setMinimumHeight(190)
    return t


def llenar(t, filas, color_estado=None):
    t.setRowCount(0)
    for i, f in enumerate(filas):
        t.insertRow(i)
        for j, v in enumerate(f):
            item = QTableWidgetItem('' if v is None else v.strftime('%d/%m/%Y') if isinstance(v, date) else str(v))
            if color_estado and v in color_estado:
                item.setForeground(QColor(color_estado[v]))
            t.setItem(i, j, item)
    t.resizeColumnsToContents()
    t.horizontalHeader().setStretchLastSection(True)


class Dashboard(QWidget):
    usuario_sesion = ''

    def __init__(self, usuario=''):
        super().__init__()
        self.usuario = usuario or Dashboard.usuario_sesion
        self.setWindowTitle('Dashboard')
        self.setStyleSheet(ESTILO_REPRODUCCION)
        self.dao = DashboardDAO()
        self.datos = None
        raiz = QVBoxLayout(self); raiz.setContentsMargins(22, 16, 22, 12); raiz.setSpacing(10)
        cab = QHBoxLayout(); cab.setSpacing(8)
        bloque = QVBoxLayout()
        t = QLabel('Dashboard general'); t.setObjectName('tituloRepro')
        s = QLabel('HINORD · Indicadores de toda la finca'); s.setObjectName('subtituloRepro')
        bloque.addWidget(t); bloque.addWidget(s)
        raiz.addLayout(bloque)
        self.desde, self.hasta = fecha(), fecha()
        self.desde.setDisplayFormat('dd/MM/yyyy'); self.hasta.setDisplayFormat('dd/MM/yyyy')
        hoy = QDate.currentDate()
        self.desde.setDate(QDate(hoy.year(), 1, 1))
        for etiqueta, w in (('Desde', self.desde), ('Hasta', self.hasta)):
            l = QLabel(etiqueta); cab.addWidget(l); cab.addWidget(w)
        for texto, meses in (('Este mes', 0), ('3 meses', 3), ('Este año', 12)):
            b = QPushButton(texto); b.setObjectName('secundarioRepro')
            b.clicked.connect(lambda _=False, m=meses: self.preset(m)); cab.addWidget(b)
        b = QPushButton('Actualizar'); b.clicked.connect(lambda: self.ejecutar(self.recargar)); cab.addWidget(b)
        self.boton_excel = QPushButton('Exportar a Excel'); self.boton_excel.setStyleSheet('QPushButton{background:#d4af37;color:#2d2400;}QPushButton:hover{background:#bf9c2f;}')
        self.boton_excel.clicked.connect(lambda: self.ejecutar(self.exportar)); cab.addWidget(self.boton_excel)
        cab.addStretch(1)
        raiz.addLayout(cab)
        self.scroll = QScrollArea(); self.scroll.setWidgetResizable(True); self.scroll.setFrameShape(QFrame.NoFrame)
        cuerpo = QWidget(); cuerpo.setStyleSheet('background:transparent;')
        self.rejilla = QGridLayout(cuerpo); self.rejilla.setSpacing(12); self.rejilla.setContentsMargins(0, 4, 8, 8)
        self.scroll.setWidget(cuerpo); raiz.addWidget(self.scroll, 1)
        self.pie = QLabel(''); self.pie.setObjectName('subtituloRepro'); raiz.addWidget(self.pie)
        self.construir()
        self.recargar()
        for i, t in enumerate(self.tarjetas.values()):
            t.entrar(120 + i * 90)

    def ejecutar(self, f):
        try:
            f()
        except (ValueError, ReglaNegocioError) as e:
            mensajes.error(self, 'Dashboard', str(e))

    def construir(self):
        defs = [('ingresos', 'Ingresos', '#08852f'), ('gastos', 'Gastos en insumos', '#b4532a'), ('balance', 'Balance', '#2f6f9f'), ('litros', 'Leche producida', '#d4af37'),
                ('animales', 'Animales activos', '#08852f'), ('gest', 'Gestaciones', '#6a4c93'), ('sanidad', 'Vacunas vencidas', '#b42e2e'), ('stock', 'Insumos críticos', '#b4532a')]
        self.tarjetas = {}
        for i, (k, titulo, color) in enumerate(defs):
            self.tarjetas[k] = Tarjeta(titulo, color)
            self.rejilla.addWidget(self.tarjetas[k], i // 4, i % 4)
        self.g_meses, self.g_leche = BarrasAgrupadas(), Linea('L')
        self.g_hato, self.g_gastos = Dona('animales'), Dona('gastado', True)
        self.g_vacas = BarrasHorizontales('L')
        self.g_repro = Dona('hembras')
        self.rejilla.addWidget(Panel('Ingresos vs gastos por mes', self.g_meses, 270), 2, 0, 1, 2)
        self.rejilla.addWidget(Panel('Producción de leche por día', self.g_leche, 270), 2, 2, 1, 2)
        self.rejilla.addWidget(Panel('Hato por clasificación', self.g_hato, 270), 3, 0, 1, 2)
        self.rejilla.addWidget(Panel('Estado reproductivo', self.g_repro, 270), 3, 2, 1, 2)
        self.rejilla.addWidget(Panel('Gasto por categoría de insumo', self.g_gastos, 270), 4, 0, 1, 2)
        self.rejilla.addWidget(Panel('Mejores vacas (litros)', self.g_vacas, 270), 4, 2, 1, 2)
        self.t_vacunas = lista(['Animal', 'Enfermedad', 'Próxima', 'Estado'])
        self.t_partos = lista(['Vaca', 'Parto estimado', 'Días', 'Alerta'])
        self.t_stock = lista(['Producto', 'Stock', 'Mínimo', 'Estado'])
        self.t_ventas = lista(['Fecha', 'Concepto', 'Comprador', 'Valor'])
        self.rejilla.addWidget(Panel('Vacunas vencidas o por vencer', self.t_vacunas), 5, 0, 1, 2)
        self.rejilla.addWidget(Panel('Partos próximos (30 días)', self.t_partos), 5, 2, 1, 2)
        self.rejilla.addWidget(Panel('Inventario agotado o bajo', self.t_stock), 6, 0, 1, 2)
        self.rejilla.addWidget(Panel('Últimas ventas', self.t_ventas), 6, 2, 1, 2)
        for c in range(4):
            self.rejilla.setColumnStretch(c, 1)

    def preset(self, meses):
        hoy = QDate.currentDate()
        self.hasta.setDate(hoy)
        self.desde.setDate(QDate(hoy.year(), hoy.month(), 1) if meses == 0 else QDate(hoy.year(), 1, 1) if meses == 12 else QDate(hoy.year(), hoy.month(), 1).addMonths(-(meses - 1)))
        self.ejecutar(self.recargar)

    def recargar(self):
        d = self.dao.panel(self.desde.date().toPython(), self.hasta.date().toPython())
        self.datos, r = d, d['resumen']
        T = self.tarjetas
        T['ingresos'].poner(pesos(r['ingresos']), f"Leche {compacto(r['ingresos_leche'], True)} · Animales {compacto(r['ingresos_animales'], True)}")
        T['gastos'].poner(pesos(r['gastos']), f"Valor del inventario {compacto(r['valor_inventario'], True)}")
        T['balance'].poner(pesos(r['balance']), 'Ingresos − gastos del periodo')
        T['litros'].poner(f"{float(r['litros']):,.0f} L".replace(',', '.'), f"Promedio {float(r['promedio_litros_dia']):,.1f} L por día con ordeño")
        T['animales'].poner(str(r['animales']), f"{r['hembras']} hembras · {r['machos']} machos")
        T['gest'].poner(str(r['gestantes']), f"{r['partos_proximos']} parto(s) en 30 días")
        T['sanidad'].poner(str(r['vacunas_vencidas']), f"{r['vacunas_proximas']} por vencer en 15 días")
        T['stock'].poner(str(r['insumos_agotados'] + r['insumos_bajos']), f"{r['insumos_agotados']} agotados · {r['insumos_bajos']} con stock bajo")
        T['sanidad'].v.setStyleSheet(f"color:{'#b42e2e' if r['vacunas_vencidas'] else '#08852f'};font-size:24px;font-weight:700;")
        self.g_meses.datos([m['mes'] for m in d['meses']], [('Ingresos leche', [m['ingresos_leche'] for m in d['meses']]), ('Ingresos animales', [m['ingresos_animales'] for m in d['meses']]),
                                                            ('Gastos', [m['gastos'] for m in d['meses']])])
        self.g_leche.datos([f['fecha'].strftime('%d/%m') for f in d['leche_diaria']], [f['litros'] for f in d['leche_diaria']])
        self.g_hato.datos([(x['etiqueta'], x['n']) for x in d['hato_clasificacion']])
        self.g_repro.datos([(x['etiqueta'], x['n']) for x in d['reproductivo']])
        self.g_gastos.datos([(x['categoria'], x['total']) for x in d['gastos_categoria']])
        self.g_vacas.datos([(x['animal'], x['litros']) for x in d['top_vacas']])
        colores = {'Vencida': '#b42e2e', 'Próxima': '#a55910', 'Agotado': '#b42e2e', 'Bajo': '#a55910', 'Vencida ': '#b42e2e', 'Parto próximo': '#a55910'}
        llenar(self.t_vacunas, [(x['nombre'], x['enfermedadpreviene'], x['fechaproxima'], x['estado']) for x in d['vacunas'][:12]], colores)
        llenar(self.t_partos, [(x['nombre_vaca'], x['fecha_parto_estimada'], x['dias_para_parto'], x['alerta']) for x in d['partos']], colores)
        llenar(self.t_stock, [(x['producto'], f"{x['stock_actual']:g}", f"{x['stock_minimo']:g}", x['estado']) for x in d['inventario_critico'][:12]], colores)
        llenar(self.t_ventas, [(x['fecha'], x['concepto'], x['tercero'], pesos(x['valor'])) for x in d['ventas'][:12]])
        self.pie.setText(f"Datos del {d['desde']:%d/%m/%Y} al {d['hasta']:%d/%m/%Y} · actualizado {datetime.now():%H:%M}")

    def exportar(self):
        if self.datos is None:
            raise ValueError('Actualice el dashboard antes de exportar.')
        ruta, _ = QFileDialog.getSaveFileName(self, 'Guardar reporte de Excel', f'HINORD_informe_{datetime.now():%Y%m%d_%H%M}.xlsx', 'Excel (*.xlsx)')
        if not ruta:
            return
        if not ruta.lower().endswith('.xlsx'):
            ruta += '.xlsx'
        try:
            generar_excel(self.datos, ruta, self.usuario)
        except OSError as e:   # antes el error no se mostraba: el botón parecía no hacer nada
            raise ValueError(mensajes.no_se_pudo_guardar(ruta, e)) from e
        mensajes.info(self, 'Dashboard', f'Reporte de Excel guardado en:\n{ruta}')
