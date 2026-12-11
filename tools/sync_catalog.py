#!/usr/bin/env python3
"""Copia el catálogo de roles desde su única fuente (iamagnet-demo/suite/catalog.json) y guarda su huella.

    python3 tools/sync_catalog.py [ruta/a/iamagnet-demo]

gen_realms.py se niega a generar los realms si tools/catalog.json no coincide con tools/catalog.sha256 o, cuando
iamagnet-demo está al lado, con el catálogo de la web. La huella va en cada cliente (atributo iamagnet.catalogo) y la
web la compara con la suya en la detección de deriva (Gobierno de identidades → Políticas y decisiones).
"""
import hashlib, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
src = os.path.join(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, "..", "..", "iamagnet-demo"), "suite", "catalog.json")
dst = os.path.join(HERE, "catalog.json")
shutil.copyfile(src, dst)
sha = hashlib.sha256(open(dst, "rb").read()).hexdigest()
open(os.path.join(HERE, "catalog.sha256"), "w").write(sha + "\n")
print("catálogo copiado ·", sha[:16])
