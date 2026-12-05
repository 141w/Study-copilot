# 三方对照（确定性判据 / Judge v2 / grounded 复评）

## 均值

| 指标 | G0′ | G3+ |
|---|---:|---:|
| SC_det | 0.202 | 0.6018 |
| SC_pre | 0.5238 | 0.9683 |
| ORDER | 0.0714 | 0.5137 |
| HR_det | 0.1498 | 0.2137 |
| HARD | 0.0085 | 0.0072 |
| CITE | 0.0 | 0.1236 |
| cov_mean | 0.3262 | 0.318 |
| judge_KR | 0.885 | 0.73 |
| judge_SC | 0.845 | 0.955 |
| judge_CA | 0.995 | 0.955 |
| judge_HR | 0.06 | 0.24 |
| grounded_KR | 0.95 | 0.805 |
| grounded_SC | 0.81 | 0.975 |
| grounded_CA | 1.0 | 0.92 |
| grounded_HR | 0.035 | 0.06 |

## 配对差异（G3+ − G0′）

| 指标 | n | 均值差 | 95% CI | 更优/更差 |
|---|---:|---:|---|---|
| SC_det | 63 | 0.3999 | [0.3161, 0.4873] | 48/3 |
| SC_pre | 63 | 0.4444 | [0.3175, 0.5714] | 28/0 |
| ORDER | 63 | 0.4423 | [0.3456, 0.535] | 46/2 |
| HR_det | 100 | 0.064 | [0.0336, 0.0939] | 30/69 |
| HARD | 100 | -0.0013 | [-0.0059, 0.0023] | 2/2 |
| CITE | 100 | 0.1236 | [0.1027, 0.1466] | 80/0 |
| cov_mean | 100 | -0.0081 | [-0.0243, 0.0081] | 46/54 |

## 相关性

```json
{
  "judge_vs_grounded_G0p": {
    "KR": 0.6099,
    "SC": 0.5488,
    "CA": null,
    "HR": 0.5017
  },
  "judge_vs_grounded_G3p": {
    "KR": 0.6969,
    "SC": 0.4345,
    "CA": 0.244,
    "HR": 0.2903
  },
  "det_vs_judge_G0p": {
    "SC_det~judge_SC": -0.0319,
    "SC_det~grounded_SC": 0.2401,
    "HR_det~judge_HR": 0.105,
    "HR_det~grounded_HR": 0.0679
  },
  "det_vs_judge_G3p": {
    "SC_det~judge_SC": 0.0414,
    "SC_det~grounded_SC": 0.232,
    "HR_det~judge_HR": 0.0811,
    "HR_det~grounded_HR": -0.0768
  }
}
```
