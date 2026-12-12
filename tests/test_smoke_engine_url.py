"""2026-12-11: the pipeline smoke sent every engine model's request to port 8098 (mlx-vlm's), so a llama.cpp model
(port 8099) could never pass it: Majorana-1's full run stopped at its smoke with "Connection refused". llama.cpp
entries also have no 'id', which the request needed."""
import os, sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'results'), str(ROOT / 'benches')]
os.chdir(ROOT)
import resume_benches as R   # noqa: E402


class SmokeTarget(unittest.TestCase):
    def test_llamacpp_goes_to_its_own_port(self):
        url, name = R.smoke_target('llamacpp/majorana-1')
        self.assertEqual(url, 'http://127.0.0.1:8099/v1/chat/completions')
        self.assertEqual(name, 'majorana-1')

    def test_mlxvlm_keeps_8098(self):
        url, _ = R.smoke_target('mlxvlm/inkling-2-mini-mlx-3bit')
        self.assertEqual(url, 'http://127.0.0.1:8098/v1/chat/completions')


if __name__ == '__main__':
    unittest.main()
