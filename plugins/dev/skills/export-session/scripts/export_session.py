#!/usr/bin/env python3
"""
export_session.py — copia uma sessão do Claude Code (transcrição .jsonl, subagentes, tool-results e memória do projeto)
de uma conta/diretório de configuração para outra NESTA máquina, sem apagar nada, e imprime o comando para retomar.

Uso:
  python export_session.py --para ~/.claude-odahcam                      # sessão mais recente do projeto do diretório atual
  python export_session.py --para ~/.claude-odahcam --id <session_id>
  python export_session.py --para ~/.claude-odahcam --cwd ~/Projects/foo [--de ~/.claude] [--alias claudahcam] [--dry-run]
"""
from __future__ import annotations

import argparse
import filecmp
import os
import re
import shutil
from pathlib import Path


def slug(path: str) -> str:
    return re.sub(r"[^A-Za-z0-9]", "-", str(Path(path).resolve()))


def resume_command(config_dir: Path, alias: str | None) -> str:
    """O alias vem por argumento: o script não lê perfis do shell, que guardam segredos."""
    if alias:
        return alias
    if os.name == "nt":
        return f'$env:CLAUDE_CONFIG_DIR="{config_dir}"; claude'
    return f'CLAUDE_CONFIG_DIR="{config_dir}" claude'


def copy_tree(src: Path, dst: Path, dry: bool) -> tuple[int, int]:
    new = upd = 0
    for f in src.rglob("*"):
        if f.is_dir():
            continue
        t = dst / f.relative_to(src)
        if t.exists() and filecmp.cmp(f, t, shallow=False):
            continue
        if t.exists():
            if f.stat().st_mtime <= t.stat().st_mtime:
                continue          # destino mais novo: não sobrescreve
            upd += 1
        else:
            new += 1
        if not dry:
            t.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(f, t)
    return new, upd


def merge_index(src: Path, dst: Path, dry: bool) -> int:
    s, d = src / "MEMORY.md", dst / "MEMORY.md"
    if not s.exists():
        return 0
    have = set(d.read_text(encoding="utf-8").splitlines()) if d.exists() else set()
    add = [l for l in s.read_text(encoding="utf-8").splitlines() if l.strip() and l not in have]
    if add and not dry:
        d.parent.mkdir(parents=True, exist_ok=True)
        with d.open("a", encoding="utf-8") as fh:
            fh.write(("\n" if have else "") + "\n".join(add) + "\n")
    return len(add)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--para", required=True, help="diretório de configuração de destino (ex.: ~/.claude-odahcam)")
    ap.add_argument("--de", default=os.environ.get("CLAUDE_CONFIG_DIR") or "~/.claude", help="origem (padrão: config atual)")
    ap.add_argument("--cwd", default=os.getcwd(), help="pasta do projeto onde a sessão foi aberta")
    ap.add_argument("--id", help="session id (padrão: a mais recente do projeto)")
    ap.add_argument("--alias", help="comando que abre a conta de destino (ex.: claudahcam), usado no comando de retomar")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    src_cfg, dst_cfg = Path(a.de).expanduser(), Path(a.para).expanduser()
    sl = slug(a.cwd)
    src, dst = src_cfg / "projects" / sl, dst_cfg / "projects" / sl
    if not src.exists():
        raise SystemExit(f"origem não existe: {src}")
    jsonls = sorted(src.glob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)
    sid = a.id or (jsonls[0].stem if jsonls else None)
    if not sid or not (src / f"{sid}.jsonl").exists():
        raise SystemExit(f"sessão não encontrada em {src}: {sid}")
    total_new = total_upd = 0
    for part in [Path(f"{sid}.jsonl"), Path(sid)]:
        p = src / part
        if p.is_file():
            t = dst / part
            if not t.exists() or not filecmp.cmp(p, t, shallow=False):
                total_new += 1
                if not a.dry_run:
                    t.parent.mkdir(parents=True, exist_ok=True); shutil.copy2(p, t)
        elif p.is_dir():
            n, u = copy_tree(p, dst / part, a.dry_run); total_new += n; total_upd += u
    n, u = copy_tree(src / "memory", dst / "memory", a.dry_run) if (src / "memory").exists() else (0, 0)
    idx = merge_index(src / "memory", dst / "memory", a.dry_run)
    run = resume_command(dst_cfg, a.alias)
    print(f"{'[dry-run] ' if a.dry_run else ''}sessão {sid}")
    print(f"  {src}  ->  {dst}")
    print(f"  arquivos novos {total_new + n}, atualizados {total_upd + u}, linhas de índice de memória +{idx}; nada apagado")
    print(f"Para retomar na outra conta:\n  cd \"{Path(a.cwd).resolve()}\"\n  {run} --resume {sid}")


if __name__ == "__main__":
    main()
