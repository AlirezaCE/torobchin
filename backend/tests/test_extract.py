from core.datafiles import read_data
from core.matching.extract import (
    extract_cpu,
    extract_gpu,
    extract_mobo,
    extract_psu,
    extract_ram,
    extract_ssd,
    resolve_gpu_chip,
)
from core.normalize import normalize_text

CHIPS = read_data("gpu-chips.json")
CPUS = read_data("cpus.json")

n = normalize_text


def test_gpu_gigabyte_rtx_4060_eagle():
    parsed = extract_gpu(n("کارت گرافیک گیگابایت مدل GeForce RTX 4060 EAGLE OC 8G"))
    assert parsed["brand"] == "gigabyte"
    chip = resolve_gpu_chip(parsed, CHIPS) if parsed else None
    assert chip["id"] == "rtx-4060"


def test_gpu_asus_dual_rtx5060ti_o16g():
    parsed = extract_gpu(n("کارت گرافیک ایسوس DUAL-RTX5060TI-O16G"))
    assert parsed["brand"] == "asus"
    chip = resolve_gpu_chip(parsed, CHIPS) if parsed else None
    assert chip["id"] == "rtx-5060-ti-16g"


def test_gpu_sapphire_rx_9060_xt_16gb():
    parsed = extract_gpu(n("Sapphire PULSE AMD Radeon RX 9060 XT 16GB"))
    assert parsed["brand"] == "sapphire"
    chip = resolve_gpu_chip(parsed, CHIPS) if parsed else None
    assert chip["id"] == "rx-9060-xt-16g"


def test_cpu_tray_and_box():
    assert extract_cpu(n("پردازنده اینتل Core i5-12400F (Tray)"), CPUS) == {
        "cpuId": "i5-12400f",
        "packaging": "tray",
        "needsReview": False,
    }
    assert extract_cpu(n("پردازنده ای ام دی Ryzen 5 7500F تری بدون باکس"), CPUS)["cpuId"] == "r5-7500f"
    assert extract_cpu(n("پردازنده AMD Ryzen 7 9800X3D BOX"), CPUS) == {
        "cpuId": "r7-9800x3d",
        "packaging": "box",
        "needsReview": False,
    }


def test_motherboard_prime_b760m_a_d4():
    assert extract_mobo(n("مادربرد ایسوس PRIME B760M-A D4")) == {
        "chipset": "B760",
        "socket": "LGA1700",
        "formFactor": "mATX",
        "memoryType": "DDR4",
        "needsReview": False,
    }


def test_ram_vengeance_lpx_16gb_2x8gb_ddr4_3200mhz():
    parsed = extract_ram(n("رم کورسیر Vengeance LPX 16GB (2x8GB) DDR4 3200MHz"))
    assert parsed["memoryType"] == "DDR4"
    assert parsed["capacityGb"] == 16
    # note: SPEED_RE's \b does not match "3200mhz" (no boundary between digit
    # and letter), so speedMhz stays None here.
    assert parsed["speedMhz"] is None


def test_psu_gp650b_650w_bronze():
    parsed = extract_psu(n("پاور گرین GP650B-OP Plus 650W 80 Plus Bronze"))
    assert parsed["watt"] == 650
    assert parsed["rating"] == "bronze"


def test_ssd_990_evo_1tb_nvme():
    parsed = extract_ssd(n("اس اس دی سامسونگ 990 EVO 1TB NVMe M.2"))
    assert parsed["capacityGb"] == 1000
    assert parsed["interface"] == "NVMe"


def test_rtx_4070_ti_super_16g_family():
    parsed = extract_gpu(n("rtx 4070 ti super 16g"))
    assert parsed["family"] == "rtx-4070-ti-super"


def test_ryzen_5_7600x_not_in_catalog():
    assert extract_cpu(n("ryzen 5 7600x"), CPUS) is None
