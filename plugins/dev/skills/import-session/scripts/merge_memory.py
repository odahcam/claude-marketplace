#!/usr/bin/env python3
"""Mescla a pasta de memória de uma sessão/conta antiga na memória da conta atual.

Uso:
  merge_memory.py <origem> <destino> [<destino2> ...] [--dry-run]
  merge_memory.py --slug "C:\\Users\\X\\Projects\\foo"   # só imprime o slug do projeto

Regras: copia arquivos .md que não existem no destino ou que são mais novos que a cópia lá;
nunca apaga nada; em MEMORY.md acrescenta as linhas de índice que faltam em vez de sobrescrever
(o índice do destino pode já ter memórias próprias). Imprime o que fez. Stdlib apenas.
"""
import argparse
import re
import shutil
import sys
from pathlib import Path


def slug(path: str) -> str:
    """Nome da pasta em <config>/projects/ para um caminho de projeto: tudo que não é letra ou número vira '-'.
    Não resolve o caminho: ele pode ser de outra máquina."""
    return re.sub(r"[^A-Za-z0-9]", "-", path.rstrip("\\/"))


def merge(src: Path, dst: Path, dry: bool):
    dst.mkdir(parents=True, exist_ok=True)
    copied, skipped = [], []
    for f in sorted(src.glob("*.md")):
        if f.name == "MEMORY.md":
            continue
        tgt = dst / f.name
        if tgt.exists() and tgt.stat().st_mtime >= f.stat().st_mtime:
            skipped.append(f.name)
            continue
        if not dry:
            shutil.copy2(f, tgt)
        copied.append(f.name)
    added = []
    idx_src = src / "MEMORY.md"
    if idx_src.exists():
        idx_dst = dst / "MEMORY.md"
        have = idx_dst.read_text(encoding="utf-8").splitlines() if idx_dst.exists() else []
        have_set = {l.strip() for l in have if l.strip()}
        for l in idx_src.read_text(encoding="utf-8").splitlines():
            if l.strip() and l.strip() not in have_set:
                added.append(l)
        if added and not dry:
            with idx_dst.open("a", encoding="utf-8") as out:
                if have and have[-1].strip():
                    out.write("\n")
                out.write("\n".join(added) + "\n")
    tag = "[dry-run] " if dry else ""
    print(f"{tag}{src} -> {dst}")
    print(f"  copiados ({len(copied)}): {', '.join(copied) or '-'}")
    print(f"  já em dia ({len(skipped)}): {', '.join(skipped) or '-'}")
    print(f"  linhas acrescentadas ao MEMORY.md: {len(added)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", nargs="?")
    ap.add_argument("dst", nargs="*")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--slug", help="imprime o slug de projeto deste caminho e sai")
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    if a.slug:
        print(slug(a.slug))
        return
    if not a.src or not a.dst:
        ap.error("informe origem e ao menos um destino")
    src = Path(a.src)
    if not src.is_dir():
        sys.exit(f"origem não existe: {src}")
    for d in a.dst:
        merge(src, Path(d), a.dry_run)


if __name__ == "__main__":
    main()
