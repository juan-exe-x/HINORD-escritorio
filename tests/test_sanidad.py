"""Sanidad: reglas puras, integración con base aislada *_test e interfaz sin base de datos."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from datetime import date, timedelta
from decimal import Decimal
from unittest.mock import patch
from uuid import uuid4
from PySide6.QtWidgets import QApplication
from hinord.conexion import conectar, transaccion
from hinord.dao.insumo_dao import ErrorInsumo, InsumoDAO
from hinord.dao.prevencion_dao import PrevencionDAO, ErrorSanidad
from hinord.gui.sanidad import Sanidad
from hinord.modelos.registro import Registro
from hinord.reglas import INTERVALOS_VACUNA, estado_vacunacion, proxima_aplicacion
app = QApplication.instance() or QApplication([])


class ReglasSanidad(unittest.TestCase):
    def test_intervalos_de_java(self):
        self.assertEqual(INTERVALOS_VACUNA['Fiebre Aftosa'], 180)
        self.assertEqual(INTERVALOS_VACUNA['Brucelosis'], 365)
        self.assertEqual(INTERVALOS_VACUNA['Mastitis (secado)'], 90)

    def test_proxima_por_enfermedad(self):
        self.assertEqual(proxima_aplicacion('Fiebre Aftosa', date(2026, 1, 1)), date(2026, 6, 30))

    def test_otra_no_programa(self):
        self.assertIsNone(proxima_aplicacion('Otra', date(2026, 1, 1)))

    def test_dias_manuales(self):
        self.assertEqual(proxima_aplicacion('Otra', date(2026, 1, 1), 10), date(2026, 1, 11))

    def test_dias_negativos(self):
        with self.assertRaises(ValueError):
            proxima_aplicacion('Rabia', date(2026, 1, 1), -1)

    def test_estados(self):
        hoy = date(2026, 5, 10)
        self.assertEqual(estado_vacunacion(date(2026, 5, 9), hoy), 'Vencida')
        self.assertEqual(estado_vacunacion(hoy, hoy), 'Próxima')
        self.assertEqual(estado_vacunacion(hoy + timedelta(days=15), hoy), 'Próxima')
        self.assertEqual(estado_vacunacion(hoy + timedelta(days=16), hoy), 'Al día')
        self.assertEqual(estado_vacunacion(None, hoy), 'Sin programar')

    def test_dosis_que_no_cabe_en_la_base_se_rechaza_con_un_aviso_claro(self):
        # prevenciones.dosis es DECIMAL(8,2): antes una dosis mayor llegaba a MariaDB y volvía como un error genérico.
        dao = PrevencionDAO()
        datos = dict(id_animal=1, enfermedad='Rabia', vacuna='Rabivac', via='Intramuscular', veterinario='Dra. Ruiz',
                     fecha_aplicacion=date.today())
        with patch('hinord.dao.prevencion_dao.transaccion', side_effect=RuntimeError('llegó a la base')):
            for guardar in (dao.registrar, lambda d: dao.actualizar(5, d)):
                with self.assertRaisesRegex(ErrorSanidad, r'no puede ser mayor que 999999\.99'):
                    guardar(dict(datos, dosis='1000000'))
            with self.assertRaisesRegex(RuntimeError, 'llegó a la base'):           # la dosis máxima sí se acepta
                dao.registrar(dict(datos, dosis='999999.99'))


@unittest.skipUnless(os.environ.get('HINORD_TEST_DB') == '1' and os.environ.get('HINORD_DB_NAME', '').endswith('_test'), 'Solo base aislada *_test con HINORD_TEST_DB=1')
class IntegracionSanidad(unittest.TestCase):
    def setUp(self):
        self.dao, self.ins = PrevencionDAO(), InsumoDAO()
        self.pref = 'QA-' + uuid4().hex[:8]
        with transaccion() as cur:
            cur.execute('INSERT INTO registro(nombre,IDICA,sexo,estado_animal) VALUES(%s,%s,%s,%s)', (self.pref, int(uuid4().int % 10**12), 'HEMBRA', 'Activo'))
            self.animal = cur.lastrowid
        cat = self.ins.categoria_nueva(self.pref)
        self.vac = self.ins.guardar_insumo(dict(nombre=self.pref + 'vac', id_categoria=cat, unidad_medida='ml', stock_minimo='1', precio_unitario='2.50'))
        self.ins.comprar([dict(id_insumo=self.vac, cantidad='20', precio_unitario='2.50')], date.today())

    def datos(self, **extra):
        d = dict(id_animal=self.animal, enfermedad='Fiebre Aftosa', vacuna='Aftobov', via='Subcutánea', dosis='2', fecha_aplicacion=date.today(),
                 fecha_proxima=date.today() + timedelta(days=180), veterinario='Dra. Ruiz', id_insumo=None)
        d.update(extra)
        return d

    def stock(self):
        return next(f for f in self.ins.inventario(self.pref, True) if f['id_insumo'] == self.vac)['stock_actual']

    def test_registrar_sin_insumo(self):
        n = self.dao.registrar(self.datos())
        fila = self.dao.listar(self.pref)[0]
        self.assertEqual((fila['idprevenciones'], fila['estado'], fila['dosis']), (n, 'Al día', Decimal('2.00')))
        self.assertEqual(self.stock(), Decimal('20.00'))

    def test_registrar_descuenta_stock_y_crea_uso(self):
        n = self.dao.registrar(self.datos(id_insumo=self.vac, dosis='2.5'))
        self.assertEqual(self.stock(), Decimal('17.50'))
        uso = self.ins.usos(id_animal=self.animal)[0]
        self.assertEqual((uso['lote'], uso['cantidad'], uso['estado']), (f'SAN-{n}', Decimal('2.50'), 'Vigente'))

    def test_stock_insuficiente_no_guarda_nada(self):
        with self.assertRaisesRegex(ErrorSanidad, 'Stock insuficiente'):
            self.dao.registrar(self.datos(id_insumo=self.vac, dosis='21'))
        self.assertEqual(self.dao.listar(self.pref), [])
        self.assertEqual(self.stock(), Decimal('20.00'))

    def test_validaciones(self):
        for cambio in [dict(dosis='0'), dict(vacuna=''), dict(veterinario=' '), dict(fecha_aplicacion=date.today() + timedelta(days=1)),
                       dict(fecha_proxima=date.today() - timedelta(days=1)), dict(id_animal=None)]:
            with self.subTest(cambio=cambio), self.assertRaises(ErrorInsumo):
                self.dao.registrar(self.datos(**cambio))
        self.assertEqual(self.dao.listar(self.pref), [])

    def test_animal_inactivo(self):
        with transaccion() as cur:
            cur.execute("UPDATE registro SET estado_animal='Vendido' WHERE idregistro=%s", (self.animal,))
        with self.assertRaisesRegex(ErrorSanidad, 'no está activo'):
            self.dao.registrar(self.datos())

    def test_actualizar(self):
        n = self.dao.registrar(self.datos())
        self.dao.actualizar(n, self.datos(vacuna='Otra marca', dosis='3'))
        fila = self.dao.listar(self.pref)[0]
        self.assertEqual((fila['vacunaaplicada'], fila['dosis']), ('Otra marca', Decimal('3.00')))
        with self.assertRaises(ErrorSanidad):
            self.dao.actualizar(n + 9999, self.datos())

    def test_eliminar_anula_el_consumo_y_devuelve_el_stock(self):
        n = self.dao.registrar(self.datos(id_insumo=self.vac))
        self.assertEqual(self.stock(), Decimal('18.00'))
        self.assertEqual(self.dao.eliminar(n), 1)
        self.assertEqual(self.dao.listar(self.pref), [])
        self.assertEqual(self.stock(), Decimal('20.00'))                       # el inventario vuelve a como estaba
        uso = self.ins.usos(id_animal=self.animal)[0]
        self.assertEqual((uso['lote'], uso['estado'], uso['motivo_anulacion']), (f'SAN-{n}', 'Anulado', f'Se eliminó la vacunación n.º {n}'))
        with self.assertRaises(ErrorSanidad):
            self.dao.eliminar(n)
        self.assertEqual(self.stock(), Decimal('20.00'))

    def test_eliminar_con_consumo_ya_anulado_no_devuelve_dos_veces(self):
        n = self.dao.registrar(self.datos(id_insumo=self.vac))
        self.ins.anular_uso(self.ins.usos(id_animal=self.animal)[0]['id_uso'], 'Anulado a mano')
        self.assertEqual(self.dao.eliminar(n), 0)
        self.assertEqual(self.stock(), Decimal('20.00'))

    def test_eliminar_sin_insumo(self):
        n = self.dao.registrar(self.datos())
        self.assertEqual(self.dao.eliminar(n), 0)
        self.assertEqual((self.dao.listar(self.pref), self.stock()), ([], Decimal('20.00')))

    def test_pendientes_solo_ultima_dosis(self):
        hoy = date.today()
        self.dao.registrar(self.datos(fecha_aplicacion=hoy - timedelta(days=200), fecha_proxima=hoy - timedelta(days=20)))
        self.assertEqual([f['estado'] for f in self.dao.pendientes(30) if f['idregistro'] == self.animal], ['Vencida'])
        self.dao.registrar(self.datos(fecha_aplicacion=hoy, fecha_proxima=hoy + timedelta(days=180)))
        self.assertEqual([f for f in self.dao.pendientes(30) if f['idregistro'] == self.animal], [])

    def test_trigger_que_descuenta_se_detecta(self):
        with conectar() as con, con.cursor() as cur:
            cur.execute('CREATE TRIGGER trg_qa_prev AFTER INSERT ON prevenciones FOR EACH ROW UPDATE insumo SET stock_actual=stock_actual WHERE id_insumo=0')
        try:
            with self.assertRaisesRegex(ErrorSanidad, 'trigger'):
                self.dao.registrar(self.datos(id_insumo=self.vac))
            self.dao.registrar(self.datos())
        finally:
            with conectar() as con, con.cursor() as cur:
                cur.execute('DROP TRIGGER IF EXISTS trg_qa_prev')


class PantallaSanidad(unittest.TestCase):
    def setUp(self):
        self.patches = {}
        for nombre in ['PrevencionDAO', 'RegistroDAO']:
            p = patch('hinord.gui.sanidad.' + nombre)
            self.patches[nombre] = p.start().return_value
            self.addCleanup(p.stop)
        for nombre in ['info', 'error']:
            p = patch('hinord.gui.mensajes.' + nombre)
            setattr(self, nombre, p.start())
            self.addCleanup(p.stop)
        self.dao = self.patches['PrevencionDAO']
        self.dao.listar.return_value = []
        self.dao.pendientes.return_value = []
        self.dao.insumos_disponibles.return_value = [dict(id_insumo=7, nombre='Aftobov', unidad_medida='ml', stock_actual=Decimal('10'))]
        self.patches['RegistroDAO'].listar.return_value = [Registro(idregistro=3, nombre='Luna', idica=111, estado_animal='Activo'),
                                                            Registro(idregistro=4, nombre='Vendida', idica=222, estado_animal='Vendido')]
        self.addCleanup(QApplication.closeAllWindows)

    def test_combos_solo_animales_activos(self):
        w = Sanidad()
        self.assertEqual([w.animal.itemData(i) for i in range(w.animal.count())], [None, 3])
        self.assertEqual(w.insumo.itemData(1), 7)

    def test_enfermedad_calcula_proxima(self):
        w = Sanidad()
        w.enfermedad.setCurrentText('Brucelosis')
        self.assertEqual(w.dias.value(), 365)
        self.assertEqual(w.fecha_proxima(), w.aplicacion.date().toPython() + timedelta(days=365))
        w.enfermedad.setCurrentText('Otra')
        self.assertEqual(w.proxima.text(), 'Sin programar')

    def test_registrar_envia_datos(self):
        w = Sanidad()
        w.animal.setCurrentIndex(1); w.insumo.setCurrentIndex(1)
        w.vacuna.setText('Aftobov'); w.veterinario.setText('Dra. Ruiz'); w.dosis.setValue(2.5)
        self.dao.registrar.return_value = 9
        w.registrar()
        d = self.dao.registrar.call_args.args[0]
        self.assertEqual((d['id_animal'], d['id_insumo'], d['dosis'], d['enfermedad']), (3, 7, Decimal('2.5'), 'Fiebre Aftosa'))
        self.assertIn('descontó', self.info.call_args.args[2])

    def test_la_dosis_no_pasa_de_lo_que_cabe_en_la_base(self):
        w = Sanidad()
        w.dosis.setValue(5000000)
        self.assertEqual(w.dosis.value(), 999999.99)

    def test_error_del_dao_se_muestra(self):
        w = Sanidad()
        self.dao.registrar.side_effect = ErrorSanidad('Stock insuficiente.')
        w.ejecutar(w.registrar)
        self.error.assert_called_once()

    def test_pendientes_y_seleccion(self):
        w = Sanidad()
        fila = dict(idprevenciones=5, idregistro=3, nombre='Luna', idica=111, enfermedadpreviene='Rabia', vacunaaplicada='Rabivac', viaadministracion='Intramuscular',
                    dosis=Decimal('2.00'), fechaapli=date(2026, 1, 1), fechaproxima=date(2027, 1, 1), veteresponsable='Dr. X', estado='Al día')
        self.dao.listar.return_value = [fila]
        w.ver_historial()
        w.tabla.selectRow(0)
        self.assertEqual((w.id_prevencion, w.vacuna.text(), w.enfermedad.currentText(), w.dias.value()), (5, 'Rabivac', 'Rabia', 365))
        self.assertFalse(w.animal.isEnabled())
        with self.assertRaises(ValueError):
            w.registrar()
        w.guardar_cambios()
        self.assertEqual(self.dao.actualizar.call_args.args[0], 5)
        w.ver_pendientes()
        self.dao.pendientes.assert_called_with(30)

    def test_eliminar_avisa_que_se_devolvio_el_stock(self):
        self.dao.listar.return_value = [dict(idprevenciones=5, idregistro=3, nombre='Luna', idica=111, enfermedadpreviene='Rabia', vacunaaplicada='Rabivac',
                                             viaadministracion='Intramuscular', dosis=Decimal('2.00'), fechaapli=date(2026, 1, 1),
                                             fechaproxima=date(2027, 1, 1), veteresponsable='Dr. X', estado='Al día')]
        w = Sanidad()
        w.tabla.selectRow(0)
        with patch('hinord.gui.mensajes.confirmar', return_value=True) as confirmar:
            for anulados, esperado in [(1, 'el stock se devolvió'), (0, None)]:
                self.dao.eliminar.return_value = anulados
                w.tabla.selectRow(0)
                w.eliminar()
                texto = self.info.call_args.args[2]
                self.assertTrue(texto.startswith('Vacunación eliminada.'))
                if esperado:
                    self.assertIn(esperado, texto)
                else:
                    self.assertNotIn('stock', texto)
            self.assertIn('se devolverá', confirmar.call_args.args[2])
        self.dao.eliminar.assert_called_with(5)

    def test_editar_conserva_enfermedad_y_via_fuera_de_la_lista(self):
        """Datos del sistema anterior: «Parásitos internos» o «Pour-on» no están en las listas y no deben cambiarse al guardar."""
        def fila(n, enfermedad, via):
            return dict(idprevenciones=n, idregistro=3, nombre='Luna', idica=111, enfermedadpreviene=enfermedad, vacunaaplicada='V',
                        viaadministracion=via, dosis=Decimal('2.00'), fechaapli=date(2026, 1, 1), fechaproxima=None,
                        veteresponsable='Dr. X', estado='Sin programar')
        self.dao.listar.return_value = [fila(1, 'Rabia', 'Intramuscular'), fila(2, 'Parásitos internos', 'Pour-on'), fila(3, 'Fiebre aftosa', 'Oral')]
        w = Sanidad()
        for i, (enfermedad, via) in enumerate([('Rabia', 'Intramuscular'), ('Parásitos internos', 'Pour-on'), ('Fiebre Aftosa', 'Oral')]):
            w.tabla.selectRow(i)
            self.assertEqual((w.enfermedad.currentText(), w.via.currentText()), (enfermedad, via))
            w.guardar_cambios()
            d = self.dao.actualizar.call_args.args[1]
            self.assertEqual((d['enfermedad'], d['via'], d['fecha_proxima']), (enfermedad, via, None))


if __name__ == '__main__':
    unittest.main()
