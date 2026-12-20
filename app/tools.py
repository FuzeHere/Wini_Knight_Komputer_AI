"""Tool deterministik yang di-expose ke LLM untuk konsultasi katalog Wini Knight Komputer."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from langchain_core.tools import StructuredTool

from app.compat_rules import (
    check_cooler_casing_height,
    check_cooler_cpu_socket,
    check_gpu_casing_length,
    check_motherboard_casing_form_factor,
    check_motherboard_ram_ddr,
    check_psu_wattage,
    evaluate_build_compatibility,
)
from app.db import get_part_by_id, get_parts_by_ids, search_parts_db

logger = logging.getLogger(__name__)


def get_price(part_id: str, db_path: Path | str | None = None) -> dict[str, Any]:
    """Mengambil informasi harga, stok, dan detail ringkas satu komponen berdasarkan part_id."""
    part = get_part_by_id(part_id, db_path=db_path)
    if part is None:
        return {
            "found": False,
            "part_id": part_id,
            "pesan": f"Komponen dengan part_id '{part_id}' tidak ditemukan di katalog Wini Knight Komputer.",
        }
    return {
        "found": True,
        "part_id": part["part_id"],
        "nama": part["nama"],
        "brand": part["brand"],
        "kategori": part["kategori"],
        "harga": part["harga"],
        "stok": part["stok"],
        "garansi_bulan": part["garansi_bulan"],
        "updated_at": part["updated_at"],
    }


def search_parts(
    kategori: str,
    max_harga: int,
    tag: str | None = None,
    db_path: Path | str | None = None,
) -> list[dict[str, Any]]:
    """Mencari daftar komponen di katalog berdasarkan kategori, harga maksimal (IDR), dan tag opsional."""
    results = search_parts_db(
        kategori=kategori,
        max_harga=max_harga,
        tag=tag,
        limit=12,
        only_in_stock=False,
        db_path=db_path,
    )
    return [
        {
            "part_id": p["part_id"],
            "nama": p["nama"],
            "brand": p["brand"],
            "kategori": p["kategori"],
            "harga": p["harga"],
            "stok": p["stok"],
            "garansi_bulan": p["garansi_bulan"],
            "spesifikasi": p["spesifikasi"],
            "tags": p["tags"],
        }
        for p in results
    ]


def check_compatibility(
    part_ids: list[str], db_path: Path | str | None = None
) -> dict[str, Any]:
    """Memeriksa kompatibilitas sekumpulan part_id menggunakan aturan deterministik."""
    if not part_ids:
        return {
            "compatible": False,
            "missing_part_ids": [],
            "checks": [],
            "errors": ["Daftar part_ids kosong."],
        }

    parts = get_parts_by_ids(part_ids, db_path=db_path)
    found_ids = {p["part_id"].upper() for p in parts}
    missing = [pid for pid in part_ids if pid.strip().upper() not in found_ids]

    eval_result = evaluate_build_compatibility(parts)
    if missing:
        eval_result["compatible"] = False
        eval_result["errors"].append(
            f"Komponen tidak ditemukan di katalog: {', '.join(missing)}."
        )

    eval_result["missing_part_ids"] = missing
    eval_result["checked_parts"] = [
        {"part_id": p["part_id"], "nama": p["nama"], "kategori": p["kategori"]}
        for p in parts
    ]
    return eval_result


def calculate_total(
    part_ids: list[str], db_path: Path | str | None = None
) -> dict[str, Any]:
    """Menghitung total harga seluruh komponen dalam part_ids dari database terbaru."""
    if not part_ids:
        return {
            "items": [],
            "missing_part_ids": [],
            "total_harga": 0,
            "jumlah_item": 0,
        }

    parts = get_parts_by_ids(part_ids, db_path=db_path)
    found_ids = {p["part_id"].upper() for p in parts}
    missing = [pid for pid in part_ids if pid.strip().upper() not in found_ids]

    items = [
        {
            "part_id": p["part_id"],
            "nama": p["nama"],
            "kategori": p["kategori"],
            "harga": p["harga"],
            "stok": p["stok"],
        }
        for p in parts
    ]
    total_harga = sum(item["harga"] for item in items)
    return {
        "items": items,
        "missing_part_ids": missing,
        "total_harga": total_harga,
        "jumlah_item": len(items),
    }


def get_stock(part_id: str, db_path: Path | str | None = None) -> int:
    """Mengembalikan jumlah stok tersedia untuk part_id tertentu (0 jika tidak ditemukan)."""
    part = get_part_by_id(part_id, db_path=db_path)
    if part is None:
        return 0
    return int(part["stok"])


def _compact_part(p: dict[str, Any]) -> dict[str, Any]:
    return {
        "part_id": p["part_id"],
        "nama": p["nama"],
        "brand": p["brand"],
        "kategori": p["kategori"],
        "harga": p["harga"],
        "stok": p["stok"],
        "garansi_bulan": p["garansi_bulan"],
        "spesifikasi": p["spesifikasi"],
    }


def _is_ssd(part: dict[str, Any]) -> bool:
    spec_type = str(part.get("spesifikasi", {}).get("type", "")).strip().lower()
    nama = str(part.get("nama", "")).strip().lower()
    return ("ssd" in spec_type) or ("nvme" in spec_type) or ("ssd" in nama) or ("nvme" in nama)


def _is_hdd(part: dict[str, Any]) -> bool:
    spec_type = str(part.get("spesifikasi", {}).get("type", "")).strip().lower()
    nama = str(part.get("nama", "")).strip().lower()
    return ("hdd" in spec_type) or ("hdd" in nama)


def recommend_build(
    budget: int,
    use_case: str = "office",
    db_path: Path | str | None = None,
) -> dict[str, Any]:
    """Menyusun rekomendasi rakitan PC 1 sistem lengkap yang deterministik dan terjamin kompatibel.

    Selalu memilih komponen berstok (> 0) untuk kategori wajib (CPU, Motherboard, RAM, Storage,
    PSU, Casing, Cooler, serta GPU diskrit jika dibutuhkan oleh use_case atau CPU tanpa iGPU),
    memprioritaskan SSD sebagai storage utama dan menambahkan storage ke-2 (opsi HDD jika ada
    spare budget, atau SSD tambahan bila cocok), memverifikasi seluruh aturan kompatibilitas,
    dan mengoptimalkan komponen sesuai budget.
    """
    budget_int = int(budget)
    use_case_norm = (use_case or "office").strip().lower()
    needs_gpu = any(
        kw in use_case_norm
        for kw in (
            "gaming",
            "game",
            "editing",
            "render",
            "desain",
            "3d",
            "ai",
            "stream",
            "streaming",
            "live",
            "konten",
            "content",
            "creator",
            "video",
        )
    )

    catalog: dict[str, list[dict[str, Any]]] = {}
    for cat in ("cpu", "motherboard", "ram", "gpu", "storage", "psu", "casing", "cooler"):
        catalog[cat] = search_parts_db(
            kategori=cat,
            max_harga=None,
            limit=250,
            only_in_stock=True,
            db_path=db_path,
        )

    ssd_storages = [s for s in catalog["storage"] if _is_ssd(s)]
    hdd_storages = [s for s in catalog["storage"] if _is_hdd(s)]
    primary_storage_pool = ssd_storages if ssd_storages else catalog["storage"]

    required_base = ("cpu", "motherboard", "ram", "storage", "psu", "casing", "cooler")
    missing_cats = [c for c in required_base if not catalog[c]]
    if needs_gpu and not catalog["gpu"]:
        missing_cats.append("gpu")
    if missing_cats:
        return {
            "found": False,
            "within_budget": False,
            "budget": budget_int,
            "use_case": use_case_norm,
            "pesan": f"Stok komponen untuk kategori berikut sedang kosong: {', '.join(missing_cats)}.",
            "parts": [],
            "part_ids": [],
            "total_harga": 0,
            "sisa_budget": budget_int,
            "compatibility": None,
        }

    def _first_valid_build_for_cpu(
        cpu: dict[str, Any], require_gpu: bool
    ) -> dict[str, dict[str, Any]] | None:
        cpu_socket = str(cpu["spesifikasi"].get("socket", "")).strip().upper()
        has_igpu = bool(cpu["spesifikasi"].get("igpu", False))
        use_gpu = require_gpu or (not has_igpu)

        mb = next(
            (
                m
                for m in catalog["motherboard"]
                if str(m["spesifikasi"].get("socket", "")).strip().upper() == cpu_socket
            ),
            None,
        )
        if mb is None:
            return None

        ram = next(
            (r for r in catalog["ram"] if check_motherboard_ram_ddr(mb, r)[0]),
            None,
        )
        if ram is None:
            return None

        storage = primary_storage_pool[0]
        gpu: dict[str, Any] | None = None
        if use_gpu:
            if not catalog["gpu"]:
                return None
            gpu = catalog["gpu"][0]

        psu = next(
            (p for p in catalog["psu"] if check_psu_wattage(p, cpu, gpu)[0]),
            None,
        )
        if psu is None:
            return None

        casing = next(
            (
                c
                for c in catalog["casing"]
                if check_motherboard_casing_form_factor(mb, c)[0]
                and (gpu is None or check_gpu_casing_length(gpu, c)[0])
            ),
            None,
        )
        if casing is None:
            return None

        cooler = next(
            (
                col
                for col in catalog["cooler"]
                if check_cooler_cpu_socket(col, cpu)[0]
                and check_cooler_casing_height(col, casing)[0]
            ),
            None,
        )
        if cooler is None:
            return None

        build: dict[str, dict[str, Any]] = {
            "cpu": cpu,
            "motherboard": mb,
            "ram": ram,
            "storage": storage,
            "psu": psu,
            "casing": casing,
            "cooler": cooler,
        }
        if gpu is not None:
            build["gpu"] = gpu
        return build

    # Urutkan kandidat CPU: jika tidak wajib GPU, prioritaskan CPU dengan iGPU lebih dulu
    cpu_candidates = list(catalog["cpu"])
    if not needs_gpu:
        igpu_cpus = [c for c in cpu_candidates if bool(c["spesifikasi"].get("igpu", False))]
        non_igpu_cpus = [c for c in cpu_candidates if not bool(c["spesifikasi"].get("igpu", False))]
        cpu_candidates = igpu_cpus + non_igpu_cpus

    best_within_budget: dict[str, dict[str, Any]] | None = None
    cheapest_overall: dict[str, dict[str, Any]] | None = None
    cheapest_total: int | None = None

    for cpu in cpu_candidates:
        candidate = _first_valid_build_for_cpu(cpu, require_gpu=needs_gpu)
        if candidate is None:
            continue
        total = sum(p["harga"] for p in candidate.values())
        if cheapest_total is None or total < cheapest_total:
            cheapest_total = total
            cheapest_overall = candidate
        if total <= budget_int:
            # Pilih base build dengan CPU terbaik yang masih menyisakan ruang untuk upgrade komponen lain
            if best_within_budget is None:
                best_within_budget = candidate
            elif cpu["harga"] <= int(budget_int * (0.28 if needs_gpu else 0.34)):
                if cpu["harga"] > best_within_budget["cpu"]["harga"]:
                    best_within_budget = candidate

    selected = best_within_budget or cheapest_overall
    if selected is None:
        return {
            "found": False,
            "within_budget": False,
            "budget": budget_int,
            "use_case": use_case_norm,
            "pesan": "Tidak ditemukan kombinasi komponen yang kompatibel di katalog saat ini.",
            "parts": [],
            "part_ids": [],
            "total_harga": 0,
            "sisa_budget": budget_int,
            "compatibility": None,
        }

    # Jika masih ada sisa budget, tambahkan storage ke-2 lebih dulu (prioritas HDD sebagai
    # storage pendamping SSD utama jika spare budget mencukupi, atau SSD ke-2 bila cocok),
    # lalu upgrade komponen secara bertahap dan seimbang sesuai use_case.
    if sum(p["harga"] for p in selected.values()) <= budget_int:
        remaining_init = budget_int - sum(p["harga"] for p in selected.values())
        primary_id = selected["storage"]["part_id"]
        hdd_fit = [
            h
            for h in hdd_storages
            if h["part_id"] != primary_id and h["harga"] <= remaining_init
        ]
        ssd_fit = [
            s
            for s in ssd_storages
            if s["part_id"] != primary_id and s["harga"] <= remaining_init
        ]
        if hdd_fit:
            selected["storage_2"] = hdd_fit[0]
        elif ssd_fit:
            selected["storage_2"] = ssd_fit[0]

        if needs_gpu and "editing" in use_case_norm:
            upgrade_order = ["cpu", "ram", "gpu", "storage", "psu", "motherboard", "cooler", "casing"]
            share_caps = {
                "cpu": 0.30,
                "gpu": 0.32,
                "ram": 0.16,
                "storage": 0.16,
                "motherboard": 0.16,
                "psu": 0.14,
                "casing": 0.12,
                "cooler": 0.10,
            }
        elif needs_gpu:
            upgrade_order = ["gpu", "cpu", "ram", "storage", "psu", "motherboard", "cooler", "casing"]
            share_caps = {
                "gpu": 0.42,
                "cpu": 0.25,
                "ram": 0.14,
                "storage": 0.14,
                "motherboard": 0.16,
                "psu": 0.14,
                "casing": 0.12,
                "cooler": 0.10,
            }
        else:
            upgrade_order = ["cpu", "ram", "storage", "motherboard", "psu", "casing", "cooler"]
            share_caps = {
                "cpu": 0.34,
                "ram": 0.20,
                "storage": 0.20,
                "motherboard": 0.22,
                "psu": 0.16,
                "casing": 0.15,
                "cooler": 0.10,
            }

        for _ in range(3):
            improved = False
            for cat in upgrade_order:
                if cat not in selected:
                    continue
                current_part = selected[cat]
                current_total = sum(p["harga"] for p in selected.values())
                remaining = budget_int - current_total
                if remaining <= 0:
                    break
                max_part_price = min(
                    current_part["harga"] + remaining,
                    int(budget_int * share_caps.get(cat, 0.25)),
                )
                pool = primary_storage_pool if cat == "storage" else catalog[cat]
                # Cari kandidat lebih baik (harga lebih tinggi namun masih masuk batas & kompatibel)
                candidates = [
                    p
                    for p in pool
                    if current_part["harga"] < p["harga"] <= max_part_price
                    and (
                        cat != "storage"
                        or "storage_2" not in selected
                        or p["part_id"] != selected["storage_2"]["part_id"]
                    )
                ]
                for cand in reversed(candidates):
                    if cat == "cpu" and not needs_gpu and "gpu" not in selected:
                        if not bool(cand["spesifikasi"].get("igpu", False)):
                            continue
                    trial = dict(selected)
                    trial[cat] = cand
                    if evaluate_build_compatibility(list(trial.values()))["compatible"]:
                        selected = trial
                        improved = True
                        break
            if not improved:
                break

    display_order = [
        "cpu",
        "motherboard",
        "ram",
        "gpu",
        "storage",
        "storage_2",
        "psu",
        "casing",
        "cooler",
    ]
    ordered_parts = [selected[c] for c in display_order if c in selected]
    total_harga = sum(p["harga"] for p in ordered_parts)
    compat_result = evaluate_build_compatibility(ordered_parts)
    part_ids = [p["part_id"] for p in ordered_parts]

    return {
        "found": True,
        "within_budget": total_harga <= budget_int,
        "budget": budget_int,
        "use_case": use_case_norm,
        "parts": [_compact_part(p) for p in ordered_parts],
        "part_ids": part_ids,
        "total_harga": total_harga,
        "sisa_budget": budget_int - total_harga,
        "compatibility": compat_result,
    }


def get_langchain_tools(db_path: Path | str | None = None) -> list[StructuredTool]:
    """Membungkus seluruh fungsi tool menjadi LangChain StructuredTool untuk LLM."""

    def _get_price(part_id: str) -> dict[str, Any]:
        """Ambil harga terbaru, stok, dan detail satu komponen berdasarkan part_id (misal CPU-0001)."""
        return get_price(part_id, db_path=db_path)

    def _search_parts(kategori: str, max_harga: int, tag: str | None = None) -> list[dict[str, Any]]:
        """Cari komponen di katalog Wini Knight Komputer.
        kategori: cpu, motherboard, ram, gpu, storage, psu, casing, atau cooler.
        max_harga: batas harga maksimal dalam Rupiah (integer).
        tag: opsional, misal gaming, budget, midrange, highend, office, editing, am4, am5, lga1700, ddr4, ddr5.
        """
        return search_parts(kategori=kategori, max_harga=max_harga, tag=tag, db_path=db_path)

    def _recommend_build(budget: int, use_case: str = "office") -> dict[str, Any]:
        """Susun rekomendasi rakitan PC 1 sistem lengkap (CPU, Motherboard, RAM, Storage, PSU, Casing, Cooler, dan GPU jika dibutuhkan) sesuai budget (Rupiah, integer) dan use_case (office, gaming, editing, general) yang sudah terverifikasi kompatibel dan berstok."""
        return recommend_build(budget=budget, use_case=use_case, db_path=db_path)

    def _check_compatibility(part_ids: list[str]) -> dict[str, Any]:
        """Cek kompatibilitas daftar part_id (socket, DDR, PSU watt, form factor, panjang GPU, tinggi cooler, iGPU)."""
        return check_compatibility(part_ids=part_ids, db_path=db_path)

    def _calculate_total(part_ids: list[str]) -> dict[str, Any]:
        """Hitung total harga seluruh daftar part_id dari database terbaru."""
        return calculate_total(part_ids=part_ids, db_path=db_path)

    def _get_stock(part_id: str) -> int:
        """Cek jumlah stok tersedia untuk satu part_id."""
        return get_stock(part_id=part_id, db_path=db_path)

    return [
        StructuredTool.from_function(func=_recommend_build, name="recommend_build"),
        StructuredTool.from_function(func=_get_price, name="get_price"),
        StructuredTool.from_function(func=_search_parts, name="search_parts"),
        StructuredTool.from_function(func=_check_compatibility, name="check_compatibility"),
        StructuredTool.from_function(func=_calculate_total, name="calculate_total"),
        StructuredTool.from_function(func=_get_stock, name="get_stock"),
    ]
