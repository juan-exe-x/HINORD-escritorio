"""Venta de animales: reglas, integración con base aislada *_test e interfaz sin base de datos."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4
from PySide6.QtWidgets import QApplication
from hinord.conexion import transaccion
from hinord.dao.insumo_dao import ErrorInsumo
from hinord.dao.venta_animal_dao import ErrorVenta, VentaAnimalDAO
from hinord.gui.venta_animal import VentaAnimal
from hinord.reglas import precio_por_peso, rendimiento_canal
app = QApplication.instance() or QApplication([])


class ReglasVenta(unittest.TestCase):
    def test_rendimiento(self):
        self.assertEqual(rendimiento_canal(500, 280), Decimal('56.00'))
        self.assertEqual(rendimiento_canal(450, 250), Decimal('55.56'))

    def test_rendimiento_sin_datos(self):
        self.assertIsNone(rendimiento_canal(0, 280))
        self.assertIsNone(rendimiento_canal(500, None))

    def test_canal_mayor_que_vivo(self):
        with self.assertRaises(ValueError):
            rendimiento_canal(300, 400)

    def test_precio_usa_canal_y_si_no_vivo(self):
        self.assertEqual(precio_por_peso(500, 280, Decimal('12000.50')), Decimal('3360140.00'))
        self.assertEqual(precio_por_peso(500, 0, 10), Decimal('5000.00'))

    def test_precio_exige_datos(self):
        with self.assertRaises(ValueError):
            precio_por_peso(0, 0, 10)
        with self.assertRaises(ValueError):
            precio_por_peso(500, 0, 0)


@unittest.skipUnless(os.environ.get('HINORD_TEST_DB') == '1' and os.environ.get('HINORD_DB_NAME', '').endswith('_test'), 'Solo base aislada *_test con HINORD_TEST_DB=1')
class IntegracionVenta(unittest.TestCase):
    def setUp(self):
        self.dao = VentaAnimalDAO()
        self.pref = 'QA-' + uuid4().hex[:8]
        self.animal = self.crear_animal()

    def crear_animal(self):
        with transaccion() as cur:
            cur.execute('INSERT INTO registro(nombre,IDICA,sexo,estado_animal) VALUES(%s,%s,%s,%s)', (self.pref, int(uuid4().int % 10**12), 'HEMBRA', 'Activo'))
            return cur.lastrowid

    def estado(self):
        with transaccion() as cur:
            cur.execute('SELECT estado_animal FROM registro WHERE idregistro=%s', (self.animal,))
            return cur.fetchone()['estado_animal']

    def datos(self, **extra):
        d = dict(id_animal=self.animal, fecha_venta=date.today(), tipo_venta='en_pie', destino='levante', comprador_tipo='persona',
                 comprador_nombre='Pedro Gómez', comprador_tel='300', comprador_nit='', precio_total='2500000.50', observaciones='')
        d.update(extra)
        return d

    def propias(self):
        return [v for v in self.dao.listar() if v['id_animal'] == self.animal]

    def test_venta_en_pie_marca_vendido(self):
        n = self.dao.registrar(self.datos())
        v = self.propias()[0]
        self.assertEqual((v['id_venta'], v['precio_total'], v['estado'], v['num_partos_finca']), (n, Decimal('2500000.50'), 'Vigente', 0))
        self.assertIsNone(v['comprador_nit'])
        self.assertEqual(self.estado(), 'Vendido')

    def test_no_se_vende_dos_veces(self):
        self.dao.registrar(self.datos())
        with self.assertRaisesRegex(ErrorVenta, 'ya no está activo'):
            self.dao.registrar(self.datos())
        self.assertEqual(len(self.propias()), 1)

    def test_carne_por_peso_recalcula_precio_y_rendimiento(self):
        self.dao.registrar(self.datos(tipo_venta='carne', destino='carne', modalidad_carne='por_peso', peso_vivo_kg='500', peso_canal_kg='280',
                                      precio_por_kg='12000', precio_total='1'))
        v = self.propias()[0]
        self.assertEqual((v['precio_total'], v['rendimiento_canal']), (Decimal('3360000.00'), Decimal('56.00')))

    def test_carne_precio_fijo_conserva_precio(self):
        self.dao.registrar(self.datos(tipo_venta='carne', modalidad_carne='precio_fijo', peso_vivo_kg='400', peso_canal_kg='0', precio_total='1800000'))
        v = self.propias()[0]
        self.assertEqual((v['precio_total'], v['rendimiento_canal'], v['peso_canal_kg']), (Decimal('1800000.00'), None, None))

    def test_validaciones_no_guardan_ni_cambian_estado(self):
        for cambio in [dict(id_animal=None), dict(comprador_nombre=' '), dict(precio_total='0'), dict(precio_total='abc'),
                       dict(fecha_venta=date.today() + timedelta(days=1)), dict(tipo_venta='otro'), dict(destino='x'),
                       dict(tipo_venta='carne', modalidad_carne='por_peso'), dict(tipo_venta='carne', modalidad_carne='precio_fijo', peso_vivo_kg='100', peso_canal_kg='200')]:
            with self.subTest(cambio=cambio), self.assertRaises(ErrorInsumo):
                self.dao.registrar(self.datos(**cambio))
        self.assertEqual(self.propias(), [])
        self.assertEqual(self.estado(), 'Activo')

    def test_anular_reactiva_y_conserva_historial(self):
        n = self.dao.registrar(self.datos())
        self.assertEqual(self.dao.anular(n, 'Se arrepintió el comprador'), 1)
        self.assertEqual(self.estado(), 'Activo')
        v = self.propias()[0]
        self.assertEqual((v['estado'], v['motivo_anulacion']), ('Anulada', 'Se arrepintió el comprador'))
        self.assertEqual(self.dao.listar(incluir_anuladas=False) and [x for x in self.dao.listar(incluir_anuladas=False) if x['id_animal'] == self.animal], [])
        with self.assertRaisesRegex(ErrorVenta, 'ya estaba anulada'):
            self.dao.anular(n, 'otra vez')
        self.dao.registrar(self.datos())

    def test_anular_exige_motivo_y_existencia(self):
        n = self.dao.registrar(self.datos())
        with self.assertRaises(ErrorInsumo):
            self.dao.anular(n, ' ')
        with self.assertRaises(ErrorVenta):
            self.dao.anular(n + 9999, 'x')


class PantallaVenta(unittest.TestCase):
    def setUp(self):
        p = patch('hinord.gui.venta_animal.VentaAnimalDAO'); self.dao = p.start().return_value; self.addCleanup(p.stop)
        for nombre in ['info', 'error', 'confirmar']:
            q = patch('hinord.gui.mensajes.' + nombre); setattr(self, nombre, q.start()); self.addCleanup(q.stop)
        self.confirmar.return_value = True
        self.dao.animales_disponibles.return_value = [dict(idregistro=3, nombre='Luna', IDICA=111, raza='Holstein', clasificacion='Vaca')]
        self.dao.partos_en_finca.return_value = 2
        self.dao.listar.return_value = []
        self.addCleanup(QApplication.closeAllWindows)

    def test_carne_calcula_rendimiento_y_precio(self):
        w = VentaAnimal()
        w.tipo.setCurrentText('carne')
        w.vivo.setValue(500); w.canal.setValue(280); w.precio_kg.setValue(12000)
        self.assertEqual(w.rend.text(), '56.00 %')
        self.assertEqual(round(w.precio.value(), 2), 3360000.00)
        self.assertEqual(w.destino.currentText(), 'carne')

    def test_en_pie_oculta_campos_de_carne(self):
        w = VentaAnimal()
        w.show()
        self.assertFalse(w.vivo.isVisible())
        w.tipo.setCurrentText('carne')
        self.assertTrue(w.vivo.isVisible())

    def test_seleccionar_animal_muestra_partos(self):
        w = VentaAnimal()
        w.animal.setCurrentIndex(1)
        self.assertIn('2 parto(s)', w.info.text())

    def test_registrar_envia_y_confirma(self):
        w = VentaAnimal()
        w.animal.setCurrentIndex(1); w.comprador.setText('Pedro'); w.precio.setValue(1000000)
        w.registrar()
        d = self.dao.registrar.call_args.args[0]
        self.assertEqual((d['id_animal'], d['comprador_nombre'], d['precio_total']), (3, 'Pedro', Decimal('1000000.0')))

    def test_cancelar_confirmacion_no_guarda(self):
        w = VentaAnimal()
        w.animal.setCurrentIndex(1); w.comprador.setText('Pedro'); w.precio.setValue(10)
        self.confirmar.return_value = False
        w.registrar()
        self.dao.registrar.assert_not_called()

    def test_sin_animal(self):
        w = VentaAnimal()
        w.ejecutar(w.registrar)
        self.error.assert_called_once()

    def test_anular_anulada(self):
        w = VentaAnimal()
        self.dao.listar.return_value = [dict(id_venta=1, nombre='Luna', IDICA=1, fecha_venta=date.today(), tipo_venta='en_pie', destino='x', comprador_nombre='a',
                                              precio_total=Decimal('1'), rendimiento_canal=None, num_partos_finca=0, estado='Anulada')]
        w.recargar(); w.tabla.selectRow(0)
        w.ejecutar(w.anular)
        self.error.assert_called_once()


if __name__ == '__main__':
    unittest.main()
