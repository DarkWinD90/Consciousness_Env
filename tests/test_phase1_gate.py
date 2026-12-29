"""Phase 1 gate regression tests: the nominal model must pass; faults must fail."""
import contextlib
import io
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

import numpy as np

from phases.phase1_optical_sensing import OpticalSensingSystem, main


class Phase1GateTests(unittest.TestCase):
    def run_gate(self, system, seed=42):
        with contextlib.redirect_stdout(io.StringIO()):
            return system.run_test_sequence(seed=seed)

    def test_known_calibration_points(self):
        system = OpticalSensingSystem(num_bundles=1)
        # Independent, literal expectations for the default 15-strand/3-diode
        # model (incident light 5000 lux gives 1000 captured lux).
        for incident, voltage, code in [(0, 0, 0), (500, .5, 409),
                                        (1000, 1, 819), (5000, 5, 4095),
                                        (6000, 5, 4095)]:
            with self.subTest(incident=incident):
                read = system.sample_all_bundles(np.array([incident]), np.array([20]))
                self.assertAlmostEqual(read['light_voltages'][0], voltage)
                self.assertEqual(read['adc_values'][0][0], code)
        for degrees, voltage, code in [(-30, 0, 0), (20, 2.5, 2047),
                                       (25, 2.75, 2252), (70, 5, 4095)]:
            with self.subTest(degrees=degrees):
                read = system.sample_all_bundles(np.array([0]), np.array([degrees]))
                self.assertAlmostEqual(read['temp_voltages'][0], voltage)
                self.assertEqual(read['adc_values'][0][1], code)

    def test_nominal_30_seeds_and_repeat_history(self):
        for seed in range(30):
            with self.subTest(seed=seed):
                system = OpticalSensingSystem()
                self.assertTrue(self.run_gate(system, seed))
                self.assertEqual(len(system.history), 110)
                self.assertTrue(self.run_gate(system, seed))
                self.assertEqual(len(system.history), 110)

    def test_alternative_bundle_layout(self):
        self.assertTrue(self.run_gate(OpticalSensingSystem(num_bundles=1, strands_per_bundle=10)))
        self.assertTrue(self.run_gate(OpticalSensingSystem(num_bundles=8, strands_per_bundle=20)))

    def test_fault_injection_30_seeds_each(self):
        def adc_zero(system): system.analog_to_digital = lambda *args: 0
        def temp_zero(system): system.sense_temperature = lambda *args: 0.0
        def light_gain(system):
            original = system.sense_light
            system.sense_light = lambda *args: original(*args) * .01
        def light_zero(system): system.sense_light = lambda *args: 0.0
        def one_bundle(system):
            original = system.sense_light
            system.sense_light = lambda i, value: 0.0 if i == 2 else original(i, value)
        def adc_wrong_resolution(system):
            original = system.analog_to_digital
            system.analog_to_digital = lambda voltage: original(voltage, 10)
        def adc_channel_swap(system):
            original = system.sample_all_bundles
            def swapped(*args):
                readings = original(*args)
                readings['adc_values'] = [(t, l) for l, t in readings['adc_values']]
                return readings
            system.sample_all_bundles = swapped
        def temp_gain(system):
            original = system.sense_temperature
            system.sense_temperature = lambda *args: 0.5 * original(*args)
        def adc_nonfinite(system): system.analog_to_digital = lambda *args: float('nan')
        def temp_offset(system):
            original = system.sense_temperature
            system.sense_temperature = lambda *args: original(*args) + .05
        def mutated_stimuli(system):
            original = system.sample_all_bundles
            def mutate(light, temp):
                light[:] = 0
                temp[:] = 20
                return original(light, temp)
            system.sample_all_bundles = mutate
        def corrupted_state(system):
            original = system.sample_all_bundles
            def corrupt(*args):
                readings = original(*args)
                for bundle in system.bundles:
                    bundle.light_intensity = 0
                    bundle.temperature = 0
                return readings
            system.sample_all_bundles = corrupt
        def dropped_sample(system):
            original = system.history.record
            count = 0
            def drop(**kwargs):
                nonlocal count
                count += 1
                if count != 50:
                    original(**kwargs)
            system.history.record = drop
        def changed_configuration(system):
            original = system.sample_all_bundles
            def change(*args):
                for bundle in system.bundles:
                    bundle.photodiode_count = 1
                return original(*args)
            system.sample_all_bundles = change
        def duplicated_sample(system):
            original = system.history.record
            previous = None
            count = 0
            def duplicate(**kwargs):
                nonlocal previous, count
                count += 1
                # Preserve the expected count, but replace sample 50 with 49.
                original(**(previous if count == 50 else kwargs))
                previous = kwargs
            system.history.record = duplicate
        def forged_logged_input(system):
            original = system.history.record
            count = 0
            def forge(**kwargs):
                nonlocal count
                count += 1
                # Preserve sequence IDs; replace sample 50 with fabricated,
                # mutually consistent telemetry from different stimuli.
                if count == 50:
                    kwargs.update(external_light=np.zeros(system.num_bundles),
                                  external_temp=np.full(system.num_bundles, 20.),
                                  light_voltages=np.zeros(system.num_bundles),
                                  temp_voltages=np.full(system.num_bundles, 2.5),
                                  captured_light=np.zeros(system.num_bundles),
                                  reported_temp=np.full(system.num_bundles, 20.),
                                  adc_pairs=np.tile([0, 2047], (system.num_bundles, 1)))
                original(**kwargs)
            system.history.record = forge
        def stale_plot_summary(system):
            original = system.history.record
            def corrupt(**kwargs):
                kwargs['voltage'] = 0.0
                original(**kwargs)
            system.history.record = corrupt
        faults = [adc_zero, temp_zero, light_gain, light_zero, one_bundle,
                  adc_wrong_resolution, adc_channel_swap, temp_gain, adc_nonfinite,
                  temp_offset, mutated_stimuli, corrupted_state, dropped_sample,
                  changed_configuration, duplicated_sample, forged_logged_input,
                  stale_plot_summary]
        for fault in faults:
            for seed in range(30):
                with self.subTest(fault=fault.__name__, seed=seed):
                    system = OpticalSensingSystem()
                    fault(system)
                    self.assertFalse(self.run_gate(system, seed))

    def test_empty_and_incomplete_history_fails(self):
        system = OpticalSensingSystem()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertFalse(system._validate_success_criteria())
            self.assertTrue(system.run_test_sequence())
            system.history.data['temp_voltages'].pop()
            self.assertFalse(system._validate_success_criteria())

    def test_main_does_not_plot_or_claim_success_on_failure(self):
        with patch.object(OpticalSensingSystem, 'run_test_sequence', return_value=False), \
                patch.object(OpticalSensingSystem, 'plot_results') as plot, \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.assertEqual(main(), 1)
            plot.assert_not_called()
            self.assertNotIn('gate passed', output.getvalue())

    def test_cli_propagates_failure_and_reports_simulation_only_success(self):
        root = Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as temp_dir:
            scratch = Path(temp_dir)
            shutil.copytree(root / 'core', scratch / 'core',
                            ignore=shutil.ignore_patterns('__pycache__'))
            (scratch / 'phases').mkdir()
            source = root / 'phases' / 'phase1_optical_sensing.py'
            target = scratch / 'phases' / source.name
            shutil.copyfile(source, target)
            shutil.copyfile(root / 'consciousness_cli.py', scratch / 'consciousness_cli.py')
            env = dict(os.environ, MPLBACKEND='Agg', MPLCONFIGDIR=str(scratch / 'mpl'))
            cmd = [sys.executable, 'consciousness_cli.py', 'run', '--phase', '1']
            normal = subprocess.run(cmd, cwd=scratch, env=env, capture_output=True,
                                    text=True, timeout=60)
            self.assertEqual(normal.returncode, 0, normal.stdout + normal.stderr)
            self.assertIn('hardware unverified', normal.stdout)
            plot = scratch / 'assets' / 'phase1_optical_sensing.png'
            self.assertTrue(plot.is_file())
            plot.unlink()
            # Mutate the copied ADC implementation, never the source checkout.
            original = target.read_text()
            code = 'return np.clip(adc_value, 0, max_value)'
            self.assertIn(code, original)
            target.write_text(original.replace(code, 'return 0', 1))
            failed = subprocess.run(cmd, cwd=scratch, env=env, capture_output=True,
                                    text=True, timeout=60)
            self.assertEqual(failed.returncode, 1, failed.stdout + failed.stderr)
            self.assertIn('OVERALL: VALIDATION FAILED', failed.stdout)
            self.assertNotIn('simulation gate passed', failed.stdout)
            self.assertFalse(plot.exists())


if __name__ == '__main__':
    unittest.main()
