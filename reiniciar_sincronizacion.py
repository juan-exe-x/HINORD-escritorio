"""Reinicia la sincronización: crea las tablas en la nube y vuelve a subir TODOS los datos locales.
Úsalo si cambiaste de servidor o si la nube quedó vacía. No borra ni modifica tus datos locales."""
from hinord.conexion import conectar
from hinord.sync.agente import Sincronizador

con = conectar()
try:
    with con.cursor() as cur:
        cur.execute("CREATE TABLE IF NOT EXISTS hinord_sync_estado (clave VARCHAR(40) PRIMARY KEY, valor VARCHAR(255) NOT NULL)")
        cur.execute("DELETE FROM hinord_sync_estado WHERE clave IN ('inicial','preparado','push_hasta','pull_hasta')")
    con.commit()
finally:
    con.close()
s = Sincronizador()
print("1/2 Creando tablas en la nube y marcando datos para subir...")
s.reinstalar()
print("2/2 Sincronizando...")
print(s.ciclo())
