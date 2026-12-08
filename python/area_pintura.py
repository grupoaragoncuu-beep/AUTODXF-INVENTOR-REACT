"""Prueba de área interior y exterior.

Exporta el ensamble abierto a STEP y lo clasifica con el motor de
NEW PINTURA AUTO (CadQuery), en otro Python. No escribe la base.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROGRESS_PATH = ROOT / "config" / "area_pintura_progress.json"
MOTOR_DIR = Path(os.environ.get("AUTODXF_AREA_MOTOR") or r"C:\Proyectos\NEW PINTURA AUTO")
MOTOR_SCRIPT = MOTOR_DIR / "clasificar_areas_pintura.py"


def correr(payload: dict | None = None) -> dict:
    payload = payload if isinstance(payload, dict) else {}
    try:
        paso("Exportando el ensamble a STEP…", 5)
        step, nombre = exportar_ensamble()
        salida = step.parent / f"{step.stem}_resultado"
        paso(f"Clasificando áreas de {nombre}…", 15)
        codigo, bitacora = _motor(step, salida, str(payload.get("tipo") or "TANK"))
        if codigo != 0:
            raise RuntimeError(bitacora.strip()[-500:] or f"El motor terminó con código {codigo}.")
        datos = leer_manifest(salida / "manifest.json")
        areas = datos.get("resultados_in2") or {}
        mensaje = (
            f"{nombre}: exterior {areas.get('exterior')} in², "
            f"interior {areas.get('interior')} in², "
            f"no cuenta {areas.get('no_cuenta_contacto')} in². "
            f"Total pintura {areas.get('total_pintura')} in². {salida}"
        )
        result = {
            "ok": True,
            "bd": False,
            "folder": str(salida),
            "step": str(step),
            "nombre": nombre,
            "exteriorIn2": areas.get("exterior"),
            "interiorIn2": areas.get("interior"),
            "noCuentaIn2": areas.get("no_cuenta_contacto"),
            "totalIn2": areas.get("total_pintura"),
            "message": mensaje,
        }
        paso("Listo", 100, done=True, result=result, message=mensaje)
        return result
    except Exception as ex:
        result = {"ok": False, "bd": False, "message": str(ex), "folder": ""}
        paso("Error", 100, done=True, result=result, message=str(ex))
        return result


def exportar_ensamble() -> tuple[Path, str]:
    from acotacion import ensure_dir, local_jpg_dir
    from inventor_session import _active_assembly, _inventor, _name
    from step_inventor import exportar_step

    inv = _inventor()
    assembly = _active_assembly(inv)
    if assembly is None:
        raise RuntimeError("Abre un ensamble (.iam) en Inventor.")
    nombre = str(_name(assembly) or "ensamble")
    slug = re.sub(r"[^\w.\-]+", "_", Path(nombre).stem).strip("_")[:80] or "ensamble"
    raiz, _nota = local_jpg_dir("")
    carpeta = ensure_dir(raiz / "AREA_PINTURA" / slug)
    step = exportar_step(assembly, carpeta / f"{slug}.stp")
    return step, nombre


def python_motor(
    candidatos: list[Path] | None = None,
    probar=None,
    buscar_launcher: bool = True,
) -> Path:
    """El intérprete que tiene CadQuery. AutoDXF corre en 3.14 y ahí no está."""
    if candidatos is None:
        env = os.environ.get("AUTODXF_AREA_PYTHON") or ""
        local = os.environ.get("LOCALAPPDATA") or ""
        candidatos = [
            Path(env) if env else Path(),
            Path(local) / "Programs" / "Python" / "Python313" / "python.exe",
        ]
    acepta = probar or _tiene_cadquery
    for candidato in candidatos:
        if candidato.is_file() and acepta(candidato):
            return candidato
    if buscar_launcher:
        hallado = _py_launcher()
        if hallado is not None:
            return hallado
    raise RuntimeError(
        "No encontré Python 3.13 con CadQuery. "
        "El motor de áreas no corre dentro del Python de AutoDXF."
    )


def leer_manifest(path: Path) -> dict:
    if not path.is_file():
        raise RuntimeError(f"El motor no escribió {path.name}.")
    datos = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(datos, dict) or not isinstance(datos.get("resultados_in2"), dict):
        raise RuntimeError("El manifiesto del motor no trae las áreas.")
    return datos


def _motor(step: Path, salida: Path, tipo: str) -> tuple[int, str]:
    if not MOTOR_SCRIPT.is_file():
        raise RuntimeError(f"No está el motor en {MOTOR_SCRIPT}.")
    exe = python_motor()
    proc = subprocess.Popen(
        [str(exe), "-u", str(MOTOR_SCRIPT), str(step), "-o", str(salida), "--tipo", tipo],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(MOTOR_DIR),
        env={**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1"},
        creationflags=0x08000000,
    )
    lineas: list[str] = []
    assert proc.stdout is not None
    for linea in proc.stdout:
        texto = linea.strip()
        if not texto:
            continue
        lineas.append(texto)
        if len(lineas) > 40:
            lineas = lineas[-40:]
        paso(texto[:140], 40)
    codigo = proc.wait()
    return codigo, "\n".join(lineas)


def _tiene_cadquery(exe: Path) -> bool:
    try:
        hecho = subprocess.run(
            [str(exe), "-c", "import cadquery"],
            capture_output=True,
            timeout=40,
            creationflags=0x08000000,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return hecho.returncode == 0


def _py_launcher() -> Path | None:
    try:
        hecho = subprocess.run(
            ["py", "-3.13", "-c", "import cadquery,sys; print(sys.executable)"],
            capture_output=True,
            text=True,
            timeout=40,
            creationflags=0x08000000,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if hecho.returncode != 0:
        return None
    ruta = Path((hecho.stdout or "").strip().splitlines()[-1])
    return ruta if ruta.is_file() else None


def paso(
    piece: str,
    percent: int,
    *,
    done: bool = False,
    result: dict | None = None,
    message: str = "",
) -> None:
    payload = {
        "running": not done,
        "done": done,
        "current": 1 if done else 0,
        "total": 1,
        "piece": piece,
        "percent": 100 if done else percent,
        "phase": "listo" if done else "area",
        "message": message,
        "result": result,
    }
    PROGRESS_PATH.parent.mkdir(parents=True, exist_ok=True)
    data = json.dumps(payload, ensure_ascii=False)
    tmp = PROGRESS_PATH.with_name(f"area_pintura_progress.{os.getpid()}.tmp")
    try:
        tmp.write_text(data, encoding="utf-8")
        os.replace(str(tmp), str(PROGRESS_PATH))
    except OSError:
        try:
            PROGRESS_PATH.write_text(data, encoding="utf-8")
        except OSError:
            pass


def read_progress() -> dict:
    if not PROGRESS_PATH.is_file():
        return {"running": False, "done": False, "piece": "", "percent": 0, "message": "", "result": None}
    try:
        data = json.loads(PROGRESS_PATH.read_text(encoding="utf-8-sig"))
    except (OSError, json.JSONDecodeError):
        return {"running": False, "done": False, "message": "", "result": None}
    return data if isinstance(data, dict) else {}
