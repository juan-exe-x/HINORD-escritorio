"""Inicio de sesión sin base de datos: si MariaDB no responde, la pantalla no debe decir «contraseña incorrecta»."""
import configparser
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pymysql  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from hinord.conexion import ErrorConexion, explicar_error  # noqa: E402
from hinord.dao.usuario_dao import UsuarioDAO  # noqa: E402
from hinord.gui.login import LoginDialog  # noqa: E402

app = QApplication.instance() or QApplication([])
SIN_SERVIDOR = pymysql.err.OperationalError(2003, "Can't connect to MySQL server on '127.0.0.1' ([Errno 61] Connection refused)")


class DaoFalso:
    def __init__(self, respuesta):
        self.respuesta = respuesta

    def autenticar(self, usuario, password):
        if isinstance(self.respuesta, Exception):
            raise self.respuesta
        return self.respuesta


class Autenticar(unittest.TestCase):
    def test_sin_servidor_lanza_error_de_conexion(self):
        with patch("hinord.dao.usuario_dao.conectar", side_effect=SIN_SERVIDOR):
            with self.assertRaises(ErrorConexion) as ctx:
                UsuarioDAO().autenticar("admin", "admin123")
        self.assertIn("No se pudo conectar con MariaDB", str(ctx.exception))

    def test_config_mal_escrito_lanza_error_de_conexion(self):
        for error in (configparser.MissingSectionHeaderError("config.ini", 1, "x"), ValueError("invalid literal for int()")):
            with patch("hinord.dao.usuario_dao.conectar", side_effect=error), self.assertRaises(ErrorConexion) as ctx:
                UsuarioDAO().autenticar("admin", "admin123")
            self.assertIn("config.ini", str(ctx.exception))

    def test_un_porcentaje_en_la_clave_se_explica_sin_mostrarla(self):
        # configparser trata % como especial: «ab%cd» no se puede leer y hay que escribir «ab%%cd».
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "config.ini"
            ruta.write_text("[base_datos]\nport = 1\npassword = sec%reta\n", encoding="utf-8")
            with patch.dict(os.environ, {"HINORD_CONFIG": str(ruta)}), self.assertLogs("hinord.dao.usuario_dao") as registro:
                with self.assertRaises(ErrorConexion) as ctx:
                    UsuarioDAO().autenticar("admin", "admin123")
        self.assertIn("%%", str(ctx.exception))
        for texto in [str(ctx.exception), *registro.output]:
            self.assertNotIn("reta", texto)                                   # ni un pedazo de la contraseña

    def test_campos_vacios_no_consultan(self):
        with patch("hinord.dao.usuario_dao.conectar", side_effect=AssertionError("no debía conectarse")):
            self.assertIsNone(UsuarioDAO().autenticar("", "x"))
            self.assertIsNone(UsuarioDAO().autenticar("admin", ""))

    def test_mensajes_segun_el_error(self):
        casos = {1045: "rechazó el usuario o la contraseña", 1049: "no existe", 1146: "Falta una tabla", 2013: "Se perdió la conexión",
                 1064: "No se pudo consultar la base de datos"}
        for codigo, texto in casos.items():
            self.assertIn(texto, explicar_error(pymysql.err.OperationalError(codigo, "detalle")), codigo)


class Dialogo(unittest.TestCase):
    def test_sin_conexion_avisa_y_conserva_la_contrasena(self):
        d = LoginDialog(DaoFalso(ErrorConexion("No se pudo conectar con MariaDB en 127.0.0.1:3306.")))
        d.txt_usuario.setText("admin")
        d.txt_password.setText("admin123")
        d.ingresar()
        self.assertEqual(d.lbl_error.text(), "No se pudo conectar con MariaDB en 127.0.0.1:3306.")
        self.assertNotIn("incorrect", d.lbl_error.text())
        self.assertEqual(d.txt_password.text(), "admin123")
        self.assertIsNone(d.usuario)

    def test_credenciales_malas(self):
        d = LoginDialog(DaoFalso(None))
        d.txt_usuario.setText("admin")
        d.txt_password.setText("mala")
        d.ingresar()
        self.assertEqual(d.lbl_error.text(), "Usuario o contraseña incorrectos.")
        self.assertEqual(d.txt_password.text(), "")

    def test_credenciales_buenas(self):
        d = LoginDialog(DaoFalso("admin"))
        d.txt_usuario.setText("admin")
        d.txt_password.setText("admin123")
        d.ingresar()
        self.assertEqual(d.usuario, "admin")


def tearDownModule():
    QApplication.closeAllWindows()
    app.processEvents()


if __name__ == "__main__":
    unittest.main()
