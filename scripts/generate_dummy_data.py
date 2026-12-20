"""Generator data dummy katalog komponen PC untuk Wini Knight Komputer.

Menghasilkan 8 file JSON deterministik (SEED=42) di data/dummy/ dengan total >= 390 item.
Tidak memanggil LLM sama sekali.
"""

from __future__ import annotations

import json
import logging
import random
from pathlib import Path
from typing import Any

import numpy as np
from faker import Faker

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("generate_dummy_data")

SEED = 42
BASE_DIR = Path(__file__).resolve().parent.parent
DUMMY_DIR = BASE_DIR / "data" / "dummy"


def _round_price(value: float, low: int, high: int, step: int = 10_000) -> int:
    clamped = max(low, min(high, int(round(value / step) * step)))
    return clamped


def _price_tier_tags(harga: int, low: int, high: int) -> list[str]:
    ratio = (harga - low) / max(1, (high - low))
    if ratio < 0.30:
        return ["budget", "office"]
    if ratio < 0.70:
        return ["midrange", "gaming", "programming"]
    return ["highend", "gaming", "editing", "streaming"]


def _make_stock(rng: random.Random) -> int:
    # 5% kemungkinan stok 0 untuk skenario uji kehabisan stok
    if rng.random() < 0.05:
        return 0
    return rng.randint(2, 35)


def generate_cpus(rng: random.Random, count: int = 62) -> list[dict[str, Any]]:
    """Generate minimal 60 CPU (harga 700.000 - 12.000.000)."""
    low, high = 700_000, 12_000_000
    templates = [
        # (brand, family, socket, min_c, max_c, base_p, max_p, tdp_choices, igpu_prob)
        ("AMD", "Ryzen 3", "AM4", 4, 4, 750_000, 1_450_000, [45, 65], 0.6),
        ("AMD", "Ryzen 5", "AM4", 6, 6, 1_250_000, 2_800_000, [65], 0.35),
        ("AMD", "Ryzen 7", "AM4", 8, 8, 2_400_000, 4_800_000, [65, 105], 0.25),
        ("AMD", "Ryzen 9", "AM4", 12, 16, 4_500_000, 7_500_000, [105], 0.0),
        ("AMD", "Ryzen 5", "AM5", 6, 6, 2_500_000, 4_200_000, [65, 105], 1.0),
        ("AMD", "Ryzen 7", "AM5", 8, 8, 4_200_000, 7_800_000, [65, 105, 120], 1.0),
        ("AMD", "Ryzen 9", "AM5", 12, 16, 7_200_000, 11_900_000, [120, 170], 1.0),
        ("Intel", "Core i3", "LGA1200", 4, 4, 850_000, 1_650_000, [60, 65], 0.5),
        ("Intel", "Core i5", "LGA1200", 6, 6, 1_550_000, 2_850_000, [65, 125], 0.5),
        ("Intel", "Core i7", "LGA1200", 8, 8, 2_900_000, 4_600_000, [65, 125], 0.6),
        ("Intel", "Core i3", "LGA1700", 4, 4, 1_100_000, 2_100_000, [58, 60], 0.5),
        ("Intel", "Core i5", "LGA1700", 6, 14, 2_000_000, 5_200_000, [65, 125], 0.55),
        ("Intel", "Core i7", "LGA1700", 12, 20, 4_800_000, 7_900_000, [65, 125], 0.65),
        ("Intel", "Core i9", "LGA1700", 16, 24, 7_500_000, 11_800_000, [125, 150], 0.75),
    ]
    amd_am4_models = ["3100", "3200G", "4100", "4500", "4600G", "5500", "5600", "5600G", "5600X", "5700X", "5700X3D", "5800X", "5900X", "5950X"]
    amd_am5_models = ["7500F", "7600", "7600X", "7700", "7700X", "7800X3D", "7900", "7900X", "7950X", "7950X3D", "8500G", "8600G", "8700G", "9600X", "9700X", "9900X", "9950X"]
    intel_1200_models = ["10100", "10100F", "10105F", "10400", "10400F", "10700", "10700F", "11400", "11400F", "11700", "11700K"]
    intel_1700_models = ["12100", "12100F", "12400", "12400F", "12600K", "12700", "12700KF", "12900K", "13100F", "13400", "13400F", "13500", "13600K", "13700K", "13900K", "14100", "14400F", "14600K", "14700K", "14900K"]
    editions = ["Box", "Tray", "MPK", "Pro", "Special Edition"]

    items: list[dict[str, Any]] = []
    used_names: set[str] = set()
    for idx in range(1, count + 1):
        brand, family, socket, min_c, max_c, p_min, p_max, tdps, igpu_p = templates[(idx - 1) % len(templates)]
        if brand == "AMD" and socket == "AM4":
            model_num = rng.choice(amd_am4_models)
        elif brand == "AMD" and socket == "AM5":
            model_num = rng.choice(amd_am5_models)
        elif brand == "Intel" and socket == "LGA1200":
            model_num = rng.choice(intel_1200_models)
        else:
            model_num = rng.choice(intel_1700_models)

        edition = rng.choice(editions)
        nama = f"{brand} {family} {model_num} ({edition})"
        suffix = 2
        while nama in used_names:
            nama = f"{brand} {family} {model_num} ({edition} Rev.{suffix})"
            suffix += 1
        used_names.add(nama)

        cores = rng.choice(sorted({min_c, max_c, (min_c + max_c) // 2}))
        threads = cores * 2 if cores <= 16 else cores + 8
        base_clock = round(rng.uniform(2.5, 4.2), 1)
        boost_clock = round(min(5.9, base_clock + rng.uniform(0.8, 1.8)), 1)
        tdp = rng.choice(tdps)

        if model_num.endswith("F") or model_num.endswith("KF"):
            igpu = False
        elif model_num.endswith("G"):
            igpu = True
        else:
            igpu = rng.random() < igpu_p

        harga = _round_price(rng.uniform(p_min, p_max), low, high)
        tags = list(dict.fromkeys(_price_tier_tags(harga, low, high) + [socket.lower()]))
        if cores >= 8:
            tags = list(dict.fromkeys(tags + ["editing", "programming"]))

        items.append(
            {
                "part_id": f"CPU-{idx:04d}",
                "nama": nama,
                "brand": brand,
                "kategori": "cpu",
                "harga": harga,
                "stok": _make_stock(rng),
                "garansi_bulan": rng.choice([12, 36]),
                "spesifikasi": {
                    "socket": socket,
                    "cores": cores,
                    "threads": threads,
                    "base_clock_ghz": base_clock,
                    "boost_clock_ghz": boost_clock,
                    "tdp_watt": tdp,
                    "igpu": igpu,
                },
                "tags": tags,
            }
        )
    return items


def generate_motherboards(rng: random.Random, count: int = 60) -> list[dict[str, Any]]:
    """Generate minimal 60 Motherboard (harga 600.000 - 5.000.000)."""
    low, high = 600_000, 5_000_000
    brands = ["ASUS", "MSI", "Gigabyte", "ASRock", "Biostar"]
    series_map = {
        "ASUS": ["Prime", "TUF Gaming", "ROG Strix", "ProArt"],
        "MSI": ["PRO", "MAG Mortar", "MAG Tomahawk", "MPG Edge"],
        "Gigabyte": ["UD", "DS3H", "Gaming X", "AORUS Elite"],
        "ASRock": ["HDV", "Pro4", "Steel Legend", "Phantom Gaming"],
        "Biostar": ["MH", "Racing", "Valkyrie"],
    }
    chipset_specs = [
        # (socket, chipset, ddr_options, p_min, p_max)
        ("AM4", "A520", ["DDR4"], 650_000, 1_250_000),
        ("AM4", "B450", ["DDR4"], 800_000, 1_550_000),
        ("AM4", "B550", ["DDR4"], 1_250_000, 2_750_000),
        ("AM4", "X570", ["DDR4"], 2_300_000, 3_900_000),
        ("AM5", "A620", ["DDR5"], 1_400_000, 2_200_000),
        ("AM5", "B650", ["DDR5"], 2_100_000, 3_800_000),
        ("AM5", "X670", ["DDR5"], 3_600_000, 4_950_000),
        ("LGA1200", "H510", ["DDR4"], 650_000, 1_250_000),
        ("LGA1200", "B560", ["DDR4"], 1_100_000, 2_100_000),
        ("LGA1700", "H610", ["DDR4"], 950_000, 1_550_000),
        ("LGA1700", "B660", ["DDR4", "DDR5"], 1_450_000, 2_850_000),
        ("LGA1700", "B760", ["DDR4", "DDR5"], 1_650_000, 3_350_000),
        ("LGA1700", "Z690", ["DDR4", "DDR5"], 2_700_000, 4_400_000),
        ("LGA1700", "Z790", ["DDR5"], 3_200_000, 4_950_000),
    ]
    form_factors = ["mATX", "ATX", "ITX"]
    ff_weights = [0.50, 0.38, 0.12]

    items: list[dict[str, Any]] = []
    used_names: set[str] = set()
    for idx in range(1, count + 1):
        socket, chipset, ddr_opts, p_min, p_max = chipset_specs[(idx - 1) % len(chipset_specs)]
        brand = rng.choice(brands)
        series = rng.choice(series_map[brand])
        ddr_type = rng.choice(ddr_opts)
        ff = rng.choices(form_factors, weights=ff_weights, k=1)[0]
        wifi = rng.random() < (0.65 if p_min >= 1_500_000 else 0.25)
        max_slots = 2 if (ff == "ITX" or chipset in {"A520", "H510", "H610"}) else 4
        max_ram_gb = max_slots * (32 if ddr_type == "DDR4" else 48)
        m2_slots = 1 if chipset in {"A520", "H510", "H610"} else (2 if ff != "ATX" else rng.choice([2, 3, 4]))

        wifi_str = " WiFi" if wifi else ""
        nama = f"{brand} {series} {chipset}M-{ddr_type}{wifi_str}" if ff == "mATX" else f"{brand} {series} {chipset} {ff} {ddr_type}{wifi_str}"
        suffix = 2
        while nama in used_names:
            nama = f"{brand} {series} {chipset} {ff} {ddr_type}{wifi_str} V{suffix}"
            suffix += 1
        used_names.add(nama)

        harga = _round_price(rng.uniform(p_min, p_max) + (200_000 if wifi else 0), low, high)
        tags = list(dict.fromkeys(_price_tier_tags(harga, low, high) + [socket.lower(), ddr_type.lower()]))

        items.append(
            {
                "part_id": f"MB-{idx:04d}",
                "nama": nama,
                "brand": brand,
                "kategori": "motherboard",
                "harga": harga,
                "stok": _make_stock(rng),
                "garansi_bulan": 36,
                "spesifikasi": {
                    "socket": socket,
                    "chipset": chipset,
                    "form_factor": ff,
                    "ddr_type": ddr_type,
                    "max_ram_slots": max_slots,
                    "max_ram_gb": max_ram_gb,
                    "wifi": wifi,
                    "m2_slots": m2_slots,
                },
                "tags": tags,
            }
        )
    return items


def generate_rams(rng: random.Random, count: int = 60) -> list[dict[str, Any]]:
    """Generate minimal 60 RAM (harga 300.000 - 2.500.000)."""
    low, high = 300_000, 2_500_000
    brands = ["Corsair", "G.Skill", "Kingston", "TeamGroup", "ADATA", "Crucial", "Klevv"]
    series_map = {
        "Corsair": ["Vengeance LPX", "Vengeance RGB", "Dominator"],
        "G.Skill": ["Aegis", "Ripjaws", "Trident Z RGB"],
        "Kingston": ["Fury Beast", "Fury Renegade"],
        "TeamGroup": ["T-Create", "T-Force Vulcan", "T-Force Delta RGB"],
        "ADATA": ["Premier", "XPG Gammix", "XPG Lancer RGB"],
        "Crucial": ["Basics", "Pro"],
        "Klevv": ["Bolt X", "Cras XR RGB"],
    }
    configs = [
        # (ddr_type, cap_gb, kit, speeds, timings, p_min, p_max)
        ("DDR4", 8, "1x8", [2666, 3200], ["CL16", "CL18"], 300_000, 450_000),
        ("DDR4", 16, "2x8", [3200, 3600], ["CL16", "CL18"], 520_000, 950_000),
        ("DDR4", 32, "2x16", [3200, 3600], ["CL16", "CL18"], 950_000, 1_650_000),
        ("DDR5", 16, "2x8", [4800, 5200, 5600], ["CL36", "CL40"], 850_000, 1_350_000),
        ("DDR5", 32, "2x16", [5200, 5600, 6000, 6400], ["CL30", "CL32", "CL36"], 1_400_000, 2_350_000),
        ("DDR5", 64, "2x32", [5600, 6000], ["CL30", "CL36"], 2_100_000, 2_500_000),
    ]

    items: list[dict[str, Any]] = []
    used_names: set[str] = set()
    for idx in range(1, count + 1):
        ddr_type, cap_gb, kit, speeds, timings, p_min, p_max = configs[(idx - 1) % len(configs)]
        brand = rng.choice(brands)
        series = rng.choice(series_map[brand])
        speed = rng.choice(speeds)
        timing = rng.choice(timings)
        rgb = "RGB" in series or rng.random() < 0.35

        rgb_label = " RGB" if (rgb and "RGB" not in series) else ""
        nama = f"{brand} {series}{rgb_label} {cap_gb}GB ({kit}) {ddr_type}-{speed}"
        suffix = 2
        while nama in used_names:
            nama = f"{brand} {series}{rgb_label} {cap_gb}GB ({kit}) {ddr_type}-{speed} {timing} Ed.{suffix}"
            suffix += 1
        used_names.add(nama)

        harga = _round_price(rng.uniform(p_min, p_max) + (80_000 if rgb else 0), low, high)
        tags = list(dict.fromkeys(_price_tier_tags(harga, low, high) + [ddr_type.lower()]))
        if rgb:
            tags.append("rgb")
        if cap_gb >= 32:
            tags = list(dict.fromkeys(tags + ["editing", "programming"]))

        items.append(
            {
                "part_id": f"RAM-{idx:04d}",
                "nama": nama,
                "brand": brand,
                "kategori": "ram",
                "harga": harga,
                "stok": _make_stock(rng),
                "garansi_bulan": rng.choice([36, 60, 120]),
                "spesifikasi": {
                    "ddr_type": ddr_type,
                    "capacity_gb": cap_gb,
                    "kit": kit,
                    "speed_mhz": speed,
                    "rgb": rgb,
                    "timing": timing,
                },
                "tags": tags,
            }
        )
    return items


def generate_gpus(rng: random.Random, count: int = 42) -> list[dict[str, Any]]:
    """Generate minimal 40 GPU (harga 1.500.000 - 20.000.000)."""
    low, high = 1_500_000, 20_000_000
    aib_brands = ["ASUS", "MSI", "Gigabyte", "Zotac", "Sapphire", "PowerColor", "Galax", "Inno3D", "ASRock"]
    models = [
        # (chipset, vram, tdp, len_min, len_max, rec_psu, p_min, p_max, vendor_type)
        ("GTX 1650", 4, 75, 170, 220, 400, 1_650_000, 2_350_000, "nvidia"),
        ("RX 6500 XT", 4, 107, 190, 240, 450, 1_750_000, 2_550_000, "amd"),
        ("RX 6600", 8, 132, 200, 260, 500, 2_850_000, 3_650_000, "amd"),
        ("RTX 3050", 8, 130, 200, 250, 500, 2_950_000, 3_850_000, "nvidia"),
        ("RTX 3060", 12, 170, 225, 290, 550, 4_100_000, 5_100_000, "nvidia"),
        ("RX 7600", 8, 165, 210, 275, 550, 4_000_000, 4_950_000, "amd"),
        ("RTX 4060", 8, 115, 200, 280, 550, 4_650_000, 5_850_000, "nvidia"),
        ("RTX 4060 Ti", 8, 160, 230, 305, 600, 6_200_000, 7_600_000, "nvidia"),
        ("RX 7700 XT", 12, 245, 265, 320, 700, 6_800_000, 8_200_000, "amd"),
        ("RTX 4070", 12, 200, 245, 315, 650, 8_900_000, 10_600_000, "nvidia"),
        ("RTX 4070 Super", 12, 220, 255, 325, 700, 9_800_000, 11_800_000, "nvidia"),
        ("RX 7800 XT", 16, 263, 270, 330, 750, 8_200_000, 9_900_000, "amd"),
        ("RTX 4070 Ti Super", 16, 285, 290, 340, 750, 13_200_000, 15_500_000, "nvidia"),
        ("RX 7900 XT", 20, 315, 295, 345, 800, 12_500_000, 14_800_000, "amd"),
        ("RTX 4080 Super", 16, 320, 310, 360, 850, 16_500_000, 19_800_000, "nvidia"),
    ]
    nvidia_brands = ["ASUS", "MSI", "Gigabyte", "Zotac", "Galax", "Inno3D"]
    amd_brands = ["ASUS", "MSI", "Gigabyte", "Sapphire", "PowerColor", "ASRock"]
    trims = ["Dual", "Ventus 2X", "Eagle OC", "Gaming OC", "TUF", "Pulse", "Fighter", "Twin Edge"]

    items: list[dict[str, Any]] = []
    used_names: set[str] = set()
    for idx in range(1, count + 1):
        chipset, vram, tdp, l_min, l_max, rec_psu, p_min, p_max, vendor = models[(idx - 1) % len(models)]
        brand = rng.choice(nvidia_brands if vendor == "nvidia" else amd_brands)
        trim = rng.choice(trims)
        length_mm = rng.randint(l_min, l_max)
        nama = f"{brand} {chipset} {trim} {vram}GB"
        suffix = 2
        while nama in used_names:
            nama = f"{brand} {chipset} {trim} {vram}GB OC V{suffix}"
            suffix += 1
        used_names.add(nama)

        harga = _round_price(rng.uniform(p_min, p_max), low, high, step=50_000)
        tags = list(dict.fromkeys(_price_tier_tags(harga, low, high) + ["gaming"]))
        if vram >= 12:
            tags = list(dict.fromkeys(tags + ["editing", "streaming"]))

        items.append(
            {
                "part_id": f"GPU-{idx:04d}",
                "nama": nama,
                "brand": brand,
                "kategori": "gpu",
                "harga": harga,
                "stok": _make_stock(rng),
                "garansi_bulan": rng.choice([24, 36]),
                "spesifikasi": {
                    "chipset": chipset,
                    "vram_gb": vram,
                    "tdp_watt": tdp,
                    "length_mm": length_mm,
                    "recommended_psu_watt": rec_psu,
                },
                "tags": tags,
            }
        )
    return items


def generate_storages(rng: random.Random, count: int = 60) -> list[dict[str, Any]]:
    """Generate minimal 60 Storage (harga 300.000 - 3.000.000)."""
    low, high = 300_000, 3_000_000
    brands = ["Samsung", "WD", "Kingston", "Crucial", "ADATA", "Seagate", "TeamGroup", "Lexar"]
    configs = [
        # (stype, cap_gb, interface, read_rng, write_rng, p_min, p_max)
        ("NVMe", 256, "PCIe 3.0 x4", (2000, 3200), (1200, 2400), 320_000, 480_000),
        ("NVMe", 512, "PCIe 3.0 x4", (2400, 3500), (1800, 3000), 480_000, 750_000),
        ("NVMe", 512, "PCIe 4.0 x4", (4500, 7000), (3500, 5500), 650_000, 1_050_000),
        ("NVMe", 1000, "PCIe 3.0 x4", (2500, 3500), (2000, 3100), 820_000, 1_250_000),
        ("NVMe", 1000, "PCIe 4.0 x4", (5000, 7400), (4200, 6800), 1_050_000, 1_850_000),
        ("NVMe", 2000, "PCIe 4.0 x4", (5000, 7450), (4500, 6900), 1_850_000, 2_950_000),
        ("SATA_SSD", 256, "SATA III", (500, 560), (420, 510), 300_000, 420_000),
        ("SATA_SSD", 512, "SATA III", (520, 560), (460, 530), 450_000, 680_000),
        ("SATA_SSD", 1000, "SATA III", (530, 560), (480, 530), 800_000, 1_200_000),
        ("HDD", 1000, "SATA III", (160, 210), (150, 200), 650_000, 900_000),
        ("HDD", 2000, "SATA III", (180, 220), (170, 210), 950_000, 1_350_000),
        ("HDD", 4000, "SATA III", (180, 230), (170, 220), 1_450_000, 2_100_000),
    ]
    series_by_type = {
        "NVMe": ["NV2", "SN580", "SN770", "980 Pro", "990 Pro", "P3 Plus", "Legend 850", "MP44L", "NM790"],
        "SATA_SSD": ["870 EVO", "BX500", "A400", "SU650", "GX2", "WD Green"],
        "HDD": ["Barracuda", "WD Blue", "WD Black", "IronWolf"],
    }

    items: list[dict[str, Any]] = []
    used_names: set[str] = set()
    for idx in range(1, count + 1):
        stype, cap_gb, iface, r_rng, w_rng, p_min, p_max = configs[(idx - 1) % len(configs)]
        brand = rng.choice(brands)
        series = rng.choice(series_by_type[stype])
        cap_label = f"{cap_gb // 1000}TB" if cap_gb >= 1000 else f"{cap_gb}GB"
        nama = f"{brand} {series} {cap_label} {stype.replace('_', ' ')}"
        suffix = 2
        while nama in used_names:
            nama = f"{brand} {series} {cap_label} {stype.replace('_', ' ')} ({iface}) #{suffix}"
            suffix += 1
        used_names.add(nama)

        harga = _round_price(rng.uniform(p_min, p_max), low, high)
        tags = list(dict.fromkeys(_price_tier_tags(harga, low, high)))
        if stype == "NVMe" and cap_gb >= 1000:
            tags = list(dict.fromkeys(tags + ["gaming", "editing"]))

        items.append(
            {
                "part_id": f"STO-{idx:04d}",
                "nama": nama,
                "brand": brand,
                "kategori": "storage",
                "harga": harga,
                "stok": _make_stock(rng),
                "garansi_bulan": rng.choice([24, 36, 60]),
                "spesifikasi": {
                    "type": stype,
                    "capacity_gb": cap_gb,
                    "interface": iface,
                    "read_mbps": rng.randint(*r_rng),
                    "write_mbps": rng.randint(*w_rng),
                },
                "tags": tags,
            }
        )
    return items


def generate_psus(rng: random.Random, count: int = 40) -> list[dict[str, Any]]:
    """Generate minimal 40 PSU (harga 300.000 - 2.500.000)."""
    low, high = 300_000, 2_500_000
    brands = ["Corsair", "Cooler Master", "Seasonic", "be quiet!", "FSP", "MSI", "DeepCool", "Super Flower", "Aerocool"]
    configs = [
        # (watt, efficiency, modular, ff, p_min, p_max)
        (450, "80+ White", "non", "ATX", 350_000, 550_000),
        (500, "80+ White", "non", "ATX", 420_000, 620_000),
        (550, "80+ Bronze", "non", "ATX", 580_000, 820_000),
        (650, "80+ Bronze", "non", "ATX", 700_000, 980_000),
        (650, "80+ Bronze", "semi", "ATX", 850_000, 1_150_000),
        (650, "80+ Gold", "full", "ATX", 1_150_000, 1_550_000),
        (750, "80+ Bronze", "semi", "ATX", 950_000, 1_280_000),
        (750, "80+ Gold", "full", "ATX", 1_350_000, 1_850_000),
        (850, "80+ Gold", "full", "ATX", 1_650_000, 2_250_000),
        (1000, "80+ Gold", "full", "ATX", 2_050_000, 2_500_000),
        (650, "80+ Gold", "full", "SFX", 1_450_000, 1_950_000),
        (750, "80+ Gold", "full", "SFX", 1_750_000, 2_350_000),
    ]
    series_names = ["MWE V2", "CV", "RMx", "Focus GX", "Hydro G", "MAG A-BN", "PK-D", "Pure Power", "Leadex III"]

    items: list[dict[str, Any]] = []
    used_names: set[str] = set()
    for idx in range(1, count + 1):
        watt, eff, modular, ff, p_min, p_max = configs[(idx - 1) % len(configs)]
        brand = rng.choice(brands)
        series = rng.choice(series_names)
        nama = f"{brand} {series} {watt}W {eff} ({modular.title()} Modular)"
        suffix = 2
        while nama in used_names:
            nama = f"{brand} {series} {watt}W {eff} {ff} Rev.{suffix}"
            suffix += 1
        used_names.add(nama)

        harga = _round_price(rng.uniform(p_min, p_max), low, high)
        tags = list(dict.fromkeys(_price_tier_tags(harga, low, high)))

        items.append(
            {
                "part_id": f"PSU-{idx:04d}",
                "nama": nama,
                "brand": brand,
                "kategori": "psu",
                "harga": harga,
                "stok": _make_stock(rng),
                "garansi_bulan": rng.choice([24, 36, 60, 84]),
                "spesifikasi": {
                    "watt": watt,
                    "efficiency": eff,
                    "modular": modular,
                    "form_factor": ff,
                },
                "tags": tags,
            }
        )
    return items


def generate_casings(rng: random.Random, count: int = 40) -> list[dict[str, Any]]:
    """Generate minimal 40 Casing (harga 200.000 - 3.000.000)."""
    low, high = 200_000, 3_000_000
    brands = ["Montech", "NZXT", "Lian Li", "Fractal Design", "DeepCool", "Cooler Master", "Corsair", "Cube Gaming", "Paradox Gaming", "Tecware"]
    configs = [
        # (ff_support, gpu_len_rng, cooler_h_rng, fans_rng, shroud, p_min, p_max, label)
        (["mATX", "ITX"], (260, 310), (150, 160), (0, 2), False, 220_000, 450_000, "Mini Tower"),
        (["mATX", "ITX"], (310, 350), (158, 168), (2, 4), True, 450_000, 950_000, "mATX Airflow"),
        (["ATX", "mATX", "ITX"], (320, 360), (160, 170), (2, 4), True, 550_000, 1_150_000, "Mid Tower"),
        (["ATX", "mATX", "ITX"], (360, 410), (165, 180), (3, 4), True, 1_100_000, 2_200_000, "Mid Tower Pro"),
        (["ATX", "mATX", "ITX"], (390, 440), (170, 185), (3, 6), True, 1_900_000, 2_950_000, "Dual Chamber"),
        (["ITX"], (250, 330), (135, 155), (1, 2), True, 950_000, 2_100_000, "SFF ITX"),
    ]
    series_names = ["Air 100", "Air 903", "H5 Flow", "H7 Flow", "Lancool 216", "O11 Dynamic", "Meshify C", "CH370", "4000D Airflow", "Forge M"]

    items: list[dict[str, Any]] = []
    used_names: set[str] = set()
    for idx in range(1, count + 1):
        ff_sup, gpu_rng, col_rng, fan_rng, shroud, p_min, p_max, label = configs[(idx - 1) % len(configs)]
        brand = rng.choice(brands)
        series = rng.choice(series_names)
        rgb = rng.random() < 0.45
        color = rng.choice(["Black", "White"])
        nama = f"{brand} {series} {label} {color}" + (" ARGB" if rgb else "")
        suffix = 2
        while nama in used_names:
            nama = f"{brand} {series} {label} {color} V{suffix}"
            suffix += 1
        used_names.add(nama)

        harga = _round_price(rng.uniform(p_min, p_max), low, high)
        tags = list(dict.fromkeys(_price_tier_tags(harga, low, high)))
        if rgb:
            tags.append("rgb")

        items.append(
            {
                "part_id": f"CAS-{idx:04d}",
                "nama": nama,
                "brand": brand,
                "kategori": "casing",
                "harga": harga,
                "stok": _make_stock(rng),
                "garansi_bulan": 12,
                "spesifikasi": {
                    "form_factor_support": list(ff_sup),
                    "max_gpu_length_mm": rng.randint(*gpu_rng),
                    "max_cooler_height_mm": rng.randint(*col_rng),
                    "fans_included": rng.randint(*fan_rng),
                    "psu_shroud": shroud,
                },
                "tags": tags,
            }
        )
    return items


def generate_coolers(rng: random.Random, count: int = 30) -> list[dict[str, Any]]:
    """Generate minimal 30 Cooler (harga 100.000 - 1.500.000)."""
    low, high = 100_000, 1_500_000
    brands = ["DeepCool", "ID-Cooling", "Thermalright", "Cooler Master", "Noctua", "be quiet!", "Arctic", "Corsair"]
    all_sockets = ["AM4", "AM5", "LGA1700", "LGA1200"]
    socket_combos = [
        ["AM4", "AM5", "LGA1700", "LGA1200"],
        ["AM4", "AM5", "LGA1700"],
        ["AM4", "LGA1200", "LGA1700"],
        ["AM4", "AM5"],
        ["LGA1700", "LGA1200"],
    ]
    configs = [
        # (ctype, tdp_rng, h_rng, rad_opts, p_min, p_max, series_list)
        ("air", (95, 130), (125, 145), [None], 120_000, 260_000, ["AG200", "SE-903", "Hyper H410R", "Assassin X 90"]),
        ("air", (150, 220), (150, 158), [None], 260_000, 520_000, ["AK400", "AG400", "SE-224-XTS", "Assassin X 120", "Hyper 212"]),
        ("air", (220, 270), (158, 168), [None], 550_000, 1_150_000, ["AK620", "Peerless Assassin 120", "Phantom Spirit", "NH-D15", "Dark Rock 4"]),
        ("AIO", (220, 280), None, [240], 750_000, 1_250_000, ["LS520", "LE520", "Frostflow X 240", "MasterLiquid 240L", "Liquid Freezer 240"]),
        ("AIO", (260, 320), None, [280, 360], 1_050_000, 1_500_000, ["LS720", "LT720", "Dashflow 360", "Frozen Notte 360", "Liquid Freezer 360"]),
    ]

    items: list[dict[str, Any]] = []
    used_names: set[str] = set()
    for idx in range(1, count + 1):
        ctype, tdp_rng, h_rng, rad_opts, p_min, p_max, series_list = configs[(idx - 1) % len(configs)]
        brand = rng.choice(brands)
        series = rng.choice(series_list)
        rad = rng.choice(rad_opts)
        rgb = rng.random() < 0.45
        sockets = all_sockets if idx <= 15 else rng.choice(socket_combos)
        height_mm = rng.randint(*h_rng) if h_rng is not None else None

        rgb_str = " ARGB" if rgb else ""
        nama = f"{brand} {series}{rgb_str} ({'Liquid AIO' if ctype == 'AIO' else 'Air Cooler'})"
        suffix = 2
        while nama in used_names:
            nama = f"{brand} {series}{rgb_str} V{suffix} ({'Liquid AIO' if ctype == 'AIO' else 'Air Cooler'})"
            suffix += 1
        used_names.add(nama)

        harga = _round_price(rng.uniform(p_min, p_max), low, high)
        tags = list(dict.fromkeys(_price_tier_tags(harga, low, high)))
        if rgb:
            tags.append("rgb")

        items.append(
            {
                "part_id": f"COL-{idx:04d}",
                "nama": nama,
                "brand": brand,
                "kategori": "cooler",
                "harga": harga,
                "stok": _make_stock(rng),
                "garansi_bulan": rng.choice([12, 24, 36, 60]),
                "spesifikasi": {
                    "type": ctype,
                    "socket_support": list(sockets),
                    "tdp_support_watt": rng.randint(*tdp_rng),
                    "height_mm": height_mm,
                    "radiator_mm": rad,
                },
                "tags": tags,
            }
        )
    return items


def main() -> None:
    random.seed(SEED)
    np.random.seed(SEED)
    Faker.seed(SEED)
    rng = random.Random(SEED)

    DUMMY_DIR.mkdir(parents=True, exist_ok=True)

    datasets = {
        "cpu.json": generate_cpus(rng, count=62),
        "motherboard.json": generate_motherboards(rng, count=60),
        "ram.json": generate_rams(rng, count=60),
        "gpu.json": generate_gpus(rng, count=42),
        "storage.json": generate_storages(rng, count=60),
        "psu.json": generate_psus(rng, count=40),
        "casing.json": generate_casings(rng, count=40),
        "cooler.json": generate_coolers(rng, count=30),
    }

    total = 0
    for filename, records in datasets.items():
        out_path = DUMMY_DIR / filename
        with out_path.open("w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False, indent=2)
        total += len(records)
        logger.info("Generated %s (%d items)", out_path.name, len(records))

    logger.info("Selesai generate data dummy: %d total item di %d kategori.", total, len(datasets))


if __name__ == "__main__":
    main()
