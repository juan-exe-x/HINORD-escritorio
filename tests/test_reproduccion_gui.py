"""Pruebas de interfaz sin base de datos."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from datetime import date
from unittest.mock import patch
from PySide6.QtCore import QDate, QEvent, QPoint, Qt
from PySide6.QtGui import QFocusEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
from hinord.gui.reproduccion import LotesSemen, Gestaciones, Partos, HistorialReproductivo, fecha
from hinord.gui.ventana_principal import VentanaPrincipal
from hinord.modelos.reproduccion import Gestacion, EstadoReproductivo, FilaHistorial
app = QApplication.instance() or QApplication([])

class FechaDeHoy(unittest.TestCase):
    """Con el programa abierto de un día para otro, los campos de fecha deben dejar elegir el día nuevo."""

    def campo_abierto_ayer(self):
        d = fecha()
        d.setMaximumDate(QDate.currentDate().addDays(-1))          # como quedaba el tope si la pantalla se abrió ayer
        self.addCleanup(d.deleteLater)
        return d

    def test_asignar_la_fecha_de_hoy_no_la_cambia_por_la_de_ayer(self):
        d = self.campo_abierto_ayer()
        d.setDate(QDate.currentDate())
        self.assertEqual(d.date(), QDate.currentDate())

    def test_al_usar_el_campo_el_tope_pasa_a_hoy(self):
        usos = {'mostrar': lambda d: d.show(),
                'enfocar': lambda d: QApplication.sendEvent(d, QFocusEvent(QEvent.Type.FocusIn)),
                'pulsar': lambda d: QTest.mousePress(d, Qt.MouseButton.LeftButton, pos=QPoint(3, 3))}
        for nombre, usar in usos.items():
            with self.subTest(nombre):
                d = self.campo_abierto_ayer()
                usar(d)
                self.assertEqual(d.maximumDate(), QDate.currentDate())

    def test_sigue_sin_dejar_elegir_un_dia_futuro(self):
        d = fecha()
        self.addCleanup(d.deleteLater)
        d.setDate(QDate.currentDate().addDays(1))
        self.assertEqual(d.date(), QDate.currentDate())


class Pantallas(unittest.TestCase):
    def setUp(self):
        self.mocks = {}
        for nombre in ['RegistroDAO','LoteSemenDAO','GestacionDAO','PartoDAO','HistorialDAO']:
            p = patch('hinord.gui.reproduccion.' + nombre)
            self.mocks[nombre] = p.start().return_value
            self.addCleanup(p.stop)
        for nombre in ['info','error']:
            p = patch('hinord.gui.mensajes.' + nombre)
            setattr(self, nombre, p.start())
            self.addCleanup(p.stop)
        for dao, metodos in {'RegistroDAO':['listar'], 'LoteSemenDAO':['obtener_todos','obtener_disponibles'],
                             'GestacionDAO':['obtener_activas'], 'PartoDAO':['buscar_madre_y_crias'],
                             'HistorialDAO':['buscar_estado_actual']}.items():
            for metodo in metodos: getattr(self.mocks[dao], metodo).return_value = []
        self.addCleanup(QApplication.closeAllWindows)

    def test_lote(self):
        w = LotesSemen()
        w.textos['codigo_lote'].setText('LOTE-1')
        w.dosis.setValue(12)
        w.guardar()
        self.assertEqual(self.mocks['LoteSemenDAO'].insertar.call_args.args[0].dosis_disponibles, 12)

    def test_inseminacion(self):
        w = Gestaciones()
        w.tipo.setCurrentIndex(1)
        for c, id in [(w.vaca, 10), (w.lote, 22)]:
            c.addItem('Prueba', id)
            c.setCurrentIndex(1)
        self.mocks['GestacionDAO'].insertar.return_value = 33
        w.guardar()
        g = self.mocks['GestacionDAO'].insertar.call_args.args[0]
        self.assertEqual((g.id_vaca,g.id_lote_semen,g.id_toro,g.id_donante), (10,22,None,None))
        self.assertFalse(w.toro.isEnabled())

    def test_servicio_incompleto(self):
        w = Gestaciones()
        w.ejecutar(w.guardar)
        self.mocks['GestacionDAO'].insertar.assert_not_called()
        self.error.assert_called_once()

    def test_parto_con_cria(self):
        w = Partos()
        w.gestacion.addItem('Prueba', 3)
        w.gestacion.setCurrentIndex(1)
        self.mocks['GestacionDAO'].obtener_por_id.return_value = Gestacion(id_gestacion=3, fecha_servicio=date(2020,1,1))
        self.mocks['PartoDAO'].registrar.return_value = 4
        w.incluir.setChecked(True)
        w.nombre.setText('Cría')
        w.idica.setText('987654')
        w.raza.setText('Holstein')
        w.peso.setValue(35)
        w.guardar()
        args = self.mocks['PartoDAO'].registrar.call_args.args
        self.assertEqual(args[0],3)
        self.assertEqual(args[-1][0].idica,987654)

    def test_historial(self):
        self.mocks['HistorialDAO'].buscar_estado_actual.return_value = [EstadoReproductivo(id_vaca=7, idica='99', nombre='Luna')]
        self.mocks['HistorialDAO'].obtener_historial_por_animal.return_value = [FilaHistorial(id_vaca=7)]
        w = HistorialReproductivo()
        w.tabla.selectRow(0)
        w.historial()
        self.mocks['HistorialDAO'].obtener_historial_por_animal.assert_called_once_with(7)
        self.assertEqual(w.tabla.rowCount(),1)

    def test_menu_sin_duplicados(self):
        with patch('hinord.gui.ventana_principal.RegistroAnimales', QWidget):
            w = VentanaPrincipal('Prueba')
            menu = next(a.menu() for a in w.menuBar().actions() if a.text() == 'Reproducción')
            for a in menu.actions():
                a.trigger()
                a.trigger()
            self.assertEqual(len(w.mdi.subWindowList()),5)
            self.assertEqual({type(s.widget()) for s in w.mdi.subWindowList()}, {QWidget,LotesSemen,Gestaciones,Partos,HistorialReproductivo})
