"""Normalized score (gap closed) on the test split, old generator setup (current turn only).

No-docs (llm_baseline) and the oracle (oracle_context_v2) of the final evaluation were generated with the
current user turn only (G0 prompt). The systems are therefore compared with the same old-setup answers of
passages (rag_rewrite_rerank_v2), graph facts only (kg_facts), E (step4_plus_facts) and E-random
(step4_plus_random_facts), all in experiments/results/test/. Nothing is generated again.

    gap_closed(sys) = (m(sys) - m(no-docs)) / (m(oracle) - m(no-docs))

Judge: the judge of commit 63873a1 (src/evaluation/judge.py, experiments/judge_answers.py) is used
unchanged; only the answer loaders for the old-setup test files are added here.

    python experiments/old_setup_gap_closed.py cost  [--limit N]
    python experiments/old_setup_gap_closed.py judge [--limit N] [--workers 8] [--max-ratio 1.5]
    python experiments/old_setup_gap_closed.py report
"""
import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import experiments.judge_answers as ja
from src.evaluation.judge import SCORES, JudgeClient
from src.evaluation.metrics import compute_metrics
from src.llm import LLMCache

TEST = PROJECT_ROOT / "experiments" / "results" / "test"
RESULTS = PROJECT_ROOT / "experiments" / "results"
JUDGE_OUT = ja.OUT_ROOT / "gpt-6-luna" / "test_old_setup"
USAGE_LOG = PROJECT_ROOT / "experiments" / "logs" / "llm_usage.jsonl"
LABEL = "old generator setup (current turn only)"

# name -> (label, test file)
FILES = {
    "nodocs": ("No docs (LLM only)", "llm_baseline"),
    "oracle": ("Oracle (gold sections)", "oracle_context_v2"),
    "p": ("Passages (Step 4 best)", "rag_rewrite_rerank_v2"),
    "b": ("Graph facts only (B)", "kg_facts"),
    "e": ("E: passages + graph facts", "step4_plus_facts"),
    "erand": ("E-random (control)", "step4_plus_random_facts"),
}
JUDGED = ("nodocs", "oracle", "p", "e", "b", "erand")
EVALUATED = ("p", "b", "e", "erand")  # systems whose gap closed is reported
# judge-side prices and output length measured on the earlier judge runs (experiments/logs/llm_usage.jsonl)
MEASURED_OUTPUT_TOKENS = 188


def rows_of(name: str) -> Dict[str, Dict[str, Any]]:
    return ja.by_id(TEST / f"{FILES[name][1]}.jsonl")


def register() -> None:
    """Old-setup loaders for the judge (the judge code itself is not changed)."""
    for name in JUDGED:
        ja.SYSTEMS["old_" + name] = (
            FILES[name][0],
            lambda split, name=name: {i: (r["model_answer"], r.get("context"), True)
                                      for i, r in rows_of(name).items()})


def context(limit=None) -> Dict[str, Any]:
    return ja.load_context("test")


# ---------------------------------------------------------------------------- cost
def estimate(ctx: Dict[str, Any], cache: LLMCache, limit) -> Dict[str, Any]:
    import tiktoken
    enc = tiktoken.get_encoding("o200k_base")
    seen, n_calls, n_in, per = set(), 0, 0, {}
    for name in JUDGED:
        rows, _, prompts, _ = ja.prepare("old_" + name, ctx, limit)
        new = [p for p in dict.fromkeys(prompts) if p not in seen and cache.get_entry(p) is None]
        seen.update(prompts)
        t = sum(len(enc.encode(p, disallowed_special=())) + ja.REQUEST_OVERHEAD for p in new)
        per[name] = {"answers": len(rows), "calls": len(new), "input_tokens": t}
        n_calls += len(new)
        n_in += t
    usd = n_in * ja.PRICE["input"] / 1e6 + n_calls * MEASURED_OUTPUT_TOKENS * ja.PRICE["output"] / 1e6
    return {"calls": n_calls, "input_tokens": n_in, "usd": usd, "per_system": per}


def print_estimate(est: Dict[str, Any], limit) -> None:
    print(f"Judge cost estimate ({'first %d questions' % limit if limit else 'full test split'}), "
          f"{MEASURED_OUTPUT_TOKENS} output tokens per call as measured earlier:")
    for k, v in est["per_system"].items():
        print(f"  {k:7} {v['answers']:5} answers  {v['calls']:5} calls  {v['input_tokens']:10,} input tokens")
    print(f"  total   {est['calls']} calls, {est['input_tokens']:,} input tokens -> USD {est['usd']:.2f}", flush=True)


def spent_since(offset: int) -> float:
    """USD of the uncached judge calls logged after line `offset` of the usage log."""
    usd = 0.0
    with open(USAGE_LOG, encoding="utf-8") as fh:
        for n, line in enumerate(fh):
            if n < offset:
                continue
            r = json.loads(line)
            if r.get("call_type") == "judge" and not r.get("cache_hit"):
                cached = r.get("cached_tokens") or 0
                usd += ((r.get("input_tokens") or 0) - cached) * ja.PRICE["input"] / 1e6
                usd += cached * ja.PRICE["cached_input"] / 1e6
                usd += (r.get("output_tokens") or 0) * ja.PRICE["output"] / 1e6
    return usd


def log_lines() -> int:
    return sum(1 for _ in open(USAGE_LOG, encoding="utf-8")) if USAGE_LOG.exists() else 0


# ---------------------------------------------------------------------------- judge
def cmd_cost(args) -> None:
    register()
    ctx = context()
    print_estimate(estimate(ctx, ja.cache_for("gpt-6-luna", None), args.limit), args.limit)


def cmd_judge(args) -> None:
    register()
    client = JudgeClient()
    cache = ja.cache_for(client.model, None)
    ctx = context()
    est = estimate(ctx, cache, args.limit)
    print_estimate(est, args.limit)
    cap = est["usd"] * args.max_ratio
    print(f"Abort if the spend goes above USD {cap:.2f} ({args.max_ratio}x the estimate).", flush=True)
    offset = log_lines()
    ids_all = ctx["ids"][:args.limit] if args.limit else ctx["ids"]
    chunk = 400
    out_rows: Dict[str, List[Dict]] = {n: [] for n in JUDGED}
    for start in range(0, len(ids_all), chunk):
        sub = dict(ctx, ids=ids_all[start:start + chunk])
        for name in JUDGED:
            out_rows[name] += ja.judge_system("old_" + name, client, cache, sub, args.workers, None)
        spent = spent_since(offset)
        print(f"  {min(start + chunk, len(ids_all))}/{len(ids_all)} questions, spent USD {spent:.2f}", flush=True)
        if spent > cap:
            raise SystemExit(f"ABORT: spent USD {spent:.2f} > {cap:.2f}. Cached verdicts are kept; nothing else is run.")
    out = JUDGE_OUT / (f"limit{args.limit}" if args.limit else "")
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in out_rows.items():
        with open(out / f"{name}.jsonl", "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
        s = ja.summarise(rows)
        print(f"{name:7} judge {s['all']['score']['mean']*100:5.1f}  F1 {s['all']['f1']*100:5.1f}  "
              f"({s['n_judge_calls']} judge calls, {s['n_failed']} failed)")
    print(f"final spend USD {spent_since(offset):.2f} (estimate {est['usd']:.2f}); verdicts -> {out}")


# ---------------------------------------------------------------------------- report
def gap(m: np.ndarray, sys_cols: List[int], lo: int, hi: int) -> np.ndarray:
    """m: (..., S) means per system; returns (m[sys] - m[lo]) / (m[hi] - m[lo]) for the given columns."""
    return (m[..., sys_cols] - m[..., [lo]]) / (m[..., [hi]] - m[..., [lo]])


def analyse(values: np.ndarray, names: List[str], n_boot: int = 10000, seed: int = 42) -> Dict[str, Any]:
    """values: (n questions, S systems). Paired bootstrap over questions, same resample for all systems."""
    n = len(values)
    lo, hi = names.index("nodocs"), names.index("oracle")
    sys_names = [s for s in names if s not in ("nodocs", "oracle")]
    cols = [names.index(s) for s in sys_names]
    rng = np.random.default_rng(seed)
    boot_means = np.empty((n_boot, len(names)))
    for start in range(0, n_boot, 500):
        k = min(500, n_boot - start)
        idx = rng.integers(0, n, size=(k, n))
        boot_means[start:start + k] = values[idx].mean(axis=1)
    point = values.mean(axis=0)
    ci = lambda a: [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))]
    res: Dict[str, Any] = {"n": n, "mean": {s: float(point[names.index(s)]) for s in names}, "gap_closed": {}, "diff": {}}
    g_point, g_boot = gap(point, cols, lo, hi), gap(boot_means, cols, lo, hi)
    for j, s in enumerate(sys_names):
        res["gap_closed"][s] = {"value": float(g_point[j]), "ci": ci(g_boot[:, j])}
    for a, b in (("e", "p"), ("e", "erand")):
        if a in sys_names and b in sys_names:
            ja_, jb = sys_names.index(a), sys_names.index(b)
            res["diff"][f"{a} - {b}"] = {"value": float(g_point[ja_] - g_point[jb]),
                                         "ci": ci(g_boot[:, ja_] - g_boot[:, jb])}
    return res


def fmt_gc(g: Dict[str, Any]) -> str:
    return f"{g['value']*100:.1f} [{g['ci'][0]*100:.1f}, {g['ci'][1]*100:.1f}]"


def cmd_report(args) -> None:
    ctx = context()
    ex = ctx["examples"]
    ids = ctx["ids"]
    data = {n: rows_of(n) for n in FILES}
    # token F1 on the questions every system answered (the content filter blocked 1 no-docs answer)
    f1_ids = [i for i in ids if all(data[n][i]["model_answer"] is not None for n in FILES)]
    names = list(FILES)
    f1 = np.array([[compute_metrics(data[n][i]["model_answer"], ex[i]["reference_answer"])["f1"] for n in names]
                   for i in f1_ids])
    ans = np.array([not ex[i]["is_unanswerable"] for i in f1_ids])
    result: Dict[str, Any] = {
        "setup": LABEL, "split": "test", "bootstrap": {"resamples": 10000, "seed": 42, "level": 0.95},
        "files": {n: f"experiments/results/test/{FILES[n][1]}.jsonl" for n in FILES},
        "f1": {"n_questions": len(f1_ids), "n_answerable": int(ans.sum()),
               "all": analyse(f1, names), "answerable": analyse(f1[ans], names)}}

    # judge on the questions with a verdict for all four judged systems
    judged = {n: {r["example_id"]: r for r in ja.load(JUDGE_OUT / f"{n}.jsonl")} for n in JUDGED}
    j_ids = [i for i in ids if all(judged[n].get(i, {}).get("score") is not None for n in JUDGED)]
    jv = np.array([[judged[n][i]["score"] for n in JUDGED] for i in j_ids])
    jans = np.array([not ex[i]["is_unanswerable"] for i in j_ids])
    result["judge"] = {"judge": "gpt-6-luna", "n_questions": len(j_ids), "n_answerable": int(jans.sum()),
                       "all": analyse(jv, list(JUDGED)), "answerable": analyse(jv[jans], list(JUDGED))}
    # F1 of the same questions as the judge, so both columns refer to one sample
    pos = {i: k for k, i in enumerate(f1_ids)}
    keep = [pos[i] for i in j_ids if i in pos]
    result["judge"]["f1_on_judged_questions"] = {n: float(f1[keep, names.index(n)].mean()) for n in JUDGED}
    (RESULTS / "old_setup_gap_closed.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    (RESULTS / "old_setup_gap_closed.md").write_text(markdown(result), encoding="utf-8")
    print(markdown(result))


def markdown(r: Dict[str, Any]) -> str:
    f, j = r["f1"], r["judge"]
    L = [f"# Normalized score (gap closed), test split, {r['setup']}", "",
         "No-docs and oracle are the runs of the final evaluation, which gave the generator the current user turn only "
         "(no dialogue history, no abstention decision from G0). The other systems are the old-setup answers of the same "
         "evaluation, so all rows below share one setup. Not comparable with the G2 + abstain(G0) runs of P, E and V1 "
         "(`experiments/results/test/step7/`).", "",
         "gap closed = (system - no-docs) / (oracle - no-docs). 95% interval: paired bootstrap over questions, "
         "10,000 resamples, seed 42, one resample for all systems.",
         f"Token F1 on {f['n_questions']} questions ({f['n_answerable']} answerable; one question is left out because "
         f"the content filter blocked the no-docs answer). Judge (gpt-6-luna, correct 1 / partial 0.5 / incorrect 0) on "
         f"{j['n_questions']} questions ({j['n_answerable']} answerable); two questions are left out there: the blocked no-docs "
         f"answer and one question whose judge call the content filter blocked for oracle, passages, E and E-random. "
         f"All six systems were judged.", ""]
    for part, title in (("all", "All questions"), ("answerable", "Answerable questions only")):
        L += [f"## {title}", "",
              "| System | F1 | Judge | Gap closed F1 [95% CI] | Gap closed judge [95% CI] |",
              "| :--- | :---: | :---: | :---: | :---: |"]
        for n in FILES:
            fm = f[part]["mean"][n] * 100
            jm = f"{j[part]['mean'][n]*100:.1f}" if n in j[part]["mean"] else "-"
            gf = "-" if n in ("nodocs", "oracle") else fmt_gc(f[part]["gap_closed"][n])
            gj = "-" if n in ("nodocs", "oracle") or n not in j[part]["gap_closed"] else fmt_gc(j[part]["gap_closed"][n])
            L.append(f"| {FILES[n][0]} | {fm:.1f} | {jm} | {gf} | {gj} |")
        L += ["", "Paired differences of gap closed (points):", "",
              "| Difference | F1 [95% CI] | Judge [95% CI] |", "| :--- | :---: | :---: |"]
        for d, label in (("e - p", "E - passages"), ("e - erand", "E - E-random")):
            gj = fmt_gc(j[part]["diff"][d]) if d in j[part]["diff"] else "-"
            L.append(f"| {label} | {fmt_gc(f[part]['diff'][d])} | {gj} |")
        L.append("")
    return "\n".join(L)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("command", choices=["cost", "judge", "report"])
    ap.add_argument("--limit", type=int)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--max-ratio", type=float, default=1.5)
    args = ap.parse_args()
    {"cost": cmd_cost, "judge": cmd_judge, "report": cmd_report}[args.command](args)


if __name__ == "__main__":
    main()
