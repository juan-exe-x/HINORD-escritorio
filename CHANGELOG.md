# Cambios

## 1.1 — 2026-12-10

Revisión completa del programa de escritorio: errores corregidos, sincronización y pruebas más seguras, instalación verificada desde cero y documentación nueva. Entre paréntesis va el código de cada problema en la lista de la revisión (C = crítico, I = importante, M = menor).

### Al actualizar, tenga en cuenta

- **La sincronización exige `https://`**, salvo si la web está en este mismo equipo. Con una dirección `http://` remota se detiene y avisa qué corregir en `config.ini`.
- **Un animal con historial ya no se puede eliminar.** Cuenta como historial tener vacunaciones, ordeños, consumos, servicios, partos o ventas. Para sacarlo del hato se le cambia el estado a «Inactivo» o «Muerto».
- **Eliminar una vacunación devuelve al inventario lo que había descontado.** El consumo queda anulado, con su motivo.
- **Cada vaca tiene como máximo un servicio abierto**, y solo se sirven hembras activas. Las gestaciones abiertas de vacas vendidas o muertas ya no cuentan como activas.
- **Los cambios que llegan de la web se guardan por lotes completos.** Si una fila no se puede guardar (por ejemplo, un IDICA repetido), no se guarda nada del lote y la barra de estado dice qué fila revisar.
- La primera sincronización después de actualizar sube los cambios que la 1.0 pudo dejar sin enviar.
- Se quitaron métodos que nada usaba: `GestacionDAO.actualizar` y `marcar_parto_registrado`, `PartoDAO.actualizar` y `eliminar`, y `LoteSemenDAO.total_lotes` y `total_dosis`. Los de escritura se saltaban las validaciones.
- Python 3.10 o más nuevo; las dependencias tienen ahora un tope de versión.

### Corregido: críticos

- Las pruebas ya no sincronizan con la página web real. `HINORD_SYNC_DESACTIVADA=1` apaga la sincronización aunque `config.ini` la tenga activa, y una base `*_test` solo se sincroniza con un servidor local. (C1)
- Eliminar un animal borraba en cascada sus vacunaciones y ordeños, y la web se quedaba con datos huérfanos. Ahora se rechaza si el animal tiene historial. (C2)
- Al subir cambios a la web se podía perder alguno hecho al mismo tiempo. Ahora se borran del registro solo los cambios que de verdad se enviaron. (C3)
- Un animal que llegaba de la web con el IDICA de otro animal local sobrescribía a ese otro animal. Ahora cada fila se busca solo por su llave primaria. (C4)

### Corregido: importantes

- Animales: «Actualizar» guardaba el estado o el sexo del animal elegido antes cuando el valor guardado no estaba en la lista (por ejemplo «Inactivo»). (I1)
- Sanidad: editar una vacunación cambiaba la enfermedad o la vía si el texto guardado no coincidía exactamente con la lista. (I2)
- Sincronización: el token y los hashes de las contraseñas podían viajar sin cifrar por `http://`. (I3)
- Exportaciones: un texto que empezara por `=`, `+`, `-` o `@` se convertía en fórmula en Excel y en el CSV. (I4)
- Inicio de sesión: si la base no respondía, decía «Usuario o contraseña incorrectos». Ahora explica qué revisar, sin mostrar la clave de `config.ini`. (I5)
- Cerrar sesión durante un envío lento cerraba el programa de golpe. (I6)
- La recarga automática tras sincronizar borraba el formulario que se estaba llenando. (I7)
- Sanidad: eliminar una vacunación dejaba el inventario descontado. (I8)
- Reproducción: se podían registrar servicios de machos, de vacas vendidas o muertas, o dos servicios abiertos a la vez. (I9)
- Pruebas: pytest no estaba en ninguna lista de dependencias, y `ejecutar_pruebas.sh` copiaba la base antes de fallar por eso. (I10)
- Pruebas de leche: fallaban al repetirlas sobre la misma base. (I11)
- Sincronización: si una fila de un lote fallaba, el lote quedaba guardado a medias. (I12)

### Corregido: menores

- Exportar a un archivo abierto en Excel no hacía nada ni avisaba. (M1)
- Nombre y raza de hasta 60 letras y dosis de hasta 999.999,99, lo que cabe en la base. Los avisos ahora dan el motivo real. (M2)
- `database/sanidad.sql` fallaba si se ejecutaba dos veces. (M3)
- Con el programa abierto pasada la medianoche no se podía elegir la fecha de hoy. (M4)
- No se podían registrar ni actualizar animales nacidos antes de 1990. (M5)
- Un intervalo de sincronización mal escrito (por ejemplo `10s`) cerraba el programa después del inicio de sesión. (M6)
- `LoteSemenDAO.descontar_dosis` descontaba dosis de lotes desactivados. (M7)
- El README decía que había una pantalla de usuarios. Ahora explica cómo crearlos y qué viaja a la web. (M8)

### Instalación, configuración y pruebas

- `requirements.txt` y `requirements-dev.txt` con versión mínima y tope. `app.py` avisa si Python es anterior a 3.10.
- PySide6-Essentials 6.12.1 o más nuevo: con la 6.12.0, Python se caía al terminar las pruebas (Segmentation fault), aunque todas pasaran. Una prueba avisa qué actualizar si el venv no cumple `requirements.txt`.
- `config.example.ini` explica cada opción y las variables de entorno. Una clave con un `%` suelto ahora da un aviso claro: en ese archivo se escribe `%%`.
- Si el servidor de sincronización no responde con JSON, el aviso muestra el comienzo de lo que respondió.
- Las pruebas con el `sync.php` real usan el mismo servidor de MariaDB que `config.ini`, no muestran los avisos de PHP dentro del JSON y solo corren si la base «nube», que vacían, es otra base `*_test` y si `HINORD_WEB_DIR` lleva a la carpeta de la web. Si falta algo, se saltan y dicen qué.
- Verificado desde cero: venv nuevo, base vacía con los scripts en el orden del README, todas las pruebas y el programa abierto con cada pantalla.

### Documentación

- README con una guía de instalación y uso en cinco pasos, y cómo actualizar desde la 1.0.
- [docs/MODULOS.md](docs/MODULOS.md): capas, pantallas, DAO y reglas.
- [docs/MODELO_DATOS.md](docs/MODELO_DATOS.md): diagrama Mermaid de las tablas y sus relaciones.

Lo que quedó pendiente está en la sección «Pendiente» del [README](README.md#pendiente).

## 1.0 — 2026-11-26

Primera versión en Python: migración por capas del sistema Java (conexión, modelos, reglas, DAO e interfaz PySide6) y sincronización con la página web.
