# 三方对照（确定性判据 / Judge v2 / grounded 复评）

## 均值

| 指标 | G0′ | G3+ |
|---|---:|---:|
| SC_det | 0.2404 | 0.4415 |
| SC_pre | 0.7831 | 0.9398 |
| ORDER | 0.1193 | 0.3723 |
| HR_det | 0.1536 | 0.2137 |
| HARD | 0.0085 | 0.0072 |
| CITE | 0.0 | 0.1236 |
| cov_mean | 0.3253 | 0.3182 |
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
| SC_det | 83 | 0.2011 | [0.1378, 0.2673] | 53/11 |
| SC_pre | 83 | 0.1566 | [0.0723, 0.253] | 15/2 |
| ORDER | 83 | 0.253 | [0.1528, 0.3538] | 51/8 |
| HR_det | 100 | 0.0601 | [0.0318, 0.0887] | 29/70 |
| HARD | 100 | -0.0013 | [-0.0059, 0.0023] | 2/2 |
| CITE | 100 | 0.1236 | [0.1027, 0.1466] | 80/0 |
| cov_mean | 100 | -0.0072 | [-0.0237, 0.0096] | 45/55 |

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
    "SC_det~judge_SC": 0.1308,
    "SC_det~grounded_SC": 0.2219,
    "HR_det~judge_HR": 0.0522,
    "HR_det~grounded_HR": 0.0265
  },
  "det_vs_judge_G3p": {
    "SC_det~judge_SC": 0.1251,
    "SC_det~grounded_SC": 0.2691,
    "HR_det~judge_HR": 0.0432,
    "HR_det~grounded_HR": -0.0848
  }
}
```
