"""Reproduce the page table from the r89 camera transcript, entirely offline."""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parent
data = root / "data"
with tempfile.TemporaryDirectory() as tmp:
    out = Path(tmp) / "pages.txt"
    subprocess.run([sys.executable, "-I", "-B", "-X", "utf8", root / "tools/pgdump/extract_pgdump.py",
                    data / "r89-fault-20261203-225821.txt", out], check=True, stdout=subprocess.DEVNULL)
    actual = out.read_text(encoding="utf8").splitlines()
    expected = (data / "pgdump-r89-20261203-clock-pages.txt").read_text(encoding="utf8").splitlines()
    # The source line is an absolute path that depends on the checkout.
    if not actual[1].startswith("source: ") or actual[:1] + actual[2:] != expected[:1] + expected[2:]:
        raise SystemExit("FAIL: extracted pages differ from the recorded reference")
    print("R89-PASS", sum(line.startswith("== page") for line in actual), "pages match")
