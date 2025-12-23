#!/usr/bin/env python3
"""
Kepler Binary Star Synchronization Experiment
=============================================

Tests the hypothesis that synchronization breakdown (measurable as entropy)
precedes visible anomalies in eclipsing binary star systems.

Theory: Time = continuous synchronization between self-observing entities.
        When sync breaks → friction spikes → cliff (visible event).

Author: Jozef + Claude
Date: December 2024
"""

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.ndimage import gaussian_filter1d
from scipy import stats
import warnings
warnings.filterwarnings('ignore')

# ============================================================================
# CONFIGURATION
# ============================================================================

# Known anomalous systems with changing eclipse depths
# Source: Kirk et al. 2016, Table in Kepler EB Catalog
# These need to be populated from the Villanova catalog
# Format: (KIC_ID, period_days, t0_bkjd)

ANOMALOUS_SYSTEMS = [
    # Example entries - replace with actual anomalous system data
    # from http://keplerebs.villanova.edu/
    # (KIC_ID, period, t0)
]

# Control systems - stable binaries for comparison
CONTROL_SYSTEMS = [
    # Matched control systems
]

# Analysis parameters
WINDOW_SIZE = 20  # Number of eclipses in rolling window
SPIKE_THRESHOLD_SIGMA = 2.0  # Sigma above mean for spike detection
CLIFF_THRESHOLD_SIGMA = 3.0  # Sigma for cliff detection


# ============================================================================
# DATA LOADING
# ============================================================================

def download_lightcurve(kic_id):
    """
    Download full Kepler light curve for a given KIC ID.
    """
    try:
        import lightkurve as lk
    except ImportError:
        print("Installing lightkurve...")
        import subprocess
        subprocess.check_call(['pip', 'install', 'lightkurve'])
        import lightkurve as lk
    
    print(f"  Downloading KIC {kic_id}...")
    
    search = lk.search_lightcurve(f'KIC {kic_id}', mission='Kepler', cadence='long')
    
    if len(search) == 0:
        print(f"  No data found for KIC {kic_id}")
        return None
    
    print(f"  Found {len(search)} quarters")
    
    # Download all quarters
    lc_collection = search.download_all()
    
    # Stitch together
    lc = lc_collection.stitch()
    
    # Clean
    lc = lc.remove_nans().remove_outliers(sigma=5)
    
    print(f"  Downloaded {len(lc)} data points")
    
    return lc


def load_eb_catalog_params(kic_id):
    """
    Load period and t0 from the EB catalog for a given KIC.
    
    In production, this should query the Villanova catalog.
    For now, returns placeholder that should be overridden.
    """
    # TODO: Implement actual catalog query
    # http://keplerebs.villanova.edu/
    return None, None


# ============================================================================
# ECLIPSE EXTRACTION
# ============================================================================

def find_eclipse_minimum(flux, time, expected_phase, phase_width=0.1):
    """
    Find the flux minimum (eclipse) near an expected phase.
    """
    mask = np.abs(expected_phase) < phase_width
    if not np.any(mask):
        return np.nan, np.nan
    
    eclipse_flux = flux[mask]
    eclipse_time = time[mask]
    
    if len(eclipse_flux) == 0:
        return np.nan, np.nan
    
    min_idx = np.argmin(eclipse_flux)
    return eclipse_flux[min_idx], eclipse_time[min_idx]


def extract_eclipse_sequence(lc, period, t0):
    """
    Extract properties of each eclipse over the mission duration.
    
    Returns DataFrame with eclipse-by-eclipse measurements.
    """
    time = lc.time.value
    flux = lc.flux.value
    
    # Normalize flux
    flux = flux / np.median(flux)
    
    # Number of complete orbits
    duration = time.max() - time.min()
    n_orbits = int(duration / period)
    
    print(f"  Extracting {n_orbits} orbital cycles...")
    
    eclipses = []
    
    for i in range(n_orbits):
        cycle_start = t0 + i * period
        cycle_end = t0 + (i + 1) * period
        
        # Get data for this cycle
        mask = (time >= cycle_start) & (time < cycle_end)
        cycle_time = time[mask]
        cycle_flux = flux[mask]
        
        if len(cycle_flux) < 10:
            continue
        
        # Phase within cycle
        phase = (cycle_time - cycle_start) / period
        
        # Primary eclipse (near phase 0)
        primary_depth, primary_time = find_eclipse_minimum(
            cycle_flux, cycle_time, phase, phase_width=0.15
        )
        
        # Secondary eclipse (near phase 0.5)  
        phase_secondary = phase - 0.5
        secondary_depth, secondary_time = find_eclipse_minimum(
            cycle_flux, cycle_time, phase_secondary, phase_width=0.15
        )
        
        # Eclipse depth = 1 - minimum flux
        primary_depth = 1 - primary_depth if not np.isnan(primary_depth) else np.nan
        secondary_depth = 1 - secondary_depth if not np.isnan(secondary_depth) else np.nan
        
        # Out-of-eclipse variability
        ooe_mask = (np.abs(phase) > 0.15) & (np.abs(phase - 0.5) > 0.15)
        if np.sum(ooe_mask) > 5:
            ooe_std = np.std(cycle_flux[ooe_mask])
        else:
            ooe_std = np.nan
        
        # Timing variation (O-C)
        expected_primary = cycle_start
        if not np.isnan(primary_time):
            timing_oc = primary_time - expected_primary
        else:
            timing_oc = np.nan
        
        eclipses.append({
            'eclipse_number': i,
            'time': cycle_start + period/2,  # Mid-cycle
            'primary_depth': primary_depth,
            'secondary_depth': secondary_depth,
            'timing_oc': timing_oc,
            'ooe_std': ooe_std
        })
    
    df = pd.DataFrame(eclipses)
    
    # Remove rows with too many NaNs
    df = df.dropna(subset=['primary_depth'])
    
    print(f"  Extracted {len(df)} valid eclipses")
    
    return df


# ============================================================================
# SYNCHRONIZATION ENTROPY
# ============================================================================

def compute_sync_entropy(eclipse_df, window_size=WINDOW_SIZE):
    """
    Compute synchronization entropy over time.
    
    This is the KEY METRIC that measures how well the two stars'
    internal "times" are synchronized.
    
    High entropy = desynchronization = friction = precursor signal
    Low entropy = synchronized = smooth flow
    """
    
    results = []
    
    for i in range(window_size, len(eclipse_df)):
        window = eclipse_df.iloc[i-window_size:i]
        
        # Get time series
        primary = window['primary_depth'].values
        secondary = window['secondary_depth'].values
        timing = window['timing_oc'].values
        
        # Handle NaNs
        valid = ~(np.isnan(primary) | np.isnan(secondary))
        if np.sum(valid) < window_size // 2:
            continue
            
        primary = primary[valid]
        secondary = secondary[valid]
        
        # Normalize
        p_norm = (primary - np.mean(primary)) / (np.std(primary) + 1e-10)
        s_norm = (secondary - np.mean(secondary)) / (np.std(secondary) + 1e-10)
        
        # 1. Correlation between primary and secondary depths
        # When synchronized, they should be correlated
        if len(p_norm) > 2:
            corr_ps = np.corrcoef(p_norm, s_norm)[0, 1]
        else:
            corr_ps = 0
        
        # 2. Autocorrelation of primary depth sequence
        # Smooth flow = high autocorrelation
        if len(p_norm) > 2:
            autocorr = np.corrcoef(p_norm[:-1], p_norm[1:])[0, 1]
        else:
            autocorr = 0
        
        # 3. Coefficient of variation (friction signature)
        cv_primary = np.std(primary) / (np.mean(primary) + 1e-10)
        cv_secondary = np.std(secondary) / (np.mean(secondary) + 1e-10)
        
        # 4. Timing coherence
        valid_timing = ~np.isnan(timing)
        if np.sum(valid_timing) > 2:
            t_norm = timing[valid_timing]
            t_norm = (t_norm - np.mean(t_norm)) / (np.std(t_norm) + 1e-10)
            timing_autocorr = np.corrcoef(t_norm[:-1], t_norm[1:])[0, 1]
        else:
            timing_autocorr = 0
        
        # COMBINED SYNC ENTROPY
        # Higher = more desynchronized = more friction
        sync_entropy = (
            (1 - abs(corr_ps)) * 0.30 +           # Primary-secondary decorrelation
            (1 - abs(autocorr)) * 0.25 +          # Temporal incoherence  
            (1 - abs(timing_autocorr)) * 0.20 +   # Timing jitter
            (cv_primary + cv_secondary) * 0.25    # Variability (friction)
        )
        
        results.append({
            'time': window['time'].iloc[-1],
            'eclipse_number': int(window['eclipse_number'].iloc[-1]),
            'sync_entropy': sync_entropy,
            'corr_ps': corr_ps,
            'autocorr': autocorr,
            'timing_autocorr': timing_autocorr,
            'cv_primary': cv_primary,
            'cv_secondary': cv_secondary
        })
    
    return pd.DataFrame(results)


# ============================================================================
# CLIFF DETECTION
# ============================================================================

def detect_cliff(eclipse_df, column='primary_depth', sigma=CLIFF_THRESHOLD_SIGMA):
    """
    Detect when visible anomaly (depth change) begins.
    This is the "cliff" - the observable event.
    """
    
    values = eclipse_df[column].values
    
    # Remove NaNs for analysis
    valid_mask = ~np.isnan(values)
    if np.sum(valid_mask) < 20:
        return None
    
    valid_values = values[valid_mask]
    valid_eclipses = eclipse_df['eclipse_number'].values[valid_mask]
    
    # Smooth
    smoothed = gaussian_filter1d(valid_values, sigma=3)
    
    # Compute derivative
    derivative = np.gradient(smoothed)
    
    # Find significant changes
    deriv_std = np.std(derivative)
    cliff_mask = np.abs(derivative) > sigma * deriv_std
    
    if not np.any(cliff_mask):
        return None
    
    # Return first significant cliff
    cliff_idx = np.argmax(cliff_mask)
    
    return int(valid_eclipses[cliff_idx])


def detect_entropy_spike(sync_df, cliff_eclipse, sigma=SPIKE_THRESHOLD_SIGMA):
    """
    Detect if there's a synchronization entropy spike before the cliff.
    
    Returns the eclipse number of the spike, or None if no spike found.
    """
    
    # Get pre-cliff data
    pre_cliff = sync_df[sync_df['eclipse_number'] < cliff_eclipse]
    
    if len(pre_cliff) < 5:
        return None, None
    
    entropy = pre_cliff['sync_entropy'].values
    eclipses = pre_cliff['eclipse_number'].values
    
    # Statistics
    mean_entropy = np.mean(entropy)
    std_entropy = np.std(entropy)
    
    # Find spikes
    threshold = mean_entropy + sigma * std_entropy
    spike_mask = entropy > threshold
    
    if not np.any(spike_mask):
        return None, None
    
    # Find first spike
    first_spike_idx = np.argmax(spike_mask)
    spike_eclipse = int(eclipses[first_spike_idx])
    spike_value = entropy[first_spike_idx]
    spike_sigma = (spike_value - mean_entropy) / std_entropy
    
    return spike_eclipse, spike_sigma


# ============================================================================
# MAIN TEST FUNCTION
# ============================================================================

def test_system(kic_id, period=None, t0=None):
    """
    Run the full synchronization test on a single system.
    
    Returns dict with results.
    """
    
    print(f"\n{'='*50}")
    print(f"Testing KIC {kic_id}")
    print(f"{'='*50}")
    
    # Get parameters if not provided
    if period is None or t0 is None:
        period, t0 = load_eb_catalog_params(kic_id)
        if period is None:
            print(f"  Could not load parameters for KIC {kic_id}")
            return None
    
    print(f"  Period: {period:.6f} days")
    
    # Download light curve
    lc = download_lightcurve(kic_id)
    if lc is None:
        return None
    
    # Extract eclipse sequence
    eclipse_df = extract_eclipse_sequence(lc, period, t0)
    if len(eclipse_df) < 30:
        print(f"  Insufficient eclipses for analysis")
        return None
    
    # Compute sync entropy
    sync_df = compute_sync_entropy(eclipse_df)
    if len(sync_df) < 10:
        print(f"  Insufficient data for sync entropy")
        return None
    
    print(f"  Computed sync_entropy for {len(sync_df)} windows")
    
    # Detect cliff
    cliff_eclipse = detect_cliff(eclipse_df)
    
    result = {
        'kic': kic_id,
        'period': period,
        'n_eclipses': len(eclipse_df),
        'cliff_detected': cliff_eclipse is not None
    }
    
    if cliff_eclipse is None:
        print(f"  No significant depth change detected")
        result['precursor_detected'] = False
        return result
    
    print(f"  CLIFF detected at eclipse {cliff_eclipse}")
    
    # Look for precursor
    spike_eclipse, spike_sigma = detect_entropy_spike(sync_df, cliff_eclipse)
    
    if spike_eclipse is None:
        print(f"  No entropy spike detected before cliff")
        result['precursor_detected'] = False
        result['cliff_eclipse'] = cliff_eclipse
        return result
    
    # Calculate lead time
    lead_eclipses = cliff_eclipse - spike_eclipse
    lead_days = lead_eclipses * period
    
    print(f"\n  *** PRECURSOR DETECTED ***")
    print(f"  Entropy spike at eclipse {spike_eclipse}")
    print(f"  Lead time: {lead_eclipses} eclipses ({lead_days:.1f} days)")
    print(f"  Spike magnitude: {spike_sigma:.2f} sigma")
    
    result.update({
        'precursor_detected': True,
        'cliff_eclipse': cliff_eclipse,
        'spike_eclipse': spike_eclipse,
        'lead_eclipses': lead_eclipses,
        'lead_days': lead_days,
        'spike_sigma': spike_sigma
    })
    
    return result


# ============================================================================
# VISUALIZATION
# ============================================================================

def plot_analysis(kic_id, eclipse_df, sync_df, cliff_eclipse=None, spike_eclipse=None):
    """
    Create visualization of the analysis.
    """
    
    fig, axes = plt.subplots(3, 1, figsize=(14, 10), sharex=True)
    
    # Panel 1: Eclipse depths
    ax1 = axes[0]
    ax1.plot(eclipse_df['eclipse_number'], eclipse_df['primary_depth'], 
             'b-', alpha=0.7, label='Primary')
    ax1.plot(eclipse_df['eclipse_number'], eclipse_df['secondary_depth'], 
             'r-', alpha=0.7, label='Secondary')
    ax1.set_ylabel('Eclipse Depth')
    ax1.legend()
    ax1.set_title(f'KIC {kic_id} - Synchronization Analysis')
    
    # Panel 2: Sync entropy
    ax2 = axes[1]
    ax2.plot(sync_df['eclipse_number'], sync_df['sync_entropy'], 
             'purple', linewidth=2)
    ax2.fill_between(sync_df['eclipse_number'], sync_df['sync_entropy'], 
                     alpha=0.3, color='purple')
    ax2.set_ylabel('Sync Entropy\n(Friction)')
    
    # Panel 3: Component signals
    ax3 = axes[2]
    ax3.plot(sync_df['eclipse_number'], 1 - np.abs(sync_df['corr_ps']), 
             label='Decorrelation', alpha=0.7)
    ax3.plot(sync_df['eclipse_number'], 1 - np.abs(sync_df['autocorr']), 
             label='Temporal incoherence', alpha=0.7)
    ax3.plot(sync_df['eclipse_number'], sync_df['cv_primary'], 
             label='Variability', alpha=0.7)
    ax3.set_ylabel('Component\nSignals')
    ax3.set_xlabel('Eclipse Number')
    ax3.legend()
    
    # Mark cliff and spike
    if cliff_eclipse is not None:
        for ax in axes:
            ax.axvline(cliff_eclipse, color='red', linestyle='--', 
                      linewidth=2, alpha=0.8, label='Cliff')
    
    if spike_eclipse is not None:
        for ax in axes:
            ax.axvline(spike_eclipse, color='green', linestyle=':', 
                      linewidth=2, alpha=0.8, label='Spike')
    
    plt.tight_layout()
    
    filename = f'kic_{kic_id}_sync_analysis.png'
    plt.savefig(filename, dpi=150, bbox_inches='tight')
    print(f"  Saved plot to {filename}")
    
    plt.show()
    
    return fig


# ============================================================================
# EXPERIMENT RUNNER
# ============================================================================

def run_experiment(anomalous_systems=None, control_systems=None, n_test=5):
    """
    Run the full experiment.
    
    If system lists not provided, will fetch from catalog.
    n_test limits the number of systems to test (for quick testing).
    """
    
    if anomalous_systems is None:
        anomalous_systems = ANOMALOUS_SYSTEMS[:n_test]
    
    if control_systems is None:
        control_systems = CONTROL_SYSTEMS[:n_test]
    
    results = {'anomalous': [], 'control': []}
    
    # Test anomalous systems
    print("\n" + "="*60)
    print("TESTING ANOMALOUS SYSTEMS")
    print("(Should show synchronization breakdown BEFORE visible change)")
    print("="*60)
    
    for system in anomalous_systems:
        if isinstance(system, tuple):
            kic, period, t0 = system
            result = test_system(kic, period, t0)
        else:
            result = test_system(system)
        
        if result:
            results['anomalous'].append(result)
    
    # Test control systems
    print("\n" + "="*60)
    print("TESTING CONTROL SYSTEMS")
    print("(Should show stable synchronization, no cliff)")
    print("="*60)
    
    for system in control_systems:
        if isinstance(system, tuple):
            kic, period, t0 = system
            result = test_system(kic, period, t0)
        else:
            result = test_system(system)
        
        if result:
            results['control'].append(result)
    
    return results


def summarize_results(results):
    """
    Print summary statistics of the experiment.
    """
    
    print("\n" + "="*60)
    print("EXPERIMENT SUMMARY")
    print("="*60)
    
    # Anomalous systems
    anomalous = results['anomalous']
    n_anomalous = len(anomalous)
    
    if n_anomalous > 0:
        n_cliff = sum(1 for r in anomalous if r.get('cliff_detected', False))
        n_precursor = sum(1 for r in anomalous if r.get('precursor_detected', False))
        
        print(f"\nANOMALOUS SYSTEMS:")
        print(f"  Tested: {n_anomalous}")
        print(f"  Cliff detected: {n_cliff}")
        print(f"  Precursor detected: {n_precursor}")
        
        if n_cliff > 0:
            precursor_rate = n_precursor / n_cliff
            print(f"  Precursor rate: {100*precursor_rate:.1f}%")
            
            if n_precursor > 0:
                lead_days = [r['lead_days'] for r in anomalous if r.get('precursor_detected')]
                print(f"  Mean lead time: {np.mean(lead_days):.1f} days")
    
    # Control systems
    control = results['control']
    n_control = len(control)
    
    if n_control > 0:
        n_control_cliff = sum(1 for r in control if r.get('cliff_detected', False))
        
        print(f"\nCONTROL SYSTEMS:")
        print(f"  Tested: {n_control}")
        print(f"  False cliff: {n_control_cliff}")
    
    # Key result
    print("\n" + "="*60)
    print("KEY QUESTION: Does sync breakdown precede cliff?")
    print("="*60)
    
    if n_anomalous > 0 and n_cliff > 0:
        if precursor_rate > 0.7:
            print("\nSTRONG SUPPORT: Synchronization breakdown precedes events")
        elif precursor_rate > 0.5:
            print("\nMODERATE SUPPORT: Theory shows promise")
        else:
            print("\nWEAK SUPPORT: Theory needs revision")


# ============================================================================
# QUICK TEST
# ============================================================================

def quick_test():
    """
    Quick test with a known eclipsing binary.
    Uses a well-studied system to verify the pipeline works.
    """
    
    # KIC 10935310 - known eclipsing binary
    # This is just to test the pipeline
    print("Running quick test on KIC 10935310...")
    
    result = test_system(
        kic_id=10935310,
        period=0.4142,  # Example period - update with actual
        t0=54953.0      # Example t0 - update with actual
    )
    
    if result:
        print("\nQuick test completed successfully!")
        return result
    else:
        print("\nQuick test failed - check parameters")
        return None


# ============================================================================
# MAIN
# ============================================================================

if __name__ == "__main__":
    print("""
    ╔═══════════════════════════════════════════════════════════════╗
    ║         KEPLER BINARY SYNCHRONIZATION EXPERIMENT              ║
    ║                                                               ║
    ║  Theory: Time = synchronization between self-observing        ║
    ║          entities. Desynchronization → friction → cliff.      ║
    ║                                                               ║
    ║  Test: Does sync_entropy spike BEFORE visible stellar events? ║
    ╚═══════════════════════════════════════════════════════════════╝
    """)
    
    # Run quick test first
    quick_test()
    
    # To run full experiment, uncomment:
    # results = run_experiment()
    # summarize_results(results)
