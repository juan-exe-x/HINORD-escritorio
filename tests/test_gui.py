"""Pruebas de la interfaz sin abrir ventanas reales (plataforma 'offscreen'). Necesitan la base con datos de ejemplo."""
import os
import unittest
from datetime import date

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QDate  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from hinord.dao.registro_dao import RegistroDAO  # noqa: E402
from hinord.dao.usuario_dao import UsuarioDAO  # noqa: E402
from hinord.gui import mensajes  # noqa: E402
from hinord.gui.login import LoginDialog  # noqa: E402
from hinord.gui.registro_animales import SIN_FECHA, RegistroAnimales  # noqa: E402

IDICA = 999000777
app = QApplication.instance() or QApplication([])


@unittest.skipUnless(os.environ.get("HINORD_TEST_DB") == "1" and os.environ.get("HINORD_DB_NAME", "").endswith("_test"), "Solo base aislada *_test con HINORD_TEST_DB=1")
class PruebasGui(unittest.TestCase):
    def setUp(self):
        self.avisos = []
        mensajes.info = lambda p, t, x: self.avisos.append(("info", x))
        mensajes.error = lambda p, t, x: self.avisos.append(("error", x))
        mensajes.confirmar = lambda p, t, x: True
        self.dao = RegistroDAO()
        for r in self.dao.buscar_idica(IDICA):
            self.dao.eliminar(r.idregistro)
        self.w = RegistroAnimales()

    def tearDown(self):
        for r in self.dao.buscar_idica(IDICA):
            self.dao.eliminar(r.idregistro)
        self.w.deleteLater()
        app.processEvents()

    def _llenar(self, nombre="Gui Prueba"):
        w = self.w
        w.txt_nombre.setText(nombre)
        w.txt_idica.setText(str(IDICA))
        w.txt_raza.setText("Holstein")
        w.cbo_sexo.setCurrentText("HEMBRA")
        w.dt_fecnac.setDate(QDate(2019, 3, 10))
        w.txt_peso.setText("480.5")

    def test_edad_y_clasificacion_se_calculan_solas(self):
        self._llenar()
        self.assertEqual(self.w.txt_clasificacion.text(), "Vaca")
        self.assertIn("año(s)", self.w.txt_edad.text())
        self.w.cbo_sexo.setCurrentText("MACHO")
        self.assertEqual(self.w.txt_clasificacion.text(), "Toro")

    def test_guardar_exige_campos_y_peso(self):
        self.w.guardar()
        self.assertEqual(self.avisos[-1], ("error", "Por favor complete todos los campos obligatorios."))
        self._llenar()
        self.w.txt_peso.setText("")
        self.w.guardar()
        self.assertEqual(self.avisos[-1], ("error", "El peso debe ser mayor a cero."))

    def test_ciclo_guardar_seleccionar_actualizar_eliminar(self):
        self._llenar()
        self.w.guardar()
        self.assertEqual(self.avisos[-1][0], "info")
        self.assertEqual(len(self.dao.buscar_idica(IDICA)), 1)
        self.assertEqual(self.w.txt_nombre.text(), "")                       # el formulario se limpió

        self.w.txt_buscar.setText(str(IDICA))
        self.w.buscar()
        self.assertEqual(self.w.tabla.rowCount(), 1)
        self.w.tabla.selectRow(0)
        self.assertEqual(self.w.txt_nombre.text(), "Gui Prueba")
        self.assertFalse(self.w.btn_guardar.isEnabled())
        self.assertTrue(self.w.btn_actualizar.isEnabled())

        self.w.txt_nombre.setText("Gui Prueba 2")
        self.w.actualizar()
        self.assertEqual(self.dao.buscar_idica(IDICA)[0].nombre, "Gui Prueba 2")

        self.w.tabla.selectRow(0)
        self.w.eliminar()
        self.assertEqual(self.dao.buscar_idica(IDICA), [])

    def test_idica_repetido_avisa(self):
        self._llenar()
        self.w.guardar()
        self._llenar("Otro")
        self.w.guardar()
        self.assertEqual(self.avisos[-1], ("error", "Revisa que el IDICA no esté repetido."))

    def test_idica_solo_acepta_numeros(self):
        QTest.keyClicks(self.w.txt_idica, "12ab3")                           # tecleando letra por letra
        self.assertEqual(self.w.txt_idica.text(), "123")

    def test_sin_fecha_deja_vacios_edad_y_clasificacion(self):
        self._llenar()
        self.w.dt_fecnac.setDate(SIN_FECHA)
        self.assertEqual((self.w.txt_edad.text(), self.w.txt_clasificacion.text()), ("", ""))


@unittest.skipUnless(os.environ.get("HINORD_TEST_DB") == "1" and os.environ.get("HINORD_DB_NAME", "").endswith("_test"), "Solo base aislada *_test con HINORD_TEST_DB=1")
class PruebasLogin(unittest.TestCase):
    def test_credenciales_de_ejemplo(self):
        self.assertEqual(UsuarioDAO().autenticar("admin", "admin123"), "admin")
        self.assertIsNone(UsuarioDAO().autenticar("admin", "otra"))
        self.assertIsNone(UsuarioDAO().autenticar("", ""))

    def test_dialogo(self):
        d = LoginDialog()
        d.txt_usuario.setText("admin")
        d.txt_password.setText("mala")
        d.ingresar()
        self.assertEqual(d.lbl_error.text(), "Usuario o contraseña incorrectos.")
        self.assertIsNone(d.usuario)
        d.txt_password.setText("admin123")
        d.ingresar()
        self.assertEqual(d.usuario, "admin")


def tearDownModule():
    QApplication.closeAllWindows()
    app.processEvents()


if __name__ == "__main__":
    unittest.main()
