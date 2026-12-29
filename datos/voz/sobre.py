# -*- coding: utf-8 -*-
"""Lleva audio privado (la voz de Jeff) a Kaggle sin que nadie más pueda oírlo: el repositorio es público.
La llave sale de un secreto de GitHub; aquí solo se ve la parte pública, que sirve para cerrar el sobre pero no para abrirlo.
  python sobre.py llave                 -> imprime la llave pública
  python sobre.py abrir EVENTO CARPETA  -> abre lo que llegó en el campo 'sobre' del workflow
  python sobre.py cerrar LLAVE A B      -> cierra el archivo A en B para quien tenga la llave privada"""
import base64, hashlib, json, os, sys
from pathlib import Path
from nacl.public import PrivateKey, PublicKey, SealedBox


def mia():
    return PrivateKey(hashlib.sha256(b"curioso-voz|" + os.environ["KAGGLE_API_TOKEN"].encode()).digest())


if sys.argv[1] == "llave":
    print("LLAVE_PUBLICA", base64.b64encode(bytes(mia().public_key)).decode())
elif sys.argv[1] == "abrir":
    s = json.loads(Path(sys.argv[2]).read_text())["inputs"]["sobre"]
    Path(sys.argv[3]).mkdir(parents=True, exist_ok=True)
    (Path(sys.argv[3]) / "voz.ogg").write_bytes(SealedBox(mia()).decrypt(base64.b64decode(s)))
else:
    Path(sys.argv[4]).write_bytes(SealedBox(PublicKey(base64.b64decode(sys.argv[2]))).encrypt(Path(sys.argv[3]).read_bytes()))
