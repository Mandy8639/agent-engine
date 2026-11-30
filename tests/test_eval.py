import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_frozen_eval_hash_matches():
    digest = hashlib.sha256((ROOT / "eval" / "cases.json").read_bytes())
    expected = (ROOT / "eval" / "cases.sha256").read_text().split()[0]
    assert digest.hexdigest() == expected


def test_frozen_eval_cases_are_synthetic():
    data = json.loads((ROOT / "eval" / "cases.json").read_text())
    assert data["meta"]["synthetic"] is True
    assert len(data["cases"]) >= 20


def test_eval_runner_passes():
    proc = subprocess.run([sys.executable, "eval/run_eval.py"],
                          capture_output=True, text=True, cwd=str(ROOT),
                          timeout=120)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    report = json.loads((ROOT / "eval" / "report.json").read_text())
    assert report["passed"] == report["total"]
