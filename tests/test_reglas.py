import unittest
from datetime import date

from hinord.reglas import calcular_edad_y_clasificacion as calc

HOY = date(2026, 11, 9)


class PruebasReglas(unittest.TestCase):
    def test_ternero_menor_de_un_ano(self):
        self.assertEqual(calc(date(2026, 8, 9), "HEMBRA", HOY), ("3 mes(es)", 0, "Ternero/a"))

    def test_limite_de_12_meses_sigue_siendo_ternero(self):
        self.assertEqual(calc(date(2025, 11, 9), "MACHO", HOY), ("1 año(s)", 1, "Ternero/a"))
        self.assertEqual(calc(date(2025, 11, 8), "MACHO", HOY)[2], "Ternero/a")   # 12 meses y 1 día

    def test_entre_13_y_24_meses(self):
        self.assertEqual(calc(date(2025, 10, 9), "MACHO", HOY)[2], "Novillo")
        self.assertEqual(calc(date(2025, 10, 9), "HEMBRA", HOY)[2], "Vaquillona")
        self.assertEqual(calc(date(2024, 11, 9), "HEMBRA", HOY)[2], "Vaquillona")   # exactamente 24 meses

    def test_mas_de_24_meses(self):
        self.assertEqual(calc(date(2024, 10, 9), "MACHO", HOY), ("2 año(s)", 2, "Toro"))
        self.assertEqual(calc(date(2019, 3, 10), "HEMBRA", HOY), ("7 año(s)", 7, "Vaca"))

    def test_meses_incompletos_no_cuentan(self):
        self.assertEqual(calc(date(2026, 1, 31), "HEMBRA", date(2026, 2, 28))[0], "0 mes(es)")

    def test_sexo_sin_definir(self):
        self.assertEqual(calc(date(2020, 1, 1), "", HOY)[2], "Defina el sexo para clasificar")

    def test_fecha_futura(self):
        with self.assertRaises(ValueError):
            calc(date(2027, 1, 1), "MACHO", HOY)


if __name__ == "__main__":
    unittest.main()
