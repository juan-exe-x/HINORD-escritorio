"""La recarga automática (cuando llegan cambios de la web) no debe borrar un formulario a medio llenar. Sin MariaDB."""
import os
import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtWidgets import QApplication, QComboBox  # noqa: E402

from hinord.gui.insumos import Compras, Consumos, Inventario  # noqa: E402
from hinord.gui.reproduccion import Gestaciones, Partos, rellenar  # noqa: E402
from hinord.gui.sanidad import Sanidad  # noqa: E402
from hinord.gui.venta_animal import VentaAnimal  # noqa: E402
from hinord.modelos.registro import Registro  # noqa: E402
from hinord.modelos.reproduccion import Gestacion, LoteSemen  # noqa: E402

app = QApplication.instance() or QApplication([])
ANIMALES = [Registro(idregistro=3, nombre='Luna', idica=111, sexo='HEMBRA', estado_animal='Activo'),
            Registro(idregistro=5, nombre='Rosa', idica=222, sexo='HEMBRA', estado_animal='Activo'),
            Registro(idregistro=8, nombre='Tauro', idica=333, sexo='MACHO', estado_animal='Activo')]


def silenciar(prueba):
    for nombre in ['info', 'error', 'confirmar']:
        p = patch('hinord.gui.mensajes.' + nombre, return_value=True)
        setattr(prueba, nombre, p.start())
        prueba.addCleanup(p.stop)
    prueba.addCleanup(QApplication.closeAllWindows)


class Rellenar(unittest.TestCase):
    def setUp(self):
        self.c = QComboBox()
        self.cambios = []
        self.c.currentIndexChanged.connect(self.cambios.append)

    def test_primera_carga_avisa(self):
        rellenar(self.c, [('Luna', 3), ('Rosa', 5)])
        self.assertEqual((self.c.currentText(), self.cambios), ('Seleccione…', [0]))

    def test_conserva_lo_elegido_sin_avisar(self):
        rellenar(self.c, [('Luna', 3), ('Rosa', 5)])
        self.c.setCurrentIndex(2)
        self.cambios.clear()
        rellenar(self.c, [('Ana', 1), ('Luna', 3), ('Rosa (editada)', 5)])
        self.assertEqual((self.c.currentData(), self.c.currentText(), self.cambios), (5, 'Rosa (editada)', []))

    def test_si_desaparece_vuelve_al_vacio_y_avisa(self):
        rellenar(self.c, [('Luna', 3), ('Rosa', 5)])
        self.c.setCurrentIndex(2)
        self.cambios.clear()
        rellenar(self.c, [('Luna', 3)])
        self.assertEqual((self.c.currentData(), self.cambios), (None, [0]))

    def test_datos_compuestos_con_clave(self):
        rellenar(self.c, [('Sal', dict(id_insumo=1, precio=Decimal('4'))), ('Sal catálogo', dict(id=1, precio=Decimal('3')))],
                 clave=lambda p: ('i', p['id_insumo']) if 'id_insumo' in p else ('c', p['id']))
        self.c.setCurrentIndex(2)
        rellenar(self.c, [('Sal', dict(id_insumo=1, precio=Decimal('5'))), ('Sal catálogo', dict(id=1, precio=Decimal('3')))],
                 clave=lambda p: ('i', p['id_insumo']) if 'id_insumo' in p else ('c', p['id']))
        self.assertEqual(self.c.currentText(), 'Sal catálogo')


class PantallasDeInsumos(unittest.TestCase):
    def setUp(self):
        silenciar(self)
        self.dao = MagicMock()
        self.producto = dict(id_insumo=1, id_categoria=1, nombre='Sal mineral', categoria='Alimentos', descripcion='', unidad_medida='kg',
                             stock_actual=Decimal('10'), stock_minimo=Decimal('2'), precio_unitario=Decimal('4.25'), activo=1)
        self.otro = dict(self.producto, id_insumo=2, nombre='Jeringa', unidad_medida='und', stock_actual=Decimal('30'))
        self.dao.inventario.return_value = [dict(self.producto), dict(self.otro)]
        self.dao.categorias.return_value = [dict(id_categoria=1, nombre='Alimentos'), dict(id_categoria=2, nombre='Medicamento')]
        self.dao.catalogo.return_value = [dict(id=1, nombre='Ivermectina', unidad_medida='ml', precio_sugerido=Decimal('900'))]
        self.dao.usos.return_value = []
        p = patch('hinord.gui.insumos.RegistroDAO')
        p.start().return_value.listar.return_value = ANIMALES
        self.addCleanup(p.stop)

    def test_inventario_no_borra_el_producto_que_se_escribe(self):
        w = Inventario(self.dao)
        w.nombre.setText('Vitamina AD3'); w.unidad.setText('ml'); w.precio.setValue(12000)
        w.categoria.setCurrentIndex(w.categoria.findData(2))
        w.recargar()                                    # llegó un cambio de la web
        self.assertEqual((w.nombre.text(), w.unidad.text(), w.precio.value(), w.categoria.currentData()), ('Vitamina AD3', 'ml', 12000, 2))
        w.nuevo()
        self.assertEqual((w.nombre.text(), w.categoria.currentIndex()), ('', 0))

    def test_inventario_guardar_deja_el_formulario_listo(self):
        w = Inventario(self.dao)
        w.nombre.setText('Vitamina AD3'); w.unidad.setText('ml'); w.categoria.setCurrentIndex(1)
        w.guardar()
        self.assertEqual((w.nombre.text(), w.id_insumo), ('', None))

    def test_compras_conserva_producto_y_precio_escrito(self):
        w = Compras(self.dao)
        w.producto.setCurrentIndex(3)                   # Catálogo · Ivermectina (id 1, igual que el id del inventario)
        w.precio.setValue(850)
        w.recargar()
        self.assertEqual((w.producto.currentText(), w.precio.value()), ('Catálogo · Ivermectina · ml', 850))

    def test_compras_al_registrar_vuelve_a_seleccione(self):
        w = Compras(self.dao)
        w.producto.setCurrentIndex(1); w.cantidad.setValue(1); w.agregar(); w.guardar()
        self.assertEqual(w.producto.currentIndex(), 0)

    def test_consumos_conserva_lo_elegido_y_muestra_el_stock_nuevo(self):
        w = Consumos(self.dao)
        w.producto.setCurrentIndex(1); w.herramienta.setCurrentIndex(2); w.animal.setCurrentIndex(w.animal.findData(5))
        self.dao.inventario.return_value = [dict(self.producto, stock_actual=Decimal('7')), dict(self.otro)]
        w.recargar()
        self.assertEqual((w.producto.currentData()['id_insumo'], w.herramienta.currentData(), w.animal.currentData()), (1, 2, 5))
        self.assertIn('Disponible: 7 kg', w.detalle.text())

    def test_consumos_al_registrar_no_repite_la_herramienta(self):
        self.dao.consumir.return_value = [1, 2]
        w = Consumos(self.dao)
        w.producto.setCurrentIndex(1); w.herramienta.setCurrentIndex(2); w.cantidad.setValue(1)
        w.guardar()
        self.assertEqual((w.producto.currentIndex(), w.herramienta.currentIndex()), (0, 0))


class OtrasPantallas(unittest.TestCase):
    def setUp(self):
        silenciar(self)

    def test_sanidad_conserva_animal_e_insumo(self):
        with patch('hinord.gui.sanidad.PrevencionDAO') as prev, patch('hinord.gui.sanidad.RegistroDAO') as reg:
            prev.return_value.listar.return_value = []
            prev.return_value.insumos_disponibles.return_value = [dict(id_insumo=7, nombre='Aftobov', unidad_medida='ml', stock_actual=Decimal('10'))]
            reg.return_value.listar.return_value = ANIMALES
            w = Sanidad()
            w.animal.setCurrentIndex(w.animal.findData(5)); w.insumo.setCurrentIndex(1); w.vacuna.setText('Aftosa bivalente')
            prev.return_value.insumos_disponibles.return_value = [dict(id_insumo=7, nombre='Aftobov', unidad_medida='ml', stock_actual=Decimal('8'))]
            w.recargar()
            self.assertEqual((w.animal.currentData(), w.insumo.currentData(), w.vacuna.text()), (5, 7, 'Aftosa bivalente'))
            self.assertIn('disponible 8', w.insumo.currentText())

    def test_venta_conserva_animal_y_resumen(self):
        with patch('hinord.gui.venta_animal.VentaAnimalDAO') as clase:
            dao = clase.return_value
            dao.animales_disponibles.return_value = [dict(idregistro=3, nombre='Luna', IDICA=111, raza='Holstein', clasificacion='Vaca')]
            dao.partos_en_finca.return_value = 2
            dao.listar.return_value = []
            w = VentaAnimal()
            w.animal.setCurrentIndex(1); w.comprador.setText('Pedro')
            w.recargar()
            self.assertEqual((w.animal.currentData(), w.comprador.text()), (3, 'Pedro'))
            self.assertIn('2 parto(s)', w.info.text())
            dao.animales_disponibles.return_value = []      # se vendió desde la web
            w.recargar()
            self.assertEqual((w.animal.currentData(), w.info.text()), (None, ''))

    def test_gestacion_y_parto_conservan_lo_elegido(self):
        nombres = ['RegistroDAO', 'LoteSemenDAO', 'GestacionDAO', 'PartoDAO']
        parches = {n: patch('hinord.gui.reproduccion.' + n) for n in nombres}
        mocks = {n: p.start().return_value for n, p in parches.items()}
        for p in parches.values():
            self.addCleanup(p.stop)
        mocks['RegistroDAO'].listar.return_value = ANIMALES
        mocks['LoteSemenDAO'].obtener_disponibles.return_value = [LoteSemen(id_lote=22, codigo_lote='L-22', nombre_toro='Zeus', dosis_disponibles=4)]
        mocks['GestacionDAO'].obtener_activas.return_value = [Gestacion(id_gestacion=40, nombre_vaca='Luna', fecha_servicio=date(2026, 1, 1))]
        mocks['PartoDAO'].buscar_madre_y_crias.return_value = []
        g = Gestaciones()
        g.tipo.setCurrentIndex(1)
        g.vaca.setCurrentIndex(g.vaca.findData(5)); g.lote.setCurrentIndex(1)
        g.recargar()
        self.assertEqual((g.vaca.currentData(), g.lote.currentData(), g.tipo.currentIndex()), (5, 22, 1))
        mocks['GestacionDAO'].insertar.return_value = 41
        g.guardar()                                       # guardado: el formulario queda listo para otro servicio
        self.assertEqual((g.vaca.currentIndex(), g.lote.currentIndex()), (0, 0))
        p = Partos()
        p.gestacion.setCurrentIndex(1)
        p.recargar()
        self.assertEqual(p.gestacion.currentData(), 40)


if __name__ == '__main__':
    unittest.main()
