"""
Phase 1: Optical Sensing Foundation

Objective: Establish the base sensory layer using optical fiber bundles
          with embedded sensor pads.

Components:
- Multi-mode optical fiber strands (10-20 per bundle cluster)
- Photodiodes (silicon or InGaAs for IR sensitivity)
- Thermistors or IR detectors for warmth sensing
- Flexible PCB substrate (polyimide or PDMS)
- ADC (analog-to-digital converter) for signal processing

REFACTORED: Now uses shared core.HistoryTracker module.
"""

import numpy as np
import matplotlib.pyplot as plt
from dataclasses import dataclass
from typing import List, Tuple
import sys
from pathlib import Path

# Support the CLI's direct-script entry point and installed package layouts.
if __package__ in (None, ''):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import HistoryTracker


@dataclass
class OpticalBundle:
    """Represents a bundle of optical fibers with integrated sensors"""
    bundle_id: int
    num_strands: int = 15  # 10-20 strands per bundle
    photodiode_count: int = 3  # Photodiodes per bundle
    thermistor_count: int = 2  # IR/warmth sensors per bundle

    # Sensor readings
    light_intensity: float = 0.0
    temperature: float = 20.0
    voltage_output: float = 0.0

    # Configuration
    adc_resolution: int = 12  # 12-bit ADC (0-4095 range)
    voltage_range: Tuple[float, float] = (0.0, 5.0)  # 0-5V output


class OpticalSensingSystem:
    """
    Phase 1: Multi-bundle optical sensing foundation with photodiode/thermistor
    hybrid pads for light and temperature detection.

    REFACTORED: Uses shared HistoryTracker from core module.
    """

    def __init__(self, num_bundles: int = 6, strands_per_bundle: int = 15):
        """
        Initialize optical sensing system.

        Args:
            num_bundles: Number of fiber bundle clusters (typically 4-8)
            strands_per_bundle: Fiber strands per bundle (10-20)
        """
        self.num_bundles = num_bundles
        self.bundles: List[OpticalBundle] = []

        # Create bundle clusters
        for i in range(num_bundles):
            bundle = OpticalBundle(
                bundle_id=i,
                num_strands=strands_per_bundle,
                photodiode_count=3,
                thermistor_count=2
            )
            self.bundles.append(bundle)

        # Use shared HistoryTracker from core module
        self.history = HistoryTracker(fields=[
            'light', 'temp', 'voltage', 'adc_values',
            'external_light', 'external_temp', 'light_voltages',
            'temp_voltages', 'adc_pairs', 'captured_light', 'reported_temp',
            'input_unchanged', 'config_unchanged', 'sample_id'
        ])
        self._expected_samples = 0
        self._reference_config = ()
        self._intended_samples = []

    def sense_light(self, bundle_idx: int, external_light: float) -> float:
        """
        Simulate light sensing through photodiodes in fiber bundle.

        Light travels through optical fibers and hits photodiodes,
        generating proportional voltage.

        Args:
            bundle_idx: Index of the bundle to sense with
            external_light: Incident light intensity (lux; nominal test range 0-1000)

        Returns:
            Voltage output from photodiodes (0-5V)
        """
        bundle = self.bundles[bundle_idx]

        # Photodiode response (linear in this simplified model)
        # Each strand captures a fraction of light
        light_per_strand = external_light / bundle.num_strands

        # Sum across photodiodes (3 per bundle)
        total_light = light_per_strand * bundle.photodiode_count

        # Convert to voltage (0-5V range, saturates at 1000 lux of modeled captured light)
        voltage = np.clip(total_light / 1000 * 5.0, 0, 5.0)

        bundle.light_intensity = total_light
        bundle.voltage_output = voltage

        return voltage

    def sense_temperature(self, bundle_idx: int, external_temp: float) -> float:
        """
        Simulate temperature sensing using thermistors/IR detectors.

        Args:
            bundle_idx: Index of the bundle
            external_temp: External temperature (°C)

        Returns:
            Voltage output from thermistors
        """
        bundle = self.bundles[bundle_idx]

        # Thermistor response (1-5°C resolution)
        # Voltage changes with temperature
        # Assume 20°C baseline = 2.5V, ±1°C = ±0.05V
        temp_diff = external_temp - 20.0
        voltage = 2.5 + temp_diff * 0.05

        voltage = np.clip(voltage, 0, 5.0)

        bundle.temperature = external_temp

        return voltage

    def analog_to_digital(self, voltage: float, resolution: int = 12) -> int:
        """
        Convert analog voltage to digital ADC value.

        Args:
            voltage: Analog voltage (0-5V)
            resolution: ADC bit resolution (default 12-bit)

        Returns:
            Digital ADC value
        """
        max_value = 2 ** resolution - 1  # 12-bit = 4095
        adc_value = int((voltage / 5.0) * max_value)
        return np.clip(adc_value, 0, max_value)

    def sample_all_bundles(self, light_pattern: np.ndarray, temp_pattern: np.ndarray):
        """
        Sample all bundles simultaneously and convert to digital signals.

        Args:
            light_pattern: Array of light intensities for each bundle
            temp_pattern: Array of temperatures for each bundle

        Returns:
            Dictionary of ADC readings
        """
        light_voltages = []
        temp_voltages = []
        adc_values = []

        for i, bundle in enumerate(self.bundles):
            # Sense light
            light_v = self.sense_light(i, light_pattern[i])
            light_voltages.append(light_v)

            # Sense temperature
            temp_v = self.sense_temperature(i, temp_pattern[i])
            temp_voltages.append(temp_v)

            # Convert to digital
            light_adc = self.analog_to_digital(light_v)
            temp_adc = self.analog_to_digital(temp_v)
            adc_values.append((light_adc, temp_adc))

        return {
            'light_voltages': light_voltages,
            'temp_voltages': temp_voltages,
            'adc_values': adc_values
        }

    def _bundle_config(self):
        """Return a snapshot of the configured model parameters (not readings)."""
        return tuple((b.bundle_id, b.num_strands, b.photodiode_count,
                      b.thermistor_count, b.adc_resolution, tuple(b.voltage_range))
                     for b in self.bundles)

    def run_test_sequence(self, num_steps: int = 100, seed: int = 42) -> bool:
        """
        Run a test sequence to validate the optical sensing system.

        This gate tests the deterministic simulation transfer functions, not
        hardware accuracy, optical efficiency, thermodynamics or physical noise.
        A PASS requires every channel of every bundle to match its expected
        reading, including calibration boundaries and repeated fixed inputs.
        """
        if num_steps < 1 or self.num_bundles < 1:
            raise ValueError("Phase 1 requires at least one step and bundle")
        self.history.clear()
        # Seven rotating calibration rows plus three fixed-input repeats.
        self._expected_samples = num_steps + 10
        self._reference_config = self._bundle_config()
        self._intended_samples = []
        rng = np.random.default_rng(seed)
        print(f"Running Phase 1 simulation test sequence (seed={seed})...")

        def record_sample(light_pattern, temp_pattern):
            # Freeze the intended stimuli before calling the implementation.
            # Passing the original arrays to the model lets us also detect any
            # unexpected in-place mutation rather than silently accepting it.
            intended_light = np.array(light_pattern, copy=True)
            intended_temp = np.array(temp_pattern, copy=True)
            # Keep a separate ordered stimulus ledger, outside HistoryTracker.
            sample_id = len(self._intended_samples)
            self._intended_samples.append((intended_light.copy(), intended_temp.copy()))
            readings = self.sample_all_bundles(light_pattern, temp_pattern)
            self.history.record(
                light=np.mean([b.light_intensity for b in self.bundles]),
                temp=np.mean([b.temperature for b in self.bundles]),
                voltage=np.mean(readings['light_voltages']),
                adc_values=np.mean([adc[0] for adc in readings['adc_values']]),
                external_light=intended_light,
                external_temp=intended_temp,
                light_voltages=np.array(readings['light_voltages'], copy=True),
                temp_voltages=np.array(readings['temp_voltages'], copy=True),
                adc_pairs=np.array(readings['adc_values'], copy=True),
                captured_light=np.array([b.light_intensity for b in self.bundles]),
                reported_temp=np.array([b.temperature for b in self.bundles]),
                input_unchanged=(np.array_equal(light_pattern, intended_light)
                                 and np.array_equal(temp_pattern, intended_temp)),
                config_unchanged=(self._bundle_config() == self._reference_config),
                sample_id=sample_id,
            )

        # Rotate independently chosen calibration inputs across bundles.
        # High and low values exercise the model's clipping boundaries;
        # they are mathematical test inputs, not physical operating limits.
        light_levels = np.array([0, 123, 500, 1000, 5000, 100000, -100])
        temp_levels = np.array([-40, 0, 20, 25, 40, 70, 80])
        indices = np.arange(self.num_bundles)
        for step in range(len(light_levels)):
            record_sample(light_levels[(indices + step) % len(light_levels)],
                          temp_levels[(indices + 2 * step) % len(temp_levels)])
        # Repeated inputs expose inconsistent outputs without confusing
        # variation in stimulus with variation in sensor output.
        for _ in range(3):
            record_sample(np.full(self.num_bundles, 500.0),
                          np.full(self.num_bundles, 25.0))

        for step in range(num_steps):
            t = step / 10.0
            light = np.clip(500 + 300 * np.sin(t + indices * 0.5)
                            + 50 * rng.standard_normal(self.num_bundles), 0, 1000)
            temp = 20 + light / 500 + rng.standard_normal(self.num_bundles) * 0.5
            record_sample(light, temp)
        return self._validate_success_criteria()

    def _validate_success_criteria(self) -> bool:
        """Fail closed for incomplete, non-finite or mismatched observations."""
        n = len(self.history)
        shape = (n, self.num_bundles)
        fields = ('external_light', 'external_temp', 'light_voltages',
                  'temp_voltages', 'adc_pairs', 'captured_light', 'reported_temp')
        try:
            light, temp, lv, tv, adc, captured, reported = (
                np.asarray(self.history.get(name), dtype=float) for name in fields
            )
            inputs_ok = np.asarray(self.history.get('input_unchanged'), dtype=bool)
            config_ok = np.asarray(self.history.get('config_unchanged'), dtype=bool)
            sample_ids = np.asarray(self.history.get('sample_id'))
            summaries = tuple(np.asarray(self.history.get(name), dtype=float)
                              for name in ('light', 'temp', 'voltage', 'adc_values'))
            valid = (n == self._expected_samples == len(self._intended_samples) and n >= 11
                     and len(self._reference_config) == self.num_bundles
                     and all(len(self.history.get(field)) == n for field in self.history.fields)
                     and all(a.shape == shape for a in (light, temp, lv, tv, captured, reported))
                     and adc.shape == (*shape, 2)
                     and inputs_ok.shape == config_ok.shape == sample_ids.shape == (n,)
                     and all(a.shape == (n,) and np.isfinite(a).all() for a in summaries)
                     and all(np.isfinite(a).all() for a in
                             (light, temp, lv, tv, adc, captured, reported)))
        except (ValueError, TypeError):
            valid = False

        if not valid:
            print("FAIL: incomplete, invalid or non-finite sample history")
            print("OVERALL: VALIDATION FAILED")
            return False

        # Reference model based on original inputs, not sensor-reported state
        # or calls to the implementations under test. Captured light is
        # incident light * diode count / strand count; 1000 captured lux -> 5V.
        # Temperature is 2.5V at 20C with 0.05V/C slope, clipped at 0 and 5V.
        ratio = np.array([diodes / strands for _, strands, diodes, *_ in self._reference_config])
        expected_input_light, expected_input_temp = (
            np.stack(channel) for channel in zip(*self._intended_samples)
        )
        expected_capture = expected_input_light * ratio
        expected_light = np.clip(expected_capture * 0.005, 0.0, 5.0)
        expected_temp = np.clip(1.5 + 0.05 * expected_input_temp, 0.0, 5.0)

        actual_volts = np.stack((lv, tv), axis=-1)
        expected_volts = np.stack((expected_light, expected_temp), axis=-1)
        # Derive expected integer ADCs from the independently computed ideal
        # voltage. One code of tolerance accommodates floating-point truncation
        # at exact bin boundaries; it does not permit wrong gain or offsets.
        expected_adc = np.floor(expected_volts * 4095 / 5.0)
        checks = {
            'Sample sequence complete and ordered': np.array_equal(sample_ids, np.arange(n)),
            'Recorded stimuli match independent ledger': np.array_equal(light, expected_input_light)
                and np.array_equal(temp, expected_input_temp),
            'Plot summaries match recorded channels': all(
                np.allclose(summary, np.mean(channel, axis=1), rtol=0, atol=1e-9)
                for summary, channel in zip(summaries, (captured, reported, lv, adc[:, :, 0]))
            ),
            'Requested stimuli unchanged': np.all(inputs_ok),
            'Bundle configuration unchanged': np.all(config_ok)
                and self._bundle_config() == self._reference_config,
            'Captured light state (all bundles)': np.allclose(captured, expected_capture, rtol=0, atol=1e-9),
            'Temperature state (all bundles)': np.allclose(reported, expected_input_temp, rtol=0, atol=1e-9),
            'Light voltage (all bundles)': np.allclose(lv, expected_light, rtol=0, atol=1e-9),
            'Temperature voltage (all bundles)': np.allclose(tv, expected_temp, rtol=0, atol=1e-9),
            'Voltage bounds': np.all((actual_volts >= 0) & (actual_volts <= 5)),
            'ADC integer and bounds': np.all((adc == np.floor(adc)) & (adc >= 0) & (adc <= 4095)),
            'ADC codes (both channels)': np.all(np.abs(adc - expected_adc) <= 1),
            'ADC zero and full-scale codes': np.all(adc[expected_volts == 0] == 0)
                and np.all(adc[expected_volts == 5] == 4095),
        }
        for name, passed in checks.items():
            print(f"{'PASS' if passed else 'FAIL'}: {name}")
        print(f"Max voltage residual: {np.max(np.abs(actual_volts - expected_volts)):.9g} V")
        print(f"Max ADC residual: {np.max(np.abs(adc - expected_adc)):.0f} codes")
        passed = bool(all(checks.values()))
        print(f"OVERALL: {'PHASE 1 SIMULATION GATE PASS' if passed else 'VALIDATION FAILED'}")
        return passed

    def plot_results(self):
        """Visualize optical sensing performance"""
        fig, axes = plt.subplots(2, 2, figsize=(14, 10))

        # Plot 1: Light intensity
        ax1 = axes[0, 0]
        ax1.plot(self.history.get('light'), color='orange', linewidth=2)
        ax1.set_xlabel('Time Step')
        ax1.set_ylabel('Light Intensity')
        ax1.set_title('Optical Fiber Light Capture')
        ax1.grid(True, alpha=0.3)

        # Plot 2: Temperature
        ax2 = axes[0, 1]
        ax2.plot(self.history.get('temp'), color='red', linewidth=2)
        ax2.set_xlabel('Time Step')
        ax2.set_ylabel('Temperature (°C)')
        ax2.set_title('Thermistor Warmth Detection')
        ax2.grid(True, alpha=0.3)

        # Plot 3: Voltage output
        ax3 = axes[1, 0]
        ax3.plot(self.history.get('voltage'), color='blue', linewidth=2)
        ax3.set_xlabel('Time Step')
        ax3.set_ylabel('Voltage (V)')
        ax3.set_title('Photodiode Voltage Output')
        ax3.set_ylim([0, 5])
        ax3.grid(True, alpha=0.3)

        # Plot 4: ADC digital values
        ax4 = axes[1, 1]
        ax4.plot(self.history.get('adc_values'), color='green', linewidth=2)
        ax4.set_xlabel('Time Step')
        ax4.set_ylabel('ADC Value (12-bit)')
        ax4.set_title('Digital Signal (Ready for CPU)')
        ax4.set_ylim([0, 4095])
        ax4.grid(True, alpha=0.3)

        plt.tight_layout()
        output = Path.cwd() / 'assets' / 'phase1_optical_sensing.png'
        output.parent.mkdir(parents=True, exist_ok=True)
        plt.savefig(output, dpi=150, bbox_inches='tight')
        print(f"\nPhase 1 plot saved to: {output}")

        return fig


def main() -> int:
    print("=" * 70)
    print("PHASE 1: OPTICAL SENSING FOUNDATION")
    print("(Refactored to use core.HistoryTracker)")
    print("=" * 70)
    print()

    # Initialize system
    print("Initializing optical sensing system...")
    print("  - 6 fiber bundle clusters")
    print("  - 15 strands per bundle")
    print("  - 3 photodiodes + 2 thermistors per bundle")
    print()

    system = OpticalSensingSystem(num_bundles=6, strands_per_bundle=15)

    # Run test
    if not system.run_test_sequence(num_steps=100):
        return 1

    # Visualize
    print("\nGenerating visualization...")
    system.plot_results()

    print("\n✓ Phase 1 simulation gate passed (hardware unverified).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
