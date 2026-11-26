"""Interfaz de insumos con DAO simulado: no requiere MariaDB."""
import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import unittest
from copy import deepcopy
from decimal import Decimal
from unittest.mock import MagicMock,patch
from PySide6.QtWidgets import QApplication,QWidget
from hinord.gui.insumos import Insumos,Compras,Inventario,Consumos
from hinord.gui.ventana_principal import VentanaPrincipal
app=QApplication.instance() or QApplication([])

class InterfazInsumos(unittest.TestCase):
    def setUp(self):
        self.dao=MagicMock()
        self.producto=dict(id_insumo=1,id_categoria=1,nombre='Sal mineral',categoria='Alimentos',descripcion='',unidad_medida='kg',stock_actual=Decimal('10'),stock_minimo=Decimal('2'),precio_unitario=Decimal('4.25'),activo=1)
        self.dao.inventario.return_value=[dict(self.producto)]
        self.dao.categorias.return_value=[dict(id_categoria=1,nombre='Alimentos')]
        self.dao.catalogo.return_value=[];self.dao.compras.return_value=[];self.dao.usos.return_value=[]
        self.dao.estadisticas.return_value=(dict(hoy=Decimal(0),semana=Decimal(0),mes=Decimal(0)),[])
        self.dao.consumir.return_value=[1]
        for objeto in ['info','error','confirmar']:
            p=patch('hinord.gui.mensajes.'+objeto,return_value=True);setattr(self,objeto,p.start());self.addCleanup(p.stop)
        p=patch('hinord.gui.insumos.RegistroDAO');p.start().return_value.listar.return_value=[];self.addCleanup(p.stop)
        self.addCleanup(QApplication.closeAllWindows)

    def test_compra_redondea_y_guarda_todas_las_lineas(self):
        guardadas=[]
        self.dao.comprar.side_effect=lambda lineas,*args: guardadas.extend(deepcopy(lineas))
        w=Compras(self.dao);w.producto.setCurrentIndex(1);w.cantidad.setValue(2.5);w.agregar()
        self.assertEqual(w.carrito[0]['subtotal'],Decimal('10.63'))
        w.cantidad.setValue(1);w.agregar();w.guardar()
        self.assertEqual(len(guardadas),2)
        self.assertEqual(sum(l['subtotal'] for l in guardadas),Decimal('14.88'))
        self.assertEqual(w.carrito,[])
        self.dao.comprar.assert_called_once()

    def test_carrito_permanece_si_falla_la_transaccion(self):
        w=Compras(self.dao);w.producto.setCurrentIndex(1);w.cantidad.setValue(2);w.agregar()
        self.dao.comprar.side_effect=ValueError('Fallo simulado')
        w.ejecutar(w.guardar)
        self.assertEqual(len(w.carrito),1);self.error.assert_called_once()

    def test_no_admite_cantidad_cero(self):
        w=Compras(self.dao);w.producto.setCurrentIndex(1);w.ejecutar(w.agregar)
        self.assertEqual(w.carrito,[]);self.error.assert_called_once()

    def test_edicion_no_envia_stock(self):
        w=Inventario(self.dao);w.tabla.selectRow(0);w.nombre.setText('Sal editada');w.guardar()
        d=self.dao.guardar_insumo.call_args.args[0]
        self.assertNotIn('stock_actual',d)
        self.assertEqual(self.dao.guardar_insumo.call_args.args[1],1)

    def test_consumo_envia_un_animal_interno_y_herramienta_explicita(self):
        w=Consumos(self.dao);w.producto.setCurrentIndex(1);w.cantidad.setValue(1)
        w.animal.addItem('Luna · 123',7);w.animal.setCurrentIndex(1)
        w.herramienta.addItem('Jeringa',22);w.herramienta.setCurrentIndex(2)
        w.motivo.setText('Aplicación');w.guardar()
        args=self.dao.consumir.call_args.args
        self.assertEqual((args[0],args[3],args[6]),(1,7,22))

    def test_modulo_tiene_cinco_pestanas(self):
        with patch('hinord.gui.insumos.InsumoDAO',return_value=self.dao):
            w=Insumos();self.assertEqual(w.tabs.count(),5)
            for i in range(5):w.tabs.setCurrentIndex(i)
            self.error.assert_not_called()

    def test_menu_insumos_abre_una_sola_ventana(self):
        with patch('hinord.gui.insumos.InsumoDAO',return_value=self.dao),patch('hinord.gui.ventana_principal.RegistroAnimales',QWidget):
            w=VentanaPrincipal('QA')
            menu=next(a.menu() for a in w.menuBar().actions() if a.text()=='Insumos')
            menu.actions()[0].trigger();menu.actions()[0].trigger()
            self.assertEqual(len([s for s in w.mdi.subWindowList() if isinstance(s.widget(),Insumos)]),1)
            self.error.assert_not_called()
