# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

HINORD is a cattle-ranch management desktop app (PySide6 + MariaDB), migrated layer by layer from an older Java/Swing system. Code, identifiers, comments and UI text are in Spanish; keep it that way. Docstrings often say which Java class a module replaces (`Equivale a clases/X.java`) and what changed — the README has the full Java → Python mapping table.

## Commands

```bash
python3 -m venv venv && source venv/bin/activate && pip install -r requirements-dev.txt   # app deps + pytest
cp config.example.ini config.ini          # set MariaDB password; config.ini is git-ignored
python app.py                             # desktop app (demo login: admin / admin123)
python consola.py                         # console menu to exercise DAOs without GUI
python sincronizar.py [--reinstalar]      # one sync pass with the web (needs [sincronizacion] in config.ini)
python reiniciar_sincronizacion.py        # re-create cloud tables and re-upload everything
python diagnostico_modulos.py             # smoke-call several DAOs and print OK/ERR
```

The base schema (`schema.sql`, `datos_demo.sql`) lives in the separate web repo (`Pagina-HINORD/database`). This repo's `database/*.sql` are additive migrations applied on top (see README for order).

### Tests
- `pip install -r requirements-dev.txt` first (adds pytest). `bash ejecutar_pruebas.sh` — the full suite. Clones `ganadb` into an isolated `ganadb_test` (uses `sudo` for MariaDB root), then runs pytest with `HINORD_TEST_DB=1 HINORD_DB_NAME=ganadb_test`.
- DB-backed test classes are `skipUnless(HINORD_TEST_DB == "1" and HINORD_DB_NAME endswith "_test")`, so they never touch the real `ganadb`. Without those vars only pure-logic/mocked tests run (`test_reglas`, `test_seguridad`, `test_config`, `test_login`, `test_sync_local`, `test_recarga_gui`, `test_*_gui` with fake DAOs…).
- Tests must never reach the real web: `tests/__init__.py` and `ejecutar_pruebas.sh` set `HINORD_SYNC_DESACTIVADA=1`, and `config.config_sync()` also turns sync off for any `*_test` database unless the sync URL is local. Never run a real `Sincronizador.bajar()/subir()` against a database you care about: use the fakes in `tests/test_sync_local.py`, or a transaction you roll back.
- Single test: `python -m pytest tests/test_reglas.py::NombreClase::test_nombre -v` (or `python -m unittest tests.test_reglas -v`).
- GUI tests set `QT_QPA_PLATFORM=offscreen` and monkeypatch `hinord.gui.mensajes.info/error/confirmar` so dialogs don't block. Any new dialog must go through `mensajes`, not `QMessageBox` directly.
- Sync tests against the web's PHP (`test_sync`) additionally need PHP, `HINORD_SYNC_TEST=1`, `HINORD_TEST_DB_PASSWORD`, `HINORD_WEB_DIR` (the web repo, with `api/sync.php`) and a separate, existing cloud DB `HINORD_SYNC_NUBE` (default `ganadb_synccloud_test`) on the same server as `config.ini`. The test drops every table in that cloud DB, so it only runs when its name ends in `_test` and differs from the local one; if anything is missing, the class is skipped with the reason. The PHP gets the DB and token through env vars, which the web's `includes/db.php` and `api/sync.php` prefer over its `config/config.php`.
- `tests/test_instalacion.py` keeps the docs honest: the README must apply every `database/*.sql`, links between `.md` files must resolve, `docs/MODULOS.md` must name every module and side-menu screen, and `docs/MODELO_DATOS.md` must name every table the code queries and (with a test DB) every foreign key. Update those docs when adding a module, table or script.

## Architecture (layers, bottom-up)

1. **Config / connection** — `hinord/config.py` reads `config.ini` (path override `HINORD_CONFIG`; env vars `HINORD_DB_HOST/_PORT/_NAME/_USER/_PASSWORD`, `HINORD_SYNC_URL/_TOKEN`, `HINORD_WEB_URL` take precedence). `hinord/conexion.py` exposes `conectar()` (PyMySQL, `DictCursor`, autocommit) and the `transaccion()` context manager (commit/rollback). When sync is active, every connection sets `auto_increment_increment=2, offset=1` so desktop ids are odd and web ids are even.
2. **Models** — `hinord/modelos/` plain dataclasses (Animal, Registro, Gestacion, LoteSemen, CriaNueva, FilaHistorial…).
3. **Business rules** — `hinord/reglas.py`: pure functions/constants with no DB or Qt (age & classification, gestation +283 days, vaccine intervals, sale price/yield, allowed enum values) and `ReglaNegocioError`. `hinord/seguridad.py`: PBKDF2-SHA256 password hashing.
4. **DAO** — `hinord/dao/*_dao.py`, one class per domain, raw SQL. Conventions:
   - DB errors (`pymysql.MySQLError`) are caught and logged; methods return `-1`/`False`/`[]`, mirroring Java. Exception: `UsuarioDAO.autenticar` raises `conexion.ErrorConexion` (text from `explicar_error`) so the login can tell "database down" from "wrong password". Rule violations are raised as `ReglaNegocioError` (or `ErrorInsumo` in insumo/leche/venta/sanidad, with shared validators `numero`, `texto`, `fecha_valida`, `errores` in `insumo_dao.py`). Validate lengths/ranges against the column types before writing (e.g. `registro.nombre` VARCHAR(60), `prevenciones.dosis` DECIMAL(8,2)): the server runs in STRICT mode.
   - Animals with history are never deleted (`RegistroDAO.eliminar` refuses): some FKs to `registro` are `ON DELETE CASCADE` and would silently erase vaccinations and milkings.
   - Multi-step writes go in a single `transaccion()` — e.g. `PartoDAO.registrar` inserts the birth, closes the gestation and creates calves atomically; `PrevencionDAO` discounts the supply stock in the same transaction as the vaccination (and refuses if a legacy DB trigger on `prevenciones` would double-discount).
   - `dao/esquema.py` `asegurar()` lazily creates Python-only auxiliary tables (e.g. `hinord_anulacion_venta_animal`; sales are annulled, never deleted).
   - Aggregators compose other DAOs: `DashboardDAO` → `ReporteDAO` + `PrevencionDAO`.
5. **GUI** — `hinord/gui/`. `app.py` loops `LoginDialog` → `VentanaPrincipal` (re-shows login on logout). `VentanaPrincipal` is a sidebar + `QMdiArea`; each module is a subwindow widget. Screens import DAOs and `reglas` directly (no service layer). Shared building blocks are borrowed across modules: `reproduccion.py` defines `Pantalla` (title + splitter form/table base), `combo`, `fecha` (a `FechaHastaHoy` whose max date stays at today), `elegir`, `rellenar` (refill a combo keeping the user's selection), `ESTILO_REPRODUCCION`; `insumos.py` defines `Pagina`, `selector`, `dinero` reused by `leche.py`; `tema.py` holds global QSS and table styling; `graficos.py` custom-painted charts for `dashboard.py`. Screens that implement `recargar` + `ejecutar` get refreshed by the main window after sync downloads changes — `recargar` must refill lists without clearing a form the user is filling. Export: `exportar_excel.py` (openpyxl, dashboard) and CSV in `reporte_dao.py`; user text goes through `seguridad.texto_para_hoja` / forced string cells so it is never read as a formula.
6. **Sync** — `hinord/sync/`. `agente.Sincronizador.ciclo()` = initialize if needed → `subir` → `bajar` → `subir_usuarios`. Each DB has a `hinord_cambios` change-log table filled by triggers; changes are POSTed as JSON to the web's `api/sync.php` with `X-Hinord-Token` (https only, unless the server is local). Applied remote changes set `@hinord_sync` so triggers don't echo them. Last write wins for the same primary key; each downloaded batch is applied in one transaction (all or nothing, `ErrorAplicar` names the row) and rows are upserted by primary key (SELECT … FOR UPDATE, then UPDATE or INSERT — never `ON DUPLICATE KEY UPDATE`, which would merge into another row through a unique key such as `IDICA`). `usuario`/`usuarios_web` are excluded from row sync; only user names and password hashes are pushed via the `usuarios` action. `hilo.HiloSync` (QThread) runs cycles every `intervalo` seconds, emits `estado` (status bar) and `cambios_bajados`, and stops between batches when asked (`parar`), so logout never waits for a slow upload. `anti_bot.py` solves a free-hosting AES cookie challenge in pure Python. After adding new tables, run `python sincronizar.py --reinstalar`.

See `GUIA_SINCRONIZACION.md` for server deployment and sync rules, `docs/MODULOS.md` for each screen/DAO/rule, `docs/MODELO_DATOS.md` for the tables and foreign keys (Mermaid diagram), and `CHANGELOG.md` for what changed in each version.
