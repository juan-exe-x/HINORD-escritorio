"""Pruebas de la interfaz sin abrir ventanas reales (plataforma 'offscreen'). Necesitan la base con datos de ejemplo."""
import os
import unittest
from datetime import date
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QDate, QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from hinord.dao.registro_dao import RegistroDAO  # noqa: E402
from hinord.dao.usuario_dao import UsuarioDAO  # noqa: E402
from hinord.gui import mensajes  # noqa: E402
from hinord.gui.login import LoginDialog  # noqa: E402
from hinord.gui.registro_animales import SIN_FECHA, RegistroAnimales  # noqa: E402
from hinord.modelos.registro import Registro  # noqa: E402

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
        self.assertEqual(self.avisos[-1], ("error", f"El IDICA {IDICA} ya pertenece a Gui Prueba. Cada animal debe tener un IDICA distinto."))
        self.assertEqual([r.nombre for r in self.dao.buscar_idica(IDICA)], ["Gui Prueba"])

    def test_actualizar_con_el_idica_de_otro_animal_lo_nombra(self):
        otro = next(r for r in self.dao.listar() if r.idica != IDICA)
        self._llenar()
        self.w.guardar()
        self.w.txt_buscar.setText(str(IDICA))
        self.w.buscar()
        self.w.tabla.selectRow(0)
        self.w.actualizar()                                                   # sin cambios: MariaDB no cambia ninguna fila
        self.assertEqual(self.avisos[-1][0], "error")
        self.assertIn("No se guardó ningún cambio", self.avisos[-1][1])
        self.w.txt_idica.setText(str(otro.idica))
        self.w.actualizar()
        self.assertEqual(self.avisos[-1], ("error", f"El IDICA {otro.idica} ya pertenece a {otro.nombre}. Cada animal debe tener un IDICA distinto."))
        self.assertEqual(len(self.dao.buscar_idica(IDICA)), 1)                 # el animal conserva su IDICA

    def test_idica_solo_acepta_numeros(self):
        QTest.keyClicks(self.w.txt_idica, "12ab3")                           # tecleando letra por letra
        self.assertEqual(self.w.txt_idica.text(), "123")

    def test_sin_fecha_deja_vacios_edad_y_clasificacion(self):
        self._llenar()
        self.w.dt_fecnac.setDate(SIN_FECHA)
        self.assertEqual((self.w.txt_edad.text(), self.w.txt_clasificacion.text()), ("", ""))


class FalsoRegistroDAO:
    """RegistroDAO sin base de datos en el que guardar y actualizar fallan (como cuando MariaDB rechaza el cambio)."""

    def __init__(self, animales):
        self.animales = list(animales)
        self.enviados = []

    def listar(self, texto=""):
        return list(self.animales)

    def buscar_idica(self, idica):
        return [a for a in self.animales if a.idica == idica]

    def guardar(self, **datos):
        self.enviados.append(datos)
        return -1

    def actualizar(self, idregistro, **datos):
        self.enviados.append(datos)
        return False


class PantallaSinBase(unittest.TestCase):
    """Pantalla de animales con un DAO falso, sin base de datos."""

    def setUp(self):
        self.avisos = []
        for tipo in ("info", "error"):
            p = patch(f"hinord.gui.mensajes.{tipo}", side_effect=lambda padre, titulo, texto, tipo=tipo: self.avisos.append((tipo, texto)))
            p.start()
            self.addCleanup(p.stop)
        hato = [Registro(idregistro=1, nombre="Luna", idica=100000001, fecnac=date(2019, 3, 10), raza="Holstein", sexo="HEMBRA",
                         edad=7, peso=520.0, clasificacion="Vaca", estado_animal="Activo"),
                Registro(idregistro=3, nombre="Mora", idica=100000003, fecnac=date(2020, 1, 5), raza="Normando", sexo="HEMBRA",
                         edad=6, peso=480.0, clasificacion="Vaca", estado_animal="Activo")]
        self.w = RegistroAnimales(FalsoRegistroDAO(hato))
        self.addCleanup(self.w.deleteLater)

    def _llenar(self, idica):
        self.w.txt_nombre.setText("Nueva")
        self.w.txt_idica.setText(str(idica))
        self.w.txt_raza.setText("Holstein")
        self.w.cbo_sexo.setCurrentText("HEMBRA")
        self.w.dt_fecnac.setDate(QDate(2021, 6, 1))
        self.w.txt_peso.setText("400")

    def test_nacido_hoy_se_puede_registrar_aunque_la_pantalla_se_abriera_ayer(self):
        self.w.dt_fecnac.setMaximumDate(QDate.currentDate().addDays(-1))     # el tope que quedaba al pasar la medianoche
        self.w.cbo_sexo.setCurrentText("HEMBRA")
        self.w.dt_fecnac.setDate(QDate.currentDate())
        self.assertEqual(self.w.dt_fecnac.date(), QDate.currentDate())
        self.assertEqual(self.avisos, [])

    def test_animal_nacido_antes_de_1990_conserva_su_fecha(self):
        # Antes la fecha mínima (la que significa «sin fecha») era 1990-01-01: este animal salía sin fecha y al
        # actualizarlo pedía completar los campos obligatorios.
        abuela = Registro(idregistro=5, nombre="Abuela", idica=100000005, fecnac=date(1988, 4, 2), raza="Criollo",
                          sexo="HEMBRA", edad=38, peso=430.0, clasificacion="Vaca", estado_animal="Activo")
        self.w.dao.animales.append(abuela)
        self.w.cargar_tabla()
        self.w.tabla.selectRow(2)
        self.assertEqual(self.w.dt_fecnac.date(), QDate(1988, 4, 2))
        self.w.actualizar()
        self.assertEqual(self.w.dao.enviados[-1]["fecnac"], date(1988, 4, 2))
        self.assertNotIn(("error", "Por favor complete todos los campos obligatorios."), self.avisos)

    def test_sin_fecha_el_calendario_abre_en_el_mes_actual(self):
        d = self.w.dt_fecnac                                                  # vacío: «Seleccione la fecha»
        d.resize(220, 32)
        QTest.mousePress(d, Qt.MouseButton.LeftButton, pos=QPoint(d.width() - 6, d.height() // 2))   # la flecha
        hoy, calendario = QDate.currentDate(), d.calendarWidget()
        self.addCleanup(calendario.parentWidget().hide)
        self.assertTrue(calendario.parentWidget().isVisible())
        self.assertEqual((calendario.yearShown(), calendario.monthShown()), (hoy.year(), hoy.month()))
        self.assertEqual(d.date(), SIN_FECHA)                                 # abrir el calendario no elige ninguna fecha

    def test_nombre_y_raza_no_pasan_de_lo_que_cabe_en_la_base(self):
        for campo in (self.w.txt_nombre, self.w.txt_raza):
            QTest.keyClicks(campo, "x" * 70)
            self.assertEqual(len(campo.text()), 60)

    def test_guardar_con_un_idica_ajeno_nombra_al_animal_que_lo_tiene(self):
        self._llenar(100000001)
        self.w.guardar()
        self.assertEqual(self.avisos, [("error", "El IDICA 100000001 ya pertenece a Luna. Cada animal debe tener un IDICA distinto.")])

    def test_si_falla_por_otro_motivo_no_culpa_al_idica(self):
        self._llenar(555)
        self.w.guardar()
        self.assertEqual(self.avisos, [("error", "No se pudo guardar el animal. Revisa la conexión con la base de datos e inténtalo de nuevo.")])

    def test_actualizar_distingue_su_propio_idica_del_de_otro_animal(self):
        self.w.tabla.selectRow(0)                                             # Luna, con su propio IDICA
        self.w.actualizar()
        self.assertEqual(self.avisos[-1], ("error", "No se guardó ningún cambio: los datos son iguales a los que ya estaban "
                                                    "o la base de datos no respondió."))
        self.w.txt_idica.setText("100000003")
        self.w.actualizar()
        self.assertEqual(self.avisos[-1], ("error", "El IDICA 100000003 ya pertenece a Mora. Cada animal debe tener un IDICA distinto."))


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
