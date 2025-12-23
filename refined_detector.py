#!/usr/bin/env python3
"""
Refined Synchronization Precursor Detector
==========================================

Improvements over v1:
1. 3-sigma threshold (not 1.5-2)
2. Persistence requirement (3+ consecutive windows)
3. Trend detection (rising entropy before cliff)
4. Cliff validation (must have real depth change)
5. Statistical significance testing (Mann-Whitney U)
6. Better baseline estimation (excludes cliff region)
"""

import numpy as np
import pandas as pd
from scipy import stats
from scipy.ndimage import gaussian_filter1d
from dataclasses import dataclass
from typing import Optional, Tuple, List
import warnings
warnings.filterwarnings('ignore')


@dataclass
class PrecursorResult:
    """Results from precursor detection."""
    kic: int
    status: str
    n_eclipses: int = 0
    depth_change_pct: float = 0.0
    cliff_eclipse: Optional[int] = None

    # Precursor detection
    precursor_detected: bool = False
    precursor_eclipse: Optional[int] = None
    lead_eclipses: Optional[int] = None
    lead_days: Optional[float] = None

    # Detection criteria met
    threshold_met: bool = False      # 3-sigma spike
    persistence_met: bool = False    # Sustained for 3+ windows
    trend_met: bool = False          # Rising entropy trend
    timing_met: bool = False         # 10-300 eclipses before cliff
    magnitude_met: bool = False      # Peak > 1.5x baseline

    # Statistical test
    mannwhitney_p: Optional[float] = None
    statistically_significant: bool = False

    # Metadata
    period: float = 0.0
    entropy_baseline: float = 0.0
    entropy_peak: float = 0.0


class RefinedPrecursorDetector:
    """
    Multi-criteria precursor detector with reduced false positives.
    """

    def __init__(
        self,
        window_size: int = 30,
        spike_sigma: float = 3.0,
        persistence_windows: int = 3,
        min_lead_eclipses: int = 10,
        max_lead_eclipses: int = 300,
        min_depth_change_pct: float = 5.0,
        magnitude_ratio: float = 1.5,
        significance_level: float = 0.05
    ):
        self.window_size = window_size
        self.spike_sigma = spike_sigma
        self.persistence_windows = persistence_windows
        self.min_lead = min_lead_eclipses
        self.max_lead = max_lead_eclipses
        self.min_depth_change = min_depth_change_pct
        self.magnitude_ratio = magnitude_ratio
        self.alpha = significance_level

    def compute_sync_entropy(
        self,
        depths: np.ndarray,
        eclipse_numbers: np.ndarray
    ) -> Tuple[np.ndarray, np.ndarray]:
        """
        Compute sync entropy with improved metrics.

        Returns entropy values and corresponding eclipse numbers.
        """
        n = len(depths)
        if n < self.window_size + 5:
            return np.array([]), np.array([])

        entropy_vals = []
        entropy_eclipses = []

        for i in range(self.window_size, n):
            window = depths[i - self.window_size:i]

            if np.std(window) < 1e-10:
                continue

            # Normalize
            w_norm = (window - np.mean(window)) / np.std(window)

            # 1. Autocorrelation decay (temporal coherence)
            if len(w_norm) > 3:
                autocorr_1 = np.corrcoef(w_norm[:-1], w_norm[1:])[0, 1]
                autocorr_2 = np.corrcoef(w_norm[:-2], w_norm[2:])[0, 1]
                temporal_incoherence = (1 - abs(autocorr_1)) * 0.6 + (1 - abs(autocorr_2)) * 0.4
            else:
                temporal_incoherence = 0.5

            # 2. Local variability (CV)
            cv = np.std(window) / (np.mean(window) + 1e-10)

            # 3. Trend strength (are depths systematically changing?)
            x = np.arange(len(window))
            slope, _, r_value, _, _ = stats.linregress(x, window)
            trend_strength = abs(r_value)  # R^2 indicates trend

            # Combined entropy: incoherence + variability + trend
            sync_entropy = (
                temporal_incoherence * 0.40 +
                min(cv * 2, 1.0) * 0.35 +
                trend_strength * 0.25
            )

            entropy_vals.append(sync_entropy)
            entropy_eclipses.append(eclipse_numbers[i])

        return np.array(entropy_vals), np.array(entropy_eclipses)

    def detect_cliff(
        self,
        depths: np.ndarray,
        eclipse_numbers: np.ndarray
    ) -> Tuple[Optional[int], float]:
        """
        Detect cliff (onset of visible depth change).

        Returns (cliff_eclipse_number, depth_change_percent).
        """
        if len(depths) < 20:
            return None, 0.0

        # Calculate overall depth change
        q = len(depths) // 4
        early_mean = np.mean(depths[:q])
        late_mean = np.mean(depths[-q:])
        depth_change = 100 * (late_mean - early_mean) / (early_mean + 1e-10)

        # Smooth and find change point
        sigma = max(5, len(depths) // 50)
        smoothed = gaussian_filter1d(depths, sigma)
        derivative = np.gradient(smoothed)

        # Cumulative absolute change
        cumsum = np.cumsum(np.abs(derivative))

        # Find where 15% of total change has occurred
        threshold = cumsum[-1] * 0.15
        cliff_idx = np.argmax(cumsum > threshold)

        if cliff_idx > 0 and cliff_idx < len(eclipse_numbers):
            return int(eclipse_numbers[cliff_idx]), depth_change

        return None, depth_change

    def find_precursor(
        self,
        entropy: np.ndarray,
        entropy_eclipses: np.ndarray,
        cliff_eclipse: int
    ) -> dict:
        """
        Find precursor using multi-criteria detection.

        Returns dict with detection results and criteria status.
        """
        result = {
            'detected': False,
            'eclipse': None,
            'threshold_met': False,
            'persistence_met': False,
            'trend_met': False,
            'timing_met': False,
            'magnitude_met': False,
            'mannwhitney_p': None,
            'significant': False
        }

        # Split into pre-cliff and baseline regions
        pre_cliff_mask = entropy_eclipses < cliff_eclipse
        pre_cliff_entropy = entropy[pre_cliff_mask]
        pre_cliff_eclipses = entropy_eclipses[pre_cliff_mask]

        if len(pre_cliff_entropy) < 20:
            return result

        # Estimate baseline from early portion (first 40%)
        baseline_end = int(len(pre_cliff_entropy) * 0.4)
        baseline = pre_cliff_entropy[:baseline_end]
        baseline_mean = np.mean(baseline)
        baseline_std = np.std(baseline)

        # Region to search for precursor (exclude immediate pre-cliff)
        search_start = baseline_end
        search_end = len(pre_cliff_entropy) - 5  # Leave buffer before cliff

        if search_end <= search_start:
            return result

        search_entropy = pre_cliff_entropy[search_start:search_end]
        search_eclipses = pre_cliff_eclipses[search_start:search_end]

        # CRITERION 1: 3-sigma threshold
        spike_threshold = baseline_mean + self.spike_sigma * baseline_std
        above_threshold = search_entropy > spike_threshold

        if not np.any(above_threshold):
            return result

        result['threshold_met'] = True

        # CRITERION 2: Persistence (3+ consecutive windows above threshold)
        persistence_found = False
        precursor_idx = None

        for i in range(len(above_threshold) - self.persistence_windows + 1):
            if np.all(above_threshold[i:i + self.persistence_windows]):
                persistence_found = True
                precursor_idx = i
                break

        if not persistence_found:
            # Fall back to first spike location
            precursor_idx = np.argmax(above_threshold)
        else:
            result['persistence_met'] = True

        precursor_eclipse = int(search_eclipses[precursor_idx])
        result['eclipse'] = precursor_eclipse

        # CRITERION 3: Rising trend before precursor
        if precursor_idx > 10:
            pre_precursor = search_entropy[:precursor_idx]
            x = np.arange(len(pre_precursor))
            slope, _, _, _, _ = stats.linregress(x, pre_precursor)
            result['trend_met'] = slope > 0

        # CRITERION 4: Timing (10-300 eclipses before cliff)
        lead_eclipses = cliff_eclipse - precursor_eclipse
        result['timing_met'] = self.min_lead <= lead_eclipses <= self.max_lead

        # CRITERION 5: Magnitude (peak > 1.5x baseline)
        peak_entropy = np.max(search_entropy)
        result['magnitude_met'] = peak_entropy > self.magnitude_ratio * baseline_mean

        # STATISTICAL TEST: Mann-Whitney U
        # Compare entropy in precursor region vs baseline
        precursor_region = search_entropy[precursor_idx:min(precursor_idx + 20, len(search_entropy))]
        if len(precursor_region) >= 5 and len(baseline) >= 5:
            try:
                _, p_value = stats.mannwhitneyu(
                    precursor_region, baseline,
                    alternative='greater'
                )
                result['mannwhitney_p'] = p_value
                result['significant'] = p_value < self.alpha
            except:
                pass

        # FINAL DECISION: Must meet majority of criteria
        criteria_met = sum([
            result['threshold_met'],
            result['persistence_met'],
            result['trend_met'],
            result['timing_met'],
            result['magnitude_met']
        ])

        # Require at least 3 of 5 criteria + statistical significance
        result['detected'] = (criteria_met >= 3) and result['significant']

        return result

    def analyze_system(
        self,
        depths: np.ndarray,
        eclipse_numbers: np.ndarray,
        kic: int,
        period: float
    ) -> PrecursorResult:
        """
        Full analysis of a single system.
        """
        result = PrecursorResult(kic=kic, status='analyzing', period=period)

        # Check sufficient data
        if len(depths) < 50:
            result.status = 'insufficient_data'
            result.n_eclipses = len(depths)
            return result

        result.n_eclipses = len(depths)

        # Detect cliff
        cliff_eclipse, depth_change = self.detect_cliff(depths, eclipse_numbers)
        result.depth_change_pct = depth_change

        # Validate: must have significant depth change
        if abs(depth_change) < self.min_depth_change:
            result.status = 'stable_system'
            return result

        if cliff_eclipse is None:
            result.status = 'no_cliff_detected'
            return result

        result.cliff_eclipse = cliff_eclipse

        # Compute sync entropy
        entropy, entropy_eclipses = self.compute_sync_entropy(depths, eclipse_numbers)

        if len(entropy) < 30:
            result.status = 'insufficient_entropy_data'
            return result

        # Find precursor
        precursor = self.find_precursor(entropy, entropy_eclipses, cliff_eclipse)

        result.threshold_met = precursor['threshold_met']
        result.persistence_met = precursor['persistence_met']
        result.trend_met = precursor['trend_met']
        result.timing_met = precursor['timing_met']
        result.magnitude_met = precursor['magnitude_met']
        result.mannwhitney_p = precursor['mannwhitney_p']
        result.statistically_significant = precursor['significant']

        if precursor['detected']:
            result.precursor_detected = True
            result.precursor_eclipse = precursor['eclipse']
            result.lead_eclipses = cliff_eclipse - precursor['eclipse']
            result.lead_days = result.lead_eclipses * period
            result.status = 'precursor_detected'
        else:
            result.status = 'no_precursor'

        # Store entropy stats
        baseline_end = int(len(entropy) * 0.4)
        result.entropy_baseline = np.mean(entropy[:baseline_end])
        result.entropy_peak = np.max(entropy)

        return result


def download_and_extract(kic: int, period: float, t0: float):
    """
    Download Kepler data and extract eclipse depths.
    """
    import lightkurve as lk

    # Download
    search = lk.search_lightcurve(f'KIC {kic}', mission='Kepler', cadence='long')
    if len(search) == 0:
        return None, None

    lc = search.download_all().stitch().remove_nans().remove_outliers(sigma=5)

    time = np.asarray(lc.time.value, dtype=float)
    flux = np.asarray(lc.flux.value, dtype=float)
    flux = flux / np.median(flux)

    # Adjust T0 to data range
    n_periods = int((time.min() - t0) / period) + 1
    T0 = t0 + n_periods * period

    # Extract eclipses
    n_orbits = int((time.max() - T0) / period)
    depths = []
    eclipse_nums = []

    for i in range(min(n_orbits, 1500)):
        t_start = T0 + i * period
        mask = (time >= t_start) & (time < t_start + period)

        if np.sum(mask) < 15:
            continue

        f_cycle = flux[mask]
        depth = float(1 - np.min(f_cycle))

        if 0 < depth < 1:
            depths.append(depth)
            eclipse_nums.append(i)

    return np.array(depths), np.array(eclipse_nums)


if __name__ == "__main__":
    print("Refined Precursor Detector - Test Run")
    print("="*60)

    # Quick test on KIC 2708156
    KIC = 2708156
    PERIOD = 1.891272
    T0 = 54954.335595

    print(f"\nTesting on KIC {KIC}...")

    depths, eclipses = download_and_extract(KIC, PERIOD, T0)

    if depths is not None:
        detector = RefinedPrecursorDetector()
        result = detector.analyze_system(depths, eclipses, KIC, PERIOD)

        print(f"\nResult: {result.status}")
        print(f"Eclipses: {result.n_eclipses}")
        print(f"Depth change: {result.depth_change_pct:+.1f}%")
        print(f"Cliff at eclipse: {result.cliff_eclipse}")
        print(f"\nCriteria met:")
        print(f"  Threshold (3σ): {result.threshold_met}")
        print(f"  Persistence (3+ windows): {result.persistence_met}")
        print(f"  Rising trend: {result.trend_met}")
        print(f"  Timing (10-300 eclipses): {result.timing_met}")
        print(f"  Magnitude (>1.5x baseline): {result.magnitude_met}")
        print(f"  Mann-Whitney p-value: {result.mannwhitney_p}")
        print(f"  Statistically significant: {result.statistically_significant}")

        if result.precursor_detected:
            print(f"\n*** PRECURSOR DETECTED ***")
            print(f"  Eclipse: {result.precursor_eclipse}")
            print(f"  Lead time: {result.lead_days:.1f} days")
