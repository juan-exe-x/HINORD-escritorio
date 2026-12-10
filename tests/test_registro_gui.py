"""Registro de animales con un DAO simulado: no requiere MariaDB."""
import os
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
import unittest
from datetime import date
from unittest.mock import patch

from PySide6.QtWidgets import QApplication, QComboBox

from hinord.gui.registro_animales import RegistroAnimales
from hinord.gui.reproduccion import elegir
from hinord.modelos.registro import Registro

app = QApplication.instance() or QApplication([])


class DaoFalso:
    def __init__(self, registros):
        self.registros = registros
        self.actualizados = []

    def listar(self, texto='', limite=500):
        return list(self.registros)

    def buscar_idica(self, idica):
        return [r for r in self.registros if r.idica == idica]

    def actualizar(self, idregistro, **datos):
        self.actualizados.append((idregistro, datos))
        return True


def animal(id_, nombre, estado, sexo='HEMBRA', fecnac=date(2019, 3, 10)):
    return Registro(idregistro=id_, nombre=nombre, idica=1000 + id_, fecnac=fecnac, raza='Holstein', sexo=sexo, edad=5,
                    peso=450.0, clasificacion='Vaca', estado_animal=estado)


class Elegir(unittest.TestCase):
    def test_exacto_sin_mayusculas_y_desconocido(self):
        c = QComboBox()
        c.addItems(['Activo', 'Vendido'])
        self.assertEqual(elegir(c, 'Vendido'), 'Vendido')
        self.assertEqual(elegir(c, 'activo'), 'Activo')          # misma opción, sin duplicarla
        self.assertEqual(c.count(), 2)
        self.assertEqual(elegir(c, 'Prestado'), 'Prestado')      # se conserva el valor guardado
        self.assertEqual(c.count(), 3)


class EstadoDelAnimal(unittest.TestCase):
    def setUp(self):
        for nombre in ['info', 'error', 'confirmar']:
            p = patch('hinord.gui.mensajes.' + nombre, return_value=True)
            setattr(self, nombre, p.start())
            self.addCleanup(p.stop)
        self.addCleanup(QApplication.closeAllWindows)

    def test_actualizar_no_cambia_un_estado_fuera_de_la_lista(self):
        dao = DaoFalso([animal(1, 'Luna', 'Activo'), animal(2, 'Rosa', 'Inactivo'), animal(3, 'Nube', 'Prestado')])
        w = RegistroAnimales(dao)
        for fila, esperado in [(0, 'Activo'), (1, 'Inactivo'), (2, 'Prestado')]:
            w.tabla.selectRow(fila)
            self.assertEqual(w.cbo_estado.currentText(), esperado)
            w.actualizar()
            self.assertEqual(dao.actualizados[-1][1]['estado_animal'], esperado)

    def test_sexo_desconocido_obliga_a_elegirlo(self):
        dao = DaoFalso([animal(1, 'Luna', 'Activo', sexo='HEMBRA'), animal(2, 'Sin sexo', 'Activo', sexo='')])
        w = RegistroAnimales(dao)
        w.tabla.selectRow(0)
        w.tabla.selectRow(1)
        self.assertEqual(w.cbo_sexo.currentText(), 'Seleccione')    # no se queda con HEMBRA de la fila anterior
        w.actualizar()
        self.assertEqual(dao.actualizados, [])
        self.error.assert_called()


if __name__ == '__main__':
    unittest.main()
