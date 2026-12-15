"""Build HWPROBE5.NKA with the project's NKA builder (build_nka.py; read-only use, it is not part of this repository).
Usage: python -I -B build_hwprobe5.py [--nka-tools DIR] [output]
  --nka-tools DIR   directory that holds build_nka.py; defaults to the environment variable Z50_NKA_TOOLS
  output            defaults to ./HWPROBE5.NKA next to this script
The app entry is hwprobe_main; on the camera the loader expects the file named SNAKE.NKA
(copy only after review: the probe writes only CPACR/NSACR/FPEXC/VBAR with restore; whether to run it on
a camera is an open decision - HWPROBE5 has never run on the camera).
"""
import hashlib, json, os, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
args = sys.argv[1:]
nka_tools = None
if args and args[0] == '--nka-tools':
    if len(args) < 2:
        sys.exit(__doc__)
    nka_tools, args = args[1], args[2:]
nka_tools = nka_tools or os.environ.get('Z50_NKA_TOOLS')
if not nka_tools:
    sys.exit('build_hwprobe5.py: pass --nka-tools <directory with build_nka.py> or set Z50_NKA_TOOLS')
if not Path(nka_tools, 'build_nka.py').is_file():
    sys.exit(f'build_hwprobe5.py: build_nka.py not found in {nka_tools}')
sys.path.insert(0, nka_tools)
import build_nka
build_nka.APPS['hwprobe5'] = ([HERE/'hwprobe5.c'], 'hwprobe_main', 'HWPROBE')
data, info = build_nka.build_app('hwprobe5')
out = Path(args[0]) if args else HERE/'HWPROBE5.NKA'
out.parent.mkdir(parents=True, exist_ok=True)
out.write_bytes(data)
print(json.dumps(dict(file=str(out), bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), **info)))
