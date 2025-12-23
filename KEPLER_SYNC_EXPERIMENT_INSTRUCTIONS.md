# Kepler Binary Star Synchronization Experiment

## Theoretical Foundation

### Core Theory: Time as Synchronization

Time is not a container - time IS the continuous synchronization process between self-observing information entities. When synchronization breaks down, friction spikes, leading to observable "cliffs" (phase transitions).

### The Hypothesis

In eclipsing binary star systems:
- Two stars are self-observing entities, each generating their own internal time
- The orbital dance IS their synchronization - continuous mutual observation maintaining coherence
- **Before any visible anomaly (eclipse depth change, orbital shift), synchronization entropy should spike**
- The visible event is the CLIFF - the catastrophic break after friction accumulates

### What We're Testing

**Standard astronomy view:** Anomalous events have local causes. You detect them when they happen.

**Our view:** Anomalous events are synchronization failures. The times desync FIRST. The visible event follows.

---

## Dataset

### Kepler Eclipsing Binary Catalog

Source: MAST Archive / Villanova EB Catalog
- **2,878 eclipsing binary systems**
- **4 years of nearly continuous observation** (Q0-Q17)
- ~30 minute cadence (long cadence data)
- Unprecedented photometric precision

### Key Subgroups

| Group | Count | Description | Our Prediction |
|-------|-------|-------------|----------------|
| Stable binaries | ~2,600 | Constant eclipse depths over 4 years | Low, stable sync_entropy |
| **Anomalous binaries** | **43** | Documented "changing eclipse depths" | Sync_entropy spike BEFORE visible change |
| Heartbeat stars | 173 | Strong tidal interactions | Interesting sync patterns |
| Systems with ETVs | Many | Eclipse timing variations | Friction in timing |

### The 43 Anomalous Systems (PRIMARY TEST CASES)

These systems show eclipse depth changes over the mission duration. Per the Kepler EB Catalog paper (Kirk et al. 2016):
> "We have come across 43 systems that exhibit eclipse depth changes. The depth variations are long-term trends spanning multiple, sequential quarters."

Physical causes include:
- Rapid inclination change
- Periastron precession  
- Third body perturbation
- Mass transfer

**Our claim:** Regardless of physical cause, synchronization breakdown (measurable as entropy) precedes the visible change.

---

## Implementation Instructions

### Step 1: Environment Setup

```python
# Required packages
pip install lightkurve numpy scipy pandas matplotlib astropy

# lightkurve provides easy access to Kepler data from MAST archive
```

### Step 2: Get the System Lists

```python
import lightkurve as lk
import numpy as np
import pandas as pd

# ANOMALOUS SYSTEMS - 43 with changing eclipse depths
# These KIC IDs need to be extracted from the Villanova catalog
# The catalog is at: http://keplerebs.villanova.edu/
# Look for systems flagged with depth variation

# For initial testing, use these known anomalous systems from the paper:
ANOMALOUS_KICS = [
    # Add KIC IDs from the 43 systems with changing eclipse depths
    # These are flagged in the online catalog
]

# CONTROL SYSTEMS - stable binaries for comparison
# Select ~50 stable systems matched by:
# - Similar orbital period
# - Similar eclipse depth
# - Similar stellar temperature
CONTROL_KICS = [
    # Add matched control KIC IDs
]
```

### Step 3: Download Light Curves

```python
def download_full_lightcurve(kic_id):
    """
    Download all available Kepler quarters for a given KIC ID.
    Returns stitched light curve spanning full mission.
    """
    # Search for all available light curves
    search_result = lk.search_lightcurve(
        f'KIC {kic_id}', 
        mission='Kepler',
        cadence='long'
    )
    
    if len(search_result) == 0:
        print(f"No data found for KIC {kic_id}")
        return None
    
    # Download all quarters
    lc_collection = search_result.download_all()
    
    # Stitch together into single light curve
    lc = lc_collection.stitch()
    
    # Basic cleaning
    lc = lc.remove_nans().remove_outliers(sigma=5)
    
    return lc
```

### Step 4: Extract Eclipse Properties Over Time

```python
def extract_eclipse_sequence(lc, period, t0, eclipse_width=0.1):
    """
    Extract properties of each individual eclipse over the mission.
    
    Returns DataFrame with:
    - eclipse_number
    - time (mid-eclipse)
    - primary_depth
    - secondary_depth (if present)
    - eclipse_timing_variation (O-C)
    - out_of_eclipse_std
    """
    
    # Fold light curve to identify eclipse phases
    folded = lc.fold(period=period, epoch_time=t0)
    
    # For each orbital cycle, extract:
    eclipses = []
    
    n_orbits = int((lc.time.max() - lc.time.min()).value / period)
    
    for i in range(n_orbits):
        cycle_start = t0 + i * period
        cycle_end = t0 + (i + 1) * period
        
        # Get data for this cycle
        mask = (lc.time.value >= cycle_start) & (lc.time.value < cycle_end)
        cycle_lc = lc[mask]
        
        if len(cycle_lc) < 10:
            continue
            
        # Measure primary eclipse depth
        # (flux minimum near phase 0)
        primary_depth = measure_eclipse_depth(cycle_lc, period, t0, phase=0)
        
        # Measure secondary eclipse depth  
        # (flux minimum near phase 0.5)
        secondary_depth = measure_eclipse_depth(cycle_lc, period, t0, phase=0.5)
        
        # Measure eclipse timing variation (O-C)
        observed_t0 = find_eclipse_minimum(cycle_lc, period, t0)
        expected_t0 = t0 + i * period
        timing_variation = observed_t0 - expected_t0
        
        # Measure out-of-eclipse variability
        ooe_mask = get_out_of_eclipse_mask(cycle_lc, period, t0)
        ooe_std = np.std(cycle_lc.flux[ooe_mask].value)
        
        eclipses.append({
            'eclipse_number': i,
            'time': cycle_start + period/2,
            'primary_depth': primary_depth,
            'secondary_depth': secondary_depth,
            'timing_variation': timing_variation,
            'ooe_std': ooe_std
        })
    
    return pd.DataFrame(eclipses)
```

### Step 5: Compute Synchronization Entropy

**THIS IS THE KEY METRIC**

```python
def compute_sync_entropy(eclipse_df, window_size=20):
    """
    Compute synchronization entropy over time.
    
    Synchronization entropy measures how well the two stars'
    "times" are aligned - computed as the entropy of the 
    correlation structure between observable quantities.
    
    High sync_entropy = desynchronization = friction accumulating
    Low sync_entropy = synchronized = smooth flow
    
    Parameters:
    - eclipse_df: DataFrame from extract_eclipse_sequence
    - window_size: number of eclipses in rolling window
    
    Returns:
    - DataFrame with time and sync_entropy columns
    """
    
    results = []
    
    for i in range(window_size, len(eclipse_df)):
        window = eclipse_df.iloc[i-window_size:i]
        
        # Extract time series for this window
        primary = window['primary_depth'].values
        secondary = window['secondary_depth'].values
        timing = window['timing_variation'].values
        ooe = window['ooe_std'].values
        
        # Normalize each series
        primary_norm = (primary - np.mean(primary)) / (np.std(primary) + 1e-10)
        secondary_norm = (secondary - np.mean(secondary)) / (np.std(secondary) + 1e-10)
        timing_norm = (timing - np.mean(timing)) / (np.std(timing) + 1e-10)
        ooe_norm = (ooe - np.mean(ooe)) / (np.std(ooe) + 1e-10)
        
        # Method 1: Correlation breakdown
        # When synchronized, primary and secondary should be correlated
        # (both respond to same orbital dynamics)
        corr_ps = np.corrcoef(primary_norm, secondary_norm)[0,1]
        
        # Method 2: Timing coherence
        # Autocorrelation of timing variations
        timing_autocorr = np.corrcoef(timing_norm[:-1], timing_norm[1:])[0,1]
        
        # Method 3: Cross-entropy of depth sequences
        # Discretize and compute entropy
        primary_discrete = np.digitize(primary_norm, bins=np.linspace(-3, 3, 10))
        secondary_discrete = np.digitize(secondary_norm, bins=np.linspace(-3, 3, 10))
        
        # Joint distribution
        joint_hist = np.histogram2d(primary_discrete, secondary_discrete, bins=10)[0]
        joint_prob = joint_hist / joint_hist.sum()
        joint_entropy = -np.sum(joint_prob * np.log(joint_prob + 1e-10))
        
        # Method 4: Coefficient of variation (friction signature from LLM work)
        cv_primary = np.std(primary) / (np.mean(primary) + 1e-10)
        cv_secondary = np.std(secondary) / (np.mean(secondary) + 1e-10)
        
        # COMBINED SYNC ENTROPY
        # Low correlation = high entropy = desynchronization
        # High timing autocorr breakdown = desynchronization
        # High joint entropy = desynchronization
        # High CV = instability = friction
        
        sync_entropy = (
            (1 - abs(corr_ps)) * 0.3 +           # Correlation breakdown
            (1 - abs(timing_autocorr)) * 0.2 +   # Timing coherence loss
            (joint_entropy / np.log(100)) * 0.3 + # Normalized joint entropy
            (cv_primary + cv_secondary) * 0.2     # Variability (friction)
        )
        
        results.append({
            'time': window['time'].iloc[-1],
            'eclipse_number': window['eclipse_number'].iloc[-1],
            'sync_entropy': sync_entropy,
            'corr_ps': corr_ps,
            'timing_autocorr': timing_autocorr,
            'joint_entropy': joint_entropy,
            'cv_primary': cv_primary,
            'cv_secondary': cv_secondary
        })
    
    return pd.DataFrame(results)
```

### Step 6: Detect Cliff (Visible Anomaly Onset)

```python
def detect_depth_change_onset(eclipse_df, threshold_sigma=3):
    """
    Find when eclipse depth change becomes visible.
    This is the "cliff" - the observable event.
    
    Returns the eclipse number where significant change begins.
    """
    
    depths = eclipse_df['primary_depth'].values
    
    # Use change point detection
    # Simple approach: find where derivative exceeds threshold
    
    # Smooth the depth sequence
    from scipy.ndimage import gaussian_filter1d
    smoothed = gaussian_filter1d(depths, sigma=5)
    
    # Compute derivative
    derivative = np.gradient(smoothed)
    
    # Find significant changes
    deriv_std = np.std(derivative)
    cliff_mask = np.abs(derivative) > threshold_sigma * deriv_std
    
    if not np.any(cliff_mask):
        return None  # No significant change detected
    
    # Return first cliff point
    cliff_idx = np.argmax(cliff_mask)
    
    return eclipse_df.iloc[cliff_idx]['eclipse_number']
```

### Step 7: The Core Test

```python
def test_synchronization_precedes_cliff(kic_id, period, t0):
    """
    Main test function for a single system.
    
    Returns:
    - Does sync_entropy spike BEFORE the visible cliff?
    - How far in advance? (number of eclipses / days)
    - Statistical significance
    """
    
    print(f"Testing KIC {kic_id}...")
    
    # Download data
    lc = download_full_lightcurve(kic_id)
    if lc is None:
        return None
    
    # Extract eclipse sequence
    eclipse_df = extract_eclipse_sequence(lc, period, t0)
    print(f"  Extracted {len(eclipse_df)} eclipses")
    
    # Compute synchronization entropy
    sync_df = compute_sync_entropy(eclipse_df)
    print(f"  Computed sync_entropy for {len(sync_df)} windows")
    
    # Detect visible cliff (depth change onset)
    cliff_eclipse = detect_depth_change_onset(eclipse_df)
    
    if cliff_eclipse is None:
        print(f"  No significant depth change detected")
        return {'kic': kic_id, 'cliff_detected': False}
    
    print(f"  Cliff detected at eclipse {cliff_eclipse}")
    
    # Find sync_entropy spike
    # Look for maximum sync_entropy before cliff
    pre_cliff = sync_df[sync_df['eclipse_number'] < cliff_eclipse]
    
    if len(pre_cliff) == 0:
        return {'kic': kic_id, 'cliff_detected': True, 'precursor_detected': False}
    
    # Find entropy spike
    entropy_mean = pre_cliff['sync_entropy'].mean()
    entropy_std = pre_cliff['sync_entropy'].std()
    
    spike_threshold = entropy_mean + 2 * entropy_std
    spike_mask = pre_cliff['sync_entropy'] > spike_threshold
    
    if not np.any(spike_mask):
        print(f"  No entropy spike detected before cliff")
        return {
            'kic': kic_id, 
            'cliff_detected': True, 
            'precursor_detected': False,
            'cliff_eclipse': cliff_eclipse
        }
    
    # Find first significant spike
    first_spike_idx = np.argmax(spike_mask)
    spike_eclipse = pre_cliff.iloc[first_spike_idx]['eclipse_number']
    
    # Calculate lead time
    lead_eclipses = cliff_eclipse - spike_eclipse
    lead_days = lead_eclipses * period
    
    print(f"  PRECURSOR DETECTED!")
    print(f"  Entropy spike at eclipse {spike_eclipse}")
    print(f"  Lead time: {lead_eclipses} eclipses ({lead_days:.1f} days)")
    
    return {
        'kic': kic_id,
        'cliff_detected': True,
        'precursor_detected': True,
        'cliff_eclipse': cliff_eclipse,
        'spike_eclipse': spike_eclipse,
        'lead_eclipses': lead_eclipses,
        'lead_days': lead_days,
        'max_entropy_before_cliff': pre_cliff['sync_entropy'].max(),
        'mean_entropy': entropy_mean,
        'entropy_spike_sigma': (pre_cliff['sync_entropy'].max() - entropy_mean) / entropy_std
    }
```

### Step 8: Run Full Experiment

```python
def run_experiment():
    """
    Run the full experiment on anomalous and control systems.
    """
    
    results = {
        'anomalous': [],
        'control': []
    }
    
    # Get system parameters from Villanova catalog
    # (period and t0 for each KIC)
    anomalous_params = load_anomalous_system_params()
    control_params = load_control_system_params()
    
    # Test anomalous systems
    print("=" * 50)
    print("TESTING ANOMALOUS SYSTEMS (should show precursor)")
    print("=" * 50)
    
    for kic, period, t0 in anomalous_params:
        result = test_synchronization_precedes_cliff(kic, period, t0)
        if result:
            results['anomalous'].append(result)
    
    # Test control systems  
    print("=" * 50)
    print("TESTING CONTROL SYSTEMS (should NOT show cliff)")
    print("=" * 50)
    
    for kic, period, t0 in control_params:
        result = test_synchronization_precedes_cliff(kic, period, t0)
        if result:
            results['control'].append(result)
    
    return results


def analyze_results(results):
    """
    Compute statistics on the experiment results.
    """
    
    anomalous = pd.DataFrame(results['anomalous'])
    control = pd.DataFrame(results['control'])
    
    print("\n" + "=" * 50)
    print("EXPERIMENT RESULTS")
    print("=" * 50)
    
    # Anomalous systems statistics
    n_anomalous = len(anomalous)
    n_cliff_detected = anomalous['cliff_detected'].sum()
    n_precursor = anomalous['precursor_detected'].sum() if 'precursor_detected' in anomalous else 0
    
    print(f"\nANOMALOUS SYSTEMS:")
    print(f"  Total tested: {n_anomalous}")
    print(f"  Cliff detected: {n_cliff_detected} ({100*n_cliff_detected/n_anomalous:.1f}%)")
    print(f"  Precursor detected: {n_precursor} ({100*n_precursor/n_cliff_detected:.1f}% of those with cliff)")
    
    if n_precursor > 0:
        precursor_df = anomalous[anomalous['precursor_detected'] == True]
        print(f"  Mean lead time: {precursor_df['lead_days'].mean():.1f} days")
        print(f"  Median lead time: {precursor_df['lead_days'].median():.1f} days")
        print(f"  Mean spike sigma: {precursor_df['entropy_spike_sigma'].mean():.2f}")
    
    # Control systems statistics
    n_control = len(control)
    n_control_cliff = control['cliff_detected'].sum() if 'cliff_detected' in control else 0
    
    print(f"\nCONTROL SYSTEMS:")
    print(f"  Total tested: {n_control}")
    print(f"  False cliff detected: {n_control_cliff} ({100*n_control_cliff/n_control:.1f}%)")
    
    # THE KEY METRIC
    print("\n" + "=" * 50)
    print("KEY RESULT: Does synchronization breakdown precede cliff?")
    print("=" * 50)
    
    if n_precursor > 0 and n_cliff_detected > 0:
        precursor_rate = n_precursor / n_cliff_detected
        print(f"\nPrecursor detection rate: {100*precursor_rate:.1f}%")
        
        if precursor_rate > 0.7:
            print("STRONG SUPPORT for theory: Sync breakdown precedes observable events")
        elif precursor_rate > 0.5:
            print("MODERATE SUPPORT for theory")
        else:
            print("WEAK SUPPORT - theory may need revision")
    
    return anomalous, control
```

### Step 9: Visualization

```python
def plot_system_analysis(kic_id, eclipse_df, sync_df, cliff_eclipse=None):
    """
    Create visualization of a single system's analysis.
    """
    
    fig, axes = plt.subplots(4, 1, figsize=(14, 12), sharex=True)
    
    # Panel 1: Eclipse depths over time
    ax1 = axes[0]
    ax1.plot(eclipse_df['time'], eclipse_df['primary_depth'], 'b-', label='Primary', alpha=0.7)
    ax1.plot(eclipse_df['time'], eclipse_df['secondary_depth'], 'r-', label='Secondary', alpha=0.7)
    ax1.set_ylabel('Eclipse Depth')
    ax1.legend()
    ax1.set_title(f'KIC {kic_id} - Eclipse Depth Evolution')
    
    # Panel 2: Timing variations
    ax2 = axes[1]
    ax2.plot(eclipse_df['time'], eclipse_df['timing_variation'] * 24 * 60, 'g-', alpha=0.7)
    ax2.set_ylabel('O-C (minutes)')
    ax2.axhline(0, color='k', linestyle='--', alpha=0.3)
    
    # Panel 3: Synchronization entropy
    ax3 = axes[2]
    ax3.plot(sync_df['time'], sync_df['sync_entropy'], 'purple', linewidth=2)
    ax3.set_ylabel('Sync Entropy')
    ax3.fill_between(sync_df['time'], sync_df['sync_entropy'], alpha=0.3, color='purple')
    
    # Panel 4: Component entropies
    ax4 = axes[3]
    ax4.plot(sync_df['time'], 1 - np.abs(sync_df['corr_ps']), label='Corr breakdown')
    ax4.plot(sync_df['time'], 1 - np.abs(sync_df['timing_autocorr']), label='Timing incoherence')
    ax4.plot(sync_df['time'], sync_df['cv_primary'], label='Primary CV')
    ax4.set_ylabel('Component Signals')
    ax4.set_xlabel('Time (BKJD)')
    ax4.legend()
    
    # Mark cliff if detected
    if cliff_eclipse is not None:
        cliff_time = eclipse_df[eclipse_df['eclipse_number'] == cliff_eclipse]['time'].values[0]
        for ax in axes:
            ax.axvline(cliff_time, color='red', linestyle='--', linewidth=2, alpha=0.7, label='Cliff')
    
    plt.tight_layout()
    plt.savefig(f'kic_{kic_id}_sync_analysis.png', dpi=150)
    plt.show()
    
    return fig
```

---

## Expected Outcomes

### If Theory Is Correct:

1. **Anomalous systems:** 
   - Sync_entropy rises significantly BEFORE visible depth change
   - Lead time of days to weeks
   - Pattern consistent across different physical causes

2. **Control systems:**
   - Sync_entropy remains low and stable
   - No false cliffs detected

3. **Universal signature:**
   - The SAME friction pattern precedes different types of anomalies
   - Because it's measuring desynchronization, not the specific physical mechanism

### If Theory Is Wrong:

1. No consistent precursor pattern
2. Sync_entropy changes AFTER or SIMULTANEOUSLY with visible event
3. High false positive rate in control systems

---

## Files to Create

1. `kepler_sync_experiment.py` - Main experiment code
2. `sync_entropy.py` - Synchronization entropy computation
3. `data_utils.py` - Data download and preprocessing
4. `visualization.py` - Plotting functions
5. `config.py` - System lists and parameters
6. `run_experiment.py` - Entry point script
7. `results/` - Directory for outputs

---

## Running on HuggingFace Spaces

```python
# For HuggingFace Space deployment:

# 1. Create requirements.txt
lightkurve>=2.0
numpy
scipy
pandas
matplotlib
astropy

# 2. Create Gradio interface for interactive exploration
import gradio as gr

def analyze_system(kic_id):
    # Run analysis on single system
    # Return plots and metrics
    pass

demo = gr.Interface(
    fn=analyze_system,
    inputs=gr.Number(label="KIC ID"),
    outputs=[
        gr.Plot(label="Sync Analysis"),
        gr.JSON(label="Metrics")
    ],
    title="Kepler Binary Synchronization Detector",
    description="Test whether synchronization breakdown precedes visible stellar events"
)

demo.launch()
```

---

## Key Insight to Remember

**We are not predicting WHAT will happen to the star.**

**We are detecting WHEN the stars' times fall out of sync.**

The visible event (depth change, flare, mass transfer) is the CLIFF.
The sync_entropy spike is the FRICTION accumulating.
Time itself is the synchronization process.

If this works, we've shown that:
1. Time-as-synchronization is measurable
2. Desynchronization precedes catastrophic events
3. The same framework that detects LLM hallucinations (0.850 AUC) detects stellar anomalies

**One theory. Multiple domains. Testable predictions.**
