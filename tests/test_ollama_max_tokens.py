"""2026-12-09 #96: Ollama's OpenAI API ignores max_completion_tokens (limit 30 -> 2,076 tokens; max_tokens 30 -> 30,
finish "length"). pi sends max_completion_tokens unless told otherwise, so every pi turn on Ollama had no output
limit: a runaway LFM tool call generated until the 64k context was full (7 of 20 tasks timed out at 15 min)."""
import json, unittest
from agent_bench import ollama_provider_compat


class OllamaMaxTokens(unittest.TestCase):
    def test_ollama_provider_sends_max_tokens(self):
        cfg = {'providers': {'ollama': {'api': 'openai-completions', 'baseUrl': 'http://127.0.0.1:11434/v1', 'models': []},
                             'llamacpp': {'api': 'openai-completions', 'baseUrl': 'http://127.0.0.1:8099/v1', 'models': []}}}
        self.assertTrue(ollama_provider_compat(cfg))
        self.assertEqual(cfg['providers']['ollama']['compat'], {'maxTokensField': 'max_tokens'})
        self.assertNotIn('compat', cfg['providers']['llamacpp'])   # llama.cpp honours max_completion_tokens
        self.assertFalse(ollama_provider_compat(cfg))              # already set: nothing changes

    def test_other_compat_settings_are_kept(self):
        cfg = {'providers': {'ollama': {'compat': {'supportsStore': False}, 'models': []}}}
        ollama_provider_compat(cfg)
        self.assertEqual(cfg['providers']['ollama']['compat'], {'supportsStore': False, 'maxTokensField': 'max_tokens'})


if __name__ == '__main__':
    unittest.main()
