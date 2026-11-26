"""Crea, si faltan, las tablas auxiliares de HINORD Python, para que no dependan de acordarse de correr un script SQL."""
from contextlib import closing
import pymysql
from ..conexion import conectar

_LISTO = set()
_TABLAS = {
    'venta_animal': """CREATE TABLE IF NOT EXISTS hinord_anulacion_venta_animal (
 id_venta INT NOT NULL PRIMARY KEY,
 motivo VARCHAR(200) NOT NULL,
 fecha_anulacion TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
 CONSTRAINT fk_hinord_anula_venta_animal FOREIGN KEY (id_venta) REFERENCES venta_animal(id_venta)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
}


def asegurar(nombre='venta_animal'):
    """Una sola vez por ejecución. Si no hay permisos o falta la tabla base, no interrumpe: la consulta mostrará el error real."""
    if nombre in _LISTO:
        return
    try:
        with closing(conectar()) as con, con.cursor() as cur:
            cur.execute(_TABLAS[nombre])
        _LISTO.add(nombre)
    except pymysql.MySQLError:
        pass
