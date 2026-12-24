import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.skill_runtime.student_qa.regulations.graphrag_adapter import MicrosoftGraphRAGAdapter


class GraphRAGAdapterEncodingTests(unittest.TestCase):
    def test_cli_runs_in_utf8_mode_so_vietnamese_answers_survive_windows_pipes(self):
        with tempfile.TemporaryDirectory() as root:
            output = Path(root) / "output"
            output.mkdir()
            (output / "entities.parquet").write_bytes(b"")
            adapter = MicrosoftGraphRAGAdapter(Path(root), output, True)
            done = SimpleNamespace(returncode=0, stdout="Nộp tại Ban Đào tạo\n", stderr="")
            with patch.object(MicrosoftGraphRAGAdapter, "_executable", return_value="graphrag"), \
                 patch("app.skill_runtime.student_qa.regulations.graphrag_adapter._run_cancellable", return_value=done) as run:
                self.assertEqual(adapter.query("thủ tục?"), ("Nộp tại Ban Đào tạo", None))
        kwargs = run.call_args.args[2]
        self.assertEqual(kwargs["encoding"], "utf-8")
        self.assertEqual(kwargs["env"]["PYTHONUTF8"], "1")
        self.assertIn(str(output), run.call_args.args[0])
        # the desktop app runs under pythonw: the CLI must not open a terminal window for every question
        self.assertEqual(kwargs["creationflags"], getattr(__import__("subprocess"), "CREATE_NO_WINDOW", 0))

    def test_the_venv_cli_next_to_this_python_wins_over_another_install_on_path(self):
        with tempfile.TemporaryDirectory() as folder:
            python = Path(folder) / "pythonw.exe"
            (Path(folder) / "graphrag.exe").write_bytes(b"")
            with patch("app.skill_runtime.student_qa.regulations.graphrag_adapter.sys.executable", str(python)), \
                 patch("app.skill_runtime.student_qa.regulations.graphrag_adapter.shutil.which", return_value="C:/other/graphrag.exe"):
                self.assertEqual(MicrosoftGraphRAGAdapter._executable(), str(Path(folder) / "graphrag.exe"))

    def test_question_comes_after_the_options_and_cli_errors_stay_in_the_log(self):
        with tempfile.TemporaryDirectory() as root:
            output = Path(root) / "output"
            output.mkdir()
            (output / "entities.parquet").write_bytes(b"")
            adapter = MicrosoftGraphRAGAdapter(Path(root), output, True)
            failed = SimpleNamespace(returncode=1, stdout="",
                                     stderr="Traceback ...\nFileNotFoundError: C:\\Users\\sv\\settings.yaml\n")
            with patch.object(MicrosoftGraphRAGAdapter, "_executable", return_value="graphrag"), \
                 patch("app.skill_runtime.student_qa.regulations.graphrag_adapter._run_cancellable", return_value=failed) as run, \
                 self.assertLogs("app.skill_runtime.student_qa.regulations.graphrag_adapter", "WARNING") as logs:
                answer, message = adapter.query("-1 điểm có bị cảnh báo không?")
        command = run.call_args.args[0]
        self.assertEqual(command[-2:], ["--", "-1 điểm có bị cảnh báo không?"])  # (Q4)
        self.assertIsNone(answer)
        self.assertEqual(message, MicrosoftGraphRAGAdapter.QUERY_FAILED)          # (Q3) nothing from stderr
        self.assertNotIn("Users", message)
        self.assertIn("settings.yaml", logs.output[0])

    def test_a_failing_query_model_is_retried_with_the_fallback_model(self):
        with tempfile.TemporaryDirectory() as root:
            output = Path(root) / "output"
            output.mkdir()
            (output / "entities.parquet").write_bytes(b"")
            (Path(root) / "settings.yaml").write_text(
                "completion_models:\n  default_completion_model:\n    model_provider: openai\n"
                "    model: seller-a/deepseek-flash  # note\n    api_key: ${XAH_API_KEY}\n"
                "vector_store:\n  db_uri: output/lancedb\n", encoding="utf-8")
            adapter = MicrosoftGraphRAGAdapter(Path(root), output, True)
            failed = SimpleNamespace(returncode=1, stdout="", stderr="NotFoundError: The model is not available.\n")
            done = SimpleNamespace(returncode=0, stdout="Nộp tại Ban Đào tạo\n", stderr="")
            staged = []

            def run(command, timeout, options):
                settings = Path(command[command.index("--root") + 1]) / "settings.yaml"
                staged.append(settings.read_text(encoding="utf-8"))
                return failed if len(staged) == 1 else done

            with patch.object(MicrosoftGraphRAGAdapter, "_executable", return_value="graphrag"), \
                 patch.dict("os.environ", {"GRAPHRAG_QUERY_FALLBACK_MODELS": "seller-b/deepseek-flash"}), \
                 patch("app.skill_runtime.student_qa.regulations.graphrag_adapter._run_cancellable", side_effect=run), \
                 self.assertLogs("app.skill_runtime.student_qa.regulations.graphrag_adapter", "WARNING"):
                self.assertEqual(adapter.query("thủ tục?"), ("Nộp tại Ban Đào tạo", None))
        self.assertIn("model: seller-a/deepseek-flash", staged[0])
        self.assertIn("model: seller-b/deepseek-flash", staged[1])
        self.assertIn("/output/lancedb", staged[1].split("db_uri:")[1].splitlines()[0])


if __name__ == "__main__":
    unittest.main()
