"""Equivale a clases/conexion.java: abre la conexión con MariaDB.

Diferencia con Java: allá, si fallaba, imprimía el error y devolvía null. Aquí se lanza la excepción
(pymysql.MySQLError) y quien llama decide qué hacer; los DAO la capturan y registran el error, como hacía Java.
"""
import configparser
from contextlib import contextmanager

import pymysql
from pymysql.cursors import DictCursor

from .config import cargar_config, sync_activo


class ErrorConexion(Exception):
    """No se pudo usar la base de datos (servidor apagado, datos de config.ini errados…). El mensaje dice qué revisar."""


def explicar_error(e: Exception) -> str:
    """Mensaje en español para el usuario a partir de un error al conectar o consultar. Nunca incluye la contraseña."""
    if isinstance(e, configparser.InterpolationError):    # un % suelto, casi siempre en la contraseña
        return ("config.ini tiene un signo % suelto (por ejemplo, en la contraseña). En ese archivo un % se escribe "
                "dos veces: %%.")
    if isinstance(e, configparser.Error):
        return "config.ini tiene un error de formato. Compárelo con config.example.ini."
    if isinstance(e, ValueError):
        return "config.ini tiene un valor inválido (por ejemplo, el puerto debe ser un número). Compárelo con config.example.ini."
    cfg = cargar_config()
    codigo = e.args[0] if isinstance(e, pymysql.MySQLError) and e.args and isinstance(e.args[0], int) else None
    if codigo in (2002, 2003):
        return (f"No se pudo conectar con MariaDB en {cfg['host']}:{cfg['port']}. "
                "Revise que el servidor esté encendido y que host y port de config.ini sean correctos.")
    if codigo in (1044, 1045):
        return "MariaDB rechazó el usuario o la contraseña de la sección [base_datos] de config.ini."
    if codigo == 1049:
        return f"La base de datos «{cfg['database']}» no existe en el servidor. Créela con los scripts SQL (vea el README)."
    if codigo == 1146:
        return "Falta una tabla en la base de datos. Ejecute los scripts SQL en el orden que indica el README."
    if codigo in (2006, 2013):
        return "Se perdió la conexión con MariaDB. Intente de nuevo."
    return "No se pudo consultar la base de datos. Revise que MariaDB esté encendido y los datos de config.ini."


def conectar() -> pymysql.connections.Connection:
    cfg = cargar_config()
    return pymysql.connect(
        host=cfg["host"], port=int(cfg["port"]), user=cfg["user"], password=cfg["password"],
        database=cfg["database"], charset="utf8mb4", cursorclass=DictCursor, autocommit=True,
        # Con sincronización activa el escritorio genera ids IMPARES (la web usa pares) y así nunca chocan.
        init_command="SET SESSION auto_increment_increment=2, auto_increment_offset=1" if sync_activo() else None,
    )


@contextmanager
def transaccion():
    """Todo lo que se haga dentro se guarda junto o no se guarda nada (en Java cada paso se guardaba por separado).

        with transaccion() as cur:
            cur.execute(...)
    """
    con = conectar()
    try:
        con.autocommit(False)
        with con.cursor() as cur:
            yield cur
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
