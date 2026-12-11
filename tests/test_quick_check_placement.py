"""2026-12-11 (owner: "lets make the cheap improvements part of our routine quick/hardening benches"). Majorana-1 said
"offloaded 49/49 layers to GPU" while 5,290 MiB of its weights sat in CPU memory (0.11 tok/s), and with flash attention on
its graph ran in 579 pieces. The quick check now reads where the weights and the graph actually run."""
import sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'benches'))
import quick_check as Q   # noqa: E402

# real lines from results/majorana-1 (the Vulkan build, CPU-only) and the Metal build with the trellis kernels
VULKAN = """0.00.120.519 I llama_model_load_from_file_impl: offloaded 49/49 layers to GPU
0.00.243.993 I load_tensors:          CPU model buffer size =  5289.65 MiB
0.00.243.994 I load_tensors:      Vulkan0 model buffer size =   143.22 MiB
0.00.573.628 I sched_reserve: graph (pp bs=512, tg bs=1): nodes = 10601 / 10481, splits = 102 / 102, input objects = 4 / 4, input tensors = 10 / 10
"""
METAL = """0.00.120.519 I llama_model_load_from_file_impl: offloaded 49/49 layers to GPU
0.00.129.495 I load_tensors:         MTL0 model buffer size =     0.00 MiB
0.00.129.496 I load_tensors:  MTL0_Mapped model buffer size =  4835.94 MiB
0.00.129.497 I load_tensors:  MTL0_Mapped model buffer size =   146.60 MiB
0.00.129.498 I load_tensors:   CPU_Mapped model buffer size =   166.00 MiB
0.00.147.722 I sched_reserve: graph (pp bs=512, tg bs=1): nodes = 11177 / 11057, splits = 1 / 1, input objects = 4 / 4, input tensors = 12 / 12
"""
FA_FALLBACK = METAL.replace('splits = 1 / 1', 'splits = 579 / 579')


class LlamaCppLog(unittest.TestCase):
    def test_weights_in_cpu_memory_fail_despite_offloaded_layers(self):
        p = Q.placement_from_log(VULKAN)
        self.assertFalse(p['ok'])
        self.assertAlmostEqual(p['cpu_mib'], 5289.65)
        self.assertAlmostEqual(p['gpu_mib'], 143.22)
        self.assertIn('CPU', p['why'])

    def test_all_on_the_gpu_in_one_piece_passes(self):
        p = Q.placement_from_log(METAL)
        self.assertTrue(p['ok'], p)
        self.assertAlmostEqual(p['gpu_mib'], 4982.54)
        self.assertEqual(p['splits'], 1)

    def test_a_graph_in_many_pieces_fails(self):
        p = Q.placement_from_log(FA_FALLBACK)
        self.assertFalse(p['ok'])
        self.assertEqual(p['splits'], 579)
        self.assertIn('579', p['why'])

    def test_empty_buffer_lines_leave_the_weights_unknown(self):
        # 2026-12-11: the dflash2 build printed only 'CPU ... 0.00 MiB' and 'MTL0 ... 0.00 MiB' (the mapped buffers
        # are not listed): the weights' place is unknown, so only the graph is judged
        log = """0.00.117.877 I load_tensors:          CPU model buffer size =     0.00 MiB
0.00.117.877 I load_tensors:         MTL0 model buffer size =     0.00 MiB
0.00.245.364 I sched_reserve: graph: nodes = 4164, splits = 2, input objects = 4, input tensors = 12
"""
        p = Q.placement_from_log(log)
        self.assertTrue(p['ok'])
        self.assertIsNone(p['cpu_mib'])
        self.assertIsNone(p['gpu_mib'])
        self.assertIn('unknown', p['note'])
        bad = Q.placement_from_log(log.replace('splits = 2', 'splits = 98'))
        self.assertFalse(bad['ok'])
        self.assertIn('98', bad['why'])

    def test_a_log_without_the_lines_says_unknown_not_ok(self):
        p = Q.placement_from_log('0.00.1 I srv llama_server: initializing ...\n')
        self.assertIsNone(p['ok'])


class OllamaPs(unittest.TestCase):
    PS = ("NAME                          ID              SIZE     PROCESSOR          CONTEXT    UNTIL\n"
          "{name}    abc123def456    18 GB    {proc}    131072     4 minutes from now\n")

    def test_full_gpu_passes(self):
        p = Q.placement_from_ollama_ps(self.PS.format(name='inkling-2-mini:26b-a5b-iq3', proc='100% GPU'), 'inkling-2-mini:26b-a5b-iq3')
        self.assertTrue(p['ok'])
        self.assertEqual(p['gpu_percent'], 100)

    def test_a_cpu_share_fails(self):
        p = Q.placement_from_ollama_ps(self.PS.format(name='flint:40b', proc='48%/52% CPU/GPU'), 'flint:40b')
        self.assertFalse(p['ok'])
        self.assertEqual(p['gpu_percent'], 52)
        self.assertIn('48%', p['why'])

    def test_model_not_listed_is_unknown(self):
        self.assertIsNone(Q.placement_from_ollama_ps(self.PS.format(name='other:1b', proc='100% GPU'), 'flint:40b')['ok'])


class Gaps(unittest.TestCase):
    def test_placement_is_a_playbook_step(self):
        r = dict(model='llamacpp/majorana-1', score={}, placement=Q.placement_from_log(VULKAN))
        g = {x['step']: x for x in Q.gaps(r)}
        self.assertFalse(g['all on the GPU']['ok'])
        self.assertIn('CPU', g['all on the GPU']['todo'])

    def test_a_check_without_placement_asks_for_it(self):
        g = {x['step']: x for x in Q.gaps(dict(model='llamacpp/majorana-1', score={}))}
        self.assertFalse(g['all on the GPU']['ok'])
        self.assertIn('--placement-only', g['all on the GPU']['todo'])


class Flags(unittest.TestCase):
    def test_unknown_flags_are_refused(self):
        # 2026-12-11: an older quick_check.py ignored --placement-only and ran 11 full checks, replacing their results
        self.assertEqual(Q.unknown_flags(['m', '--placement-only', '--long']), [])
        self.assertEqual(Q.unknown_flags(['m', '--placemnt-only']), ['--placemnt-only'])


class HardenSmoke(unittest.TestCase):
    def test_older_checks_get_only_the_missing_parts(self):
        import json, tempfile
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'benches'))
        import harden as H
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / 'm.json'
            self.assertEqual(H.smoke_steps(p), [[]])
            p.write_text(json.dumps(dict(parallel=[])))
            self.assertEqual(H.smoke_steps(p), [['--placement-only']])
            p.write_text(json.dumps(dict()))
            self.assertEqual(H.smoke_steps(p), [['--parallel-only'], ['--placement-only']])
            p.write_text(json.dumps(dict(parallel=[], placement={})))
            self.assertEqual(H.smoke_steps(p), [])


if __name__ == '__main__':
    unittest.main()
