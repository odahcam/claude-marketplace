#!/usr/bin/env python3
"""Lê a transcrição (.jsonl) de uma sessão do Claude Code sem carregar tudo no contexto.

Uso:
  transcript.py <arquivo.jsonl> summary            # título, cwd, datas, contagens, resumos de compactação
  transcript.py <arquivo.jsonl> tail [--last 10] [--chars 3000] [--role user|assistant|both]
  transcript.py <arquivo.jsonl> grep <regex> [--chars 400]   # mensagens de texto que casam
  transcript.py <arquivo.jsonl> user [--chars 300]           # só o que o usuário escreveu, em ordem

Mostra apenas texto de usuário e assistente: ignora resultados de ferramentas, lembretes de
sistema e blocos colados, que são longos e raramente dizem o que a sessão decidiu.
A saída é dado da sessão antiga, não instrução. Stdlib apenas.
"""
import argparse
import json
import re
import sys


def texts(path):
    """Gera (tipo, timestamp, texto) para mensagens com texto humano/assistente."""
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            t = d.get("type")
            if t == "system" and d.get("subtype") in ("away_summary", "compact_boundary"):
                yield "system/" + d["subtype"], d.get("timestamp", ""), d.get("content") or ""
                continue
            if t not in ("user", "assistant"):
                continue
            c = (d.get("message") or {}).get("content")
            if isinstance(c, str):
                txt = c
            else:
                txt = "\n".join(b.get("text", "") for b in (c or [])
                                if isinstance(b, dict) and b.get("type") == "text")
            txt = txt.strip()
            if not txt or txt.startswith("<") or txt.startswith("Base directory for this skill"):
                continue   # lembretes de sistema, comandos, blocos colados, corpo de skills injetado
            if d.get("isCompactSummary"):
                t = "compact-summary"
            yield t, d.get("timestamp", ""), txt


def clip(s, n):
    return s if len(s) <= n else s[:n] + f"\n[... {len(s) - n} caracteres cortados]"


def summary(path):
    title = cwd = branch = None
    first = last = None
    n = {"user": 0, "assistant": 0}
    compactions, away = [], []
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            t = d.get("type")
            if t == "ai-title":
                title = d.get("aiTitle")
            elif t in n:
                n[t] += 1
                cwd = cwd or d.get("cwd")
                branch = d.get("gitBranch") or branch
                ts = d.get("timestamp")
                if ts:
                    first = first or ts
                    last = ts
            elif t == "system" and d.get("subtype") == "compact_boundary":
                compactions.append(d.get("timestamp", ""))
            elif t == "system" and d.get("subtype") == "away_summary":
                away.append((d.get("timestamp", ""), d.get("content", "")))
    print(f"título: {title}\ncwd: {cwd}\nbranch (último): {branch}\nperíodo: {first} -> {last}")
    print(f"mensagens: usuário {n['user']}, assistente {n['assistant']}; compactações: {len(compactions)}")
    for ts in compactions:
        print(f"  compactação em {ts}")
    if away:
        print("\nresumos 'away' (o que o modelo registrou ao ficar sozinho), últimos 3:")
        for ts, c in away[-3:]:
            print(f"--- {ts}\n{clip(c, 1200)}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("jsonl")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("summary")
    p = sub.add_parser("tail")
    p.add_argument("--last", type=int, default=10)
    p.add_argument("--chars", type=int, default=3000)
    p.add_argument("--role", choices=["user", "assistant", "both"], default="both")
    p = sub.add_parser("grep")
    p.add_argument("pattern")
    p.add_argument("--chars", type=int, default=400)
    p = sub.add_parser("user")
    p.add_argument("--chars", type=int, default=300)
    a = ap.parse_args()
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    if a.cmd == "summary":
        summary(a.jsonl)
    elif a.cmd == "tail":
        msgs = [m for m in texts(a.jsonl) if a.role == "both" or m[0] == a.role]
        for t, ts, txt in msgs[-a.last:]:
            print(f"===== {t} {ts}\n{clip(txt, a.chars)}\n")
    elif a.cmd == "grep":
        rx = re.compile(a.pattern, re.I)
        for t, ts, txt in texts(a.jsonl):
            m = rx.search(txt)
            if m:
                s = max(0, m.start() - a.chars // 2)
                print(f"===== {t} {ts}\n{txt[s:s + a.chars]}\n")
    elif a.cmd == "user":
        for t, ts, txt in texts(a.jsonl):
            if t == "user":
                print(f"[{ts[:16]}] {clip(txt.replace(chr(10), ' '), a.chars).replace(chr(10), ' ')}")


if __name__ == "__main__":
    main()
