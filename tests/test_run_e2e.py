import os
from pathlib import Path
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic, sleep
import unittest


RUNNER = Path(__file__).with_name("run_e2e.py").resolve()


class E2eRunnerTest(unittest.TestCase):
    def wait_for(self, condition, message):
        deadline = monotonic() + 5
        while monotonic() < deadline:
            if condition():
                return
            sleep(0.01)
        self.fail(message)

    @unittest.skipUnless(os.name == "posix", "Ctrl+C via le groupe de processus POSIX")
    def test_ctrl_c_annule_la_classe_en_attente_et_laisse_finir_la_classe_active(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            tests = root / "tests"
            tests.mkdir()
            (tests / "__init__.py").touch()
            (tests / "test_fake_e2e.py").write_text("""
from pathlib import Path
from time import sleep
import unittest

class Active(unittest.TestCase):
    def test_active(self):
        Path("active").touch()
        while not Path("release").exists():
            sleep(0.01)
        Path("finished").touch()

class Queued(unittest.TestCase):
    def test_queued(self):
        Path("queued").touch()
""")
            output = root / "output"
            with output.open("w") as log, subprocess.Popen(
                [sys.executable, str(RUNNER), "--jobs", "1"],
                cwd=root, stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
            ) as runner:
                try:
                    self.wait_for((root / "active").exists, "La première classe doit démarrer")
                    os.killpg(runner.pid, signal.SIGINT)
                    self.wait_for(
                        lambda: "Classes en attente annulées" in output.read_text(),
                        "Le lanceur doit traiter Ctrl+C",
                    )
                finally:
                    (root / "release").touch()
                    runner.wait(timeout=10)

            self.assertEqual(runner.returncode, 130, output.read_text())
            self.assertTrue((root / "finished").exists())
            self.assertFalse((root / "queued").exists())
