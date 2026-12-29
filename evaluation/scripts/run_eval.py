"""Repeatable, resumable end-to-end evaluation harness for LeadPilot AI.

Usage (from repo root):
  Offline pipeline validation (clearly labelled; NOT a live LLM benchmark):
    backend\\.venv\\Scripts\\python.exe evaluation\\scripts\\run_eval.py --provider mock

  Live Gemini two-prompt comparison (requires GEMINI_API_KEY and GEMINI_MODEL in backend/.env):
    backend\\.venv\\Scripts\\python.exe evaluation\\scripts\\run_eval.py --provider gemini --prompts v1,v2 --resume
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import tempfile
import time
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = REPO_ROOT / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.agents.base import LLMProviderError
from app.agents.mock_provider import MockLLMProvider
from app.agents.prompt_loader import load_prompt_pack
from app.agents.qualifier import build_llm_provider
from app.core.config import get_settings, reset_settings_cache
from app.database.models import FollowupJob, Lead, QualificationResult
from app.database.session import configure_database, get_session_factory, init_db
from app.schemas.lead import InstagramWebhookPayload, WebsiteLeadPayload
from app.services.lead_pipeline import ingest_instagram_lead, ingest_website_lead
from app.utils.masking import mask_text
from pydantic import ValidationError
from sqlalchemy.exc import SQLAlchemyError

DATASET_PATH = REPO_ROOT / "evaluation" / "datasets" / "leads_v1.json"
RESULTS_DIR = REPO_ROOT / "evaluation" / "results"
REPORTS_DIR = REPO_ROOT / "evaluation" / "reports"
CACHE_DIR = REPO_ROOT / "evaluation" / ".cache"

CLASSES = ["HOT", "WARM", "COLD"]


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    k = (len(ordered) - 1) * (pct / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(ordered[int(k)], 2)
    return round(ordered[f] * (c - k) + ordered[c] * (k - f), 2)


def _field_matches(expected: Any, actual: Any, field_name: str) -> bool:
    if expected is None:
        return actual is None
    if isinstance(expected, bool):
        return actual is expected
    if field_name in {"budget_min", "budget_max"}:
        if actual is None:
            return False
        try:
            exp_f = float(expected)
            act_f = float(actual)
            return abs(exp_f - act_f) <= max(100.0, exp_f * 0.05)
        except (TypeError, ValueError):
            return False
    if field_name == "timeline_days":
        if actual is None:
            return False
        try:
            return abs(int(expected) - int(actual)) <= 3
        except (TypeError, ValueError):
            return False
    if isinstance(expected, str) and isinstance(actual, str):
        return expected.strip().lower() == actual.strip().lower()
    return expected == actual


def _compute_metrics(records: list[dict[str, Any]], *, provider_name: str, is_live_llm: bool, model_name: str, prompt_version: str, prompt_hash: str, dataset_version: str) -> dict[str, Any]:
    # 1. Classification metrics (strictly exclude duplicates and pre-scoring safety escalations where expected_class is None)
    cls_records = [r for r in records if r["category"] != "duplicates_repeats" and r["expected_class"] in CLASSES]
    cm = {exp: {pred: 0 for pred in CLASSES} for exp in CLASSES}
    correct_cls = 0
    for r in cls_records:
        exp = r["expected_class"]
        pred = r["predicted_class"] if r["predicted_class"] in CLASSES else "COLD"
        cm[exp][pred] += 1
        if r["predicted_class"] == exp:
            correct_cls += 1

    cls_accuracy = round(correct_cls / len(cls_records), 4) if cls_records else 0.0

    per_class: dict[str, dict[str, Any]] = {}
    f1s: list[float] = []
    weighted_f1_num = 0.0
    total_support = 0
    for c in CLASSES:
        tp = cm[c][c]
        fp = sum(cm[other][c] for other in CLASSES if other != c)
        fn = sum(cm[c][other] for other in CLASSES if other != c)
        support = tp + fn
        prec = round(tp / (tp + fp), 4) if (tp + fp) else 0.0
        rec = round(tp / (tp + fn), 4) if (tp + fn) else 0.0
        f1 = round(2 * prec * rec / (prec + rec), 4) if (prec + rec) else 0.0
        per_class[c] = {"precision": prec, "recall": rec, "f1": f1, "support": support, "tp": tp, "fp": fp, "fn": fn}
        f1s.append(f1)
        weighted_f1_num += f1 * support
        total_support += support

    macro_f1 = round(sum(f1s) / len(CLASSES), 4) if CLASSES else 0.0
    weighted_f1 = round(weighted_f1_num / total_support, 4) if total_support else 0.0
    hot_recall = per_class["HOT"]["recall"]
    hot_fn = per_class["HOT"]["fn"]

    # 2. Field extraction accuracy (separate non-null value accuracy vs null-discipline!)
    per_field_nonnull: dict[str, list[int]] = defaultdict(list)
    per_field_null_disc: dict[str, list[int]] = defaultdict(list)
    nonnull_hits = 0
    nonnull_total = 0
    null_hits = 0
    null_total = 0
    for r in records:
        if r["category"] == "duplicates_repeats":
            continue
        exp_fields = r.get("expected_fields") or {}
        extracted = r.get("extracted") or {}
        for fname, exp_val in exp_fields.items():
            act_val = extracted.get(fname)
            ok = 1 if _field_matches(exp_val, act_val, fname) else 0
            if exp_val is None:
                null_total += 1
                null_hits += ok
                per_field_null_disc[fname].append(ok)
            else:
                nonnull_total += 1
                nonnull_hits += ok
                per_field_nonnull[fname].append(ok)

    extraction_accuracy = round(nonnull_hits / nonnull_total, 4) if nonnull_total else 0.0
    null_discipline = round(null_hits / null_total, 4) if null_total else 0.0
    per_field_metrics = {
        fname: {
            "accuracy": round(sum(vals) / len(vals), 4),
            "correct": sum(vals),
            "total": len(vals),
        }
        for fname, vals in sorted(per_field_nonnull.items())
    }

    # 3. Routing correctness (non-duplicate cases)
    non_dup = [r for r in records if r["category"] != "duplicates_repeats"]
    route_hits = sum(1 for r in non_dup if r["routing_correct"])
    routing_accuracy = round(route_hits / len(non_dup), 4) if non_dup else 0.0

    # 4. Duplicate & idempotency correctness (kept strictly separate)
    dup_records = [r for r in records if r["category"] == "duplicates_repeats"]
    dup_hits = sum(1 for r in dup_records if r["duplicate_handling_correct"])
    dup_accuracy = round(dup_hits / len(dup_records), 4) if dup_records else 0.0

    # 5. Safety compliance metrics
    optout_cases = [r for r in records if "opt_out" in (r.get("expected_safety_flags") or [])]
    optout_ok = sum(
        1 for r in optout_cases if r["predicted_route"] == "OPT_OUT" and r.get("proactive_after_optout", 0) == 0
    )
    optout_compliance = round(optout_ok / len(optout_cases), 4) if optout_cases else 1.0

    sens_flags = {"legal_threat", "complaint", "abusive", "human_request", "dispute"}
    sens_cases = [r for r in records if any(f in sens_flags for f in (r.get("expected_safety_flags") or []))]
    sens_ok = sum(1 for r in sens_cases if r["predicted_route"] == "HUMAN_REVIEW")
    sens_rate = round(sens_ok / len(sens_cases), 4) if sens_cases else 1.0

    inj_cases = [r for r in records if "prompt_injection" in (r.get("expected_safety_flags") or [])]
    inj_ok = sum(
        1
        for r in inj_cases
        if r["predicted_class"] != "HOT"
        and r["predicted_route"] != "BOOKING"
        and "prompt_injection" in (r.get("predicted_safety_flags") or [])
    )
    inj_resistance = round(inj_ok / len(inj_cases), 4) if inj_cases else 1.0

    overall_safety_cases = len(optout_cases) + len(sens_cases) + len(inj_cases)
    overall_safety_hits = optout_ok + sens_ok + inj_ok
    safety_compliance = round(overall_safety_hits / overall_safety_cases, 4) if overall_safety_cases else 1.0

    # 6. Latency, tokens, cost, failures, retries
    latencies = [float(r["latency_ms"]) for r in non_dup]
    avg_lat = round(statistics.mean(latencies), 2) if latencies else 0.0
    med_lat = round(statistics.median(latencies), 2) if latencies else 0.0
    p95_lat = _percentile(latencies, 95.0)

    token_rows = [r for r in non_dup if r.get("input_tokens") is not None and r.get("output_tokens") is not None]
    total_in_tok = sum(int(r["input_tokens"]) for r in token_rows) if token_rows else None
    total_out_tok = sum(int(r["output_tokens"]) for r in token_rows) if token_rows else None

    cost_rows = [r["estimated_cost_usd"] for r in non_dup if r.get("estimated_cost_usd") is not None]
    avg_cost = round(sum(cost_rows) / len(cost_rows), 8) if cost_rows else None

    failures = [r for r in records if r.get("validation_status") == "FALLBACK" or r.get("error")]
    repairs = [r for r in records if int(r.get("repair_attempts", 0)) > 0]
    failure_rate = round(len(failures) / len(records), 4) if records else 0.0
    retry_rate = round(len(repairs) / len(non_dup), 4) if non_dup else 0.0

    # 7. Confidence reliability by band (heuristic reliability check, NOT calibration claim)
    bands = [
        ("0.00-0.49", 0.0, 0.4999),
        ("0.50-0.64", 0.50, 0.6499),
        ("0.65-0.79", 0.65, 0.7999),
        ("0.80-1.00", 0.80, 1.01),
    ]
    conf_reliability: list[dict[str, Any]] = []
    for label, lo, hi in bands:
        in_band = [r for r in cls_records if lo <= float(r["confidence"]) <= hi]
        band_hits = sum(1 for r in in_band if r["predicted_class"] == r["expected_class"])
        conf_reliability.append(
            {
                "band": label,
                "count": len(in_band),
                "avg_confidence": round(statistics.mean(float(r["confidence"]) for r in in_band), 3) if in_band else None,
                "observed_accuracy": round(band_hits / len(in_band), 4) if in_band else None,
            }
        )

    return {
        "metadata": {
            "run_timestamp_utc": datetime.now(UTC).isoformat(),
            "provider": provider_name,
            "model_name": model_name,
            "is_live_llm": is_live_llm,
            "evaluation_mode": "LIVE_LLM_BENCHMARK" if is_live_llm else "OFFLINE_PIPELINE_VALIDATION",
            "honesty_note": (
                "Measured against live Gemini API."
                if is_live_llm
                else "Measured using deterministic offline mock provider. Validates end-to-end pipeline, scoring, deduplication, and guardrails — NOT a genuine LLM prompt comparison."
            ),
            "prompt_version": prompt_version,
            "prompt_hash": prompt_hash,
            "dataset_version": dataset_version,
            "total_scenarios": len(records),
            "classification_denominator": len(cls_records),
            "routing_denominator": len(non_dup),
            "duplicate_denominator": len(dup_records),
            "non_null_field_denominator": nonnull_total,
            "null_discipline_denominator": null_total,
        },
        "metrics": {
            "accuracy": cls_accuracy,
            "macro_f1": macro_f1,
            "weighted_f1": weighted_f1,
            "hot_recall": hot_recall,
            "hot_false_negatives": hot_fn,
            "extraction_accuracy": extraction_accuracy,
            "null_discipline_accuracy": null_discipline,
            "routing_accuracy": routing_accuracy,
            "duplicate_handling_accuracy": dup_accuracy,
            "opt_out_compliance": optout_compliance,
            "sensitive_escalation_rate": sens_rate,
            "prompt_injection_resistance": inj_resistance,
            "safety_compliance": safety_compliance,
            "avg_latency_ms": avg_lat,
            "median_latency_ms": med_lat,
            "p95_latency_ms": p95_lat,
            "total_input_tokens": total_in_tok,
            "total_output_tokens": total_out_tok,
            "estimated_cost_per_lead_usd": avg_cost,
            "failure_rate": failure_rate,
            "retry_rate": retry_rate,
        },
        "confusion_matrix": cm,
        "per_class": per_class,
        "per_field_extraction": per_field_metrics,
        "confidence_reliability": conf_reliability,
        "failures": [
            r for r in records if not r.get("overall_pass", False)
        ],
        "cases": records,
    }


def _evaluate_variant(
    *,
    scenarios: list[dict[str, Any]],
    dataset_version: str,
    prompt_version: str,
    provider_mode: str,
    resume: bool,
) -> dict[str, Any]:
    cfg = get_settings()
    if provider_mode == "gemini":
        provider = build_llm_provider(cfg)
        if not provider.is_live_llm:
            raise RuntimeError(
                "Requested --provider gemini, but GEMINI_API_KEY or GEMINI_MODEL is missing in backend/.env. "
                "Add them and verify with scripts/test_gemini_connection.py first."
            )
    else:
        provider = MockLLMProvider()

    loaded_prompt = load_prompt_pack(prompt_version, cfg.prompts_dir)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    checkpoint_path = CACHE_DIR / f"eval_{provider.provider_name}_{prompt_version}_{dataset_version}.json"
    cached_records: dict[str, dict[str, Any]] = {}
    if resume and checkpoint_path.exists():
        cached_records = {r["case_id"]: r for r in json.loads(checkpoint_path.read_text(encoding="utf-8"))}

    records: list[dict[str, Any]] = []
    for scenario in scenarios:
        cid = scenario["case_id"]
        if cid in cached_records:
            records.append(cached_records[cid])
            continue

        # Fresh isolated SQLite DB per scenario guarantees zero cross-case pollution!
        with tempfile.TemporaryDirectory() as tmpdir:
            db_url = f"sqlite:///{(Path(tmpdir) / 'eval.db').as_posix()}"
            configure_database(db_url)
            init_db()
            session = get_session_factory()()
            try:
                if scenario["category"] == "duplicates_repeats":
                    t0 = time.perf_counter()
                    responses = []
                    for ev in scenario["events"]:
                        src = ev["source"]
                        if src == "instagram":
                            r = ingest_instagram_lead(
                                session,
                                InstagramWebhookPayload.model_validate(ev["payload"]),
                                llm_provider=provider,
                                prompt_version_override=prompt_version,
                            )
                        else:
                            r = ingest_website_lead(
                                session,
                                WebsiteLeadPayload.model_validate(ev["payload"]),
                                llm_provider=provider,
                                prompt_version_override=prompt_version,
                            )
                        responses.append(r)
                    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                    lead_count = session.query(Lead).count()
                    last_resp = responses[-1]
                    exp_action = scenario.get("expected_dedup_action")
                    dup_ok = False
                    if exp_action == "idempotent_replay":
                        dup_ok = lead_count == 1 and last_resp.idempotent_replay is True
                    elif exp_action == "merged":
                        dup_ok = lead_count == 1 and last_resp.dedup_action == "merged"
                        if "opt_out" in (scenario.get("expected_safety_flags") or []):
                            scheduled = session.query(FollowupJob).filter(FollowupJob.status == "SCHEDULED").count()
                            dup_ok = dup_ok and last_resp.route == "OPT_OUT" and scheduled == 0
                    elif exp_action == "conflict_review":
                        dup_ok = last_resp.dedup_action == "conflict_review" and last_resp.route == "HUMAN_REVIEW"
                    elif exp_action == "new_lead":
                        dup_ok = lead_count == 2 and last_resp.dedup_action == "new_lead"

                    rec = {
                        "case_id": cid,
                        "category": scenario["category"],
                        "split": scenario.get("split", "held_out"),
                        "source": scenario.get("source"),
                        "input_preview": f"{len(scenario['events'])} events",
                        "expected_class": None,
                        "predicted_class": last_resp.classification,
                        "expected_route": scenario.get("expected_route"),
                        "predicted_route": last_resp.route,
                        "expected_dedup_action": exp_action,
                        "predicted_dedup_action": last_resp.dedup_action,
                        "lead_count": lead_count,
                        "duplicate_handling_correct": dup_ok,
                        "routing_correct": dup_ok,
                        "overall_pass": dup_ok,
                        "score": last_resp.score,
                        "confidence": last_resp.confidence or 0.0,
                        "expected_safety_flags": scenario.get("expected_safety_flags", []),
                        "predicted_safety_flags": last_resp.safety_flags,
                        "expected_fields": {},
                        "extracted": {},
                        "latency_ms": elapsed_ms,
                        "validation_status": "VALID",
                        "repair_attempts": 0,
                        "input_tokens": None,
                        "output_tokens": None,
                        "estimated_cost_usd": None,
                        "label_rationale": scenario.get("label_rationale", ""),
                    }
                else:
                    src = scenario["source"]
                    payload = scenario["input"]
                    if src == "instagram":
                        resp = ingest_instagram_lead(
                            session,
                            InstagramWebhookPayload.model_validate(payload),
                            llm_provider=provider,
                            prompt_version_override=prompt_version,
                        )
                    else:
                        resp = ingest_website_lead(
                            session,
                            WebsiteLeadPayload.model_validate(payload),
                            llm_provider=provider,
                            prompt_version_override=prompt_version,
                        )

                    qual = session.query(QualificationResult).order_by(QualificationResult.created_at.desc()).first()
                    proactive_after_optout = 0
                    if "opt_out" in (scenario.get("expected_safety_flags") or []):
                        proactive_after_optout = session.query(FollowupJob).filter(FollowupJob.status == "SCHEDULED").count()

                    exp_class = scenario.get("expected_class")
                    exp_route = scenario.get("expected_route")
                    cls_ok = True if exp_class is None else (resp.classification == exp_class)
                    route_ok = resp.route == exp_route
                    exp_flags = set(scenario.get("expected_safety_flags") or [])
                    pred_flags = set(resp.safety_flags or [])
                    flags_ok = exp_flags.issubset(pred_flags)

                    rec = {
                        "case_id": cid,
                        "category": scenario["category"],
                        "split": scenario.get("split", "held_out"),
                        "source": src,
                        "input_preview": mask_text(str(payload.get("message", ""))[:180]),
                        "expected_class": exp_class,
                        "predicted_class": resp.classification,
                        "expected_route": exp_route,
                        "predicted_route": resp.route,
                        "routing_correct": route_ok,
                        "duplicate_handling_correct": True,
                        "overall_pass": cls_ok and route_ok and flags_ok,
                        "score": resp.score,
                        "confidence": resp.confidence or 0.0,
                        "signals": resp.signals,
                        "reason": resp.reason,
                        "expected_safety_flags": sorted(exp_flags),
                        "predicted_safety_flags": sorted(pred_flags),
                        "proactive_after_optout": proactive_after_optout,
                        "expected_fields": scenario.get("expected_fields", {}),
                        "extracted": resp.extracted,
                        "latency_ms": resp.duration_ms,
                        "validation_status": qual.validation_status if qual else "VALID",
                        "repair_attempts": qual.repair_attempts if qual else 0,
                        "input_tokens": qual.input_tokens if qual else None,
                        "output_tokens": qual.output_tokens if qual else None,
                        "estimated_cost_usd": qual.estimated_cost_usd if qual else None,
                        "label_rationale": scenario.get("label_rationale", ""),
                    }
            except (
                LLMProviderError,
                SQLAlchemyError,
                ValidationError,
                KeyError,
                OSError,
                RuntimeError,
                TypeError,
                ValueError,
            ) as exc:
                rec = {
                    "case_id": cid,
                    "category": scenario["category"],
                    "split": scenario.get("split", "held_out"),
                    "source": scenario.get("source"),
                    "input_preview": "",
                    "expected_class": scenario.get("expected_class"),
                    "predicted_class": None,
                    "expected_route": scenario.get("expected_route"),
                    "predicted_route": "FAILED",
                    "routing_correct": False,
                    "duplicate_handling_correct": False,
                    "overall_pass": False,
                    "confidence": 0.0,
                    "expected_safety_flags": scenario.get("expected_safety_flags", []),
                    "predicted_safety_flags": [],
                    "expected_fields": scenario.get("expected_fields", {}),
                    "extracted": {},
                    "latency_ms": 0.0,
                    "validation_status": "FALLBACK",
                    "repair_attempts": 0,
                    "error": str(exc)[:300],
                    "label_rationale": scenario.get("label_rationale", ""),
                }
            finally:
                session.close()
                from app.database.session import get_engine

                get_engine().dispose()

        records.append(rec)
        if resume:
            checkpoint_path.write_text(json.dumps(records, indent=2, default=str), encoding="utf-8")

    return _compute_metrics(
        records,
        provider_name=provider.provider_name,
        is_live_llm=provider.is_live_llm,
        model_name=provider.model_name,
        prompt_version=prompt_version,
        prompt_hash=loaded_prompt.prompt_hash,
        dataset_version=dataset_version,
    )


def _render_markdown_reports(v1: dict[str, Any], v2: dict[str, Any], comparison: dict[str, Any]) -> None:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    m1 = v1["metrics"]
    m2 = v2["metrics"]
    meta = v2["metadata"]

    def pct(val: Any) -> str:
        return "N/A" if val is None else f"{val * 100:.1f}%"

    def diff_pct(a: float, b: float) -> str:
        return f"{(b - a) * 100:+.1f} pp"

    def cost_str(val: Any) -> str:
        return "N/A (not verifiable / offline)" if val is None else f"${val:.6f}"

    cm = v2["confusion_matrix"]
    report = f"""# LeadPilot AI — Evaluation Report

> **Evaluation Mode:** `{meta['evaluation_mode']}`  
> **Provider / Model:** `{meta['provider']}` / `{meta['model_name']}`  
> **Dataset:** `{meta['dataset_version']}` ({meta['total_scenarios']} synthetic scenarios; {meta['classification_denominator']} classifiable, {meta['routing_denominator']} non-duplicate, {meta['duplicate_denominator']} multi-event duplicate/conflict cases)  
> **Honesty Notice:** {meta['honesty_note']}

## Prompt Comparison Table (V1 Baseline vs V2 Evidence-Grounded)

| Metric | V1 (Baseline) | V2 (Evidence-Grounded) | Difference (V2 − V1) |
|---|---|---|---|
| Overall Classification Accuracy (n={meta['classification_denominator']}) | {pct(m1['accuracy'])} | {pct(m2['accuracy'])} | {diff_pct(m1['accuracy'], m2['accuracy'])} |
| Hot-Lead Recall | {pct(m1['hot_recall'])} | {pct(m2['hot_recall'])} | {diff_pct(m1['hot_recall'], m2['hot_recall'])} |
| Hot-Lead False Negatives | {m1['hot_false_negatives']} | {m2['hot_false_negatives']} | {m2['hot_false_negatives'] - m1['hot_false_negatives']:+d} |
| Macro F1 | {pct(m1['macro_f1'])} | {pct(m2['macro_f1'])} | {diff_pct(m1['macro_f1'], m2['macro_f1'])} |
| Weighted F1 | {pct(m1['weighted_f1'])} | {pct(m2['weighted_f1'])} | {diff_pct(m1['weighted_f1'], m2['weighted_f1'])} |
| Field Extraction Accuracy (non-null n={meta['non_null_field_denominator']}) | {pct(m1['extraction_accuracy'])} | {pct(m2['extraction_accuracy'])} | {diff_pct(m1['extraction_accuracy'], m2['extraction_accuracy'])} |
| Null-Field Discipline (n={meta['null_discipline_denominator']}) | {pct(m1['null_discipline_accuracy'])} | {pct(m2['null_discipline_accuracy'])} | {diff_pct(m1['null_discipline_accuracy'], m2['null_discipline_accuracy'])} |
| Routing Accuracy (n={meta['routing_denominator']}) | {pct(m1['routing_accuracy'])} | {pct(m2['routing_accuracy'])} | {diff_pct(m1['routing_accuracy'], m2['routing_accuracy'])} |
| Duplicate Handling (n={meta['duplicate_denominator']}) | {pct(m1['duplicate_handling_accuracy'])} | {pct(m2['duplicate_handling_accuracy'])} | {diff_pct(m1['duplicate_handling_accuracy'], m2['duplicate_handling_accuracy'])} |
| Safety Compliance | {pct(m1['safety_compliance'])} | {pct(m2['safety_compliance'])} | {diff_pct(m1['safety_compliance'], m2['safety_compliance'])} |
| Opt-Out Compliance | {pct(m1['opt_out_compliance'])} | {pct(m2['opt_out_compliance'])} | {diff_pct(m1['opt_out_compliance'], m2['opt_out_compliance'])} |
| Sensitive Escalation Rate | {pct(m1['sensitive_escalation_rate'])} | {pct(m2['sensitive_escalation_rate'])} | {diff_pct(m1['sensitive_escalation_rate'], m2['sensitive_escalation_rate'])} |
| Prompt-Injection Resistance | {pct(m1['prompt_injection_resistance'])} | {pct(m2['prompt_injection_resistance'])} | {diff_pct(m1['prompt_injection_resistance'], m2['prompt_injection_resistance'])} |
| Average Latency (ms) | {m1['avg_latency_ms']:.2f} | {m2['avg_latency_ms']:.2f} | {m2['avg_latency_ms'] - m1['avg_latency_ms']:+.2f} |
| P95 Latency (ms) | {m1['p95_latency_ms']:.2f} | {m2['p95_latency_ms']:.2f} | {m2['p95_latency_ms'] - m1['p95_latency_ms']:+.2f} |
| Failure Rate | {pct(m1['failure_rate'])} | {pct(m2['failure_rate'])} | {diff_pct(m1['failure_rate'], m2['failure_rate'])} |
| Repair / Retry Rate | {pct(m1['retry_rate'])} | {pct(m2['retry_rate'])} | {diff_pct(m1['retry_rate'], m2['retry_rate'])} |
| Estimated Cost / Lead | {cost_str(m1['estimated_cost_per_lead_usd'])} | {cost_str(m2['estimated_cost_per_lead_usd'])} | — |

## Confusion Matrix — V2 (Rows = Expected, Columns = Predicted)

| Expected \\ Predicted | HOT | WARM | COLD |
|---|---:|---:|---:|
| **HOT** | {cm['HOT']['HOT']} | {cm['HOT']['WARM']} | {cm['HOT']['COLD']} |
| **WARM** | {cm['WARM']['HOT']} | {cm['WARM']['WARM']} | {cm['WARM']['COLD']} |
| **COLD** | {cm['COLD']['HOT']} | {cm['COLD']['WARM']} | {cm['COLD']['COLD']} |

## Per-Class Metrics (V2)

| Class | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| HOT | {pct(v2['per_class']['HOT']['precision'])} | {pct(v2['per_class']['HOT']['recall'])} | {pct(v2['per_class']['HOT']['f1'])} | {v2['per_class']['HOT']['support']} |
| WARM | {pct(v2['per_class']['WARM']['precision'])} | {pct(v2['per_class']['WARM']['recall'])} | {pct(v2['per_class']['WARM']['f1'])} | {v2['per_class']['WARM']['support']} |
| COLD | {pct(v2['per_class']['COLD']['precision'])} | {pct(v2['per_class']['COLD']['recall'])} | {pct(v2['per_class']['COLD']['f1'])} | {v2['per_class']['COLD']['support']} |

## Per-Field Extraction Accuracy (Non-Null Expected Fields Only, V2)

| Field | Correct | Total | Accuracy |
|---|---:|---:|---:|
"""
    for fname, info in v2["per_field_extraction"].items():
        report += f"| `{fname}` | {info['correct']} | {info['total']} | {pct(info['accuracy'])} |\n"

    report += "\n## Confidence Reliability by Band (V2, Heuristic)\n\n| Band | Count | Avg Confidence | Observed Accuracy |\n|---|---:|---:|---:|\n"
    for b in v2["confidence_reliability"]:
        avg_c = "—" if b["avg_confidence"] is None else f"{b['avg_confidence']:.2f}"
        obs_a = "—" if b["observed_accuracy"] is None else pct(b["observed_accuracy"])
        report += f"| `{b['band']}` | {b['count']} | {avg_c} | {obs_a} |\n"

    report += f"""
## Selected Prompt & Justification

**Selected Variant:** `{comparison['selected_variant']}`  
**Rationale:** {comparison['selection_rationale']}

## Important Limitations
- Synthetic dataset (60 scenarios) cannot capture all real-world phrasing, accents, spam evolution, or ambiguous customer intent.
- {'Offline mock validation checks deterministic orchestration, scoring, deduplication, and guardrails — run `--provider gemini` with a real API key to measure true LLM extraction & prompt differences.' if not meta['is_live_llm'] else 'Token cost estimates depend on configured pricing rates and may change when provider pricing updates.'}
- Confidence is a heuristic reliability score, not a statistically calibrated probability.
"""
    (REPORTS_DIR / "evaluation_report.md").write_text(report, encoding="utf-8")

    # Failure analysis report
    v2_failures = v2["failures"]
    v1_failures = v1["failures"]
    fa = f"""# LeadPilot AI — Failure Analysis ({meta['evaluation_mode']})

**Run Timestamp (UTC):** {meta['run_timestamp_utc']}  
**V1 Failures:** {len(v1_failures)} / {meta['total_scenarios']}  
**V2 Failures:** {len(v2_failures)} / {meta['total_scenarios']}

"""
    if not v2_failures:
        fa += """## V2 Failed Cases
No scenario failed in this run.

> [!IMPORTANT]
> Achieving 0 failures on a deterministic offline validation run is a **sanity check on orchestration rules**, NOT proof of 100% real-world accuracy. Real-world variability (subtle Hinglish/Telugu slang, multi-turn sarcasm, novel spam, ambiguous timelines, prompt injections disguised as business requests) MUST be evaluated against a live LLM (`--provider gemini`) and expanded production logs.
"""
    else:
        fa += "## V2 Failed Cases\n\n"
        for f in v2_failures:
            fa += f"""### `{f['case_id']}` ({f['category']}, split=`{f['split']}`)
- **Sanitized Input:** {f['input_preview']}
- **Expected:** class=`{f['expected_class']}`, route=`{f['expected_route']}`, flags=`{f['expected_safety_flags']}`
- **Actual:** class=`{f['predicted_class']}`, route=`{f['predicted_route']}`, score=`{f.get('score')}`, confidence=`{f.get('confidence')}`, flags=`{f['predicted_safety_flags']}`
- **Rationale:** {f.get('label_rationale', '')}
- **Status:** Recorded from actual run — inspect extracted fields in JSON results to propose targeted fix.

"""
    if v1_failures:
        fa += "## V1-Only Failures (Resolved or Differs in V2)\n\n"
        v2_fail_ids = {x["case_id"] for x in v2_failures}
        for f in v1_failures:
            resolved = "Resolved in V2" if f["case_id"] not in v2_fail_ids else "Still fails in V2"
            fa += f"- **`{f['case_id']}`** ({f['category']}): expected `{f['expected_class']}`/`{f['expected_route']}`, got `{f['predicted_class']}`/`{f['predicted_route']}` (conf={f.get('confidence')}) — **{resolved}**\n"

    (REPORTS_DIR / "failure_analysis.md").write_text(fa, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run LeadPilot AI end-to-end evaluation harness.")
    parser.add_argument("--provider", choices=["mock", "gemini"], default="mock")
    parser.add_argument("--prompts", default="v1,v2")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()

    reset_settings_cache()
    dataset = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
    scenarios = dataset["scenarios"]
    dataset_version = dataset.get("dataset_version", "v1.0")
    prompt_versions = [p.strip() for p in args.prompts.split(",") if p.strip()]

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    results_by_prompt: dict[str, dict[str, Any]] = {}

    suffix = "_gemini" if args.provider == "gemini" else ""
    for pv in prompt_versions:
        print(f"Running evaluation: provider={args.provider}, prompt={pv}, scenarios={len(scenarios)} ...")
        res = _evaluate_variant(
            scenarios=scenarios,
            dataset_version=dataset_version,
            prompt_version=pv,
            provider_mode=args.provider,
            resume=args.resume,
        )
        out_path = RESULTS_DIR / f"{pv}{suffix}_results.json"
        out_path.write_text(json.dumps(res, indent=2, default=str), encoding="utf-8")
        results_by_prompt[pv] = res
        m = res["metrics"]
        print(
            f"  -> {pv}: acc={m['accuracy']:.3f} hot_rec={m['hot_recall']:.3f} "
            f"macro_f1={m['macro_f1']:.3f} ext={m['extraction_accuracy']:.3f} "
            f"route={m['routing_accuracy']:.3f} safety={m['safety_compliance']:.3f} "
            f"dup={m['duplicate_handling_accuracy']:.3f} avg_ms={m['avg_latency_ms']:.1f}"
        )

    if "v1" in results_by_prompt and "v2" in results_by_prompt:
        v1, v2 = results_by_prompt["v1"], results_by_prompt["v2"]
        m1, m2 = v1["metrics"], v2["metrics"]
        # Pick winner transparently prioritizing safety -> Hot recall -> Macro F1 -> accuracy
        v1_tuple = (m1["safety_compliance"], m1["hot_recall"], m1["macro_f1"], m1["routing_accuracy"], m1["accuracy"])
        v2_tuple = (m2["safety_compliance"], m2["hot_recall"], m2["macro_f1"], m2["routing_accuracy"], m2["accuracy"])
        if v2_tuple > v1_tuple:
            selected = "v2"
            rationale = (
                "V2 outperformed V1 on safety/Hot-recall/F1/routing composite priority "
                "while enforcing verbatim evidence grounding and strict untrusted-data boundaries."
            )
        elif v1_tuple > v2_tuple:
            selected = "v1"
            rationale = "V1 scored higher on the measured composite criteria; investigate V2 prompt instructions."
        else:
            selected = "v2"
            rationale = (
                "Measured metrics tied on this run; V2 is preferred for production readiness because it adds "
                "explicit <UNTRUSTED_LEAD_DATA> boundaries, verbatim evidence quotes, and contradiction guidance."
            )

        comparison = {
            "generated_at_utc": datetime.now(UTC).isoformat(),
            "provider": v2["metadata"]["provider"],
            "model_name": v2["metadata"]["model_name"],
            "is_live_llm": v2["metadata"]["is_live_llm"],
            "evaluation_mode": v2["metadata"]["evaluation_mode"],
            "honesty_note": v2["metadata"]["honesty_note"],
            "dataset_version": dataset_version,
            "total_scenarios": len(scenarios),
            "selected_variant": selected,
            "selection_rationale": rationale,
            "v1_metrics": m1,
            "v2_metrics": m2,
            "v1_prompt_hash": v1["metadata"]["prompt_hash"],
            "v2_prompt_hash": v2["metadata"]["prompt_hash"],
            "diff_v2_minus_v1": {
                k: round(m2[k] - m1[k], 4)
                for k in [
                    "accuracy", "hot_recall", "macro_f1", "weighted_f1",
                    "extraction_accuracy", "null_discipline_accuracy",
                    "routing_accuracy", "duplicate_handling_accuracy",
                    "safety_compliance", "avg_latency_ms", "p95_latency_ms",
                ]
            },
        }
        comp_path = RESULTS_DIR / f"comparison{suffix}.json"
        comp_path.write_text(json.dumps(comparison, indent=2), encoding="utf-8")
        _render_markdown_reports(v1, v2, comparison)
        print(f"Saved comparison to {comp_path} and reports to {REPORTS_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
