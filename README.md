# HINORD en Python

Programa de escritorio para la gestión de una finca ganadera: animales, reproducción, insumos, leche, sanidad, ventas y reportes. Usa PySide6 (Qt) y MariaDB. Es la migración por capas del sistema hecho en Java y puede sincronizarse con la página web de HINORD.

Versión 1.1. Qué cambió: [CHANGELOG.md](CHANGELOG.md).

## Instalación y uso en cinco pasos

Necesita:
- **Python 3.10 o más nuevo** (probado con 3.14). Si es más viejo, `app.py` lo dice al arrancar.
- **MariaDB encendido** (probado con la versión 13.0). En Mac con Homebrew: `brew services start mariadb`. En Linux: `sudo systemctl start mariadb`.
- **El repositorio de la página web** (`Pagina-HINORD`): ahí están `schema.sql` y `datos_demo.sql`.

Los comandos son para Mac y Linux. En Windows, use el «Símbolo del sistema» (cmd), porque PowerShell no acepta `<`. Además, cambie `sudo mariadb` por `mariadb -u root -p`, `source venv/bin/activate` por `venv\Scripts\activate` y `cp` por `copy`.

### 1. Crear la base de datos

> ⚠️ `schema.sql` **borra y vuelve a crear** todas las tablas de `ganadb`. Úselo solo en una instalación nueva. Para pasar de la versión 1.0 a la 1.1 vea [Actualizar desde la versión 1.0](#actualizar-desde-la-versión-10).

Desde la carpeta de la página web, cree las tablas y cargue los datos de ejemplo:

    cd ruta/de/Pagina-HINORD
    sudo mariadb --default-character-set=utf8mb4 < database/schema.sql
    sudo mariadb --default-character-set=utf8mb4 < database/datos_demo.sql

`datos_demo.sql` trae animales de ejemplo y el usuario `admin` / `admin123`. Sin él no hay ningún usuario para entrar al programa: habría que crearlo como dice [Usuarios](#usuarios-compartidos-con-la-página-web).

Cree el usuario de MariaDB con el que entra el programa. Ponga su propia clave y escriba las órdenes dentro del cliente, así la clave no queda en el historial de la terminal:

    sudo mariadb
    MariaDB [(none)]> CREATE USER IF NOT EXISTS 'hinord_user'@'localhost' IDENTIFIED BY 'escriba-aquí-una-clave';
    MariaDB [(none)]> GRANT ALL PRIVILEGES ON ganadb.* TO 'hinord_user'@'localhost';
    MariaDB [(none)]> exit

Después, desde la carpeta de este programa, aplique sus scripts en este orden:

    cd ruta/de/hinord_py
    sudo mariadb --default-character-set=utf8mb4 ganadb < database/reproduccion.sql
    sudo mariadb --default-character-set=utf8mb4 ganadb < database/insumos.sql
    sudo mariadb --default-character-set=utf8mb4 ganadb < database/leche.sql
    sudo mariadb --default-character-set=utf8mb4 ganadb < database/venta_animal.sql
    sudo mariadb --default-character-set=utf8mb4 ganadb < database/sanidad.sql

Estos cinco scripts se pueden repetir: no borran nada ni duplican datos.

### 2. Instalar el programa

    python3 -m venv venv
    source venv/bin/activate
    pip install -r requirements.txt

### 3. Configurar

    cp config.example.ini config.ini

Abra `config.ini` y escriba en `password` la clave de `hinord_user`; si la clave tiene un `%`, escríbalo dos veces (`%%`). Lo demás ya sirve para un MariaDB en este mismo equipo. La sincronización con la web viene apagada; para activarla, vea [GUIA_SINCRONIZACION.md](GUIA_SINCRONIZACION.md). Cada opción está explicada dentro de [config.example.ini](config.example.ini). `config.ini` no se sube al repositorio.

### 4. Abrir y usar

    python app.py

Entre con `admin` / `admin123` y cambie esa contraseña antes de cargar datos reales (vea [Usuarios](#usuarios-compartidos-con-la-página-web)). Un orden práctico para empezar:

1. **Animales:** registre el hato. La edad y la clasificación se calculan solas.
2. **Insumos:** categorías, productos y compras, para que haya stock.
3. **Reproducción:** lotes de semen, servicios, confirmaciones y partos. Las crías quedan registradas como animales nuevos.
4. **Producción de leche**, **Sanidad** y **Venta de animales** en el día a día.
5. **Dashboard** y **Reportes** para ver los resultados y exportarlos a Excel o CSV.

Ventas, ordeños y consumos no se borran: se **anulan** con un motivo y quedan en el historial. Un animal con historial tampoco se elimina; se le cambia el estado. Qué hace cada pantalla: [docs/MODULOS.md](docs/MODULOS.md).

### 5. Comprobar la instalación

    pip install -r requirements-dev.txt
    bash ejecutar_pruebas.sh

`ejecutar_pruebas.sh` copia `ganadb` en una base aparte (`ganadb_test`) y corre todas las pruebas contra esa copia. El resultado queda en `resultado_pruebas.txt`. Nunca toca `ganadb` ni sincroniza con la web. Usa `sudo` para copiar la base, así que pide la contraseña del equipo. Sin base de datos (por ejemplo, en Windows), `python -m pytest tests` corre solo las pruebas que no la necesitan.

## Actualizar desde la versión 1.0

1. Traiga la versión nueva (`git pull`). Con el venv activado, ejecute `pip install -r requirements.txt`.
2. Vuelva a aplicar los cinco scripts de `database/` del paso 1, pero **no** `schema.sql`. No tocan sus datos.
3. `config.ini` sigue sirviendo. Si sincroniza con una web que no está en este equipo, la URL debe empezar por `https://`. Con `http://`, la sincronización se detiene y avisa qué corregir.
4. La primera sincronización sube los cambios que la versión 1.0 pudo dejar sin enviar.

## Documentación

- [CHANGELOG.md](CHANGELOG.md): qué se corrigió en cada versión.
- [docs/MODULOS.md](docs/MODULOS.md): capas, pantallas, DAO y reglas de negocio.
- [docs/MODELO_DATOS.md](docs/MODELO_DATOS.md): tablas y relaciones, con diagrama.
- [GUIA_SINCRONIZACION.md](GUIA_SINCRONIZACION.md): montar la web y sincronizar.
- [config.example.ini](config.example.ini): todas las opciones de configuración.

## Usuarios compartidos con la página web
El programa de escritorio todavía **no** tiene una pantalla de usuarios: solo inicia sesión con los que ya están en la tabla `usuario` (con los datos de ejemplo, `admin` / `admin123`). Para crear uno, genere el hash de su contraseña y péguelo desde el cliente de MariaDB:

    python -c "import getpass; from hinord.seguridad import hashear; print(hashear(getpass.getpass('Contraseña nueva: ')))"
    mariadb -u hinord_user -p ganadb
    MariaDB [ganadb]> INSERT INTO usuario (user, password) VALUES ('ana', 'pegue-aquí-el-hash');

(Escriba el `INSERT` dentro del cliente, como se muestra: el hash lleva signos `$` que la terminal cambiaría si fuera entre comillas dobles en `mariadb -e "..."`.) Para cambiar una contraseña, por ejemplo la de `admin`, lo mismo con `UPDATE usuario SET password='...' WHERE user='admin';`.

Las contraseñas se guardan con hash (PBKDF2-SHA256, `hinord/seguridad.py`). Si alguna quedó en texto plano (del sistema Java), se convierte sola en el primer inicio de sesión de ese usuario o en la siguiente sincronización. La tabla `usuario` no viaja con las demás tablas: al sincronizar, el escritorio envía a la web solo el nombre de cada usuario y el hash de su contraseña, nunca la contraseña (`api/sync.php`, acción `usuarios`). Así el mismo usuario y la misma contraseña sirven en los dos lados.

## Pruebas
- `bash ejecutar_pruebas.sh` (Mac y Linux) corre todo contra la copia `ganadb_test`, como en el paso 5.
- Una sola prueba: `python -m pytest tests/test_reglas.py -v`. Sin las variables de abajo, se saltan las que necesitan base de datos.
- Las pruebas con base de datos solo corren con `HINORD_TEST_DB=1` y una base cuyo nombre termine en `_test` (`HINORD_DB_NAME=ganadb_test`), así nunca usan `ganadb`. Tampoco sincronizan con la web: `tests/__init__.py` y el script fijan `HINORD_SYNC_DESACTIVADA=1`.
- Las pruebas de sincronización contra el `sync.php` real (`tests/test_sync.py`) necesitan, además, `php` y la carpeta de la página web en `HINORD_WEB_DIR`; si falta algo, se saltan y dicen qué. También necesitan otra base vacía que hace de «nube»: `HINORD_SYNC_NUBE`, por defecto `ganadb_synccloud_test`. **La prueba borra todas las tablas de esa base.** Por eso solo corre si su nombre termina en `_test` y es distinta de la local. Usan el mismo servidor de MariaDB que `config.ini`:

      sudo mariadb -e "CREATE DATABASE IF NOT EXISTS ganadb_synccloud_test CHARACTER SET utf8mb4; GRANT ALL ON ganadb_synccloud_test.* TO 'hinord_user'@'localhost';"
      export HINORD_SYNC_TEST=1 HINORD_WEB_DIR=ruta/de/Pagina-HINORD HINORD_TEST_DB_PASSWORD='clave de hinord_user'
      bash ejecutar_pruebas.sh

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
- **Animales:** no se elimina un animal que tenga historial (vacunaciones, ordeños, servicios, ventas…), porque la base borraría en cascada sus vacunaciones y ordeños. Se le cambia el estado a «Inactivo» o «Muerto».
- **Sanidad:** el descuento del insumo al vacunar se hace en Python dentro de la misma transacción, y al eliminar la vacunación ese consumo se anula y el stock vuelve. Si su base original tiene un trigger sobre `prevenciones` que ya descuenta insumos, el sistema se niega a guardar para no descontar dos veces: bórrelo con `DROP TRIGGER nombre;` (búsquelo con `SHOW TRIGGERS LIKE 'prevenciones';`).
- **Venta de animales:** en Java «eliminar» borraba la venta; aquí se **anula** con motivo (tabla `hinord_anulacion_venta_animal`), el animal vuelve a Activo y el historial se conserva. Los reportes ignoran lo anulado.
- **Reportes:** reemplazan los paneles de Swing por un solo módulo con resumen, listados y exportación a CSV (se abre en Excel).

## Pendiente
- Recomendaciones con IA (RecomendacionesIA/GeminiIA): requieren una clave de API que se leerá de la variable de entorno `GEMINI_API_KEY`, nunca del código.
- Una pantalla para crear usuarios y cambiar contraseñas (por ahora se hace en MariaDB; ver arriba).
- Opcional, en la base: cambiar a `RESTRICT` las llaves `prevenciones.idregistro` y `produccion_leche.idregistro`, que hoy borran en cascada. El programa ya no elimina animales con historial, así que no es urgente.
- Mostrar en el Dashboard los lotes de semen con pocas dosis: `LoteSemenDAO.stock_bajo()` ya los cuenta.
- En la página web (otro repositorio): `api/sync.php` recibe los cambios con `INSERT … ON DUPLICATE KEY UPDATE`, que puede sobrescribir otra fila por un dato único como el IDICA (el escritorio ya no lo hace). `includes/db.php` usa una constante que PHP 8.5 marca como obsoleta, y si el servidor muestra los avisos, ese texto rompe la respuesta de la sincronización. Los borrados en cascada de la web no quedan registrados por los triggers, así que no llegan al escritorio.

## Base de datos y página web
`schema.sql` y `datos_demo.sql` están en el repositorio de la página web (`Pagina-HINORD/database`). Este repositorio contiene la aplicación de escritorio y, en `database/`, los scripts que se aplican encima (paso 1). Las tablas y sus relaciones están en [docs/MODELO_DATOS.md](docs/MODELO_DATOS.md).
