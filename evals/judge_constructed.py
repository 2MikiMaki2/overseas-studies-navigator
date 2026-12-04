"""Runs the claim judge on the constructed calibration claims (they never came from a run) and stores its
labels in evals/calibration/judge_key.json. Prints nothing about the labels, so labeling stays blind.
    python -m evals.judge_constructed"""
import json
from pathlib import Path

from evals.corpus import chunk_lookup
from evals.judges import judge_claims

KEY = Path(__file__).resolve().parent / "calibration" / "judge_key.json"


def main():
    key = json.loads(KEY.read_text())
    rows = [k for k in key if k["origin"] == "constructed"]
    claims = [{"text": k["text"], "citations": [{"chunk_id": cid, "quote": ""} for cid in k["cited_ids"]]} for k in rows]
    labels, err = judge_claims(claims, chunk_lookup())
    if err:
        raise SystemExit(err)
    for row, label in zip(rows, labels):
        row.update(judge_support=label["support"], judge_equivalency=label["equivalency"], judge_reason=label["reason"])
    KEY.write_text(json.dumps(key, indent=1, ensure_ascii=False))
    print(f"judged {len(rows)} constructed claims; labels saved to {KEY.name} (not shown)")


if __name__ == "__main__":
    main()
