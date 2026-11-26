"""Menú de consola temporal para probar la lógica sin interfaz (la interfaz se migra al final)."""
import logging
from datetime import date

from hinord.dao.animal_dao import AnimalDAO
from hinord.dao.registro_dao import RegistroDAO

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

MENU = """
=== HINORD (consola) ===
1. Listar vacas activas
2. Listar toros activos
3. Ver animal por id
4. Buscar por IDICA
5. Registrar animal
6. Eliminar animal
0. Salir
"""


def main() -> None:
    animales, registro = AnimalDAO(), RegistroDAO()
    while True:
        print(MENU)
        op = input("Opción: ").strip()
        if op == "1":
            [print(" ", a) for a in animales.obtener_vacas_activas()]
        elif op == "2":
            [print(" ", a) for a in animales.obtener_toros_activos()]
        elif op == "3":
            print(" ", animales.obtener_por_id(int(input("Id: "))) or "No existe")
        elif op == "4":
            for r in registro.buscar_idica(int(input("IDICA: "))):
                print(" ", r)
        elif op == "5":
            nuevo = registro.guardar(input("Nombre: "), int(input("IDICA: ")), date.fromisoformat(input("Nacimiento (AAAA-MM-DD): ")),
                                     input("Raza: "), input("Sexo (HEMBRA/MACHO): ").upper(), int(input("Edad: ")),
                                     float(input("Peso: ")), input("Clasificación: "), "Activo")
            print("  Guardado con id", nuevo) if nuevo > 0 else print("  No se pudo guardar")
        elif op == "6":
            print(" ", registro.eliminar(int(input("Id: "))))
        elif op == "0":
            break


if __name__ == "__main__":
    main()
