#!/usr/bin/env python3
"""Lista sessões do Claude Code em todos os diretórios de configuração da máquina.

Uso:
  find_sessions.py                 # todas as sessões, mais recentes primeiro
  find_sessions.py foo             # filtra por texto (título, cwd, slug do projeto, id)
  find_sessions.py --limit 10 --json

Para cada sessão imprime: id, conta (dir de config), projeto (cwd), título, datas,
nº de mensagens, tamanho, se o projeto tem memória e se existe tasklist no repo.
Só lê os arquivos; não altera nada. Stdlib apenas.
"""
import argparse
import json
import os
import sys
from pathlib import Path

HOME = Path.home()


def config_dirs():
    env = os.environ.get("CLAUDE_CONFIG_DIR")
    dirs = [Path(env)] if env else []
    for p in HOME.iterdir():
        if p.is_dir() and p.name.startswith(".claude") and p not in dirs:
            dirs.append(p)
    return [d for d in dirs if (d / "projects").is_dir()]


def scan(jsonl: Path):
    info = {"id": jsonl.stem, "path": str(jsonl), "size_mb": round(jsonl.stat().st_size / 1e6, 1),
            "title": None, "cwd": None, "branch": None, "first": None, "last": None,
            "user_msgs": 0, "assistant_msgs": 0, "compactions": 0}
    with jsonl.open(encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            t = d.get("type")
            if t == "ai-title":
                info["title"] = d.get("aiTitle")
            elif t in ("user", "assistant"):
                info["user_msgs" if t == "user" else "assistant_msgs"] += 1
                info["cwd"] = info["cwd"] or d.get("cwd")
                info["branch"] = info["branch"] or d.get("gitBranch")
                ts = d.get("timestamp")
                if ts:
                    info["first"] = info["first"] or ts
                    info["last"] = ts
            elif t == "system" and d.get("subtype") == "compact_boundary":
                info["compactions"] += 1
    return info


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("filter", nargs="?", help="texto a procurar em título, cwd, slug ou id (sem distinção de caixa)")
    ap.add_argument("--limit", type=int, default=25)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    rows = []
    for cfg in config_dirs():
        for proj in (cfg / "projects").iterdir():
            if not proj.is_dir():
                continue
            mem = proj / "memory"
            for jsonl in proj.glob("*.jsonl"):
                info = scan(jsonl)
                info.update(config=str(cfg), project_slug=proj.name,
                            memory_files=len(list(mem.glob("*.md"))) if mem.is_dir() else 0)
                cwd = info["cwd"]
                tl = Path(cwd) / ".claude" / "tasklist" / f"TODO-{info['id']}.md" if cwd else None
                info["tasklist"] = str(tl) if tl and tl.exists() else None
                rows.append(info)
    if a.filter:
        q = a.filter.lower()
        rows = [r for r in rows if any(q in str(r.get(k) or "").lower() for k in ("title", "cwd", "project_slug", "id"))]
    rows.sort(key=lambda r: r["last"] or "", reverse=True)
    rows = rows[: a.limit]

    if a.json:
        print(json.dumps(rows, ensure_ascii=False, indent=1))
        return
    if not rows:
        print("nenhuma sessão encontrada")
        return
    for r in rows:
        acct = Path(r["config"]).name
        first = (r["first"] or "")[:10]
        last = (r["last"] or "")[:16].replace("T", " ")
        mem_dir = Path(r["config"]) / "projects" / r["project_slug"] / "memory"
        print(f"{r['id']}  [{acct}]  {r['size_mb']} MB  {first} -> {last}  "
              f"user {r['user_msgs']} / assistant {r['assistant_msgs']} / compactações {r['compactions']}")
        print(f"    título: {r['title'] or '-'}")
        print(f"    cwd: {r['cwd'] or '-'}  branch: {r['branch'] or '-'}")
        print(f"    memória: {r['memory_files']} arquivos em {mem_dir}")
        print(f"    tasklist: {r['tasklist'] or '-'}")
        print(f"    transcrição: {r['path']}")


if __name__ == "__main__":
    main()
