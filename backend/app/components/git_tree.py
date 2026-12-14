"""Identifiant Git (« tree ») du contenu d'une archive, calculé sans Git.

Deux contenus identiques ont le même identifiant : c'est ce que Git lui-même vérifie. GitHub ne publie pas d'empreinte pour
ses archives ZIP, et leur compression peut changer ; le contenu, lui, ne change pas pour une version donnée.
"""

from __future__ import annotations

import hashlib
import stat
import zipfile
from collections.abc import Iterable

Tree = dict[str, "Tree | tuple[bytes, bytes]"]  # nom -> sous-dossier, ou (mode, empreinte)


def _object_id(kind: bytes, data: bytes) -> bytes:
    return hashlib.sha1(b"%s %d\0" % (kind, len(data)) + data, usedforsecurity=False).digest()


def _tree_id(tree: Tree) -> bytes:
    entries = []
    for name, item in tree.items():
        raw = name.encode()
        if isinstance(item, dict):
            # Git trie les dossiers comme si leur nom finissait par « / ».
            entries.append((raw + b"/", b"40000 " + raw + b"\0" + _tree_id(item)))
        else:
            mode, digest = item
            entries.append((raw, mode + b" " + raw + b"\0" + digest))
    return _object_id(b"tree", b"".join(data for _, data in sorted(entries)))


def tree_id(files: Iterable[tuple[str, bytes, bytes]]) -> str:
    """`files` : chemin (séparé par des « / »), mode Git et contenu de chaque fichier."""
    root: Tree = {}
    for path, mode, content in files:
        *folders, name = path.split("/")
        tree = root
        for folder in folders:
            tree = tree.setdefault(folder, {})  # type: ignore[assignment]
        tree[name] = (mode, _object_id(b"blob", content))
    return _tree_id(root).hex()


def _mode(entry: zipfile.ZipInfo) -> bytes:
    unix = entry.external_attr >> 16
    if stat.S_ISLNK(unix):
        return b"120000"
    return b"100755" if unix & 0o111 else b"100644"


def archive_tree_id(archive: zipfile.ZipFile) -> str:
    """Identifiant du contenu d'une archive GitHub, sans le dossier qui l'enveloppe (« projet-version/ »)."""
    entries = (entry for entry in archive.infolist() if not entry.is_dir())
    return tree_id((entry.filename.split("/", 1)[1], _mode(entry), archive.read(entry)) for entry in entries)
