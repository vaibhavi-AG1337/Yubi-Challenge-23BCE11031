import json
import re
from pathlib import Path

import pandas as pd

from illiquid.cli import main

ROOT = Path(__file__).resolve().parents[1]


def test_generate_run_quote_roundtrip(tmp_path, capsys):
    data, out = tmp_path / "data", tmp_path / "out"
    assert main(["generate", "--out", str(data), "--n-issuers", "70", "--seed", "5"]) == 0
    assert main(["run", "--data", str(data), "--out", str(out)]) == 0
    for f in ("predictions.csv", "metrics.json", "report.html", "rejects.csv",
              "figures/calibration.png", "figures/examples.png"):  # fmt: skip
        assert (out / f).stat().st_size > 0, f
    metrics = json.loads((out / "metrics.json").read_text())
    assert "illiquid" in metrics["truth_metrics"]
    isin = pd.read_csv(out / "predictions.csv")["isin"].iloc[0]
    capsys.readouterr()
    assert main(["quote", isin, "--predictions", str(out / "predictions.csv")]) == 0
    assert "90% interval" in capsys.readouterr().out


def test_missing_input_files_exit_code_2(tmp_path, capsys):
    assert main(["run", "--data", str(tmp_path), "--out", str(tmp_path / "o")]) == 2
    assert "missing input file" in capsys.readouterr().err


def test_unknown_isin_quote(tmp_path):
    pd.DataFrame({"isin": ["A"]}).to_csv(tmp_path / "p.csv", index=False)
    assert main(["quote", "ZZZ", "--predictions", str(tmp_path / "p.csv")]) == 1


def test_submission_word_limit():
    text = (ROOT / "SUBMISSION.md").read_text()
    words = len(re.findall(r"\S+", text))
    assert words <= 800, f"SUBMISSION.md has {words} words (limit 800)"
