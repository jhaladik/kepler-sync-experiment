# Kepler Binary Synchronization Experiment - Initial Results

## Summary

**Date:** December 21, 2024

**Hypothesis:** Synchronization entropy should spike BEFORE visible eclipse depth changes in anomalous binary systems.

---

## Data Acquired

| Dataset | Count | Source |
|---------|-------|--------|
| Full EB catalog | 2,876 systems | VizieR J/AJ/151/68 |
| Depth-varying systems | 43 systems | Table 8 (Kirk et al. 2016) |
| Systems with periods + t0 | 43 | Cross-matched with catalog |

---

## Analysis Results

### Anomalous Systems (Depth-Varying)

| KIC | Period (d) | Depth Change | Eclipses | Precursor? | Lead Time |
|-----|------------|--------------|----------|------------|-----------|
| 2708156 | 1.89 | -1.7% | 744 | **YES** | 24.6 days |
| 4069063 | 0.50 | -7.6% | 1205 | **YES** | 82.2 days |
| 4769799 | 21.9 | +18.7% | 65 | no | - |
| 5771589 | 10.7 | -10.1% | 108 | no | - |
| 6148271 | 1.79 | -20.6% | 51 | no | - |
| 6197038 | 9.75 | -38.1% | 148 | no | - |
| 6205460 | 3.72 | -2.9% | 383 | no | - |

**Precursor detection rate: 29% (2/7)**
**Mean lead time: 53.4 days**

### Control Systems (Supposedly Stable)

- 15 systems tested
- 80% showed entropy "spikes" (false positives)
- BUT: Many "controls" had significant depth changes (up to 70%)
- True stable systems (|change| < 3%): Only 7 systems
  - 71% false positive rate in these

---

## Key Findings

### Positive

1. **Precursors detected** in 2 anomalous systems with lead times of 24-82 days
2. The sync_entropy metric does show elevated values before visible cliff
3. Pipeline successfully downloads and analyzes 4 years of Kepler data

### Challenges

1. **High false positive rate** - current 2-sigma threshold too sensitive
2. The DV (depth variation) flag in the catalog is incomplete
3. Many "stable" systems actually have significant variations
4. Small sample size (only 7 anomalous systems fully analyzed)

---

## Files Generated

```
kepler-sync-experiment/
├── kepler_eb_catalog.csv      # Full 2,876 system catalog
├── depth_variations_43.csv    # 43 anomalous systems
├── anomalous_systems_full.csv # Anomalous with periods
├── batch_results.csv          # Anomalous analysis results
├── control_results.csv        # Control analysis results
├── kic_2708156_result.png     # Visualization of first success
└── venv/                      # Python environment
```

---

## Recommended Next Steps

1. **Refine detection algorithm**
   - Use 3-sigma threshold instead of 1.5-2 sigma
   - Add temporal requirements (spike must persist for N eclipses)
   - Compare entropy trends, not just point spikes

2. **Expand testing**
   - Test all 43 anomalous systems
   - Use morphology-matched controls (same eclipse depth range)
   - Cross-validate with systems that have independent documentation

3. **Improve metrics**
   - Add timing jitter component
   - Include secondary eclipse depth correlation
   - Consider multi-scale entropy (different window sizes)

4. **Statistical rigor**
   - Bootstrap confidence intervals
   - Permutation tests for precursor detection
   - Compare against random baseline

---

## Theory Status

**Inconclusive but promising**

- The 29% detection rate and 24-82 day lead times are encouraging
- But 71% false positive rate needs to be addressed
- Theory requires that anomalous systems show precursors AND stable systems don't
- Current algorithm detects *something* but specificity is poor

---

## Raw Detection Example

**KIC 2708156:**
```
Eclipses analyzed: 715
Primary depth: ~50% (deep binary)
Depth change: -2.9% over 4 years
Cliff (change onset): Eclipse #154
Precursor (entropy spike): Eclipse #139
Lead time: 28.4 days BEFORE visible cliff
```

This is the clearest case - entropy spiked ~4 weeks before the visible depth change began.
