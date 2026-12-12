import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("import_check", Path(__file__).with_name("import_check.py"))
ic = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ic)


def _unit(root, folder, files):
    d = root / folder
    d.mkdir(parents=True)
    for name, body in files.items():
        (d / name).parent.mkdir(parents=True, exist_ok=True)
        (d / name).write_text(body)


def test_repo_follows_the_rules():
    assert ic.check() == []


def test_upward_import_internal_import_and_feature_to_feature_are_caught(tmp_path):
    _unit(tmp_path, "shared/rules", {"rules.py": ""})
    _unit(tmp_path, "data/sources/meter", {"meter.py": "import ledger\n", "parse_csv.py": ""})
    _unit(tmp_path, "features/ledger", {"ledger.py": "import rules\nimport meter\nimport cleaning\n"})
    _unit(tmp_path, "features/cleaning", {"cleaning.py": "import parse_csv\n"})
    problems = ic.check(tmp_path)
    found = "\n".join(problems)
    assert "data/sources may not import features/ledger" in found
    assert "feature imports another feature features/cleaning" in found
    assert "internal of data/sources/meter" in found
    assert not any("shared/rules" in p for p in problems)  # shared is open to all
