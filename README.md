# HINORD en Python

Migración por capas del sistema Java (conexión, modelos, reglas, DAO) y, encima, la interfaz de escritorio con PySide6 (Qt).

## Puesta en marcha
    python3 -m venv venv && source venv/bin/activate
    pip install -r requirements.txt
    cp config.example.ini config.ini      # y pon tu clave de MariaDB
    mariadb --default-character-set=utf8mb4 ganadb < database/reproduccion.sql   # una vez, después de schema.sql y datos_demo.sql
    mariadb --default-character-set=utf8mb4 ganadb < database/insumos.sql
    mariadb --default-character-set=utf8mb4 ganadb < database/leche.sql
    mariadb --default-character-set=utf8mb4 ganadb < database/venta_animal.sql    # antes de usar Ventas y Reportes
    mariadb --default-character-set=utf8mb4 ganadb < database/sanidad.sql         # índices de apoyo (se puede repetir)
    python -m unittest -v                 # pruebas (lógica y pantallas, sin abrir ventanas)
    python app.py                         # aplicación de escritorio
    python consola.py                     # menú de consola (alternativa para probar la lógica)

Con los datos de ejemplo cargados, el usuario de prueba es `admin` / `admin123`.

## Equivalencias con el código Java
| Java | Python |
|---|---|
| clases/conexion.java | hinord/conexion.py y hinord/config.py |
| clases/Animal.java | hinord/modelos/animal.py |
| clases/registro.java | hinord/dao/registro_dao.py y hinord/modelos/registro.py |
| dao/AnimalDAO.java | hinord/dao/animal_dao.py |
| consulta de login (fmrLoginnuevo) | hinord/dao/usuario_dao.py y hinord/gui/login.py |
| calcularEdadYClasificacionAutomatica (MDIregistronuevo) | hinord/reglas.py (con pruebas) |
| MDIregistronuevo.java | hinord/gui/registro_animales.py |
| frmnuevomenu.java | hinord/gui/ventana_principal.py |
| TemaGanadero.java | hinord/gui/tema.py |
| clases/Gestacion.java, dao/GestacionDAO.java | hinord/modelos/reproduccion.py, hinord/dao/gestacion_dao.py |
| clases/LoteSemen.java, dao/LoteSemenDAO.java | hinord/dao/lote_semen_dao.py |
| clases/Parto.java, RegistroCria.java, RegistroCriaDAO.java | hinord/dao/parto_dao.py (parto y crías en una sola transacción) |
| HistorialReproductivoDAO/DTO, EstadoReproductivoDTO | hinord/dao/historial_dao.py |
| fecha de parto +283 días, confirmación, tipos de parto | hinord/reglas.py |
| clases/prevenciones.java, interfaz/mdiPrevenciones.java | hinord/dao/prevencion_dao.py, hinord/gui/sanidad.py (intervalos de vacunas en reglas.py) |
| interfaz/mdiVentaAnimal.java | hinord/dao/venta_animal_dao.py, hinord/gui/venta_animal.py |
| PanelDashboard, PanelIngresos, PanelGastos, PanelProduccion, PanelVentas | hinord/dao/reporte_dao.py, hinord/gui/reportes.py |

## Decisiones de la migración (diferencias con Java)
- **Sanidad:** el descuento del insumo al vacunar se hace en Python dentro de la misma transacción. Si tu base original tiene un trigger sobre `prevenciones` que ya descuenta insumos, el sistema se niega a guardar para no descontar dos veces: bórralo con `DROP TRIGGER nombre;` (míralo con `SHOW TRIGGERS LIKE 'prevenciones';`).
- **Venta de animales:** en Java «eliminar» borraba la venta; aquí se **anula** con motivo (tabla `hinord_anulacion_venta_animal`), el animal vuelve a Activo y el historial se conserva. Los reportes ignoran lo anulado.
- **Reportes:** reemplazan los paneles de Swing por un solo módulo con resumen, listados y exportación a CSV (se abre en Excel).

## Pendiente
- Recomendaciones con IA (RecomendacionesIA/GeminiIA): requieren una clave de API que se leerá de la variable de entorno `GEMINI_API_KEY`, nunca del código.
- Una pantalla para crear usuarios y cambiar contraseñas (por ahora se hace en MariaDB; ver abajo).

## Usuarios compartidos con la página web
El programa de escritorio todavía **no** tiene una pantalla de usuarios: solo inicia sesión con los que ya están en la tabla `usuario` (con los datos de ejemplo, `admin` / `admin123`). Para crear uno, genere el hash de su contraseña y péguelo desde el cliente de MariaDB:

    python -c "import getpass; from hinord.seguridad import hashear; print(hashear(getpass.getpass('Contraseña nueva: ')))"
    mariadb -u hinord_user -p ganadb
    MariaDB [ganadb]> INSERT INTO usuario (user, password) VALUES ('ana', 'pegue-aquí-el-hash');

(Escriba el `INSERT` dentro del cliente, como se muestra: el hash lleva signos `$` que la terminal cambiaría si fuera entre comillas dobles en `mariadb -e "..."`.) Para cambiar una contraseña, lo mismo con `UPDATE usuario SET password='...' WHERE user='ana';`.

Las contraseñas se guardan con hash (PBKDF2-SHA256, `hinord/seguridad.py`). Si alguna quedó en texto plano (del sistema Java), se convierte sola en el primer inicio de sesión de ese usuario o en la siguiente sincronización. La tabla `usuario` no viaja con las demás tablas: al sincronizar, el escritorio envía a la web solo el nombre de cada usuario y el hash de su contraseña, nunca la contraseña (`api/sync.php`, acción `usuarios`). Así el mismo usuario y la misma contraseña sirven en los dos lados.

## Pruebas
Primero instale las dependencias de desarrollo (`pip install -r requirements-dev.txt`, agrega pytest). Después, `bash ejecutar_pruebas.sh` crea una copia aislada de la base (`ganadb_test`) y ejecuta todas las pruebas. Las de sincronización necesitan además PHP y `HINORD_SYNC_TEST=1`, `HINORD_TEST_DB_PASSWORD=<clave de hinord_user>`.

## Base de datos y página web
`schema.sql` y `datos_demo.sql` están en el repositorio de la página web (`Pagina-HINORD/database`). Este repositorio contiene solo la aplicación de escritorio.
