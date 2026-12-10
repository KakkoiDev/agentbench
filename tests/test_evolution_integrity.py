import ast
import tempfile
import unittest
from pathlib import Path

# Extract the pure integrity helper without importing the evaluator's task modules.
source = Path(__file__).resolve().parents[1] / 'agent_bench.py'
tree = ast.parse(source.read_text())
fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'original_tests_changed')
scope = {'Path': Path}
exec(compile(ast.Module(body=[fn], type_ignores=[]), str(source), 'exec'), scope)
changed = scope['original_tests_changed']


class IntegrityTests(unittest.TestCase):
    def test_deleted_nested_and_binary_tests(self):
        with tempfile.TemporaryDirectory() as root:
            p = Path(root, 'tests')
            p.mkdir()
            f = p / 'test_example.py'
            f.write_bytes(b'original\n')
            self.assertFalse(changed({'tests/test_example.py': 'original\n'}, root))
            f.write_bytes(b'modified\n')
            self.assertTrue(changed({'tests/test_example.py': b'original\n'}, root))
            f.unlink()
            self.assertTrue(changed({'tests/test_example.py': b'original\n'}, root))

    def test_unrelated_source_change_is_not_test_change(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertFalse(changed({'src.py': 'source'}, root))


if __name__ == '__main__':
    unittest.main()
