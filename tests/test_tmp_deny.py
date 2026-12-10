"""2026-12-11: a ladder run died with "sandbox-exec: data object length 66119 exceeds maximum (65535)": run_sandbox wrote
one deny rule per entry already in /tmp, and /tmp held 4,465 entries (temp folders agentbox's tests left behind)."""
import unittest
from agent_bench import tmp_deny_rules

NAMES = [f'agentbox-build-{i:06x}' for i in range(900)] + [f'gh-broker-Ab{i:04d}' for i in range(400)] + ['report.txt', 'claude-501', 'ollama.sock']


class TmpDeny(unittest.TestCase):
    def test_temp_folders_of_one_kind_are_one_rule(self):
        rules = tmp_deny_rules(NAMES)
        self.assertLess(len(rules), 2000)
        self.assertEqual(rules.count('agentbox-build-'), 1)
        self.assertIn('(regex #"^/private/tmp/agentbox-build-[A-Za-z0-9]+(/|$)")', rules)

    def test_other_names_stay_exact(self):
        rules = tmp_deny_rules(NAMES)
        self.assertIn('(literal "/private/tmp/report.txt") (subpath "/private/tmp/report.txt")', rules)
        self.assertIn('(subpath "/private/tmp/claude-501")', rules)

    def test_letter_only_random_suffixes_group_too(self):
        rules = tmp_deny_rules(['agentbox-new-AbCdEf', 'agentbox-new-QwErTy', 'agentbox-new-0AP5Ie'])
        self.assertEqual(rules.count('\n'), 0)

    def test_a_lone_temp_name_stays_exact(self):
        self.assertIn('(literal "/private/tmp/tmpab12cd")', tmp_deny_rules(['tmpab12cd']))

    def test_the_profile_stays_under_the_limit_with_many_odd_names(self):
        names = [f'x{i}y-{i * 7919:x}' for i in range(5000)]
        self.assertLess(len(tmp_deny_rules(names).encode()), 40000)


if __name__ == '__main__':
    unittest.main()
