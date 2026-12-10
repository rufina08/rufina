import json
import pytest
import models
from models import make_shipment, add_reference
from storage import Registry
from search import multi, by_product, by_status, by_destination, by_destination_exact
from sorting import sort_by_keys, binary_search
from report import summary, export_summary

def test_01_multi_empty(reg):
    """Ни одного критерия: возвращается пустое множество set(), а не None."""
    ids = multi(reg)
    assert ids == set()
    assert isinstance(ids, set)

def test_02_multi_one_criterion(reg):
    """None-старт пересечения и игнорирование пустых границ."""
    ids = multi(reg, status="в пути")
    assert ids == by_status(reg, "в пути") == {2}
    assert multi(reg, status="в пути", date_from=None, date_to=None) == ids

def test_03_copy_not_link(reg):
    """by_product возвращает копию множества, не затрагивая внутренний индекс."""
    ids = by_product(reg, "АИ-92")
    ids.add(999)
    assert 999 not in reg.by_product["АИ-92"]
    assert reg.by_product["АИ-92"] == {1}

def test_04_add_reference_twice(reg):
    """Первое пополнение — True, повторное — False, неизвестный справочник — KeyError."""
    assert add_reference("products", "Керосин ТС-1") is True
    assert "Керосин ТС-1" in models.PRODUCTS
    assert add_reference("products", "Керосин ТС-1") is False

    with pytest.raises(KeyError):
        add_reference("no_such", "x")

def test_05_shipment_after_refill(reg):
    """Создание записи с новым продуктом работает сразу без перезапуска."""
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
    """Поиск по подстроке (by_destination) и точный поиск (by_destination_exact)."""
    assert by_destination(reg, "Омск") == {1, 3}
    assert by_destination(reg, "Войновка") == {2}
    assert by_destination(reg, "zzz") == set()
    assert by_destination(reg, "   ") == set()
    assert by_destination_exact(reg, "НПЗ Омск") == {1, 3}
    assert by_destination_exact(reg, "Омск") == set()

def test_07_delete_last_id(reg):
    """При удалении последнего носителя ключ полностью исчезает из индекса."""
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
    """Проверка границ объёма (0; 100000]."""
    with pytest.raises(ValueError):
        make_shipment(99, "2026-11-30", "АИ-92", 0, "НПЗ Омск", "жд", "план")

    with pytest.raises(ValueError):
        make_shipment(99, "2026-11-30", "АИ-92", 100001, "НПЗ Омск", "жд", "план")

def test_09_summary_and_export(reg, tmp_path):
    """Контрольное равенство сводки, экспорт в JSON и отказ на пустом реестре."""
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
    """Повторная загрузка с диска восстанавливает записи и индексы."""
    r2 = Registry(reg.path)
    assert r2.records == reg.records
    assert r2.by_product == reg.by_product
    assert r2.by_status == reg.by_status

def test_11_new_ops(reg):
    """Редактирование записи (edit), удаление из справочника и бинарный поиск."""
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
