import plant_ledger_report as r


def test_inr_format():
    assert r.inr(9500) == "₹9,500"
    assert r.inr(185000) == "₹1.85 lakh"
    assert r.inr(3.4e7) == "₹3.40 crore"


def test_report_smoke(sample_dir, tmp_path):
    import plant_daily
    plant_daily.run(sample_dir, tmp_path, as_of="2026-05-26")
    html = (tmp_path / "morning_ledger.html").read_text()
    assert html.startswith("<!DOCTYPE html>") and "the plant lost" in html and "<svg" in html
