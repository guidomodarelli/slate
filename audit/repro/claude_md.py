"""CLAUDE.md del commit auditado: qué reglas se pierden en la próxima actualización del kit.

El instalador del kit (instalador/instalar.py:510-517 y 528-545) reescribe CLAUDE.md con el texto nuevo del kit hasta
«## Mi estilo» y conserva solo lo que está de ahí en adelante (deja un respaldo y una nota PARA CLAUDE). Acá se recalcula
su huella igual que parte_del_kit y se simula la unión de unir_claude_md, sin importar instalar.py (importarlo instalaría).

Uso, desde la raíz del repo:  ~/editar-con-ia/python/Scripts/python.exe audit/repro/claude_md.py
"""
import hashlib
import re
import subprocess
import sys

import common

MI_ESTILO = "## Mi estilo"                      # instalador/instalar.py:483
FINGERPRINT_LENGTH = 16                         # instalador/instalar.py:511
STORED_FINGERPRINT = common.KIT_FOLDER / ".claude-md"
ADDED_BULLET = re.compile(r"^- \*\*Git:\*\*.*\n", re.MULTILINE)
ADDED_SECTION = re.compile(r"^## Verificar siempre, en cada paso \(obligatorio\)\n.*?(?=^## )", re.MULTILINE | re.DOTALL)
RULES_TO_KEEP = ("**Git:**", "## Verificar siempre", "hook_antes_de_subir.py", "verificar_reel.py")


def kit_fingerprint(text):
    """Igual que instalar.parte_del_kit: sha256 de lo que está antes de «## Mi estilo»."""
    return hashlib.sha256(text.replace("\r\n", "\n").split(MI_ESTILO)[0].strip().encode()).hexdigest()[:FINGERPRINT_LENGTH]


def merge(new, old):
    """Igual que instalar.unir_claude_md: el texto nuevo del kit + «Mi estilo» (y lo que siga) de la persona."""
    old_index, new_index = old.find(MI_ESTILO), new.find(MI_ESTILO)
    return new if old_index < 0 or new_index < 0 else new[:new_index] + old.replace("\r\n", "\n")[old_index:]


def main():
    common.banner("CLAUDE.md: qué sobrevive a la próxima actualización del kit")
    text = subprocess.run(["git", "show", f"{common.SNAPSHOT_COMMIT}:CLAUDE.md"], cwd=common.REPO, capture_output=True, text=True,
                          encoding="utf-8", check=True).stdout.replace("\r\n", "\n")
    stored = STORED_FINGERPRINT.read_text(encoding="utf-8").strip()
    pristine = ADDED_SECTION.sub("", ADDED_BULLET.sub("", text))
    print(f"  huella guardada por la instalación del kit (~/editar-con-ia/.claude-md): {stored}")
    print(f"  huella del CLAUDE.md del commit:                                        {kit_fingerprint(text)}")
    print(f"  huella del commit sin el bullet «Git» ni «Verificar siempre»:            {kit_fingerprint(pristine)}"
          f" → {'igual a la guardada: son agregados a mano encima del texto del kit' if kit_fingerprint(pristine) == stored else 'distinta'}")
    merged = merge(pristine, text)
    print("  después de la actualización (texto del kit + «Mi estilo» del commit):")
    lost = 0
    for rule in RULES_TO_KEEP:
        survives = rule in merged
        lost += not survives
        print(f"      {'queda' if survives else 'SE PIERDE':<9} {rule}")
    common.summary([f"Reglas propias que la próxima actualización saca del CLAUDE.md activo: {lost} de {len(RULES_TO_KEEP)}"],
                  ok=lost == 0)
    return 0


if __name__ == "__main__":
    sys.exit(main())
