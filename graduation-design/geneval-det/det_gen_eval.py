#!/usr/bin/env python3
"""确定性生成层评测（零 LLM）：断言级语料可溯源判据。

背景
----
教材语料为扫描件 OCR 转写（抽检 40 片，30 片含明显讹字）。因此任何词法判据都
必须先做"噪声底校准"：用教材自身句子的自覆盖度分布确定阈值，低于该分布的断言
才算"比语料对自身更不可溯源"。

指标
----
COV        断言语料覆盖度（最佳单切片 IDF 覆盖）
HR_det     覆盖度 < 噪声底阈值的断言占比
HARD       含"语料全文不存在的专名/⩾2 位数字"的断言占比（阈值无关、OCR 稳健）
CITE       带 [片段N] 的断言占比
NOCITE     引用越界/空引用断言占比（见 README）

用法
----
    python3 det_gen_eval.py --chunks textbook_chunks.csv --gen generations.jsonl \
        --out out/ --label G3p [--scores scores.jsonl --scores-grounded scores_grounded.jsonl]

噪声底校准可单独跑：--calibrate-only
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

_CJK = r"\u4e00-\u9fff\u3400-\u4dbf"
_TOKEN_RE = re.compile(rf"[{_CJK}]+|[A-Za-z][A-Za-z0-9\-_/\.]*|\d+(?:\.\d+)?")
_STRIP_MD = re.compile(r"[*_`#>|]+")
_CITE_RE = re.compile(r"\[片段\s*(\d+)\]")
_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s*")
_SENT_SPLIT = re.compile(r"[。！？；\n]+")


def norm(text: str) -> str:
    return unicodedata.normalize("NFKC", text)


def tokenize(text: str) -> list[str]:
    out: list[str] = []
    for m in _TOKEN_RE.finditer(norm(text).lower()):
        tok = m.group(0)
        if re.fullmatch(rf"[{_CJK}]+", tok):
            if len(tok) == 1:
                out.append(tok)
            else:
                out.extend(tok[i : i + 2] for i in range(len(tok) - 1))
        else:
            out.append(tok)
    return out


class Corpus:
    def __init__(self, chunk_csv: Path) -> None:
        self.docs: list[dict] = []
        self.doc_tokens: list[set[str]] = []
        self.postings: dict[str, list[int]] = defaultdict(list)
        with chunk_csv.open(newline="", encoding="utf-8") as f:
            for row in csv.reader(f):
                if len(row) >= 4 and row[3].strip():
                    self.docs.append({"id": row[0], "title": row[1], "content": row[3]})
        df: Counter[str] = Counter()
        for i, doc in enumerate(self.docs):
            toks = set(tokenize(doc["content"]))
            self.doc_tokens.append(toks)
            df.update(toks)
            for t in toks:
                self.postings[t].append(i)
        n = len(self.docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}
        self.vocab = {t for t in df if re.fullmatch(r"[a-z][a-z0-9\-_/\.]*|\d{2,}", t)}
        self.vocab_index: dict[str, set[str]] = defaultdict(set)
        for t in self.vocab:
            self.vocab_index[t[:1]].add(t)

    def coverage(
        self,
        text: str,
        exclude: int | None = None,
        max_cand: int = 2000,
        skip_verbatim: bool = False,
    ) -> tuple[float, str]:
        toks = {t for t in tokenize(text) if t in self.idf}
        if not toks:
            return 0.0, ""
        total = sum(self.idf[t] for t in toks)
        rare = sorted(toks, key=lambda t: len(self.postings.get(t, ())))[:4]
        cand: set[int] = set()
        for t in rare:
            cand.update(self.postings.get(t, ()))
            if len(cand) >= max_cand:
                break
        if exclude is not None:
            cand.discard(exclude)
        if skip_verbatim:
            probe = text.strip()
            cand = {i for i in cand if probe not in self.docs[i]["content"]}
        if len(cand) > max_cand:
            cand = set(sorted(cand)[:max_cand])
        best, best_id = 0.0, ""
        for i in cand:
            inter = toks & self.doc_tokens[i]
            if not inter:
                continue
            cov = sum(self.idf[t] for t in inter) / total
            if cov > best:
                best, best_id = cov, self.docs[i]["id"]
        return best, best_id


def split_claims(answer: str) -> list[dict]:
    """切断言。约定：句末标点之后的 [片段N] 归属上一句（本项目生成风格）。"""
    claims: list[dict] = []
    heading = ""
    pending: list[int] = []
    for raw_line in norm(answer).splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if _HEADING_RE.match(raw_line) or (
            line.startswith("**") and line.endswith("**") and len(line) < 40
        ):
            heading = _STRIP_MD.sub("", line).strip()
            continue
        for piece in _SENT_SPLIT.split(line):
            piece = piece.strip()
            if not piece:
                continue
            cites = [int(x) for x in _CITE_RE.findall(piece)]
            text = _CITE_RE.sub("", _STRIP_MD.sub("", piece)).strip()
            if len(text) < 12:
                # 纯标记片段：挂到上一句
                if cites and claims:
                    claims[-1]["cites"].extend(cites)
                continue
            # 行首标记归上一句（生成端风格：句号后标注）
            if cites and claims and not claims[-1]["cites"]:
                claims[-1]["cites"].extend(cites)
                cites = []
            claims.append({"heading": heading, "text": text, "cites": cites})
    return claims


_LATEX = re.compile(r"\$[^$]*\$|\\[A-Za-z]+")
_ACRONYM = re.compile(r"\b[A-Z][A-Za-z0-9]*[A-Z][A-Za-z0-9]*\b")
_NUM3 = re.compile(r"\b\d{3,}\b")


def hard_terms(text: str) -> list[str]:
    """硬证据词：大写专名（≥2 位大写字母）与 ≥3 位数字。

    先去 LaTeX/公式残留，避免 \\mathrm、\\times 之类被当成专名。
    """
    clean = _LATEX.sub(" ", norm(text))
    out: list[str] = []
    for m in _ACRONYM.finditer(clean):
        tok = m.group(0)
        if 2 <= len(tok) <= 12:
            out.append(tok.lower())
    out.extend(_NUM3.findall(clean))
    return out


def fuzzy_in_vocab(term: str, index: dict[str, set[str]]) -> bool:
    """编辑距离 ≤1 的容错：抵消 OCR 讹字（ipv6/lpv6）与拼写变体。"""
    if not term:
        return False
    pool = index.get(term[:1], set())
    for t in pool:
        if len(t) == len(term):
            if term in pool:
                return True
            if sum(1 for a, b in zip(t, term) if a != b) <= 1:
                return True
        elif abs(len(t) - len(term)) == 1:
            short, long = (t, term) if len(t) < len(term) else (term, t)
            if any(long[:i] + long[i + 1 :] == short for i in range(len(long))):
                return True
    return False


def calibrate(corpus: Corpus, sample: int = 400, seed: int = 20261206) -> dict:
    """噪声底：教材句子对教材自身的覆盖度分布（排除自身切片）。"""
    rnd = random.Random(seed)
    idxs = rnd.sample(range(len(corpus.docs)), min(sample, len(corpus.docs)))
    covs: list[float] = []
    for i in idxs:
        content = corpus.docs[i]["content"]
        for sent in _SENT_SPLIT.split(content):
            sent = sent.strip()
            if len(sent) < 20:
                continue
            cov, _ = corpus.coverage(sent, exclude=i, skip_verbatim=True)
            covs.append(cov)
    covs.sort()
    n = len(covs)
    q = lambda p: round(covs[min(n - 1, int(p * n))], 4) if covs else 0.0
    return {
        "n_sentences": n,
        "p10": q(0.10),
        "p25": q(0.25),
        "p50": q(0.50),
        "p75": q(0.75),
        "p90": q(0.90),
        "mean": round(sum(covs) / n, 4) if covs else 0.0,
    }


def evaluate(corpus: Corpus, gen_path: Path, threshold: float) -> tuple[list[dict], list[dict]]:
    rows, detail = [], []
    with gen_path.open(encoding="utf-8") as f:
        for line in f:
            g = json.loads(line)
            claims = split_claims(g.get("answer") or "")
            if not claims:
                continue
            n = len(claims)
            n_cited = n_unsup = n_hard = 0
            covs: list[float] = []
            flagged: list[dict] = []
            for c in claims:
                cov, cid = corpus.coverage(c["text"])
                covs.append(cov)
                miss = [
                    t for t in hard_terms(c["text"]) if not fuzzy_in_vocab(t, corpus.vocab_index)
                ]
                if c["cites"]:
                    n_cited += 1
                if cov < threshold:
                    n_unsup += 1
                if miss:
                    n_hard += 1
                if cov < threshold or miss:
                    flagged.append(
                        {
                            "heading": c["heading"],
                            "text": c["text"][:200],
                            "cites": c["cites"],
                            "cov": round(cov, 3),
                            "best_chunk": cid,
                            "missing_terms": miss[:8],
                        }
                    )
            rows.append(
                {
                    "system": g.get("system"),
                    "id": g.get("id"),
                    "subset": g.get("subset"),
                    "n_claims": n,
                    "CITE": round(n_cited / n, 4),
                    "cov_mean": round(sum(covs) / n, 4),
                    "cov_median": round(sorted(covs)[n // 2], 4),
                    "HR_det": round(n_unsup / n, 4),
                    "HARD": round(n_hard / n, 4),
                }
            )
            detail.append(
                {
                    "system": g.get("system"),
                    "id": g.get("id"),
                    "subset": g.get("subset"),
                    "n_claims": n,
                    "n_unsupported": n_unsup,
                    "n_hard": n_hard,
                    "flagged": flagged,
                }
            )
    return rows, detail


def mean(xs):
    return sum(xs) / len(xs) if xs else 0.0


def ranks(xs):
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    r = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            r[order[k]] = avg
        i = j + 1
    return r


def spearman(a, b):
    if len(a) < 3:
        return None
    ra, rb = ranks(a), ranks(b)
    ma, mb = mean(ra), mean(rb)
    num = sum((x - ma) * (y - mb) for x, y in zip(ra, rb))
    den = math.sqrt(sum((x - ma) ** 2 for x in ra) * sum((y - mb) ** 2 for y in rb))
    return round(num / den, 4) if den else None


def load_scores(path: Path | None) -> dict[str, float]:
    if not path or not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return {json.loads(l)["id"]: float(json.loads(l)["HR"]) for l in f}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--chunks", required=True)
    ap.add_argument("--gen")
    ap.add_argument("--scores")
    ap.add_argument("--scores-grounded")
    ap.add_argument("--out", required=True)
    ap.add_argument("--label", default="")
    ap.add_argument("--threshold", type=float, default=None, help="缺省用噪声底 p25")
    ap.add_argument("--calibrate-only", action="store_true")
    args = ap.parse_args()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    corpus = Corpus(Path(args.chunks))
    cal = calibrate(corpus)
    (out / "noise_floor.json").write_text(
        json.dumps(cal, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print("noise_floor:", json.dumps(cal, ensure_ascii=False))
    if args.calibrate_only:
        return

    threshold = args.threshold if args.threshold is not None else cal["p25"]
    rows, detail = evaluate(corpus, Path(args.gen), threshold)
    label = args.label or rows[0]["system"]

    with (out / f"hr_det_{label}.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    with (out / f"claims_{label}.jsonl").open("w", encoding="utf-8") as f:
        for d in detail:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")

    judge = load_scores(Path(args.scores) if args.scores else None)
    grounded = load_scores(Path(args.scores_grounded) if args.scores_grounded else None)
    ids = [r["id"] for r in rows]
    summary = {
        "label": label,
        "n_items": len(rows),
        "n_claims": sum(r["n_claims"] for r in rows),
        "noise_floor_threshold": threshold,
        "HR_det": round(mean([r["HR_det"] for r in rows]), 4),
        "HARD": round(mean([r["HARD"] for r in rows]), 4),
        "CITE": round(mean([r["CITE"] for r in rows]), 4),
        "cov_mean": round(mean([r["cov_mean"] for r in rows]), 4),
        "corr_vs_judge_HR": spearman([r["HR_det"] for r in rows], [judge.get(i, 0.0) for i in ids])
        if judge
        else None,
        "corr_vs_grounded_HR": spearman(
            [r["HR_det"] for r in rows], [grounded.get(i, 0.0) for i in ids]
        )
        if grounded
        else None,
        "by_subset": {},
    }
    for s in sorted({r["subset"] for r in rows}):
        sub = [r for r in rows if r["subset"] == s]
        summary["by_subset"][s] = {
            "n": len(sub),
            "HR_det": round(mean([r["HR_det"] for r in sub]), 4),
            "HARD": round(mean([r["HARD"] for r in sub]), 4),
            "CITE": round(mean([r["CITE"] for r in sub]), 4),
            "cov_mean": round(mean([r["cov_mean"] for r in sub]), 4),
        }
    (out / f"summary_{label}.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
