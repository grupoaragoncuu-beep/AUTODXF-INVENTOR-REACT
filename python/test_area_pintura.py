import json
import tempfile
import unittest
from pathlib import Path

from area_pintura import leer_manifest, python_motor


class AreaPintura(unittest.TestCase):
    def test_el_manifiesto_trae_las_tres_areas(self):
        with tempfile.TemporaryDirectory() as tmp:
            ruta = Path(tmp) / "manifest.json"
            ruta.write_text(
                json.dumps(
                    {
                        "resultados_in2": {
                            "exterior": 10.5,
                            "interior": 4.25,
                            "no_cuenta_contacto": 1.0,
                            "total_pintura": 14.75,
                        }
                    }
                ),
                encoding="utf-8",
            )
            datos = leer_manifest(ruta)
        self.assertEqual(datos["resultados_in2"]["interior"], 4.25)

    def test_el_motor_usa_el_python_con_cadquery(self):
        bueno = Path(tempfile.gettempdir()) / "python313-falso.exe"
        bueno.write_bytes(b"")
        try:
            hallado = python_motor([bueno], probar=lambda _ruta: True, buscar_launcher=False)
        finally:
            bueno.unlink(missing_ok=True)
        self.assertEqual(hallado, bueno)

    def test_sin_cadquery_explica_el_python(self):
        with self.assertRaises(RuntimeError) as ctx:
            python_motor([Path("C:/no-existe/python.exe")], probar=lambda _ruta: False, buscar_launcher=False)
        self.assertIn("CadQuery", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
