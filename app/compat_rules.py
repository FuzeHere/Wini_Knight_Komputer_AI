"""Aturan kompatibilitas komponen PC murni Python (deterministik, tanpa LLM).

Setiap fungsi aturan mengembalikan tuple (bool, pesan_bahasa_indonesia).
"""

from __future__ import annotations

import math
from typing import Any


def _specs(part: dict[str, Any]) -> dict[str, Any]:
    return part.get("spesifikasi", {}) or {}


def check_cpu_motherboard_socket(
    cpu: dict[str, Any], motherboard: dict[str, Any]
) -> tuple[bool, str]:
    """Memeriksa kesesuaian socket CPU dengan socket Motherboard."""
    cpu_socket = str(_specs(cpu).get("socket", "")).strip().upper()
    mb_socket = str(_specs(motherboard).get("socket", "")).strip().upper()
    if not cpu_socket or not mb_socket:
        return False, "Informasi socket CPU atau Motherboard tidak lengkap."
    if cpu_socket == mb_socket:
        return (
            True,
            f"Kompatibel: Socket CPU ({cpu_socket}) cocok dengan Motherboard ({mb_socket}).",
        )
    return (
        False,
        f"Tidak kompatibel: Socket CPU ({cpu_socket}) berbeda dengan socket Motherboard ({mb_socket}).",
    )


def check_motherboard_ram_ddr(
    motherboard: dict[str, Any], ram: dict[str, Any]
) -> tuple[bool, str]:
    """Memeriksa kesesuaian tipe DDR Motherboard dengan RAM."""
    mb_ddr = str(_specs(motherboard).get("ddr_type", "")).strip().upper()
    ram_ddr = str(_specs(ram).get("ddr_type", "")).strip().upper()
    if not mb_ddr or not ram_ddr:
        return False, "Informasi tipe DDR pada Motherboard atau RAM tidak lengkap."
    if mb_ddr == ram_ddr:
        return (
            True,
            f"Kompatibel: Tipe memori Motherboard ({mb_ddr}) cocok dengan RAM ({ram_ddr}).",
        )
    return (
        False,
        f"Tidak kompatibel: Motherboard mendukung {mb_ddr}, sedangkan RAM bertipe {ram_ddr}.",
    )


def check_psu_wattage(
    psu: dict[str, Any],
    cpu: dict[str, Any],
    gpu: dict[str, Any] | None = None,
) -> tuple[bool, str]:
    """Memeriksa apakah PSU watt >= (TDP CPU + TDP GPU + 100W baseline) * 1.3."""
    psu_watt = int(_specs(psu).get("watt", 0))
    cpu_tdp = int(_specs(cpu).get("tdp_watt", 0))
    gpu_tdp = int(_specs(gpu).get("tdp_watt", 0)) if gpu else 0
    required_watt = math.ceil((cpu_tdp + gpu_tdp + 100) * 1.3)

    if psu_watt >= required_watt:
        return (
            True,
            f"Kompatibel: Daya PSU {psu_watt}W mencukupi kebutuhan minimal {required_watt}W "
            f"(TDP CPU {cpu_tdp}W + GPU {gpu_tdp}W + 100W baseline x 1,3).",
        )
    return (
        False,
        f"Tidak kompatibel: Daya PSU {psu_watt}W kurang dari kebutuhan minimal {required_watt}W "
        f"(TDP CPU {cpu_tdp}W + GPU {gpu_tdp}W + 100W baseline x 1,3).",
    )


def check_motherboard_casing_form_factor(
    motherboard: dict[str, Any], casing: dict[str, Any]
) -> tuple[bool, str]:
    """Memeriksa apakah form factor Motherboard didukung oleh Casing."""
    mb_ff = str(_specs(motherboard).get("form_factor", "")).strip()
    supported = [str(f).strip() for f in _specs(casing).get("form_factor_support", [])]
    supported_upper = {f.upper() for f in supported}

    if not mb_ff or not supported:
        return False, "Informasi form factor Motherboard atau dukungan Casing tidak lengkap."
    if mb_ff.upper() in supported_upper:
        return (
            True,
            f"Kompatibel: Form factor Motherboard ({mb_ff}) didukung oleh Casing ({', '.join(supported)}).",
        )
    return (
        False,
        f"Tidak kompatibel: Form factor Motherboard ({mb_ff}) tidak masuk dukungan Casing ({', '.join(supported)}).",
    )


def check_gpu_casing_length(
    gpu: dict[str, Any], casing: dict[str, Any]
) -> tuple[bool, str]:
    """Memeriksa apakah panjang GPU <= batas panjang GPU maksimum Casing."""
    gpu_len = int(_specs(gpu).get("length_mm", 0))
    max_len = int(_specs(casing).get("max_gpu_length_mm", 0))
    if gpu_len <= 0 or max_len <= 0:
        return False, "Informasi panjang GPU atau batas ruang GPU Casing tidak lengkap."
    if gpu_len <= max_len:
        return (
            True,
            f"Kompatibel: Panjang GPU ({gpu_len} mm) muat pada Casing (maks {max_len} mm).",
        )
    return (
        False,
        f"Tidak kompatibel: Panjang GPU ({gpu_len} mm) melebihi batas ruang Casing ({max_len} mm).",
    )


def check_cooler_cpu_socket(
    cooler: dict[str, Any], cpu: dict[str, Any]
) -> tuple[bool, str]:
    """Memeriksa apakah daftar socket_support Cooler mencakup socket CPU."""
    cpu_socket = str(_specs(cpu).get("socket", "")).strip().upper()
    supported = [str(s).strip() for s in _specs(cooler).get("socket_support", [])]
    supported_upper = {s.upper() for s in supported}

    if not cpu_socket or not supported:
        return False, "Informasi socket CPU atau dukungan socket Cooler tidak lengkap."
    if cpu_socket in supported_upper:
        return (
            True,
            f"Kompatibel: Cooler mendukung socket CPU {cpu_socket}.",
        )
    return (
        False,
        f"Tidak kompatibel: Cooler hanya mendukung socket ({', '.join(supported)}), tidak mendukung {cpu_socket}.",
    )


def check_cooler_casing_height(
    cooler: dict[str, Any], casing: dict[str, Any]
) -> tuple[bool, str]:
    """Memeriksa tinggi Cooler terhadap Casing. Untuk Cooler AIO, height_mm diabaikan."""
    cooler_type = str(_specs(cooler).get("type", "air")).strip().lower()
    if cooler_type == "aio":
        rad = _specs(cooler).get("radiator_mm")
        rad_info = f" (radiator {rad} mm)" if rad else ""
        return (
            True,
            f"Kompatibel: Cooler bertipe AIO{rad_info}, sehingga pengecekan tinggi heatsink (height_mm) diabaikan.",
        )

    cooler_h = _specs(cooler).get("height_mm")
    max_h = _specs(casing).get("max_cooler_height_mm")
    if cooler_h is None or max_h is None:
        return False, "Informasi tinggi Air Cooler atau batas tinggi Cooler Casing tidak lengkap."

    cooler_h_int = int(cooler_h)
    max_h_int = int(max_h)
    if cooler_h_int <= max_h_int:
        return (
            True,
            f"Kompatibel: Tinggi Air Cooler ({cooler_h_int} mm) muat pada Casing (maks {max_h_int} mm).",
        )
    return (
        False,
        f"Tidak kompatibel: Tinggi Air Cooler ({cooler_h_int} mm) melebihi batas Casing ({max_h_int} mm).",
    )


def check_display_output(
    cpu: dict[str, Any], gpu: dict[str, Any] | None = None
) -> tuple[bool, str]:
    """Memeriksa ketersediaan output grafis (iGPU pada CPU atau GPU diskrit)."""
    has_igpu = bool(_specs(cpu).get("igpu", False))
    if gpu is not None:
        return (
            True,
            f"Kompatibel: Rakitan memiliki GPU diskrit ({gpu.get('nama', 'GPU')}) untuk output tampilan.",
        )
    if has_igpu:
        return (
            True,
            f"Kompatibel: CPU ({cpu.get('nama', 'CPU')}) memiliki iGPU sehingga dapat menyala tanpa GPU diskrit.",
        )
    return (
        False,
        f"Tidak kompatibel: CPU ({cpu.get('nama', 'CPU')}) tidak memiliki iGPU dan belum ada GPU diskrit yang dipilih.",
    )


def evaluate_build_compatibility(parts: list[dict[str, Any]]) -> dict[str, Any]:
    """Menjalankan seluruh aturan kompatibilitas yang berlaku untuk daftar komponen."""
    by_cat: dict[str, list[dict[str, Any]]] = {}
    for p in parts:
        cat = str(p.get("kategori", "")).lower()
        by_cat.setdefault(cat, []).append(p)

    cpu = by_cat.get("cpu", [None])[0]
    mb = by_cat.get("motherboard", [None])[0]
    rams = by_cat.get("ram", [])
    gpu = by_cat.get("gpu", [None])[0]
    psu = by_cat.get("psu", [None])[0]
    casing = by_cat.get("casing", [None])[0]
    cooler = by_cat.get("cooler", [None])[0]

    checks: list[dict[str, Any]] = []
    errors: list[str] = []

    def _record(rule_name: str, ok: bool, message: str) -> None:
        checks.append({"aturan": rule_name, "ok": ok, "pesan": message})
        if not ok:
            errors.append(message)

    if cpu and mb:
        ok, msg = check_cpu_motherboard_socket(cpu, mb)
        _record("cpu_motherboard_socket", ok, msg)

    if mb and rams:
        for ram in rams:
            ok, msg = check_motherboard_ram_ddr(mb, ram)
            _record("motherboard_ram_ddr", ok, msg)

    if psu and cpu:
        ok, msg = check_psu_wattage(psu, cpu, gpu)
        _record("psu_wattage", ok, msg)

    if mb and casing:
        ok, msg = check_motherboard_casing_form_factor(mb, casing)
        _record("motherboard_casing_form_factor", ok, msg)

    if gpu and casing:
        ok, msg = check_gpu_casing_length(gpu, casing)
        _record("gpu_casing_length", ok, msg)

    if cooler and cpu:
        ok, msg = check_cooler_cpu_socket(cooler, cpu)
        _record("cooler_cpu_socket", ok, msg)

    if cooler and casing:
        ok, msg = check_cooler_casing_height(cooler, casing)
        _record("cooler_casing_height", ok, msg)

    if cpu:
        ok, msg = check_display_output(cpu, gpu)
        _record("display_output_igpu_or_gpu", ok, msg)

    return {
        "compatible": len(errors) == 0,
        "total_checks": len(checks),
        "checks": checks,
        "errors": errors,
    }
