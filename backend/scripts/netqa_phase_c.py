"""Phase C 一键编排 CLI（v1 基线留证 → 第8版五源入库 → v1 零漂移复核 → v2 评测）。

真实子进程编排；纯规划/比对逻辑在 app.experimental.netqa.phase_c。

用法：
  python scripts/netqa_phase_c.py --dry-run                  # 只打印计划与命令
  python scripts/netqa_phase_c.py                            # 真跑（写库！需 DB 就绪）
  python scripts/netqa_phase_c.py --skip-baseline            # 已有基线留证时跳过
  python scripts/netqa_phase_c.py --with-gen-eval --user u1  # 附带 G0–G3 生成层评测
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

_BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(_BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(_BACKEND_ROOT))

from app.experimental.netqa import ed8_ingest_config, phase_c  # noqa: E402

_REPO_ROOT = _BACKEND_ROOT.parent
ARTIFACT_DIR = Path(os.getenv("NETQA_ARTIFACT_DIR") or (_REPO_ROOT / "graduation-design" / "netqa_corpus" / "_derived"))
CORPUS_ROOT = _REPO_ROOT / "graduation-design" / "netqa_corpus"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def _run(cmd: list[str], timeout: int, artifact_dir: Path | None = None) -> dict:
    print("[run]", " ".join(cmd))
    t0 = time.monotonic()
    env = {**os.environ, "NETQA_ARTIFACT_DIR": str(artifact_dir or ARTIFACT_DIR)}
    try:
        p = subprocess.run(cmd, cwd=str(_BACKEND_ROOT), capture_output=True, text=True, timeout=timeout, env=env)
    except subprocess.TimeoutExpired as exc:
        return {"ok": False, "error": f"timeout after {timeout}s", "elapsed": round(time.monotonic() - t0, 2), "stderr": str(exc)[:500]}
    dur = round(time.monotonic() - t0, 2)
    if p.returncode != 0:
        print("[fail]", (p.stderr or p.stdout or "")[-800:])
        return {"ok": False, "error": f"exit {p.returncode}", "elapsed": dur, "stderr": (p.stderr or "")[-800:]}
    print("[ok]", dur, "s")
    return {"ok": True, "elapsed": dur, "stdout_tail": (p.stdout or "")[-400:]}


def _stage_files(files: list[str]) -> tuple[Path, tempfile.TemporaryDirectory]:
    td = tempfile.TemporaryDirectory(prefix="phase_c_stage_")
    d = Path(td.name)
    for f in files:
        src = Path(f)
        os.symlink(str(src), str(d / src.name))
    return d, td


def main() -> int:
    ap = argparse.ArgumentParser(description="Phase C 一键编排")
    ap.add_argument("--corpus-root", default=str(CORPUS_ROOT))
    ap.add_argument("--out", default=str(ARTIFACT_DIR / "phase_c"))
    ap.add_argument("--page-offset", type=int, default=ed8_ingest_config.DEFAULT_PAGE_OFFSET)
    ap.add_argument("--skip-baseline", action="store_true")
    ap.add_argument("--skip-ingest", action="store_true")
    ap.add_argument("--skip-v2-eval", action="store_true")
    ap.add_argument("--with-gen-eval", action="store_true")
    ap.add_argument("--user", default=None)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--strict", action="store_true", help="任一入库源缺失即失败")
    ap.add_argument("--no-exact-eval", action="store_true", help="关闭确定性精确检索（默认开启，v1 零漂移门禁需开启）")
    ap.add_argument("--python", default=sys.executable)
    ap.add_argument("--timeout", type=int, default=3600)
    args = ap.parse_args()
    exact = not args.no_exact_eval

    corpus_root = Path(args.corpus_root)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    py = args.python
    jobs = phase_c.build_ingest_jobs(corpus_root, args.page_offset)

    if args.dry_run:
        print("=== Phase C 计划 ===")
        for s in phase_c.phase_c_steps(corpus_root, args.page_offset, args.with_gen_eval):
            print(" ", s)
        print("=== 计划命令 ===")
        print("[baseline]", py, "scripts/netqa_eval.py --corpus-version", phase_c.V1_VERSIONS, "--exact-search" if exact else "")
        for j in jobs:
            cmd = [py, "scripts/netqa_ingest.py", "--corpus", j["corpus"] or "<stage: " + ", ".join(Path(x).name for x in j["files"]) + ">",
                   "--out", f"{out}/netqa_ingest_{j['key']}", "--version", phase_c.V2_VERSION, "--write-db",
                   "--source-type", j["source_type"], "--no-ocr"]
            if j["use_ed8_profile"]:
                cmd += ["--profile", "ed8", "--page-offset", str(j["page_offset"])]
            if j["qa_isolation"]:
                cmd += ["--qa-isolation"]
            tag = "" if j["available"] else "  (缺失->跳过)"
            print("[ingest]", " ".join(cmd), tag)
        print("[post-v1 ]", py, "scripts/netqa_eval.py --corpus-version", phase_c.V1_VERSIONS, "--exact-search" if exact else "", "(zero-drift check)")
        print("[v2-eval ]", py, "scripts/netqa_eval.py --corpus-version", phase_c.V2_VERSION, "--exact-search" if exact else "")
        if args.with_gen_eval:
            print("[gen-eval]", py, "scripts/netqa_gen_eval.py --corpus-version", phase_c.V2_VERSION, "--user", args.user or "<账号>")
        return 0

    manifest: dict = {"started_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "corpus_root": str(corpus_root),
                      "page_offset": args.page_offset, "jobs": [], "steps": {}, "drift": None, "status": "ok"}
    # 评测产物写独立目录，绝不覆盖 canonical 的 netqa_eval_v1/results.json（13 号基线）
    eval_work = out / "eval_work"
    eval_dir = phase_c.prepare_eval_workdir(eval_work, ARTIFACT_DIR / "netqa_eval_v1" / "questions.jsonl")
    eval_results = eval_dir / "results.json"
    baseline_path = out / "v1_baseline_results.json"

    try:
        # 1) v1 基线留证
        if not args.skip_baseline:
            r = _run([py, "scripts/netqa_eval.py", "--corpus-version", phase_c.V1_VERSIONS, *(["--exact-search"] if exact else [])], args.timeout, artifact_dir=eval_work)
            manifest["steps"]["baseline"] = r
            if not r["ok"]:
                raise SystemExit("基线留证失败")
            cached = _read_json(eval_results)
            if cached is not None:
                baseline_path.write_text(json.dumps(cached, ensure_ascii=False, indent=2), encoding="utf-8")
                manifest["steps"]["baseline"]["sha256"] = _sha256(baseline_path)
        baseline = _read_json(baseline_path)

        # 2) 五源入库
        if not args.skip_ingest:
            missing = [j for j in jobs if not j["available"]]
            if missing:
                print("[warn] 缺失源：", ", ".join(j['label'] for j in missing))
                if args.strict:
                    raise SystemExit("严格模式：存在缺失入库源 " + ", ".join(j['label'] for j in missing))
            for j in jobs:
                rec = {"key": j["key"], "label": j["label"], "available": j["available"]}
                if not j["available"]:
                    rec["status"] = "missing_skipped"
                    manifest["jobs"].append(rec)
                    continue
                staged = None
                try:
                    if j["files"]:
                        corpus, staged = _stage_files(j["files"])
                    else:
                        corpus = Path(j["corpus"])
                    cmd = [py, "scripts/netqa_ingest.py", "--corpus", str(corpus),
                           "--out", f"{out}/netqa_ingest_{j['key']}", "--version", phase_c.V2_VERSION,
                           "--write-db", "--source-type", j["source_type"], "--no-ocr"]
                    if j["use_ed8_profile"]:
                        cmd += ["--profile", "ed8", "--page-offset", str(j["page_offset"])]
                    if j["qa_isolation"]:
                        cmd += ["--qa-isolation"]
                    r = _run(cmd, args.timeout)
                    rec["status"] = "ok" if r["ok"] else "failed"
                    rec["run"] = r
                    stats = _read_json(Path(f"{out}/netqa_ingest_{j['key']}") / "stats.json")
                    if stats:
                        rec["stats"] = {k: stats.get(k) for k in ("files", "units", "chunks", "corpus_version")}
                finally:
                    if staged is not None:
                        staged.cleanup()
                manifest["jobs"].append(rec)
                if rec["status"] == "failed":
                    raise SystemExit(f"入库失败：{j['label']}")

        # 3) v1 零漂移复核
        if baseline is not None:
            r = _run([py, "scripts/netqa_eval.py", "--corpus-version", phase_c.V1_VERSIONS, *(["--exact-search"] if exact else [])], args.timeout, artifact_dir=eval_work)
            manifest["steps"]["post_v1"] = r
            current = _read_json(eval_results)
            diffs = phase_c.diff_metric_results(baseline, current or {})
            manifest["drift"] = {"zero_drift": len(diffs) == 0, "diffs": diffs[:20]}
            if diffs:
                manifest["status"] = "drift_detected"
                if current is not None:
                    (out / "drift_current_results.json").write_text(json.dumps(current, ensure_ascii=False, indent=2), encoding="utf-8")
                print("[DRIFT]", diffs[:5])
                (out / "phase_c_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
                raise SystemExit("v1 基线出现漂移，终止")
            print("[ok] v1 零漂移")

        # 4) v2 评测
        if not args.skip_v2_eval:
            r = _run([py, "scripts/netqa_eval.py", "--corpus-version", phase_c.V2_VERSION, *(["--exact-search"] if exact else [])], args.timeout, artifact_dir=eval_work)
            manifest["steps"]["v2_eval"] = r
            cur = _read_json(eval_results)
            if cur is not None:
                (out / "v2_results.json").write_text(json.dumps(cur, ensure_ascii=False, indent=2), encoding="utf-8")

        # 5) 生成层评测（可选，需模型账号）
        if args.with_gen_eval:
            if not args.user:
                print("[warn] --with-gen-eval 需 --user，跳过")
            else:
                r = _run([py, "scripts/netqa_gen_eval.py", "--corpus-version", phase_c.V2_VERSION,
                          "--user", args.user, "--out", f"{out}/gen_eval"], args.timeout)
                manifest["steps"]["gen_eval"] = r
                if not r["ok"]:
                    manifest["status"] = "gen_eval_failed"
    finally:
        manifest["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
        (out / "phase_c_manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=== Phase C 完成 ===")
    print("status:", manifest["status"], "| drift:", manifest["drift"])
    print("manifest:", out / "phase_c_manifest.json")
    return 0 if manifest["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
