"""Unit tests untuk seluruh aturan kompatibilitas deterministik di app/compat_rules.py."""

from __future__ import annotations

from app.compat_rules import (
    check_cooler_casing_height,
    check_cooler_cpu_socket,
    check_cpu_motherboard_socket,
    check_display_output,
    check_gpu_casing_length,
    check_motherboard_casing_form_factor,
    check_motherboard_ram_ddr,
    check_psu_wattage,
    evaluate_build_compatibility,
)


def _sample_parts():
    cpu = {
        "part_id": "CPU-0001",
        "nama": "AMD Ryzen 5 5600",
        "kategori": "cpu",
        "spesifikasi": {"socket": "AM4", "tdp_watt": 65, "igpu": False},
    }
    mb = {
        "part_id": "MB-0001",
        "nama": "MSI B550M Pro",
        "kategori": "motherboard",
        "spesifikasi": {"socket": "AM4", "form_factor": "mATX", "ddr_type": "DDR4"},
    }
    ram = {
        "part_id": "RAM-0001",
        "nama": "Corsair Vengeance 16GB DDR4",
        "kategori": "ram",
        "spesifikasi": {"ddr_type": "DDR4", "capacity_gb": 16},
    }
    gpu = {
        "part_id": "GPU-0001",
        "nama": "ASUS RTX 4060 Dual 8GB",
        "kategori": "gpu",
        "spesifikasi": {"tdp_watt": 115, "length_mm": 227},
    }
    psu = {
        "part_id": "PSU-0001",
        "nama": "Cooler Master MWE 550W",
        "kategori": "psu",
        "spesifikasi": {"watt": 550},
    }
    casing = {
        "part_id": "CAS-0001",
        "nama": "Montech Air 100",
        "kategori": "casing",
        "spesifikasi": {
            "form_factor_support": ["mATX", "ITX"],
            "max_gpu_length_mm": 330,
            "max_cooler_height_mm": 161,
        },
    }
    cooler_air = {
        "part_id": "COL-0001",
        "nama": "DeepCool AK400",
        "kategori": "cooler",
        "spesifikasi": {
            "type": "air",
            "socket_support": ["AM4", "AM5", "LGA1700"],
            "height_mm": 155,
            "radiator_mm": None,
        },
    }
    return cpu, mb, ram, gpu, psu, casing, cooler_air


def test_cpu_motherboard_socket():
    cpu, mb, *_ = _sample_parts()
    ok, _ = check_cpu_motherboard_socket(cpu, mb)
    assert ok is True

    mb_wrong = {**mb, "spesifikasi": {**mb["spesifikasi"], "socket": "LGA1700"}}
    ok2, msg2 = check_cpu_motherboard_socket(cpu, mb_wrong)
    assert ok2 is False
    assert "AM4" in msg2 and "LGA1700" in msg2


def test_motherboard_ram_ddr():
    _, mb, ram, *_ = _sample_parts()
    ok, _ = check_motherboard_ram_ddr(mb, ram)
    assert ok is True

    ram_ddr5 = {**ram, "spesifikasi": {"ddr_type": "DDR5", "capacity_gb": 32}}
    ok2, msg2 = check_motherboard_ram_ddr(mb, ram_ddr5)
    assert ok2 is False
    assert "DDR4" in msg2 and "DDR5" in msg2


def test_psu_wattage():
    cpu, _, _, gpu, psu, _, _ = _sample_parts()
    # (65 + 115 + 100) * 1.3 = 364W <= 550W
    ok, _ = check_psu_wattage(psu, cpu, gpu)
    assert ok is True

    gpu_heavy = {**gpu, "spesifikasi": {"tdp_watt": 320, "length_mm": 320}}
    # (65 + 320 + 100) * 1.3 = 631W > 550W
    ok2, msg2 = check_psu_wattage(psu, cpu, gpu_heavy)
    assert ok2 is False
    assert "550W" in msg2


def test_motherboard_casing_form_factor():
    _, mb, _, _, _, casing, _ = _sample_parts()
    ok, _ = check_motherboard_casing_form_factor(mb, casing)
    assert ok is True

    mb_atx = {**mb, "spesifikasi": {**mb["spesifikasi"], "form_factor": "ATX"}}
    ok2, _ = check_motherboard_casing_form_factor(mb_atx, casing)
    assert ok2 is False


def test_gpu_casing_length():
    _, _, _, gpu, _, casing, _ = _sample_parts()
    ok, _ = check_gpu_casing_length(gpu, casing)
    assert ok is True

    gpu_long = {**gpu, "spesifikasi": {**gpu["spesifikasi"], "length_mm": 360}}
    ok2, _ = check_gpu_casing_length(gpu_long, casing)
    assert ok2 is False


def test_cooler_cpu_socket():
    cpu, _, _, _, _, _, cooler = _sample_parts()
    ok, _ = check_cooler_cpu_socket(cooler, cpu)
    assert ok is True

    cooler_intel = {
        **cooler,
        "spesifikasi": {**cooler["spesifikasi"], "socket_support": ["LGA1700", "LGA1200"]},
    }
    ok2, _ = check_cooler_cpu_socket(cooler_intel, cpu)
    assert ok2 is False


def test_cooler_casing_height_air_and_aio():
    _, _, _, _, _, casing, cooler_air = _sample_parts()
    ok, _ = check_cooler_casing_height(cooler_air, casing)
    assert ok is True

    cooler_tall = {
        **cooler_air,
        "spesifikasi": {**cooler_air["spesifikasi"], "height_mm": 170},
    }
    ok_tall, _ = check_cooler_casing_height(cooler_tall, casing)
    assert ok_tall is False

    # Cooler AIO harus mengabaikan height_mm
    cooler_aio = {
        "part_id": "COL-0099",
        "nama": "DeepCool LS520 AIO",
        "kategori": "cooler",
        "spesifikasi": {
            "type": "AIO",
            "socket_support": ["AM4", "AM5", "LGA1700"],
            "height_mm": 999,
            "radiator_mm": 240,
        },
    }
    ok_aio, msg_aio = check_cooler_casing_height(cooler_aio, casing)
    assert ok_aio is True
    assert "AIO" in msg_aio


def test_display_output_igpu_requirement():
    cpu, _, _, gpu, _, _, _ = _sample_parts()
    # CPU tanpa iGPU + tanpa GPU => error
    ok_fail, _ = check_display_output(cpu, None)
    assert ok_fail is False

    # CPU tanpa iGPU + ada GPU => ok
    ok_gpu, _ = check_display_output(cpu, gpu)
    assert ok_gpu is True

    # CPU dengan iGPU + tanpa GPU => ok
    cpu_igpu = {**cpu, "spesifikasi": {**cpu["spesifikasi"], "igpu": True}}
    ok_igpu, _ = check_display_output(cpu_igpu, None)
    assert ok_igpu is True


def test_evaluate_full_build():
    parts = list(_sample_parts())
    result = evaluate_build_compatibility(parts)
    assert result["compatible"] is True
    assert result["errors"] == []
    assert result["total_checks"] == 8
