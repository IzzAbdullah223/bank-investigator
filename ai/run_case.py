"""Investigate one alert from the terminal:  uv run python run_case.py 31"""

import sys

from investigator.team import DEFAULT_MODEL, FIRST_MODEL, investigate

alert_id = int(sys.argv[1])
model = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_MODEL
case = investigate(alert_id, model, first_model=FIRST_MODEL)

print(f"ALERT {alert_id} ({model})\n\nSteps the agent chose:")
for number, step in enumerate(case.steps, start=1):
    print(f"  {number}. {step['agent']}: {step['tool']} {step['input']}")
if case.report is None:
    print("\nThe agent stopped without a report.")
else:
    if case.review:
        print(f"\nThe investigator wanted to: {case.first_report.recommendation}")
        for check in case.review.checks:
            print(f"  skeptic on finding {check.finding}: {check.verdict.upper()}. {check.reason}")
        for finding in case.review.missed:
            print(f"  skeptic found something new: {finding.claim} {finding.payment_ids}")
        print("  skeptic's strongest point:", case.review.strongest_point)
    print(f"\nRecommendation: {case.report.recommendation.upper()} (risk {case.report.risk_score}/100)")
    print(case.report.summary, "\n\nFindings:")
    for finding in case.report.findings:
        print(f"  - {finding.claim} {finding.payment_ids}")
    print("\nInnocent explanation:", case.report.innocent_explanation)
    print("\nFindings without real proof:", len(case.unproven))
print(f"\n{case.model_calls} model calls, {case.input_tokens:,} tokens in, {case.output_tokens:,} out, "
      f"${case.cost_usd:.4f}, {case.seconds:.0f} seconds")
