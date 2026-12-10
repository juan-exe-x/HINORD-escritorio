"""Dashboard: escala de gráficos, Excel, datos con base aislada *_test e interfaz sin base de datos."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import tempfile
import unittest
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4
from openpyxl import load_workbook
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from hinord.conexion import conectar, transaccion
from hinord.dao import esquema
from hinord.dao.dashboard_dao import DashboardDAO
from hinord.exportar_excel import generar_excel
from hinord.gui.dashboard import Dashboard
from hinord.gui.graficos import BarrasAgrupadas, Dona, Linea, compacto, escala
app = QApplication.instance() or QApplication([])
D = Decimal


def panel_falso():
    resumen = dict(ingresos_leche=D('1880600'), ingresos_animales=D('1500000'), ingresos=D('3380600'), gastos=D('855400'), balance=D('2525200'), litros=D('350'), animales=24,
                   hembras=17, machos=7, gestantes=3, vacunas_vencidas=9, vacunas_proximas=1, promedio_litros_dia=D('87.50'), insumos_agotados=2, insumos_bajos=1,
                   valor_inventario=D('869250'), partos_proximos=1, ventas_cantidad=2)
    return dict(desde=date(2026, 1, 1), hasta=date(2026, 11, 16), resumen=resumen,
                meses=[dict(mes='2026-06', ingresos_leche=D('463100'), ingresos_animales=D('1500000'), gastos=D('69300'), balance=D('1893800')),
                       dict(mes='2026-09', ingresos_leche=D('1417500'), ingresos_animales=D(0), gastos=D('166000'), balance=D('1251500'))],
                leche_diaria=[dict(fecha=date(2026, 6, 3), litros=D('23'), vacas=1), dict(fecha=date(2026, 9, 9), litros=D('189'), vacas=12)],
                gastos_categoria=[dict(categoria='Medicamento', compras=3, total=D('225000'))], gastos_producto=[dict(producto='Ivermectina', unidad_medida='ml', cantidad=D('5'), total=D('90000'))],
                top_vacas=[dict(animal='Luna', idica=1, litros=D('43'), dias=3, promedio_dia=D('14.33'))],
                hato_clasificacion=[dict(etiqueta='Vaca', n=10), dict(etiqueta='Toro', n=3)], hato_estado=[dict(etiqueta='Activo', n=24)], hato_raza=[dict(etiqueta='Holstein', n=9)],
                reproductivo=[dict(etiqueta='Gestante', n=3), dict(etiqueta='Vacía', n=14)],
                partos=[dict(nombre_vaca='Luna', idica_vaca=1, fecha_parto_estimada=date(2026, 12, 1), dias_para_parto=15, alerta='Parto próximo')],
                vacunas=[dict(nombre='Luna', enfermedadpreviene='Rabia', vacunaaplicada='Rabivac', fechaapli=date(2025, 1, 1), fechaproxima=date(2026, 1, 1), estado='Vencida', veteresponsable='Dr. X')],
                inventario_critico=[dict(producto='Aguja', categoria='Material', unidad_medida='und', stock_actual=D('0'), stock_minimo=D('5'), estado='Agotado')],
                ventas=[dict(fecha=date(2026, 9, 9), concepto='Leche', tercero='Miguel', detalle='189 L', valor=D('567000'))])


class Graficos(unittest.TestCase):
    def test_escala_con_pasos_limpios(self):
        for maximo, esperado in [(0, 1.0), (189, 200), (1500000, 1600000), (3380600, 4000000)]:
            self.assertAlmostEqual(escala(maximo)[0], esperado)
        tope, paso = escala(43)
        self.assertAlmostEqual(tope, paso * 4)
        self.assertGreaterEqual(tope, 43)

    def test_compacto(self):
        self.assertEqual(compacto(1_500_000, True), '$ 1.5 M')
        self.assertEqual(compacto(855_400, True), '$ 855.4 mil')
        self.assertEqual(compacto(12), '12')
        self.assertEqual(compacto(-2000), '-2 mil')

    def test_widgets_se_dibujan_con_y_sin_datos(self):
        for w, datos in [(BarrasAgrupadas(), ([], [])), (Linea(), ([], [])), (Dona(), ([],))]:
            w.datos(*datos); w.resize(400, 250); self.assertFalse(w.hay_datos()); self.assertFalse(w.grab().isNull())
        b, l, d = BarrasAgrupadas(), Linea(), Dona()
        b.datos(['a', 'b'], [('x', [1, 2]), ('y', [0, 3])]); l.datos(['1', '2', '3'], [1, 5, 2]); l.datos(['1'], [4]); d.datos([('a', 3), ('b', 0), ('c', 1)])
        for w in (b, l, d):
            w.resize(400, 250); self.assertTrue(w.hay_datos()); self.assertFalse(w.grab().isNull())
        self.assertEqual(len(d.items), 2)


class ExcelDashboard(unittest.TestCase):
    def test_hojas_formulas_y_graficos(self):
        with tempfile.TemporaryDirectory() as t:
            ruta = generar_excel(panel_falso(), os.path.join(t, 'r.xlsx'), 'admin')
            wb = load_workbook(ruta)
        self.assertEqual(wb.sheetnames, ['Resumen', 'Finanzas', 'Producción', 'Hato', 'Gastos', 'Ventas', 'Alertas'])
        self.assertEqual(wb['Resumen']['A1'].value, 'HINORD · Informe general de la finca')
        self.assertIn('Usuario: admin', wb['Resumen']['A2'].value)
        self.assertEqual(sum(len(h._charts) for h in wb.worksheets), 8)
        fin = wb['Finanzas']
        self.assertEqual((fin['B5'].value, fin['E5'].value, fin['B7'].value), (463100.0, '=B5+C5-D5', '=SUM(B5:B6)'))
        self.assertEqual(wb['Ventas']['E6'].value, '=SUM(E5:E5)')

    def test_graficos_nativos_existen(self):
        with tempfile.TemporaryDirectory() as t:
            ruta = generar_excel(panel_falso(), os.path.join(t, 'r.xlsx'))
            import zipfile
            with zipfile.ZipFile(ruta) as z:
                graficos = [n for n in z.namelist() if n.startswith('xl/charts/chart')]
        self.assertGreaterEqual(len(graficos), 8)

    def test_texto_de_usuario_no_se_guarda_como_formula(self):
        p = panel_falso()
        p['ventas'][0]['tercero'] = '=1+1'
        p['gastos_producto'][0]['producto'] = '=HYPERLINK("http://x.invalid","clic")'
        with tempfile.TemporaryDirectory() as t:
            ruta = generar_excel(p, os.path.join(t, 'r.xlsx'))
            wb = load_workbook(ruta)
        celdas = [c for h in ('Ventas', 'Gastos') for fila in wb[h].iter_rows() for c in fila
                  if c.value in ('=1+1', '=HYPERLINK("http://x.invalid","clic")')]
        self.assertEqual(len(celdas), 2)
        self.assertEqual({c.data_type for c in celdas}, {'s'})                       # texto, no fórmula
        self.assertEqual(wb['Ventas']['E6'].data_type, 'f')                           # las fórmulas propias siguen

    def test_sin_datos_no_falla(self):
        p = panel_falso()
        for k in ['meses', 'leche_diaria', 'gastos_categoria', 'gastos_producto', 'top_vacas', 'hato_clasificacion', 'hato_estado', 'hato_raza', 'reproductivo', 'partos', 'vacunas', 'inventario_critico', 'ventas']:
            p[k] = []
        with tempfile.TemporaryDirectory() as t:
            self.assertTrue(os.path.exists(generar_excel(p, os.path.join(t, 'v.xlsx'))))


@unittest.skipUnless(os.environ.get('HINORD_TEST_DB') == '1' and os.environ.get('HINORD_DB_NAME', '').endswith('_test'), 'Solo base aislada *_test con HINORD_TEST_DB=1')
class IntegracionDashboard(unittest.TestCase):
    def test_panel_tiene_todas_las_secciones(self):
        p = DashboardDAO().panel(date(1972, 1, 1), date(1972, 12, 31))
        for k in ['resumen', 'meses', 'leche_diaria', 'gastos_categoria', 'top_vacas', 'hato_clasificacion', 'hato_estado', 'reproductivo', 'partos', 'vacunas', 'inventario_critico', 'ventas']:
            self.assertIn(k, p)
        r = p['resumen']
        self.assertEqual((r['ingresos'], r['gastos'], r['balance'], r['litros'], r['promedio_litros_dia']), (0, 0, 0, 0, 0))
        self.assertEqual(r['animales'], r['hembras'] + r['machos'])

    def test_inventario_critico_y_valor(self):
        pref = 'QA-' + uuid4().hex[:8]
        with transaccion() as cur:
            cur.execute('INSERT INTO categoria_insumo(nombre,activo) VALUES(%s,1)', (pref,)); cat = cur.lastrowid
            cur.execute("INSERT INTO insumo(id_categoria,nombre,unidad_medida,precio_unitario,stock_actual,stock_minimo,activo) VALUES(%s,%s,'kg',100,0,5,1)", (cat, pref + 'a'))
            cur.execute("INSERT INTO insumo(id_categoria,nombre,unidad_medida,precio_unitario,stock_actual,stock_minimo,activo) VALUES(%s,%s,'kg',100,3,5,1)", (cat, pref + 'b'))
            cur.execute("INSERT INTO insumo(id_categoria,nombre,unidad_medida,precio_unitario,stock_actual,stock_minimo,activo) VALUES(%s,%s,'kg',100,50,5,1)", (cat, pref + 'c'))
        mios = {f['producto']: f['estado'] for f in DashboardDAO().inventario_critico() if f['producto'].startswith(pref)}
        self.assertEqual(mios, {pref + 'a': 'Agotado', pref + 'b': 'Bajo'})
        self.assertGreaterEqual(DashboardDAO().valor_inventario(), D('5300'))

    def test_rango_invalido(self):
        with self.assertRaises(ValueError):
            DashboardDAO().panel(date(2026, 2, 1), date(2026, 1, 1))

    def test_tabla_de_anulaciones_se_crea_sola(self):
        with conectar() as con, con.cursor() as cur:
            cur.execute('DROP TABLE IF EXISTS hinord_anulacion_venta_animal')
        esquema._LISTO.discard('venta_animal')
        DashboardDAO().resumen(date(1972, 1, 1), date(1972, 12, 31))
        with conectar() as con, con.cursor() as cur:
            cur.execute("SHOW TABLES LIKE 'hinord_anulacion_venta_animal'")
            self.assertEqual(len(cur.fetchall()), 1)


class PantallaDashboard(unittest.TestCase):
    def setUp(self):
        p = patch('hinord.gui.dashboard.DashboardDAO'); self.dao = p.start().return_value; self.addCleanup(p.stop)
        self.dao.panel.return_value = panel_falso()
        for nombre in ['info', 'error']:
            q = patch('hinord.gui.mensajes.' + nombre); setattr(self, nombre, q.start()); self.addCleanup(q.stop)
        self.addCleanup(QApplication.closeAllWindows)

    def test_muestra_indicadores_y_tablas(self):
        w = Dashboard('admin')
        QTest.qWait(1200)   # las cifras cuentan hacia arriba durante ~0,9 s
        self.assertEqual(w.tarjetas['ingresos'].v.text(), '$ 3.380.600')
        self.assertEqual(w.tarjetas['animales'].d.text(), '17 hembras · 7 machos')
        self.assertEqual(w.tarjetas['stock'].v.text(), '3')
        self.assertEqual(w.t_vacunas.rowCount(), 1)
        self.assertEqual(w.t_vacunas.item(0, 3).text(), 'Vencida')
        self.assertEqual(w.t_stock.item(0, 3).text(), 'Agotado')
        self.assertTrue(w.g_meses.hay_datos() and w.g_leche.hay_datos() and w.g_hato.hay_datos())
        self.assertFalse(w.grab().isNull())

    def test_preset_este_mes_usa_el_primer_dia(self):
        w = Dashboard()
        w.preset(0)
        desde, hasta = self.dao.panel.call_args.args
        self.assertEqual((desde.day, desde.month), (1, hasta.month))

    def test_error_se_muestra(self):
        w = Dashboard()
        self.dao.panel.side_effect = ValueError('La fecha inicial debe ser anterior o igual a la final.')
        w.ejecutar(w.recargar)
        self.error.assert_called_once()

    def test_exportar_guarda_xlsx(self):
        w = Dashboard('admin')
        with tempfile.TemporaryDirectory() as t:
            destino = os.path.join(t, 'informe')
            with patch('hinord.gui.dashboard.QFileDialog.getSaveFileName', return_value=(destino, 'Excel')):
                w.exportar()
            self.assertTrue(os.path.exists(destino + '.xlsx'))
        self.info.assert_called_once()

    def test_exportar_cancelado(self):
        w = Dashboard()
        with patch('hinord.gui.dashboard.QFileDialog.getSaveFileName', return_value=('', '')):
            w.exportar()
        self.info.assert_not_called()

    def test_exportar_a_un_archivo_bloqueado_avisa(self):
        """Antes el PermissionError (archivo abierto en Excel) no se mostraba: el botón parecía no hacer nada."""
        w = Dashboard('admin')
        for error, texto in [(PermissionError(13, 'Permission denied'), '¿Excel?'), (OSError(28, 'No space left on device'), 'No space left')]:
            with self.subTest(error=error), patch('hinord.gui.dashboard.QFileDialog.getSaveFileName', return_value=('/tmp/x.xlsx', 'Excel')), \
                    patch('hinord.gui.dashboard.generar_excel', side_effect=error):
                self.error.reset_mock()
                w.ejecutar(w.exportar)
                self.error.assert_called_once()
                self.assertIn(texto, self.error.call_args.args[2])
        self.info.assert_not_called()


if __name__ == '__main__':
    unittest.main()
