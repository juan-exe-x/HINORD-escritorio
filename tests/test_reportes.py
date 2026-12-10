"""Reportes: rango, exportación CSV, integración con base aislada *_test (se comparan diferencias) e interfaz sin base de datos."""
import csv
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import tempfile
import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QApplication
from hinord.conexion import transaccion
from hinord.dao.insumo_dao import ErrorInsumo
from hinord.dao.reporte_dao import ReporteDAO, exportar_csv, rango_valido
from hinord.gui.reportes import Reportes, pesos
app = QApplication.instance() or QApplication([])
D, H = date(2001, 1, 1), date(2001, 12, 31)


class Utilidades(unittest.TestCase):
    def test_rango(self):
        self.assertEqual(rango_valido(D, H), (D, H))
        for a, b in [(H, D), (None, H), ('2001-01-01', H)]:
            with self.subTest(a=a), self.assertRaises(ErrorInsumo):
                rango_valido(a, b)

    def test_csv_con_tildes_y_vacios(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, 'r.csv')
            self.assertEqual(exportar_csv([dict(a='Añejo', b=None, c=Decimal('1.50'))], ['a', 'b', 'c'], ruta), 1)
            with open(ruta, encoding='utf-8-sig') as f:
                self.assertEqual(f.read().splitlines(), ['a;b;c', 'Añejo;;1.50'])

    def test_csv_no_deja_formulas_y_respeta_negativos(self):
        """Un comprador llamado «=HYPERLINK(...)» no debe ejecutarse al abrir el CSV en Excel."""
        fila = dict(tercero='=HYPERLINK("http://x.invalid","clic")', detalle='-tarde', otro='@SUM(1)', valor=Decimal('-150.00'), mes='2026-01')
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, 'r.csv')
            exportar_csv([fila], list(fila), ruta)
            with open(ruta, encoding='utf-8-sig', newline='') as f:
                datos = list(csv.reader(f, delimiter=';'))[1]
        self.assertEqual(datos, ["'=HYPERLINK(\"http://x.invalid\",\"clic\")", "'-tarde", "'@SUM(1)", '-150.00', '2026-01'])

    def test_pesos(self):
        self.assertEqual(pesos(Decimal('1234567.5')), '$ 1.234.567,50')


@unittest.skipUnless(os.environ.get('HINORD_TEST_DB') == '1' and os.environ.get('HINORD_DB_NAME', '').endswith('_test'), 'Solo base aislada *_test con HINORD_TEST_DB=1')
class IntegracionReportes(unittest.TestCase):
    def setUp(self):
        self.dao = ReporteDAO()
        self.antes = self.dao.resumen(D, H)
        self.pref = 'QA-' + uuid4().hex[:8]

    def sembrar(self):
        with transaccion() as cur:
            cur.execute('INSERT INTO registro(nombre,IDICA,sexo,estado_animal) VALUES(%s,%s,%s,%s)', (self.pref, int(uuid4().int % 10**12), 'HEMBRA', 'Activo'))
            self.animal = cur.lastrowid
            cur.execute("INSERT INTO venta_leche(fecha_venta,fecha_desde,fecha_hasta,entidad,litros_totales,valor_total) VALUES('2001-03-10','2001-03-10','2001-03-10',%s,100,500000.50)", (self.pref,))
            leche_ok = cur.lastrowid
            cur.execute("INSERT INTO venta_leche(fecha_venta,fecha_desde,fecha_hasta,entidad,litros_totales,valor_total) VALUES('2001-03-11','2001-03-11','2001-03-11',%s,10,999)", (self.pref,))
            cur.execute('INSERT INTO hinord_anulacion_venta_leche(id_venta,motivo) VALUES(%s,%s)', (cur.lastrowid, 'x'))
            cur.execute("INSERT INTO venta_animal(id_animal,fecha_venta,tipo_venta,comprador_nombre,precio_total) VALUES(%s,'2001-04-01','en_pie',%s,2000000)", (self.animal, self.pref))
            cur.execute("INSERT INTO venta_animal(id_animal,fecha_venta,tipo_venta,comprador_nombre,precio_total) VALUES(%s,'2001-04-02','en_pie',%s,777)", (self.animal, self.pref))
            cur.execute('INSERT INTO hinord_anulacion_venta_animal(id_venta,motivo) VALUES(%s,%s)', (cur.lastrowid, 'x'))
            cur.execute('INSERT INTO categoria_insumo(nombre,activo) VALUES(%s,1)', (self.pref,))
            cat = cur.lastrowid
            cur.execute("INSERT INTO insumo(id_categoria,nombre,unidad_medida,precio_unitario,stock_actual,stock_minimo,activo) VALUES(%s,%s,'kg',1,0,0,1)", (cat, self.pref))
            ins = cur.lastrowid
            cur.execute("INSERT INTO compra_insumo(id_insumo,fecha_compra,cantidad,precio_unitario) VALUES(%s,'2001-03-05',10,25000)", (ins,))
            cur.execute("INSERT INTO produccion_leche(idregistro,fecha,litros,turno) VALUES(%s,'2001-03-10',12.5,'AM')", (self.animal,))
            cur.execute("INSERT INTO produccion_leche(idregistro,fecha,litros,turno) VALUES(%s,'2001-03-10',99,'PM')", (self.animal,))
            cur.execute('INSERT INTO hinord_anulacion_produccion_leche(id_produccion,motivo) VALUES(%s,%s)', (cur.lastrowid, 'x'))

    def test_resumen_excluye_anulados(self):
        self.sembrar()
        d = self.dao.resumen(D, H)
        self.assertEqual(d['ingresos_leche'] - self.antes['ingresos_leche'], Decimal('500000.50'))
        self.assertEqual(d['ingresos_animales'] - self.antes['ingresos_animales'], Decimal('2000000.00'))
        self.assertEqual(d['gastos'] - self.antes['gastos'], Decimal('250000.00'))
        self.assertEqual(d['balance'] - self.antes['balance'], Decimal('2250000.50'))
        self.assertEqual(d['litros'] - self.antes['litros'], Decimal('12.50'))
        self.assertEqual(d['animales'] - self.antes['animales'], 1)

    def test_listados_propios(self):
        self.sembrar()
        ventas = [v for v in self.dao.ventas(D, H) if self.pref in (v['tercero'] or '')]
        self.assertEqual(sorted((v['concepto'], v['valor']) for v in ventas), [('Animal en_pie', Decimal('2000000.00')), ('Leche', Decimal('500000.50'))])
        self.assertEqual([(f['categoria'], f['total']) for f in self.dao.gastos_por_categoria(D, H) if f['categoria'] == self.pref], [(self.pref, Decimal('250000.00'))])
        self.assertEqual([f['total'] for f in self.dao.gastos_por_producto(D, H) if f['producto'] == self.pref], [Decimal('250000.00')])
        self.assertEqual([f['litros'] for f in self.dao.produccion_por_vaca(D, H) if f['animal'] == self.pref], [Decimal('12.50')])
        self.assertIn(date(2001, 3, 10), [f['fecha'] for f in self.dao.produccion_diaria(D, H)])

    def test_por_mes_calcula_balance(self):
        self.sembrar()
        meses = {m['mes']: m for m in self.dao.por_mes(D, H)}
        self.assertEqual(meses['2001-04']['ingresos_animales'] - Decimal('0'), meses['2001-04']['ingresos_animales'])
        self.assertEqual(meses['2001-03']['balance'], meses['2001-03']['ingresos_leche'] + meses['2001-03']['ingresos_animales'] - meses['2001-03']['gastos'])
        self.assertEqual(sorted(meses), list(meses))

    def test_rango_invalido(self):
        with self.assertRaises(ErrorInsumo):
            self.dao.resumen(H, D)


class PantallaReportes(unittest.TestCase):
    def setUp(self):
        p = patch('hinord.gui.reportes.ReporteDAO'); self.dao = p.start().return_value; self.addCleanup(p.stop)
        for nombre in ['info', 'error']:
            q = patch('hinord.gui.mensajes.' + nombre); setattr(self, nombre, q.start()); self.addCleanup(q.stop)
        self.dao.resumen.return_value = dict(ingresos_leche=Decimal(1), ingresos_animales=Decimal(2), ingresos=Decimal(3), gastos=Decimal(1), balance=Decimal(2),
                                             litros=Decimal(10), animales=5, hembras=3, machos=2, gestantes=1, vacunas_vencidas=1, vacunas_proximas=2)
        self.dao.por_mes.return_value = [dict(mes='2026-01', ingresos_leche=Decimal(1), ingresos_animales=Decimal(2), gastos=Decimal(1), balance=Decimal(2))]
        self.dao.ventas.return_value = []
        self.addCleanup(QApplication.closeAllWindows)

    def test_muestra_tarjetas_y_tabla(self):
        w = Reportes()
        self.assertIn('1 vacuna(s) vencida(s)', w.tarjetas.text())
        self.assertEqual((w.tabla.rowCount(), w.tabla.columnCount()), (1, 5))
        self.assertEqual(w.tabla.horizontalHeaderItem(4).text(), 'Balance ($)')

    def test_cambiar_reporte(self):
        w = Reportes()
        w.reporte.setCurrentIndex(1)
        w.recargar()
        self.dao.ventas.assert_called_once()
        self.assertEqual(w.tabla.rowCount(), 0)

    def test_fechas_invertidas(self):
        w = Reportes()
        w.desde.setDate(QDate.currentDate()); w.hasta.setDate(QDate.currentDate().addDays(-1))
        self.dao.resumen.side_effect = AssertionError('no debe consultar')
        w.ejecutar(w.recargar)
        self.error.assert_called_once()

    def test_exportar_sin_filas_y_con_filas(self):
        w = Reportes()
        w.dao.ventas.return_value = []
        w.reporte.setCurrentIndex(1); w.recargar()
        w.ejecutar(w.exportar)
        self.error.assert_called_once()
        w.reporte.setCurrentIndex(0); w.recargar()
        with tempfile.TemporaryDirectory() as d, patch('hinord.gui.reportes.QFileDialog.getSaveFileName', return_value=(os.path.join(d, 'x.csv'), 'CSV')):
            w.exportar()
            with open(os.path.join(d, 'x.csv'), encoding='utf-8-sig') as f:
                fila = list(csv.reader(f, delimiter=';'))
        self.assertEqual(fila[0][0], 'mes')
        self.assertEqual(fila[1][0], '2026-01')

    def test_exportar_a_un_archivo_bloqueado_avisa(self):
        w = Reportes()
        with patch('hinord.gui.reportes.QFileDialog.getSaveFileName', return_value=('/tmp/x.csv', 'CSV')), \
                patch('hinord.gui.reportes.exportar_csv', side_effect=PermissionError(13, 'Permission denied')):
            w.ejecutar(w.exportar)
        self.error.assert_called_once()
        self.assertIn('abierto en otro programa', self.error.call_args.args[2])
        self.info.assert_not_called()


if __name__ == '__main__':
    unittest.main()
