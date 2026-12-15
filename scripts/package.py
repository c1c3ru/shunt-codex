#!/usr/bin/env python3
"""Create reproducible source and local-marketplace ZIPs without publishing."""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[1]
MANIFEST=json.loads((ROOT/'plugin.json').read_text())
VERSION=MANIFEST['version']
MARKETPLACE={'name':'shunt-local','plugins':[{'name':'shunt-codex','source':{'source':'local','path':'./plugins/shunt-codex'},'policy':{'installation':'AVAILABLE','authentication':'ON_INSTALL'},'category':'Productivity'}]}


def member(z,name,data,mode=0o644):
    info=zipfile.ZipInfo(name,(2020,1,1,0,0,0)); info.create_system=3; info.external_attr=(0o100000|mode)<<16
    z.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED)


def build(destination):
    destination.mkdir(parents=True,exist_ok=True)
    source=destination/f'shunt-codex-v{VERSION}.zip'
    market=destination/f'shunt-marketplace-v{VERSION}.zip'
    # Explicit allowlist: never sweep local settings, caches, logs, or credentials.
    top=['README.md','LICENSE','plugin.json','install.sh','.gitignore']
    dirs=['skills','tests','benchmarks','docs','scripts','.github']
    files=[ROOT/name for name in top]+[p for d in dirs for p in (ROOT/d).rglob('*') if p.is_file() and not p.is_symlink() and '__pycache__' not in p.parts and p.suffix in ('.py','.md','.yml','.yaml','.json','.sh')]
    with zipfile.ZipFile(source,'w') as z:
        for path in sorted(files):
            member(z,'shunt-codex/'+path.relative_to(ROOT).as_posix(),path.read_bytes(),0o755 if path.suffix=='.sh' else 0o644)
    with zipfile.ZipFile(market,'w') as z:
        member(z,'.agents/plugins/marketplace.json',json.dumps(MARKETPLACE,indent=2).encode())
        for path in sorted(files):
            rel=path.relative_to(ROOT).as_posix()
            if rel in ('plugin.json','README.md','LICENSE') or rel.startswith('skills/'):
                member(z,'plugins/shunt-codex/'+rel,path.read_bytes())
    checks=destination/'SHA256SUMS'
    checks.write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n' for p in (source,market)))
    return source,market,checks

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--out',type=Path,required=True)
    for path in build(p.parse_args().out): print(path)
