import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
import subprocess
import sys
from time import monotonic
from typing import Iterator
import unittest


def test_cases(suite: unittest.TestSuite) -> Iterator[unittest.TestCase]:
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from test_cases(test)
        else:
            yield test


def run_class(test_ids: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "unittest", "-v", *test_ids],
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True,
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Exécuter les tests Compose par classe isolée.")
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs doit être supérieur ou égal à 1")

    loader = unittest.TestLoader()
    suite = loader.discover("tests", pattern="test_*_e2e.py", top_level_dir=".")
    if loader.errors:
        print(*loader.errors, sep="\n", file=sys.stderr)
        return 1
    classes: dict[str, list[str]] = {}
    for test in test_cases(suite):
        test_id = test.id()
        class_name, _ = test_id.rsplit(".", 1)
        classes.setdefault(class_name, []).append(test_id)
    if not classes:
        print("Aucun test de bout en bout trouvé.", file=sys.stderr)
        return 1

    start = monotonic()
    failed = 0
    print(f"{suite.countTestCases()} tests dans {len(classes)} classes, {args.jobs} tâches en parallèle.", flush=True)
    with ThreadPoolExecutor(max_workers=args.jobs) as executor:
        try:
            futures = {executor.submit(run_class, test_ids): name for name, test_ids in classes.items()}
            for future in as_completed(futures):
                result = future.result()
                print(f"\n{futures[future]}\n{result.stdout}", end="", flush=True)
                failed += bool(result.returncode)
        except KeyboardInterrupt:
            executor.shutdown(wait=False, cancel_futures=True)
            print("\nClasses en attente annulées. Les classes actives terminent leur nettoyage.", flush=True)
            return 130
    print(f"\n{len(classes)} classes en {monotonic() - start:.1f} s, {failed} en échec.", flush=True)
    return int(failed > 0)


if __name__ == "__main__":
    raise SystemExit(main())
