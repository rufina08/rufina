import json
import pytest
import models
from models import make_shipment, add_reference
from storage import Registry
from search import multi, by_product, by_status, by_destination, by_destination_exact
from sorting import sort_by_keys, binary_search
from report import summary, export_summary


def test_01_multi_empty(reg):
    ids = multi(reg)
    assert ids == set()
    assert isinstance(ids, set)


def test_02_multi_one_criterion(reg):
    ids = multi(reg, status="в пути")
    assert ids == by_status(reg, "в пути") == {2}
    assert multi(reg, status="в пути", date_from=None, date_to=None) == ids


def test_03_copy_not_link(reg):
    ids = by_product(reg, "АИ-92")
    ids.add(999)
    assert 999 not in reg.by_product["АИ-92"]
    assert reg.by_product["АИ-92"] == {1}


def test_04_add_reference_twice(reg):
    assert add_reference("products", "Керосин ТС-1") is True
    assert "Керосин ТС-1" in models.PRODUCTS
    assert add_reference("products", "Керосин ТС-1") is False

    with pytest.raises(KeyError):
        add_reference("no_such", "x")


def test_05_shipment_after_refill(reg):
    add_reference("products", "Керосин ТС-1")
    rec = make_shipment(
        reg.next_id(), "2026-11-30", "Керосин ТС-1", 1200, "НПЗ Омск", "жд", "план"
    )
    assert rec["product"] == "Керосин ТС-1"

    with pytest.raises(ValueError):
        make_shipment(
            99, "2026-11-30", "Керосин ТС-2", 100, "НПЗ Омск", "жд", "план"
        )


def test_06_destination_search(reg):
    assert by_destination(reg, "Омск") == {1, 3}
    assert by_destination(reg, "Войновка") == {2}
    assert by_destination(reg, "zzz") == set()
    assert by_destination(reg, "   ") == set()
    assert by_destination_exact(reg, "НПЗ Омск") == {1, 3}
    assert by_destination_exact(reg, "Омск") == set()


def test_07_delete_last_id(reg):
    add_reference("products", "Керосин ТС-1")
    rec = make_shipment(
        reg.next_id(), "2026-11-30", "Керосин ТС-1", 1200, "НПЗ Омск", "жд", "план"
    )
    reg.add(rec)

    assert reg.delete(6) is True
    assert "Керосин ТС-1" not in reg.by_product
    assert by_product(reg, "Керосин ТС-1") == set()
    assert reg.by_product["АИ-92"] == {1}


def test_08_volume_bounds(reg):
    with pytest.raises(ValueError):
        make_shipment(99, "2026-11-30", "АИ-92", 0, "НПЗ Омск", "жд", "план")

    with pytest.raises(ValueError):
        make_shipment(99, "2026-11-30", "АИ-92", 100001, "НПЗ Омск", "жд", "план")


def test_09_summary_and_export(reg, tmp_path):
    add_reference("products", "Керосин ТС-1")
    reg.add(
        make_shipment(
            reg.next_id(), "2026-11-30", "Керосин ТС-1", 1200, "НПЗ Омск", "жд", "план"
        )
    )

    ids = reg.all_ids()
    s = summary(reg, ids)
    assert sum(s["volume_by_product"].values()) == sum(s["volume_by_status"].values()) == 18700
    assert s["unique_destinations"] == 4

    out_file = tmp_path / "summary_test.json"
    assert export_summary(reg, ids, str(out_file)) is True
    with open(out_file, encoding="utf-8") as fh:
        assert json.load(fh) == s

    empty_reg = Registry(str(tmp_path / "empty.json"))
    empty_out = tmp_path / "summary_empty.json"
    assert export_summary(empty_reg, set(), str(empty_out)) is False
    assert not empty_out.exists()


def test_10_persistence(reg):
    r2 = Registry(reg.path)
    assert r2.records == reg.records
    assert r2.by_product == reg.by_product
    assert r2.by_status == reg.by_status


def test_11_new_ops(reg):
    assert reg.edit(5, status="погрузка") is True
    assert 5 not in reg.by_status.get("план", set())
    assert 5 in reg.by_status["погрузка"]
    assert reg.records[5]["status"] == "погрузка"

    s = summary(reg, reg.all_ids())
    assert s["volume_by_status"]["погрузка"] == 2700

    ok, reason = reg.remove_reference("statuses", "доставлено")
    assert ok is False and "by_status" in reason

    assert add_reference("products", "Тест-маркер") is True
    ok, reason = reg.remove_reference("products", "Тест-маркер")
    assert ok is True and "Тест-маркер" not in models.PRODUCTS

    ids_sorted = sort_by_keys(reg, reg.all_ids(), "date")
    assert binary_search(reg, ids_sorted, "date", "2026-11-20") == 4
    assert binary_search(reg, ids_sorted, "date", "2026-12-31") is None

    with pytest.raises(ValueError):
        sort_by_keys(reg, reg.all_ids(), "product ")


@pytest.mark.parametrize("bad_date", [
    "", "   ", "30.11.2026", "2026/11/30", "2026-13-01", "2026-02-30", "не-дата"
])
def test_12_bad_dates_rejected(bad_date):
    with pytest.raises(ValueError):
        make_shipment(1, bad_date, "АИ-92", 1000, "НПЗ Омск", "жд", "план")


@pytest.mark.parametrize("bad_dest", ["", "   ", "\t\n"])
def test_13_empty_destination_rejected(bad_dest):
    with pytest.raises(ValueError):
        make_shipment(1, "2026-11-30", "АИ-92", 1000, bad_dest, "жд", "план")


@pytest.mark.parametrize("bad_vol", [0, -0.01, -500, 100_000.1, float("nan"), float("inf")])
def test_14_bad_volumes_rejected(bad_vol):
    with pytest.raises(ValueError):
        make_shipment(1, "2026-11-30", "АИ-92", bad_vol, "НПЗ Омск", "жд", "план")


def test_15_inverted_ranges_and_missing_ids(reg):
    assert multi(reg, date_from="2026-12-31", date_to="2026-01-01") == set()
    assert multi(reg, volume_lo=9000, volume_hi=1000) == set()
    assert reg.get(999) is None
    assert reg.delete(999) is False
    assert reg.edit(999, status="план") is False
    assert reg.edit(1) is True
    with pytest.raises(KeyError):
        reg.remove_reference("unknown_dict", "АИ-92")


def test_16_corrupted_index_and_rebuild_recovery(reg):
    reg.by_product["АИ-92"] = set()
    assert by_product(reg, "АИ-92") == set()
    s_broken = summary(reg, by_product(reg, "АИ-92"))
    assert s_broken["shipments"] == 0
    assert sum(s_broken["volume_by_product"].values()) == 0.0
    reg._rebuild_indexes()
    assert by_product(reg, "АИ-92") == {1}

