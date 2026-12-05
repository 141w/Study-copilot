#!/usr/bin/env bash
# 生成层确定性评测 · 一键复算
# 只读：从 PostgreSQL 导出语料与本体 → 跑三条判据 → 出三方对照
set -euo pipefail

DB=${DB:-study_copilot}
PGUSER=${PGUSER:-wweiqi}
WORK=${WORK:-/tmp/geneval_det}
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GEN="$HERE/../netqa_corpus/_derived/netqa_gen_eval_v1"
OUT="$HERE/out"

mkdir -p "$WORK" "$OUT"

echo "[1/5] 导出语料与本体"
psql -h 127.0.0.1 -U "$PGUSER" -d "$DB" -c "COPY (SELECT c.id, c.unit_title, c.section_path, c.content FROM exp_netqa_chunks c JOIN exp_netqa_documents d ON d.id = c.document_id WHERE d.source_type = 'textbook' AND d.corpus_version = 'netqa_v2_ed8') TO STDOUT WITH (FORMAT csv)" > "$WORK/textbook_chunks.csv"
psql -h 127.0.0.1 -U "$PGUSER" -d "$DB" -c "COPY (SELECT id, name, aliases, status FROM exp_netqa_concepts) TO STDOUT WITH (FORMAT csv)" > "$WORK/concepts.csv"
psql -h 127.0.0.1 -U "$PGUSER" -d "$DB" -c "COPY (SELECT source_id, target_id, relation_type, status FROM exp_netqa_relations) TO STDOUT WITH (FORMAT csv)" > "$WORK/relations.csv"

for S in G0p G3p; do
  case "$S" in
    G0p) D="full_v3_g0p" ;;
    G3p) D="full_v3_g3p" ;;
    *) echo "unknown system: $S" >&2; exit 1 ;;
  esac
  echo "[2/5] $S · 确定性 HR（含噪声底校准）"
  python3 "$HERE/det_gen_eval.py" --chunks "$WORK/textbook_chunks.csv" \
    --gen "$GEN/$D/generations.jsonl" --scores "$GEN/$D/scores.jsonl" \
    --scores-grounded "$GEN/$D/scores_grounded.jsonl" --out "$OUT" --label "$S"

  echo "[3/5] $S · 确定性 SC"
  python3 "$HERE/det_prereq.py" --concepts "$WORK/concepts.csv" --relations "$WORK/relations.csv" \
    --gen "$GEN/$D/generations.jsonl" --out "$OUT" --label "$S"
done

echo "[4/5] 三方对照"
python3 "$HERE/compare.py" --det-dir "$OUT" --gen-dir "$GEN" --out "$OUT"

echo "[5/5] 完成：$OUT/compare.md"
