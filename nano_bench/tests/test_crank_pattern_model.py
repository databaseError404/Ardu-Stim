"""Математическая модель генератора ДПКВ (Timer1 CTC + ISR), не исполнение AVR.

Модель повторяет `crankTiming()` и переключения ISR прошивки: ползуб = один
интервал, зуб = высокий и низкий полузубья, интервал пропуска равен
(2*missing+1) полузубьям и стоит на месте низкого уровня последнего зуба.
Геометрия pattern 4 (36-2) сверена с осциллограммой Voge 350AC
(diagnostics/oscilloscope/2026-11-16_voge350ac_crank): 34 зуба между
пропусками, длинный интервал 3.0 шага, скважность 50 %.
"""
import unittest

F_CPU = 16_000_000
PRESCALERS = (1, 8, 64, 256, 1024)
PATTERNS = {0: (60, 2), 1: (36, 1), 2: (24, 1), 3: (48, 1), 4: (36, 2)}
DEFAULT_PATTERN = 4


def crank_timing(rpm, teeth, missing):
    """Аналог crankTiming(): (clock_select, base_ticks, gap_ticks) или None."""
    if not rpm:
        return None
    for index, prescaler in enumerate(PRESCALERS):
        denominator = rpm * teeth * prescaler
        ticks = (F_CPU * 30 + denominator // 2) // denominator
        if ticks < 1 or ticks > 65536:
            continue
        gap = ticks * (missing * 2 + 1)
        if gap > 65536:
            continue
        return index + 1, ticks, gap
    return None


def intervals(pattern, rpm, count=400):
    """Список (длительность_мкс, состояние D8) начиная с запуска генератора."""
    teeth, missing = PATTERNS[pattern]
    clock_select, base, gap = crank_timing(rpm, teeth, missing)
    prescaler = PRESCALERS[clock_select - 1]
    tick_us = prescaler / (F_CPU / 1e6)
    result = [(base * tick_us, False)]  # startCrank(): OCR1A=base, crankOut=false
    phase = half = 0
    for _ in range(count - 1):
        state = not result[-1][1]
        duration = base
        half += 1
        if half == 2:
            half = 0
            phase += 1
            if phase >= teeth - missing:
                phase = 0
            if phase == 0:
                duration = gap
        result.append((duration * tick_us, state))
    return result


def geometry(pattern, rpm):
    rows = intervals(pattern, rpm)
    rises = [i for i, row in enumerate(rows) if row[1]]
    times = []
    now = 0.0
    for duration, _ in rows:
        times.append(now)
        now += duration
    pitch = [times[b] - times[a] for a, b in zip(rises, rises[1:])]
    median = sorted(pitch)[len(pitch) // 2]
    gaps = [i for i, value in enumerate(pitch) if value > median * 1.5]
    teeth, missing = PATTERNS[pattern]
    return {
        "teeth_per_rev": teeth - missing,
        "missing": missing,
        "pitch_ms": median / 1000.0,
        "rev_ms": teeth * 2 * rows[0][0] / 1000.0,
        "teeth_between_gaps": [b - a for a, b in zip(gaps, gaps[1:])],
        "gap_ratio": [pitch[i] / median for i in gaps],
        "duty": sum(1 for _, state in rows if state) / len(rows),
    }


class CrankPatternModelTests(unittest.TestCase):
    def test_boot_default_is_measured_voge_36_minus_2(self):
        self.assertEqual(PATTERNS[DEFAULT_PATTERN], (36, 2))

    def test_voge_pattern_matches_oscillogram_geometry(self):
        g = geometry(4, 1590)
        self.assertEqual(g["teeth_per_rev"], 34)
        self.assertEqual(g["teeth_between_gaps"][0], 34)
        self.assertEqual(g["gap_ratio"][0], 3.0)
        self.assertEqual(g["duty"], 0.5)
        self.assertAlmostEqual(g["pitch_ms"], 1.0482, places=3)
        self.assertAlmostEqual(g["rev_ms"], 37.737, places=3)

    def test_gap_interval_is_two_missing_plus_one_half_teeth(self):
        for pattern, (teeth, missing) in PATTERNS.items():
            clock_select, base, gap = crank_timing(1000, teeth, missing)
            self.assertEqual(gap, base * (2 * missing + 1), pattern)
            g = geometry(pattern, 1000)
            self.assertEqual(g["gap_ratio"][0], float(missing + 1), pattern)
            self.assertEqual(g["teeth_between_gaps"][0], teeth - missing, pattern)
            self.assertEqual(g["duty"], 0.5, pattern)

    def test_revolution_period_follows_rpm_for_all_patterns(self):
        for pattern, (teeth, missing) in PATTERNS.items():
            for rpm in (10, 1000, 6000, 20000):
                clock_select, base, gap = crank_timing(rpm, teeth, missing)
                self.assertIsNotNone(clock_select, (pattern, rpm))
                self.assertLessEqual(gap, 65536)
                rows = intervals(pattern, rpm, count=4 * teeth + 4)
                now = 0.0
                rises = []
                for duration, state in rows:
                    now += duration
                    if state:
                        rises.append(now - duration)
                revolution = rises[teeth - missing] - rises[0]
                self.assertAlmostEqual(revolution, 60e6 / rpm, delta=60e6 / rpm * 0.001)
                self.assertAlmostEqual(rises[1] - rises[0], 60e6 / rpm / teeth,
                                       delta=60e6 / rpm / teeth * 0.001)

    def test_unsupported_pattern_id_has_no_timing(self):
        self.assertNotIn(5, PATTERNS)


if __name__ == '__main__':
    unittest.main()
