"""Equivale a clases/conexion.java: abre la conexión con MariaDB.

Diferencia con Java: allá, si fallaba, imprimía el error y devolvía null. Aquí se lanza la excepción
(pymysql.MySQLError) y quien llama decide qué hacer; los DAO la capturan y registran el error, como hacía Java.
"""
from contextlib import contextmanager

import pymysql
from pymysql.cursors import DictCursor

from .config import cargar_config, sync_activo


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
