"""Build HWPROBE5.NKA with the project's NKA builder (read-only use of Z:/proshivka/emulator/tools/build_nka.py).
Usage: python build_hwprobe5.py [output]   (default: ./HWPROBE5.NKA next to this script)
The app entry is hwprobe_main; on the camera the loader expects the file named SNAKE.NKA
(copy only after review - the probe writes only CPACR/NSACR/FPEXC/VBAR with restore, but the decision
to run it belongs to the owner).
"""
import hashlib, json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, 'Z:/proshivka/emulator/tools')
import build_nka
build_nka.APPS['hwprobe5'] = ([HERE/'hwprobe5.c'], 'hwprobe_main', 'HWPROBE')
data, info = build_nka.build_app('hwprobe5')
out = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE/'HWPROBE5.NKA'
out.parent.mkdir(parents=True, exist_ok=True)
out.write_bytes(data)
print(json.dumps(dict(file=str(out), bytes=len(data), sha256=hashlib.sha256(data).hexdigest(), **info)))
