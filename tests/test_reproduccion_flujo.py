"""Recorrido completo de las pantallas contra una base explícita de prueba."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from unittest.mock import patch
from datetime import date
from PySide6.QtWidgets import QApplication
from hinord.gui.reproduccion import LotesSemen, Gestaciones, Partos, HistorialReproductivo
from tests.test_reproduccion import Base, crear_vaca
from hinord.dao.lote_semen_dao import LoteSemenDAO
from hinord.dao.gestacion_dao import GestacionDAO
from hinord.dao.registro_dao import RegistroDAO
app = QApplication.instance() or QApplication([])

class FlujoPantallas(Base):
    def test_lote_inseminacion_confirmacion_parto_historial(self):
        vaca = crear_vaca(100, 'Flujo')
        with patch('hinord.gui.mensajes.info'), patch('hinord.gui.mensajes.error') as error:
            l = LotesSemen()
            l.textos['codigo_lote'].setText('TEST-FLUJO')
            l.dosis.setValue(2)
            l.guardar()
            lote = LoteSemenDAO().buscar_por_codigo('TEST-FLUJO')[0]
            g = Gestaciones()
            g.tipo.setCurrentIndex(1)
            g.vaca.setCurrentIndex(g.vaca.findData(vaca))
            g.lote.setCurrentIndex(g.lote.findData(lote.id_lote))
            g.guardar()
            self.assertEqual(LoteSemenDAO().obtener_por_id(lote.id_lote).dosis_disponibles, 1)
            servicio = GestacionDAO().obtener_por_vaca(vaca)[0]
            fila = next(i for i, f in enumerate(g.filas) if f.id_gestacion == servicio.id_gestacion)
            g.tabla.selectRow(fila)
            g.confirmar()
            p = Partos()
            p.gestacion.setCurrentIndex(p.gestacion.findData(servicio.id_gestacion))
            p.incluir.setChecked(True)
            p.nombre.setText('Cría flujo')
            p.idica.setText('998000101')
            p.raza.setText('Holstein')
            p.peso.setValue(32)
            p.guardar()
            self.assertEqual(GestacionDAO().obtener_por_id(servicio.id_gestacion).estado, 'parto_registrado')
            self.assertEqual(len(RegistroDAO().buscar_idica(998000101)), 1)
            h = HistorialReproductivo()
            h.filtro.setText('998000100')
            h.recargar()
            h.tabla.selectRow(0)
            h.historial()
            self.assertEqual(len(h.filas), 1)
            self.assertEqual(h.filas[0].peso_nacimiento, 32)
            error.assert_not_called()
            for w in [l,g,p,h]: w.deleteLater()
