"""Run agent_v5.py for every class, mode and repetition of the evaluation."""
import argparse
import csv
import os
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

DOSSIER = Path(__file__).resolve().parent
AGENT = "agent_v5.py"
RESULTS = DOSSIER / "resultats.csv"

# (project folder, class path inside the project, short project name)
CLASSES = [
    ("eval/arepo/Serveur", "src/main/java/com/arepo/serveur/service/ProjetService.java", "arepo"),
    ("eval/gildedrose/Java", "src/main/java/com/gildedrose/GildedRose.java", "gildedrose"),
    ("eval/arepo/Serveur", "src/main/java/com/arepo/serveur/service/MarcheService.java", "arepo"),
    ("eval/petclinic", "src/main/java/org/springframework/samples/petclinic/owner/Owner.java", "petclinic"),
    ("eval/petclinic", "src/main/java/org/springframework/samples/petclinic/owner/PetController.java",
     "petclinic"),
]
MODES = ["A", "B", "C"]
REPETITIONS = 3


def count_results():
    """Number of lines in resultats.csv for each (project folder name, class, mode)."""
    if not RESULTS.exists():
        return Counter()
    with open(RESULTS, encoding="utf-8", newline="") as file:
        return Counter((line["projet"], line["classe"], line["mode"])
                       for line in csv.DictReader(file))


def test_file(folder, path):
    """The test file that agent_v5.py writes for this class."""
    source = Path(path)
    relative = source.relative_to("src/main/java")
    return DOSSIER / folder / "src/test/java" / relative.with_name(source.stem + "Test.java")


def restore(file, content):
    """Put the test file back as it was; content is None if it did not exist."""
    if content is None:
        file.unlink(missing_ok=True)
    else:
        file.write_bytes(content)


def main():
    names = [Path(path).stem for _, path, _ in CLASSES]
    parser = argparse.ArgumentParser(description="Run the evaluation of agent_v5.py.")
    parser.add_argument("--only", choices=names, metavar="CLASS",
                        help="run a single class: " + ", ".join(names))
    parser.add_argument("--dry-run", action="store_true",
                        help="print the commands without running anything")
    parser.add_argument("--delay", type=float, default=20,
                        help="seconds to wait between two runs (default: 20)")
    args = parser.parse_args()
    if args.delay < 0:
        parser.error("--delay cannot be negative")

    runs = [(folder, path, project, mode, repetition)
            for folder, path, project in CLASSES
            if args.only in (None, Path(path).stem)
            for mode in MODES
            for repetition in range(1, REPETITIONS + 1)]

    # The agent prints emojis: this avoids a crash when the output goes to a file.
    environment = dict(os.environ, PYTHONIOENCODING="utf-8")
    planned = Counter()   # dry run only: the lines the previous runs would add
    started, failures = 0, []

    for number, (folder, path, project, mode, repetition) in enumerate(runs, start=1):
        name = Path(path).stem
        label = f"Run {number}/{len(runs)}: {name}, mode {mode}, repetition {repetition}"
        # agent_v5.py writes the name of the project folder, not the short name
        key = ((DOSSIER / folder).name, name, mode)
        done = count_results()[key] + planned[key]
        if done >= REPETITIONS:
            print(f"{label} - skipped ({project}: already {done} lines)", flush=True)
            continue

        command = [sys.executable, AGENT, folder, path, mode]
        file = test_file(folder, path)
        print(label, flush=True)
        if args.dry_run:
            print("  " + subprocess.list2cmdline(command))
            action = "restored" if file.exists() else "deleted"
            print(f"  after the run, {file.name} would be {action}")
            planned[key] += 1
            continue

        if started:
            time.sleep(args.delay)
        started += 1
        original = file.read_bytes() if file.exists() else None
        try:
            code = subprocess.run(command, cwd=DOSSIER, env=environment).returncode
        finally:   # also restores after Ctrl+C
            restore(file, original)
        if code != 0:
            print(f"FAILED (exit code {code}): {label}", flush=True)
            failures.append(f"{label} (exit code {code})")

    if args.dry_run:
        print(f"\nDry run: {sum(planned.values())} run(s) would be started.")
        return
    print(f"\nFinished: {started} run(s) started, {len(failures)} failed.")
    for failure in failures:
        print("  " + failure)


if __name__ == "__main__":
    main()
