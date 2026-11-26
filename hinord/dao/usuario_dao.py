"""Inicio de sesión (equivale a la consulta de fmrLoginnuevo.java).

Las contraseñas se guardan con hash (hinord/seguridad.py). Si en la tabla `usuario` queda alguna en texto plano
(del sistema Java), se convierte a hash en el primer inicio de sesión o al sincronizar con la web.
Ojo: una vez convertida, el programa Java antiguo ya no podrá iniciar sesión con ella.
"""
import logging
from contextlib import closing
from typing import Optional

import pymysql

from .. import seguridad
from ..conexion import conectar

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
        """Devuelve el nombre de usuario si las credenciales son correctas; si no, None."""
        if not usuario or not password:
            return None
        try:
            with closing(conectar()) as con, con.cursor() as cur:
                cur.execute("SELECT idusuario, user, password FROM usuario WHERE user = %s", (usuario,))
                fila = cur.fetchone()
                if fila and seguridad.verificar(password, fila["password"]):
                    if not seguridad.es_hash(fila["password"]):   # primera vez: se guarda ya con hash
                        cur.execute("UPDATE usuario SET password=%s WHERE idusuario=%s",
                                    (seguridad.hashear(password), fila["idusuario"]))
                    return fila["user"]
        except pymysql.MySQLError as e:
            log.error("Error al autenticar: %s", e)
        return None
