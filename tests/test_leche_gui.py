import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import unittest
from unittest.mock import MagicMock,patch
from decimal import Decimal
from datetime import date
from PySide6.QtWidgets import QApplication,QWidget
from hinord.gui.leche import Leche,ProduccionDiaria,VentaLeche
from hinord.gui.ventana_principal import VentanaPrincipal
app=QApplication.instance() or QApplication([])

class InterfazLeche(unittest.TestCase):
    def setUp(self):
        self.dao=MagicMock()
        self.dao.vacas.return_value=[dict(idregistro=7,nombre='Luna',IDICA=10000001,raza='Holstein')]
        self.dao.produccion.return_value=[];self.dao.ventas.return_value=[]
        self.dao.estadisticas.return_value=dict(hoy=Decimal(10),semana=Decimal(20),mes=Decimal(30))
        self.dao.calcular_venta.return_value=(dict(litros=Decimal('12.50'),valor=Decimal('25000'),animales=1),[dict(idregistro=7,animal='Luna',idica=10000001,litros=Decimal('12.50'),valor_estimado=Decimal('25000'),porcentaje=Decimal(100))])
        for nombre in ['info','error','confirmar']:
            p=patch('hinord.gui.mensajes.'+nombre,return_value=True);setattr(self,nombre,p.start());self.addCleanup(p.stop)
        self.addCleanup(QApplication.closeAllWindows)
    def test_registro_envia_id_y_turno(self):
        w=ProduccionDiaria(self.dao);w.vaca.setCurrentIndex(1);w.litros.setValue(12.5);w.turno.setCurrentIndex(1);w.guardar()
        a=self.dao.registrar.call_args.args
        self.assertEqual((a[0],a[2],a[3]),(7,'tarde','12.5'))
        self.assertEqual(w.litros.value(),0)
    def test_cero_no_se_envia(self):
        w=ProduccionDiaria(self.dao);w.vaca.setCurrentIndex(1);w.ejecutar(w.guardar)
        self.dao.registrar.assert_not_called();self.error.assert_called_once()
    def test_calculo_de_venta_se_invalida_al_cambiar_precio(self):
        w=VentaLeche(self.dao);w.precio.setValue(2000);w.calcular();self.assertTrue(w.btn_guardar.isEnabled())
        w.precio.setValue(2100);self.assertIsNone(w.calculo);self.assertFalse(w.btn_guardar.isEnabled())
    def test_calculo_invalida_al_cambiar_fecha(self):
        w=VentaLeche(self.dao);w.precio.setValue(2000);w.calcular();w.desde.setDate(w.desde.date().addDays(-1))
        self.assertIsNone(w.calculo)
    def test_guardar_venta_envia_litros_confirmados(self):
        w=VentaLeche(self.dao);w.precio.setValue(2000);w.calcular();w.entidad.setText('Cooperativa');w.guardar()
        self.assertEqual(self.dao.vender.call_args.kwargs['litros_esperados'],Decimal('12.50'))
        self.assertIsNone(w.calculo)
    def test_no_guarda_sin_calculo(self):
        w=VentaLeche(self.dao);w.ejecutar(w.guardar);self.dao.vender.assert_not_called()
    def test_cuatro_pestanas_y_menu_sin_duplicados(self):
        with patch('hinord.gui.leche.LecheDAO',return_value=self.dao),patch('hinord.gui.ventana_principal.RegistroAnimales',QWidget):
            w=VentanaPrincipal('QA');menu=next(a.menu() for a in w.menuBar().actions() if a.text()=='Producción de leche')
            menu.actions()[0].trigger();menu.actions()[0].trigger()
            ventanas=[s for s in w.mdi.subWindowList() if isinstance(s.widget(),Leche)]
            self.assertEqual(len(ventanas),1);self.assertEqual(ventanas[0].widget().tabs.count(),4)
            self.error.assert_not_called()
