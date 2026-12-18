#!/usr/bin/env bash
set -euo pipefail
base="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
command -v python3 >/dev/null || { echo 'Python 3 é obrigatório' >&2; exit 1; }
target_parent=""
if [[ $# -gt 0 ]]; then
  [[ $# -eq 2 && "$1" == --target-dir ]] || { echo 'Uso: install.sh [--target-dir DIRETORIO_DE_SKILLS]' >&2; exit 2; }
  target_parent="$2"
  [[ -n "$target_parent" ]] || { echo 'Diretório vazio' >&2; exit 2; }
fi
python3 - "$base" "$target_parent" <<'PY'
import pathlib, shutil, sys, tempfile
source = pathlib.Path(sys.argv[1]) / 'skills' / 'shunt-codex'
parent = pathlib.Path(sys.argv[2]).expanduser().absolute() if sys.argv[2] else pathlib.Path.home() / '.agents' / 'skills'
parent.mkdir(parents=True, exist_ok=True)
target = parent / 'shunt-codex'
if target.exists() or target.is_symlink():
    raise SystemExit(f'Já existe: {target}. Faça backup e remova manualmente para atualizar.')
with tempfile.TemporaryDirectory(dir=parent) as staging:
    copy = pathlib.Path(staging) / 'shunt-codex'
    shutil.copytree(source, copy, ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    copy.rename(target)
print(f'Skill instalada em {target}. Reinicie o Codex.')
PY
