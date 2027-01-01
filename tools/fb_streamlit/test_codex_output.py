import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import providers


class CodexOutputTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "last_message.txt").touch()
        self.enterContext(patch.object(providers, "_codex_bin", return_value="codex"))
        self.enterContext(patch.object(providers.tempfile, "mkdtemp", return_value=temp.name))
        self.run_cli = self.enterContext(patch.object(providers.subprocess, "run"))

    def test_empty_output_does_not_hide_a_usage_limit(self):
        error = "ERROR: You've hit your usage limit. Please try again at 10:27 PM."
        self.run_cli.return_value = subprocess.CompletedProcess([], 1, "", error)
        with self.assertRaisesRegex(providers.ProviderError, "hết hạn mức.*10:27 PM"):
            providers._codex_chat("test", "", self.root)
        with self.assertRaisesRegex(providers.ProviderError, "hết hạn mức") as failure:
            providers.codex_generate_image("test", home=self.root)
        self.assertNotIsInstance(failure.exception, providers.ImageCapabilityError)

    def test_exec_disables_curated_plugin_sync(self):
        self.run_cli.return_value = subprocess.CompletedProcess([], 0, "OK", "")
        (self.root / "last_message.txt").write_text("OK", encoding="utf-8")

        providers._codex_chat("test", "", self.root)
        self.assertIn("--disable", self.run_cli.call_args.args[0])
        self.assertIn("plugins", self.run_cli.call_args.args[0])

        self.run_cli.reset_mock()
        image = self.root / "generated_images" / "thread" / "image.png"
        image.parent.mkdir(parents=True)
        image.write_bytes(b"image")
        self.run_cli.return_value = subprocess.CompletedProcess(
            [], 0, '{"type":"thread.started","thread_id":"thread"}', ""
        )
        providers.codex_generate_image("test", home=self.root)
        self.assertIn("--disable", self.run_cli.call_args.args[0])
        self.assertIn("plugins", self.run_cli.call_args.args[0])

    def test_empty_output_is_an_error_even_on_success(self):
        self.run_cli.return_value = subprocess.CompletedProcess([], 0, "", "")
        with self.assertRaisesRegex(providers.ProviderError, "trống"):
            providers._codex_chat("test", "", self.root)

    def test_overlapping_images_are_scoped_to_the_cli_thread(self):
        paths = {}
        for name in ("first", "second"):
            image = self.root / "generated_images" / name / "image.png"
            image.parent.mkdir(parents=True)
            image.write_bytes(name.encode())
            paths[name] = image
        for name in ("second", "first"):
            output = '{"type":"thread.started","thread_id":"' + name + '"}\n'
            self.run_cli.return_value = subprocess.CompletedProcess([], 0, output, "")
            result = providers.codex_generate_image("test", home=self.root)
            self.assertIn("--json", self.run_cli.call_args.args[0])
            self.assertEqual(result, paths[name])

    def test_missing_image_never_takes_another_threads_file(self):
        other = self.root / "generated_images" / "other" / "image.png"
        other.parent.mkdir(parents=True)
        other.write_bytes(b"other")
        for output in ("", '{"type":"thread.started","thread_id":"missing"}'):
            self.run_cli.return_value = subprocess.CompletedProcess([], 0, output, str(other))
            with self.assertRaises(providers.ProviderError):
                providers.codex_generate_image("test", home=self.root)

    def test_only_retry_without_reference_after_clean_exit(self):
        ref = self.root / "ref.jpg"
        ref.write_bytes(b"reference")
        for code, count in ((0, 2), (1, 1)):
            self.run_cli.reset_mock()
            self.run_cli.return_value = subprocess.CompletedProcess([], code, "", "")
            with self.assertRaises(providers.ProviderError):
                providers.codex_generate_image("test", [ref], home=self.root)
            self.assertEqual(self.run_cli.call_count, count)
            self.assertIn("-i", self.run_cli.call_args_list[0].args[0])
            if count == 2:
                self.assertNotIn("-i", self.run_cli.call_args_list[1].args[0])
