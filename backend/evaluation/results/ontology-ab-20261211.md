# Ontology A/B 2026-12-11

- Generated at: 2026-12-11T07:20:22.121030+00:00
- Mode order: off, scaffold, contrast, full
- top_k=5, temperature=0.0

## Group-Pub

- Course: 计算机网络（第8版） (64dbadcb-f45a-41f7-9af5-2308bb1da3f7)
- Engine: netqa_v2_ed8; public: True
- Ontology profile: netqa_readonly
- Documents: 8; chunks: 7496
- doc_set_hash: 1c25cbf634a09b202f1646c7674d0f9878238eca2913d9c1e1259857eb3b90fd (netqa_v2_ed8 embedded non-duplicate chunks)
- Question set: /Users/wweiqi/Desktop/update plan/Study-copilot/backend/evaluation/datasets/ontology_pub_40.jsonl (40 questions)
- Question set SHA-256: a8b619452ee8e0fa639ab428af56ef9659acf9423e0b13d06172b92cf7eb2286

### Overall metrics

| Mode | hit@1 | hit@5 | Recall@5 | MRR@5 | Context Hit | Context Recall | Context MRR | Concept Coverage@5 | Context Concept Coverage | avg_ctx_chunks | avg_ctx_tokens | scaffold_hit_rate | coverage | ontology_p95_ms | total_p95_ms | scaffold_gain_hit@k |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| off | 0.1500 | 0.3750 | 0.1121 | 0.2254 | 0.3750 | 0.1121 | 0.2254 | 0.7112 | 0.7112 | 5.0000 | 518.7500 | 0.0000 | 0.0000 | 0.0000 | 364.8600 | n/a |
| scaffold | 0.1500 | 0.3750 | 0.1121 | 0.2254 | 0.4500 | 0.1400 | 0.2373 | 0.7112 | 0.7267 | 7.2000 | 745.2700 | 0.5000 | 0.6581 | 21.4200 | 374.7600 | 0.0000 |
| contrast | 0.1500 | 0.3750 | 0.1121 | 0.2254 | 0.4500 | 0.1450 | 0.2367 | 0.7112 | 0.7508 | 6.3000 | 658.6700 | 0.0000 | 0.6581 | 12.6700 | 328.7500 | n/a |
| full | 0.1500 | 0.3750 | 0.1121 | 0.2254 | 0.5250 | 0.1729 | 0.2470 | 0.7112 | 0.7621 | 8.5000 | 885.2000 | 0.5000 | 0.6581 | 27.2200 | 326.8800 | n/a |

### Delta vs off

| Mode | Δhit@1 | Δhit@5 | ΔRecall@5 | ΔMRR@5 | Δcontext_hit@5 | Δcontext_Recall@5 | Δcontext_MRR@5 | Δontology_p95_ms | Δtotal_p95_ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| off | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| scaffold | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0750 | 0.0279 | 0.0119 | 21.4200 | 9.9000 |
| contrast | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0750 | 0.0329 | 0.0113 | 12.6700 | -36.1100 |
| full | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.1500 | 0.0608 | 0.0216 | 27.2200 | -37.9800 |

### Hybrid Top-10 budget control (off mode)

| Control | Hit@10 | Recall@10 | MRR@10 | Concept Coverage@10 | Avg tokens |
|---|---:|---:|---:|---:|---:|
| Hybrid Top-10 | 0.4250 | 0.1350 | 0.2307 | 0.7758 | 1032.1700 |

Compare each enriched mode against both off@5 and Hybrid Top-10. Top-10 is a slice-count control, not an equal-token guarantee; inspect avg_context_tokens.


### Subset metrics — off

| Subset | n | hit@1 | hit@5 | Recall@5 | MRR@5 | context_Recall@5 | context_MRR@5 | pair@5 | pair@context | scaffold_hit_rate | ontology_p95_ms | total_p95_ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B | 10 | 0.1000 | 0.5000 | 0.1200 | 0.2233 | 0.1200 | 0.2233 | n/a | n/a | 0.0000 | 0.0000 | 416.7600 |
| C | 10 | 0.1000 | 0.3000 | 0.1333 | 0.1583 | 0.1333 | 0.1583 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 364.8600 |
| D | 10 | 0.1000 | 0.2000 | 0.0450 | 0.1200 | 0.0450 | 0.1200 | n/a | n/a | 0.0000 | 0.0000 | 309.1300 |
| B+D | 20 | 0.1000 | 0.3500 | 0.0825 | 0.1717 | 0.0825 | 0.1717 | n/a | n/a | 0.0000 | 0.0000 | 309.1300 |

### Subset metrics — scaffold

| Subset | n | hit@1 | hit@5 | Recall@5 | MRR@5 | context_Recall@5 | context_MRR@5 | pair@5 | pair@context | scaffold_hit_rate | ontology_p95_ms | total_p95_ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B | 10 | 0.1000 | 0.5000 | 0.1200 | 0.2233 | 0.2067 | 0.2567 | n/a | n/a | 0.4000 | 18.8900 | 374.7600 |
| C | 10 | 0.1000 | 0.3000 | 0.1333 | 0.1583 | 0.1333 | 0.1583 | 0.0000 | 0.0000 | 0.5000 | 19.2900 | 300.1400 |
| D | 10 | 0.1000 | 0.2000 | 0.0450 | 0.1200 | 0.0700 | 0.1343 | n/a | n/a | 0.7000 | 21.7900 | 381.7000 |
| B+D | 20 | 0.1000 | 0.3500 | 0.0825 | 0.1717 | 0.1383 | 0.1955 | n/a | n/a | 0.5500 | 21.4200 | 374.7600 |

### Subset metrics — contrast

| Subset | n | hit@1 | hit@5 | Recall@5 | MRR@5 | context_Recall@5 | context_MRR@5 | pair@5 | pair@context | scaffold_hit_rate | ontology_p95_ms | total_p95_ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B | 10 | 0.1000 | 0.5000 | 0.1200 | 0.2233 | 0.1567 | 0.2400 | n/a | n/a | 0.0000 | 8.2000 | 781.2900 |
| C | 10 | 0.1000 | 0.3000 | 0.1333 | 0.1583 | 0.1833 | 0.1726 | 0.0000 | 0.0000 | 0.0000 | 12.6700 | 295.5200 |
| D | 10 | 0.1000 | 0.2000 | 0.0450 | 0.1200 | 0.0900 | 0.1343 | n/a | n/a | 0.0000 | 14.8500 | 328.3800 |
| B+D | 20 | 0.1000 | 0.3500 | 0.0825 | 0.1717 | 0.1233 | 0.1871 | n/a | n/a | 0.0000 | 10.5000 | 385.1100 |

### Subset metrics — full

| Subset | n | hit@1 | hit@5 | Recall@5 | MRR@5 | context_Recall@5 | context_MRR@5 | pair@5 | pair@context | scaffold_hit_rate | ontology_p95_ms | total_p95_ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B | 10 | 0.1000 | 0.5000 | 0.1200 | 0.2233 | 0.2433 | 0.2733 | n/a | n/a | 0.4000 | 25.1500 | 399.6800 |
| C | 10 | 0.1000 | 0.3000 | 0.1333 | 0.1583 | 0.1833 | 0.1726 | 0.0000 | 0.0000 | 0.5000 | 20.5100 | 303.3800 |
| D | 10 | 0.1000 | 0.2000 | 0.0450 | 0.1200 | 0.1150 | 0.1420 | n/a | n/a | 0.7000 | 29.8200 | 326.8800 |
| B+D | 20 | 0.1000 | 0.3500 | 0.0825 | 0.1717 | 0.1792 | 0.2077 | n/a | n/a | 0.5500 | 27.2200 | 326.8800 |

## Group-Std

- Course: 计算机网络（第8版）· 标准课本体验真 (0acef422-7854-4917-9a21-96695002d8af)
- Engine: standard; public: False
- Ontology profile: product_course
- Documents: 9; chunks: 1575
- doc_set_hash: 2db4bd1de637a03730e8ca8039a6a3e211dee7e7f8fdcd2f52bd0ac90047e209 (product ready leaf chunks)
- Question set: /Users/wweiqi/Desktop/update plan/Study-copilot/backend/evaluation/datasets/ontology_std_20.jsonl (20 questions)
- Question set SHA-256: b4237d5af0abef6c6f70fe0bc5d595b1da2ad7e6c8a2ab15179613b9e733bacb

### Overall metrics

| Mode | hit@1 | hit@5 | Recall@5 | MRR@5 | Context Hit | Context Recall | Context MRR | Concept Coverage@5 | Context Concept Coverage | avg_ctx_chunks | avg_ctx_tokens | scaffold_hit_rate | coverage | ontology_p95_ms | total_p95_ms | scaffold_gain_hit@k |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| off | 0.1500 | 0.5000 | 0.1967 | 0.2767 | 0.5000 | 0.1967 | 0.2767 | 0.6442 | 0.6442 | 5.0000 | 589.3500 | 0.0000 | 0.0000 | 0.0000 | 3.3500 | n/a |
| scaffold | 0.1500 | 0.5000 | 0.1967 | 0.2767 | 0.5500 | 0.2050 | 0.2850 | 0.6442 | 0.6650 | 7.2500 | 919.3500 | 0.4000 | 0.6056 | 10.2700 | 12.6500 | 0.0000 |
| contrast | 0.1500 | 0.5000 | 0.1967 | 0.2767 | 0.5000 | 0.1967 | 0.2767 | 0.6442 | 0.6442 | 5.0000 | 589.3500 | 0.0000 | 0.6056 | 2.2300 | 4.6200 | n/a |
| full | 0.1500 | 0.5000 | 0.1967 | 0.2767 | 0.5500 | 0.2050 | 0.2850 | 0.6442 | 0.6650 | 7.2500 | 919.3500 | 0.4000 | 0.6056 | 8.0000 | 10.1300 | n/a |

### Delta vs off

| Mode | Δhit@1 | Δhit@5 | ΔRecall@5 | ΔMRR@5 | Δcontext_hit@5 | Δcontext_Recall@5 | Δcontext_MRR@5 | Δontology_p95_ms | Δtotal_p95_ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| off | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| scaffold | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0500 | 0.0083 | 0.0083 | 10.2700 | 9.3000 |
| contrast | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 2.2300 | 1.2700 |
| full | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 0.0500 | 0.0083 | 0.0083 | 8.0000 | 6.7800 |

### Hybrid Top-10 budget control (off mode)

| Control | Hit@10 | Recall@10 | MRR@10 | Concept Coverage@10 | Avg tokens |
|---|---:|---:|---:|---:|---:|
| Hybrid Top-10 | 0.6500 | 0.3092 | 0.3017 | 0.8108 | 1199.7000 |

Compare each enriched mode against both off@5 and Hybrid Top-10. Top-10 is a slice-count control, not an equal-token guarantee; inspect avg_context_tokens.


### Subset metrics — off

| Subset | n | hit@1 | hit@5 | Recall@5 | MRR@5 | context_Recall@5 | context_MRR@5 | pair@5 | pair@context | scaffold_hit_rate | ontology_p95_ms | total_p95_ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B | 5 | 0.4000 | 0.8000 | 0.2133 | 0.5167 | 0.2133 | 0.5167 | n/a | n/a | 0.0000 | 0.0000 | 3.3500 |
| C | 5 | 0.0000 | 0.4000 | 0.2000 | 0.1400 | 0.2000 | 0.1400 | 0.0000 | 0.0000 | 0.0000 | 0.0000 | 2.8600 |
| D | 5 | 0.0000 | 0.4000 | 0.0900 | 0.1500 | 0.0900 | 0.1500 | n/a | n/a | 0.0000 | 0.0000 | 2.8600 |
| B+D | 10 | 0.2000 | 0.6000 | 0.1517 | 0.3333 | 0.1517 | 0.3333 | n/a | n/a | 0.0000 | 0.0000 | 3.3500 |

### Subset metrics — scaffold

| Subset | n | hit@1 | hit@5 | Recall@5 | MRR@5 | context_Recall@5 | context_MRR@5 | pair@5 | pair@context | scaffold_hit_rate | ontology_p95_ms | total_p95_ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B | 5 | 0.4000 | 0.8000 | 0.2133 | 0.5167 | 0.2467 | 0.5500 | n/a | n/a | 0.4000 | 10.2700 | 12.6500 |
| C | 5 | 0.0000 | 0.4000 | 0.2000 | 0.1400 | 0.2000 | 0.1400 | 0.0000 | 0.0000 | 0.4000 | 7.1000 | 9.6200 |
| D | 5 | 0.0000 | 0.4000 | 0.0900 | 0.1500 | 0.0900 | 0.1500 | n/a | n/a | 0.8000 | 9.4500 | 11.7000 |
| B+D | 10 | 0.2000 | 0.6000 | 0.1517 | 0.3333 | 0.1683 | 0.3500 | n/a | n/a | 0.6000 | 10.2700 | 12.6500 |

### Subset metrics — contrast

| Subset | n | hit@1 | hit@5 | Recall@5 | MRR@5 | context_Recall@5 | context_MRR@5 | pair@5 | pair@context | scaffold_hit_rate | ontology_p95_ms | total_p95_ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B | 5 | 0.4000 | 0.8000 | 0.2133 | 0.5167 | 0.2133 | 0.5167 | n/a | n/a | 0.0000 | 3.3800 | 6.1600 |
| C | 5 | 0.0000 | 0.4000 | 0.2000 | 0.1400 | 0.2000 | 0.1400 | 0.0000 | 0.0000 | 0.0000 | 1.7300 | 4.3400 |
| D | 5 | 0.0000 | 0.4000 | 0.0900 | 0.1500 | 0.0900 | 0.1500 | n/a | n/a | 0.0000 | 1.4400 | 3.7100 |
| B+D | 10 | 0.2000 | 0.6000 | 0.1517 | 0.3333 | 0.1517 | 0.3333 | n/a | n/a | 0.0000 | 3.3800 | 6.1600 |

### Subset metrics — full

| Subset | n | hit@1 | hit@5 | Recall@5 | MRR@5 | context_Recall@5 | context_MRR@5 | pair@5 | pair@context | scaffold_hit_rate | ontology_p95_ms | total_p95_ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| B | 5 | 0.4000 | 0.8000 | 0.2133 | 0.5167 | 0.2467 | 0.5500 | n/a | n/a | 0.4000 | 7.4400 | 9.3900 |
| C | 5 | 0.0000 | 0.4000 | 0.2000 | 0.1400 | 0.2000 | 0.1400 | 0.0000 | 0.0000 | 0.4000 | 7.4400 | 9.2600 |
| D | 5 | 0.0000 | 0.4000 | 0.0900 | 0.1500 | 0.0900 | 0.1500 | n/a | n/a | 0.8000 | 9.3200 | 11.9000 |
| B+D | 10 | 0.2000 | 0.6000 | 0.1517 | 0.3333 | 0.1683 | 0.3500 | n/a | n/a | 0.6000 | 9.3200 | 11.9000 |
