"""Reporte gerencial en Excel (.xlsx) con tablas, fórmulas y gráficos nativos, a partir de los datos de DashboardDAO.panel()."""
from datetime import date, datetime
from decimal import Decimal
from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, PieChart, Reference
from openpyxl.chart.label import DataLabelList
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

VERDE, VERDE_CLARO, DORADO, GRIS = '08652A', 'E3F1E7', 'D4AF37', 'F4F7F5'
COLORES = ['08852F', 'D4AF37', '2F6F9F', 'B4532A', '6A4C93', '3A9D9D', '8C8C3A', 'C2577E']
MONEDA, LITROS, FECHA, ENTERO = '"$" #,##0', '#,##0.00', 'DD/MM/YYYY', '#,##0'
FINO = Side(style='thin', color='D3E4D7')
BORDE = Border(left=FINO, right=FINO, top=FINO, bottom=FINO)


def num(v):
    return float(v) if isinstance(v, Decimal) else v


def titulo(ws, texto, subtitulo, ancho):
    ws.sheet_view.showGridLines = False
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ancho)
    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=ancho)
    ws['A1'], ws['A2'] = texto, subtitulo
    ws['A1'].font, ws['A2'].font = Font(name='Calibri', size=18, bold=True, color='FFFFFF'), Font(name='Calibri', size=10, color='FFFFFF')
    for fila in (1, 2):
        for c in range(1, ancho + 1):
            ws.cell(fila, c).fill = PatternFill('solid', fgColor=VERDE)
        ws.cell(fila, 1).alignment = Alignment(vertical='center', indent=1)
    ws.row_dimensions[1].height, ws.row_dimensions[2].height = 32, 18
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 'landscape', 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True


def tabla(ws, fila, col, cabeceras, filas, formatos, total=None):
    """Escribe una tabla con encabezado verde, filas cebra y, si se pide, fila de total con SUM. Devuelve (primera_fila_datos, ultima_fila_datos)."""
    for j, h in enumerate(cabeceras):
        c = ws.cell(fila, col + j, h)
        c.font, c.fill, c.border = Font(bold=True, color='FFFFFF'), PatternFill('solid', fgColor=VERDE), BORDE
        c.alignment = Alignment(horizontal='center', vertical='center', wrap_text=True)
    ws.row_dimensions[fila].height = 22
    for i, datos in enumerate(filas, start=1):
        for j, v in enumerate(datos):
            c = ws.cell(fila + i, col + j, num(v))
            if isinstance(v, str) and v.startswith('='):
                c.data_type = 's'   # texto escrito por un usuario (comprador, producto…): nunca se guarda como fórmula
            c.border = BORDE
            if i % 2 == 0:
                c.fill = PatternFill('solid', fgColor=GRIS)
            if formatos[j]:
                c.number_format = formatos[j]
            c.alignment = Alignment(horizontal='left' if formatos[j] is None else 'right')
    ultima = fila + len(filas)
    if total and filas:
        t = ultima + 1
        ws.cell(t, col, 'TOTAL').font = Font(bold=True)
        for j in total:
            L = get_column_letter(col + j)
            ws.cell(t, col + j, f'=SUM({L}{fila + 1}:{L}{ultima})')
        for j in range(len(cabeceras)):
            c = ws.cell(t, col + j)
            c.fill, c.border, c.font = PatternFill('solid', fgColor=VERDE_CLARO), BORDE, Font(bold=True)
            if formatos[j]:
                c.number_format = formatos[j]
    return fila + 1, ultima


def anchos(ws, medidas):
    for i, a in enumerate(medidas, start=1):
        ws.column_dimensions[get_column_letter(i)].width = a


def seccion(ws, fila, texto, ancho=8):
    c = ws.cell(fila, 1, texto)
    c.font = Font(bold=True, size=12, color=VERDE)
    for j in range(1, ancho + 1):
        ws.cell(fila, j).border = Border(bottom=Side(style='medium', color=DORADO))


def colorear(grafico, n=None):
    for i, s in enumerate(grafico.series):
        s.graphicalProperties.solidFill = COLORES[i % len(COLORES)]
        s.graphicalProperties.line.solidFill = COLORES[i % len(COLORES)]


def barras(ws, ancla, titulo_g, filas_cat, cols, ancho=17, alto=8.5, horizontal=False, moneda=False):
    g = BarChart()
    g.type, g.title, g.style, g.width, g.height = ('bar' if horizontal else 'col'), titulo_g, 10, ancho, alto
    for col in cols:
        g.add_data(Reference(ws, min_col=col, min_row=filas_cat[0] - 1, max_row=filas_cat[1]), titles_from_data=True)
    g.set_categories(Reference(ws, min_col=filas_cat[2], min_row=filas_cat[0], max_row=filas_cat[1]))
    g.y_axis.numFmt = MONEDA if moneda else '#,##0'
    g.y_axis.majorGridlines.spPr = None
    g.x_axis.delete = g.y_axis.delete = False
    if len(cols) == 1:
        g.legend = None
    else:
        g.legend.position = 'b'
    colorear(g)
    ws.add_chart(g, ancla)


def pastel(ws, ancla, titulo_g, filas_cat, col_valor, col_cat, ancho=12, alto=8.5):
    g = PieChart()
    g.title, g.style, g.width, g.height = titulo_g, 10, ancho, alto
    g.add_data(Reference(ws, min_col=col_valor, min_row=filas_cat[0] - 1, max_row=filas_cat[1]), titles_from_data=True)
    g.set_categories(Reference(ws, min_col=col_cat, min_row=filas_cat[0], max_row=filas_cat[1]))
    g.dataLabels = DataLabelList(); g.dataLabels.showPercent = True
    g.dataLabels.showVal = g.dataLabels.showCatName = g.dataLabels.showSerName = g.dataLabels.showLeaderLines = False
    from openpyxl.chart.series import DataPoint
    for i in range(filas_cat[1] - filas_cat[0] + 1):
        pt = DataPoint(idx=i); pt.graphicalProperties.solidFill = COLORES[i % len(COLORES)]; g.series[0].dPt.append(pt)
    g.legend.position = 'r'
    ws.add_chart(g, ancla)


def generar_excel(panel, ruta, usuario=''):
    wb = Workbook()
    r, d, h = panel['resumen'], panel['desde'], panel['hasta']
    periodo = f"Periodo: {d:%d/%m/%Y} al {h:%d/%m/%Y}   ·   Generado: {datetime.now():%d/%m/%Y %H:%M}" + (f"   ·   Usuario: {usuario}" if usuario else '')

    ws = wb.active; ws.title = 'Resumen'
    titulo(ws, 'HINORD · Informe general de la finca', periodo, 8)
    anchos(ws, [34, 20, 4, 34, 20, 4, 4, 4])
    bloques = [
        ('Finanzas', [('Ingresos totales', r['ingresos'], MONEDA), ('  · Venta de leche', r['ingresos_leche'], MONEDA), ('  · Venta de animales', r['ingresos_animales'], MONEDA),
                      ('Gastos en insumos', r['gastos'], MONEDA), ('Balance del periodo', r['balance'], MONEDA)]),
        ('Producción de leche', [('Litros producidos', r['litros'], LITROS), ('Promedio por día con ordeño', r['promedio_litros_dia'], LITROS), ('Ventas registradas', r['ventas_cantidad'], ENTERO)]),
        ('Hato', [('Animales activos', r['animales'], ENTERO), ('  · Hembras', r['hembras'], ENTERO), ('  · Machos', r['machos'], ENTERO)]),
        ('Reproducción y sanidad', [('Gestaciones activas', r['gestantes'], ENTERO), ('Partos en los próximos 30 días', r['partos_proximos'], ENTERO),
                                    ('Vacunas vencidas', r['vacunas_vencidas'], ENTERO), ('Vacunas por vencer (15 días)', r['vacunas_proximas'], ENTERO)]),
        ('Inventario de insumos', [('Valor del inventario', r['valor_inventario'], MONEDA), ('Productos agotados', r['insumos_agotados'], ENTERO), ('Productos con stock bajo', r['insumos_bajos'], ENTERO)]),
    ]
    izq = [bloques[0], bloques[2], bloques[4]]
    der = [bloques[1], bloques[3]]
    for lado, col in ((izq, 1), (der, 4)):
        f = 4
        for nombre, items in lado:
            c = ws.cell(f, col, nombre); c.font = Font(bold=True, color='FFFFFF'); c.fill = PatternFill('solid', fgColor=VERDE)
            ws.cell(f, col + 1).fill = PatternFill('solid', fgColor=VERDE)
            for k, (et, val, fmt) in enumerate(items, start=1):
                a, b = ws.cell(f + k, col, et), ws.cell(f + k, col + 1, num(val))
                a.border = b.border = BORDE
                b.number_format, b.alignment = fmt, Alignment(horizontal='right')
                b.font = Font(bold=not et.startswith('  '), color=VERDE if not et.startswith('  ') else '555555')
                if k % 2 == 0:
                    a.fill = b.fill = PatternFill('solid', fgColor=GRIS)
            f += len(items) + 2
    ws['A22'].value = None
    seccion(ws, 21, 'Ingresos, gastos y balance del periodo', 8)
    for j, (et, val) in enumerate([('Ingresos', r['ingresos']), ('Gastos', r['gastos']), ('Balance', r['balance'])]):
        ws.cell(23 + j, 1, et); ws.cell(23 + j, 2, num(val)).number_format = MONEDA
    ws.cell(22, 1, 'Concepto').font = ws.cell(22, 2, 'Valor').font = Font(bold=True, color='808080')
    barras(ws, 'D22', 'Ingresos, gastos y balance', (23, 25, 1), [2], ancho=14, alto=7, moneda=True)
    from openpyxl.chart.series import DataPoint
    for i, color in enumerate(['08852F', 'B4532A', 'D4AF37']):
        pt = DataPoint(idx=i); pt.graphicalProperties.solidFill = color; ws._charts[-1].series[0].dPt.append(pt)

    ws = wb.create_sheet('Finanzas')
    titulo(ws, 'Finanzas por mes', periodo, 8)
    anchos(ws, [14, 20, 22, 20, 20])
    filas = [(m['mes'], m['ingresos_leche'], m['ingresos_animales'], m['gastos'], None) for m in panel['meses']]
    a, b = tabla(ws, 4, 1, ['Mes', 'Ingresos leche', 'Ingresos animales', 'Gastos insumos', 'Balance'], filas, [None, MONEDA, MONEDA, MONEDA, MONEDA], total=[1, 2, 3, 4])
    for i in range(a, b + 1):
        ws.cell(i, 5, f'=B{i}+C{i}-D{i}')
    if filas:
        barras(ws, 'G4', 'Ingresos vs gastos por mes', (a, b, 1), [2, 3, 4], ancho=18, alto=9, moneda=True)

    ws = wb.create_sheet('Producción')
    titulo(ws, 'Producción de leche', periodo, 9)
    anchos(ws, [14, 14, 12, 4, 22, 12, 12, 16])
    filas = [(x['fecha'], x['litros'], x['vacas']) for x in panel['leche_diaria']]
    a, b = tabla(ws, 4, 1, ['Fecha', 'Litros', 'Vacas'], filas, [FECHA, LITROS, ENTERO], total=[1])
    if filas:
        g = LineChart(); g.title, g.style, g.width, g.height = 'Litros por día', 12, 18, 8.5
        g.add_data(Reference(ws, min_col=2, min_row=a - 1, max_row=b), titles_from_data=True)
        g.set_categories(Reference(ws, min_col=1, min_row=a, max_row=b)); g.legend = None
        g.x_axis.number_format = 'DD/MM'; g.x_axis.delete = g.y_axis.delete = False
        g.series[0].graphicalProperties.line.solidFill = COLORES[0]; g.series[0].graphicalProperties.line.width = 28000; g.series[0].marker.symbol = 'circle'; g.series[0].smooth = False
        ws.add_chart(g, 'J4')
    filas = [(x['animal'], x['idica'], x['litros'], x['dias'], x['promedio_dia']) for x in panel['top_vacas']]
    ws.column_dimensions['E'].width, ws.column_dimensions['F'].width, ws.column_dimensions['G'].width = 22, 14, 12
    a2, b2 = tabla(ws, 4, 5, ['Vaca', 'IDICA', 'Litros', 'Días', 'Prom./día'], filas, [None, '0', LITROS, ENTERO, LITROS])
    if filas:
        barras(ws, 'J22', 'Litros por vaca', (a2, min(b2, a2 + 9), 5), [7], ancho=18, alto=8.5, horizontal=True)

    ws = wb.create_sheet('Hato')
    titulo(ws, 'Composición del hato y estado reproductivo', periodo, 9)
    anchos(ws, [26, 12, 4, 26, 12, 4, 26, 12])
    bloques = [(1, 'Clasificación (activos)', panel['hato_clasificacion']), (4, 'Estado reproductivo', panel['reproductivo']), (7, 'Raza (activos)', panel['hato_raza'])]
    pos = {}
    for col, nombre, datos in bloques:
        pos[col] = tabla(ws, 4, col, [nombre, 'Animales'], [(x['etiqueta'], x['n']) for x in datos], [None, ENTERO], total=[1])
    for col, nombre, datos in bloques[:2]:
        if datos:
            pastel(ws, f'{get_column_letter(col)}14', nombre, (pos[col][0], pos[col][1]), col + 1, col, ancho=8.3, alto=7.5)
    if panel['hato_raza']:
        barras(ws, 'A32', 'Animales por raza', (pos[7][0], pos[7][1], 7), [8], ancho=18, alto=8, horizontal=True)

    ws = wb.create_sheet('Gastos')
    titulo(ws, 'Gastos en insumos', periodo, 9)
    anchos(ws, [26, 12, 18, 4, 30, 12, 14, 18])
    a, b = tabla(ws, 4, 1, ['Categoría', 'Compras', 'Total'], [(x['categoria'], x['compras'], x['total']) for x in panel['gastos_categoria']], [None, ENTERO, MONEDA], total=[1, 2])
    if panel['gastos_categoria']:
        pastel(ws, 'A24', 'Gasto por categoría', (a, b), 3, 1, ancho=11, alto=9)
    tabla(ws, 4, 5, ['Producto', 'Unidad', 'Cantidad', 'Total'], [(x['producto'], x['unidad_medida'], x['cantidad'], x['total']) for x in panel['gastos_producto']], [None, None, LITROS, MONEDA], total=[3])

    ws = wb.create_sheet('Ventas')
    titulo(ws, 'Ventas de leche y animales', periodo, 5)
    anchos(ws, [14, 18, 30, 26, 18])
    tabla(ws, 4, 1, ['Fecha', 'Concepto', 'Comprador', 'Detalle', 'Valor'], [(x['fecha'], x['concepto'], x['tercero'], x['detalle'], x['valor']) for x in panel['ventas']],
          [FECHA, None, None, None, MONEDA], total=[4])

    ws = wb.create_sheet('Alertas')
    titulo(ws, 'Alertas: sanidad, partos e inventario', periodo, 8)
    anchos(ws, [24, 28, 22, 14, 14, 14, 20, 4])
    f = 4
    seccion(ws, f, 'Vacunas vencidas o por vencer (30 días)', 7)
    _, ult = tabla(ws, f + 1, 1, ['Animal', 'Enfermedad', 'Vacuna', 'Aplicada', 'Próxima', 'Estado', 'Veterinario'],
                   [(x['nombre'], x['enfermedadpreviene'], x['vacunaaplicada'], x['fechaapli'], x['fechaproxima'], x['estado'], x['veteresponsable']) for x in panel['vacunas']],
                   [None, None, None, FECHA, FECHA, None, None])
    f = max(ult, f + 1) + 3
    seccion(ws, f, 'Partos próximos (30 días)', 7)
    _, ult = tabla(ws, f + 1, 1, ['Vaca', 'IDICA', 'Parto estimado', 'Días', 'Alerta'],
                   [(x['nombre_vaca'], x['idica_vaca'], x['fecha_parto_estimada'], x['dias_para_parto'], x['alerta']) for x in panel['partos']], [None, '0', FECHA, '0', None])
    f = max(ult, f + 1) + 3
    seccion(ws, f, 'Inventario agotado o con stock bajo', 7)
    tabla(ws, f + 1, 1, ['Producto', 'Categoría', 'Unidad', 'Stock', 'Mínimo', 'Estado'],
          [(x['producto'], x['categoria'], x['unidad_medida'], x['stock_actual'], x['stock_minimo'], x['estado']) for x in panel['inventario_critico']], [None, None, None, LITROS, LITROS, None])

    for hoja in wb.worksheets:
        hoja.sheet_properties.tabColor = VERDE
    wb.save(ruta)
    return ruta
