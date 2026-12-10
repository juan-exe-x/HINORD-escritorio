#!/bin/bash
# Crea una copia aislada de la base (ganadb_test) y ejecuta TODAS las pruebas contra ella.
# No toca ganadb. Usa sudo porque root de MariaDB entra por permisos del sistema (te pide la contraseña de tu Mac).
cd "$(dirname "$0")" || exit 1
# Antes de pedir sudo, revisar que el entorno esté listo (así no se copia la base para nada).
if [ ! -f venv/bin/activate ]; then
    echo "No existe venv/. Créelo con:"
    echo "  python3 -m venv venv && source venv/bin/activate && pip install -r requirements-dev.txt"
    exit 1
fi
source venv/bin/activate
if ! python -c "import pytest" 2>/dev/null; then
    echo "Falta pytest en venv/. Instálelo con:  source venv/bin/activate && pip install -r requirements-dev.txt"
    exit 1
fi
sudo -v || exit 1
MYSQL=$(command -v mysql || command -v mariadb)
DUMP=$(command -v mysqldump || command -v mariadb-dump)
sudo "$MYSQL" -u root -e "DROP DATABASE IF EXISTS ganadb_test; CREATE DATABASE ganadb_test CHARACTER SET utf8mb4;" || exit 1
sudo "$DUMP" -u root --routines --triggers ganadb | sudo "$MYSQL" -u root ganadb_test || exit 1
sudo "$MYSQL" -u root -N -e "SELECT CONCAT('GRANT ALL ON ganadb_test.* TO ''',user,'''@''',host,''';') FROM mysql.user WHERE user='hinord_user'" | sudo "$MYSQL" -u root
export HINORD_TEST_DB=1 HINORD_DB_NAME=ganadb_test
# Nunca sincronizar con la página web mientras corren las pruebas (algunas abren la ventana principal).
export HINORD_SYNC_DESACTIVADA=1
# pipefail: el script termina con el resultado de pytest (y no con el de tee), así se nota si algo falló.
set -o pipefail
python -m pytest tests -v 2>&1 | tee resultado_pruebas.txt
