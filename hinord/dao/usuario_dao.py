"""Inicio de sesión (equivale a la consulta de fmrLoginnuevo.java).

Las contraseñas se guardan con hash (hinord/seguridad.py). Si en la tabla `usuario` queda alguna en texto plano
(del sistema Java), se convierte a hash en el primer inicio de sesión o al sincronizar con la web.
Ojo: una vez convertida, el programa Java antiguo ya no podrá iniciar sesión con ella.
"""
import configparser
import logging
from contextlib import closing
from typing import Optional

import pymysql

from .. import seguridad
from ..conexion import ErrorConexion, conectar, explicar_error

log = logging.getLogger(__name__)


def migrar_a_hash(con) -> int:
    """Convierte a hash todas las contraseñas que estén en texto plano. Devuelve cuántas cambió."""
    n = 0
    with con.cursor() as cur:
        cur.execute("SELECT idusuario, password FROM usuario")
        for f in cur.fetchall():
            if not seguridad.es_hash(f["password"]):
                cur.execute("UPDATE usuario SET password=%s WHERE idusuario=%s",
                            (seguridad.hashear(str(f["password"])), f["idusuario"]))
                n += 1
    return n


class UsuarioDAO:
    def autenticar(self, usuario: str, password: str) -> Optional[str]:
        """Devuelve el nombre de usuario si las credenciales son correctas; si no, None.

        Si la base de datos no responde lanza ErrorConexion (antes devolvía None y la pantalla decía
        «Usuario o contraseña incorrectos», lo que hacía buscar el problema donde no estaba).
        """
        if not usuario or not password:
            return None
        try:
            con = conectar()
        except (configparser.Error, ValueError) as e:   # config.ini mal escrito: no se registra su contenido
            log.error("config.ini no válido: %s", type(e).__name__)
            raise ErrorConexion(explicar_error(e)) from e
        except pymysql.MySQLError as e:
            log.error("Error al conectar para autenticar: %s", e)
            raise ErrorConexion(explicar_error(e)) from e
        try:
            with closing(con), con.cursor() as cur:
                cur.execute("SELECT idusuario, user, password FROM usuario WHERE user = %s", (usuario,))
                fila = cur.fetchone()
                if fila and seguridad.verificar(password, fila["password"]):
                    if not seguridad.es_hash(fila["password"]):   # primera vez: se guarda ya con hash
                        cur.execute("UPDATE usuario SET password=%s WHERE idusuario=%s",
                                    (seguridad.hashear(password), fila["idusuario"]))
                    return fila["user"]
        except pymysql.MySQLError as e:
            log.error("Error al autenticar: %s", e)
            raise ErrorConexion(explicar_error(e)) from e
        return None
