from core.domain.compat import cpu_fits_mobo, gpu_fits_case
from core.domain.psu import required_psu_w


def test_required_psu_w_rounds_up_to_50w_steps_with_450w_floor():
    assert required_psu_w(90, 115) == 450
    assert required_psu_w(130, 360) == 900
    assert required_psu_w(100, 300) == 750


def test_am5_cpu_does_not_fit_ddr4_board():
    assert cpu_fits_mobo({"socket": "AM5", "memorySupport": "DDR5"}, {"socket": "AM4", "memoryType": "DDR4"}) is False
    assert cpu_fits_mobo({"socket": "AM5", "memorySupport": "DDR5"}, {"socket": "AM5", "memoryType": "DDR4"}) is False
    assert cpu_fits_mobo({"socket": "AM5", "memorySupport": "DDR5"}, {"socket": "AM5", "memoryType": "DDR5"}) is True
    assert cpu_fits_mobo({"socket": "LGA1700", "memorySupport": "DDR4,DDR5"}, {"socket": "LGA1700", "memoryType": "DDR4"}) is True


def test_330mm_gpu_does_not_fit_300mm_case():
    assert gpu_fits_case({"lengthMm": 330}, {"maxGpuLengthMm": 300}) is False
    assert gpu_fits_case({"lengthMm": 299}, {"maxGpuLengthMm": 300}) is True
