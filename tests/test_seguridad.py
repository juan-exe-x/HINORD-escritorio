import unittest

from hinord import seguridad


class PruebasSeguridad(unittest.TestCase):
    def test_hash_y_verificacion(self):
        h = seguridad.hashear("clave-secreta-1")
        self.assertTrue(seguridad.es_hash(h))
        self.assertNotIn("clave-secreta-1", h)
        self.assertTrue(seguridad.verificar("clave-secreta-1", h))
        self.assertFalse(seguridad.verificar("otra-clave", h))

    def test_dos_hashes_de_la_misma_clave_son_distintos(self):
        self.assertNotEqual(seguridad.hashear("abc12345"), seguridad.hashear("abc12345"))

    def test_acepta_texto_plano_antiguo(self):
        self.assertFalse(seguridad.es_hash("12345678"))
        self.assertTrue(seguridad.verificar("12345678", "12345678"))
        self.assertFalse(seguridad.verificar("1234567", "12345678"))

    def test_tildes_y_vacios(self):
        h = seguridad.hashear("contraseña-ñandú")
        self.assertTrue(seguridad.verificar("contraseña-ñandú", h))
        self.assertFalse(seguridad.verificar("", h))
        self.assertFalse(seguridad.es_hash(""))
        self.assertFalse(seguridad.es_hash("a$b$c"))

    def test_formato_compatible_con_php(self):
        # Vector fijo: lo que PHP calcula con hash_pbkdf2('sha256', 'password', 'salt', 1, 0, false)
        almacenado = "pbkdf2_sha256$1$salt$120fb6cffcf8b32c43e7225256c4f837a86548c92ccc35480805987cb70be17b"
        self.assertTrue(seguridad.verificar("password", almacenado))


if __name__ == "__main__":
    unittest.main()
