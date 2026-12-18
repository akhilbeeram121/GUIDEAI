from __future__ import annotations

import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.agents.evaluation.runner import run_evaluations, to_markdown
from apps.agents.models import EvaluationRun


class Command(BaseCommand):
    help = "Run the GuidAI AI evaluation pipeline over the test-profile dataset."

    def add_arguments(self, parser):
        parser.add_argument("--mode", choices=["rules", "configured"], default="rules")
        parser.add_argument("--output", default=str(Path(settings.BASE_DIR) / "eval_reports"))
        parser.add_argument("--no-save", action="store_true", help="Do not store an EvaluationRun row.")

    def handle(self, *args, **options):
        report = run_evaluations(options["mode"])
        out = Path(options["output"])
        out.mkdir(parents=True, exist_ok=True)
        stem = f"eval-{report['mode']}-{report['run_on']}"
        (out / f"{stem}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        (out / f"{stem}.md").write_text(to_markdown(report), encoding="utf-8")
        if not options["no_save"]:
            EvaluationRun.objects.create(mode=report["mode"], dataset_version=report["dataset_version"], results=report["results"], summary=report["summary"], passed=report["passed"])
        style = self.style.SUCCESS if report["passed"] else self.style.ERROR
        self.stdout.write(style(f"Evaluation {'passed' if report['passed'] else 'FAILED'}: {report['summary']}"))
        self.stdout.write(f"Reports written to {out / stem}.json and .md")
        if not report["passed"]:
            raise SystemExit(1)
