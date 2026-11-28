"""Port of src/lib/domain/psu.ts."""
import math


def required_psu_w(cpu_power_w: int, gpu_board_power_w: int) -> int:
    raw = (cpu_power_w + gpu_board_power_w + 80) * 1.5
    return max(450, math.ceil(raw / 50) * 50)
