import os

import build_site


def _build(tmp_path, monkeypatch, ga_id=""):
    monkeypatch.setattr(build_site, "OUT", str(tmp_path / "_site"))
    monkeypatch.setenv("GA_MEASUREMENT_ID", ga_id)
    build_site.main()
    with open(os.path.join(build_site.OUT, "index.html"), encoding="utf-8") as f:
        return f.read()


def test_static_home_has_no_server_links(tmp_path, monkeypatch):
    html = _build(tmp_path, monkeypatch)
    assert "/dashboard" not in html and "HIVE_STATUS_URL" not in html
    assert 'href="static/css/home.css"' in html
    assert "googletagmanager" not in html
    assert os.path.isfile(os.path.join(build_site.OUT, "static", "js", "home.js"))
    assert os.path.isfile(os.path.join(build_site.OUT, ".nojekyll"))


def test_static_home_with_analytics(tmp_path, monkeypatch):
    html = _build(tmp_path, monkeypatch, "G-TEST123")
    assert "gtag/js?id=G-TEST123" in html and "Google Analytics" in html


def test_flask_home_analytics_off_by_default(client):
    assert b"googletagmanager" not in client.get("/").data
