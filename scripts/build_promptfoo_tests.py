"""Generate Promptfoo test files from the agents' evaluation-dataset.json files (single source of truth)."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tests/ai-evals/promptfoo/generated"
AGENTS = {
    "claim-classification": (
        "services/claim-service/claim_service/ai/claim_classification/evaluation-dataset.json",
        lambda e: f"const o = JSON.parse(output); o.category === '{e['category']}' && o.severity === '{e['severity']}'",
    ),
    "fraud-detection": (
        "services/fraud-service/fraud_service/ai/fraud_detection/evaluation-dataset.json",
        lambda e: (f"const o = JSON.parse(output); o.risk_level === '{e['risk_level']}' && "
                   f"{json.dumps(e['signals'])}.every(s => o.signals.includes(s))"),
    ),
    "document-validation": (
        "services/document-service/document_service/ai/document_validation/evaluation-dataset.json",
        lambda e: (f"const o = JSON.parse(output); o.status === '{e['status']}' && "
                   f"{json.dumps(e['issues'])}.every(i => o.issues.includes(i))"),
    ),
}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, (dataset_path, assertion) in AGENTS.items():
        dataset = json.loads((ROOT / dataset_path).read_text(encoding="utf-8"))
        tests = []
        for case in dataset["cases"]:
            variables = {"case_id": case["id"], **case["input"]}
            if "reference_date" in dataset:
                variables["reference_date"] = dataset["reference_date"]
            tests.append({
                "description": f"{case['id']} [{', '.join(case.get('tags', []))}]",
                "vars": variables,
                "assert": [{"type": "javascript", "value": assertion(case["expected"])}],
            })
        target = OUT / f"{name}.tests.json"
        target.write_text(json.dumps(tests, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {len(tests)} tests -> {target.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
