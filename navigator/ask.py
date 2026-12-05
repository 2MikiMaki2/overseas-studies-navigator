"""CLI: python -m navigator.ask "question" --major "Cognitive Science" --year junior --term "Spring 2027" --gpa "3.5-3.7" """
import argparse

from . import pipeline
from .render import chunks_index, render


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("question")
    ap.add_argument("--major"), ap.add_argument("--year"), ap.add_argument("--term"), ap.add_argument("--gpa")
    ap.add_argument("--snapshot", help="snapshot folder name (default: latest)")
    ap.add_argument("--verify", action="store_true", help="verify every claim, revise up to 2 times (Exp 1)")
    a = ap.parse_args()
    profile = dict(major=a.major, year=a.year, term=a.term, gpa=a.gpa)
    trace, path = pipeline.run(a.question, profile, snapshot=a.snapshot, verify=a.verify)
    print(render(trace, chunks_index(a.snapshot)))
    print(f"\nOutcome: {trace['outcome']} · trace: {path.relative_to(pipeline.ROOT)}")


if __name__ == "__main__":
    main()
