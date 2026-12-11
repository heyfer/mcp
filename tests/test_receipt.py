"""Unit tests of the verifiable receipts (no network)."""

from datetime import datetime, timezone

from ine_mcp.receipt import RevisionLedger, api_url, build_receipt, content_sha256

AT = datetime(2026, 12, 11, 9, 0, tzinfo=timezone.utc)


def test_api_url_keeps_repeated_params_in_order():
    url = api_url("https://servicios.ine.es/wstempus/js/ES", "DATOS_TABLA/4247",
                  [("tv", "3:1"), ("tv", "70:9009"), ("nult", "1")])
    assert url == ("https://servicios.ine.es/wstempus/js/ES/DATOS_TABLA/4247"
                   "?tv=3%3A1&tv=70%3A9009&nult=1")


def test_hash_ignores_key_order_and_number_spelling():
    a = {"Data": [{"Valor": 12.0, "Fecha": 1700000000000}]}
    b = {"Data": [{"Fecha": 1700000000000, "Valor": 12}]}
    assert content_sha256(a) == content_sha256(b)


def test_hash_changes_when_a_value_changes():
    assert content_sha256({"Valor": 12.3}) != content_sha256({"Valor": 12.4})


def test_known_hash_is_stable_across_implementations():
    # sha256 of the bytes {"Data":[{"Fecha":1700000000000,"Valor":12.3}]}
    assert content_sha256({"Data": [{"Fecha": 1700000000000, "Valor": 12.3}]}) == (
        "b4bd72a20dfaa22317eb80f067ff7db527d52e1383a5814495b96b6735bebbbd"
    )


def test_receipt_fields():
    r = build_receipt("https://x/DATOS_TABLA/1?nult=1", {"Data": []}, AT)
    assert r["api_url"] == "https://x/DATOS_TABLA/1?nult=1"
    assert r["retrieved_at"] == "2026-12-11T09:00:00Z"
    assert r["sha256"] == content_sha256({"Data": []})
    assert "revision" not in r


def test_ledger_reports_first_seen_unchanged_and_changed():
    ledger = RevisionLedger()
    url = "https://x/DATOS_TABLA/1?nult=1"
    assert build_receipt(url, {"v": 1}, AT, ledger)["revision"] == {"status": "first_seen"}
    assert build_receipt(url, {"v": 1}, AT, ledger)["revision"]["status"] == "unchanged"
    rev = build_receipt(url, {"v": 2}, AT, ledger)["revision"]
    assert rev["status"] == "changed"
    assert rev["previous_sha256"] == content_sha256({"v": 1})
    assert rev["previous_retrieved_at"] == "2026-12-11T09:00:00Z"


def test_ledger_is_bounded():
    ledger = RevisionLedger(max_entries=2)
    for u in ("a", "b", "c"):
        ledger.observe(u, "h", "t")
    assert ledger.observe("a", "h", "t") == {"status": "first_seen"}
