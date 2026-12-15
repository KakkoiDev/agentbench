import importlib.util
import json
from pathlib import Path
import unittest

import turboquant_bench as bench

ROOT = Path(__file__).resolve().parents[1]


class TurboQuantCampaign(unittest.TestCase):
    def setUp(self):
        self.config = json.loads(bench.CONFIG.read_text())

    def test_liquid_does_not_repeat_mismatched_head_padding_crash(self):
        self.assertEqual(bench.cache_setting(self.config, 'liquid', 'turbo3'),
                         dict(k='turbo3', v='turbo3'))
        self.assertEqual(bench.cache_setting(self.config, 'flint', 'turbo3'),
                         dict(k='q8_0', v='turbo3'))

    def test_baselines_use_same_runtime_weights_context_and_flash_attention(self):
        for model in self.config['models']:
            commands = [bench.server_command(self.config, model, setting)
                        for setting in self.config['settings']]
            def value(command, flag):
                return command[command.index(flag) + 1]
            for flag in ['-m', '-c', '-np', '-fa', '--seed', '--temp']:
                self.assertEqual(len({value(c, flag) for c in commands}), 1)
            self.assertTrue(all(value(c, '-fa') == 'on' for c in commands))
            for setting, command in zip(self.config['settings'], commands):
                cache = bench.cache_setting(self.config, model, setting)
                self.assertEqual(value(command, '-ctk'), cache['k'])
                self.assertEqual(value(command, '-ctv'), cache['v'])

    def test_pi_registry_matches_campaign_allocation_and_does_not_replace_daily_models(self):
        spec = importlib.util.spec_from_file_location('test_tq_engines', ROOT / 'benches/local_engines.py')
        engines = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(engines)
        for model, item in self.config['models'].items():
            for setting in self.config['settings']:
                key = f"llamacpp/{item['id']}-{setting}"
                registered = engines.MODELS[key]
                self.assertEqual(registered['ctx'], self.config['context'])
                command = engines.ENGINES['llamacpp']['cmd'](registered)
                cache = bench.cache_setting(self.config, model, setting)
                self.assertEqual(command[command.index('-ctk') + 1], cache['k'])
                self.assertEqual(command[command.index('-ctv') + 1], cache['v'])
        self.assertNotIn('llama-turboquant', engines.MODELS['llamacpp/flint-1.1-q3'].get('bin', ''))

    def test_needles_reach_long_context_and_remain_at_three_positions(self):
        prompt = bench.recall_prompt(10000)
        self.assertGreater(len(prompt.split()), 10000)
        self.assertEqual(prompt.count('DELTA-4471'), 1)
        self.assertEqual(prompt.count('Marigold Seven'), 1)
        self.assertEqual(prompt.count('ochre'), 1)
        self.assertLess(prompt.index('DELTA-4471'), prompt.index('Marigold Seven'))
        self.assertLess(prompt.index('Marigold Seven'), prompt.index('ochre'))
