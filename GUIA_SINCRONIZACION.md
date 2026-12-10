# Sincronización escritorio ↔ página web

El programa de escritorio trabaja con su MariaDB local (sirve sin internet). Con internet, cada ~10 s sube lo que cambió a la página web y baja lo que se cambió desde la web. Se ve en la barra inferior: `● En línea · sincronizado 10:27:49` / `○ Sin conexión`.

## 1. Montar la web en un servidor (gratis)
Opción recomendada: una máquina **Oracle Cloud Always Free** (Ubuntu) con Docker. Cualquier VPS con Docker sirve.

```bash
# en el servidor
sudo apt update && sudo apt install -y docker.io docker-compose-v2
# copia aquí la carpeta Pagina-HINORD (git clone o scp), luego:
cd Pagina-HINORD
cp .env.example .env
nano .env                      # pon DB_PASSWORD, DB_ROOT_PASSWORD y SYNC_TOKEN (openssl rand -hex 24)
sudo docker compose up -d --build
```
La web queda en `http://IP-DEL-SERVIDOR:8080` (abre el puerto 8080 en la red del servidor).

**HTTPS (obligatorio para sincronizar por internet):** la forma gratuita más simple es un túnel de Cloudflare:
`cloudflared tunnel --url http://localhost:8080` te da una dirección `https://algo.trycloudflare.com` (o usa tu dominio con un túnel fijo).

Crea el primer usuario de la web: `docker compose exec web php crear_usuario.php` (según tu script) o ábrelo en el navegador y bórralo después.

## 2. Activar en el escritorio
En `hinord_py/config.ini`:
```ini
[sincronizacion]
activo = si
url = https://TU-DIRECCION/api/sync.php
token = el-mismo-SYNC_TOKEN-del-servidor
intervalo = 10
```
Prueba: `python sincronizar.py` (la primera vez crea las tablas en la nube y sube todo). Luego `python app.py`.

## Qué se sincroniza y reglas
- Todas las tablas del sistema (animales, insumos, leche, ventas, sanidad, reproducción…), **excepto** las de usuarios (`usuario` y `usuarios_web`). De los usuarios del escritorio se envía aparte solo el nombre y el hash de la contraseña (acción `usuarios`), nunca la contraseña, para que sirvan también en la web.
- La web solo escribe en lo que ya tenía (insumos y usuarios web); el resto lo ven en el tablero.
- Si algo cambia en los dos lados a la vez, gana el último cambio que llegue.
- Los ids nuevos del escritorio son impares y los de la web pares: no chocan aunque trabajen a la vez.
- Los cambios que bajan de la web se aplican por lotes completos. Si una fila no se puede guardar (por ejemplo, un animal con un IDICA que en el escritorio ya tiene otro animal), **no se aplica nada de ese lote**. La barra inferior muestra `⚠` con la tabla, la fila y el motivo. Corrija el dato en uno de los dos lados y la siguiente sincronización lo aplicará. Nunca se sobrescribe otra fila por un dato repetido.
- La dirección debe empezar por `https://`: la clave y los hashes de contraseñas viajan en cada envío. `http://` solo se acepta si el servidor está en el mismo equipo (`localhost`, `127.0.0.1`).
- Al cerrar sesión o el programa con un envío en curso, la ventana se cierra igual; lo que falte se envía la próxima vez.
- Las pruebas nunca sincronizan con la web real: `ejecutar_pruebas.sh` fija `HINORD_SYNC_DESACTIVADA=1`, y una base cuyo nombre termina en `_test` solo sincroniza con un servidor del mismo equipo.
- Si agregas tablas nuevas a la base: `python sincronizar.py --reinstalar`.
- La clave (`token`) y `config.ini` no se suben a GitHub.
