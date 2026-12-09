#!/usr/bin/env python3
"""计算双人盲审 Cohen's kappa（二元 + 3 类）并输出分歧清单。"""
import csv, json, sys
from collections import Counter

def load(path):
    out={}
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            v=(r.get("verdict") or "").strip().lower()
            if v: out[r["edge_id"]]=v
    return out

def kappa(pairs):
    n=len(pairs)
    if n==0: return {"n":0,"po":0.0,"pe":0.0,"kappa":0.0}
    po=sum(1 for a,b in pairs if a==b)/n
    ca=Counter(a for a,_ in pairs); cb=Counter(b for _,b in pairs)
    pe=sum((ca[k]/n)*(cb[k]/n) for k in set(ca)|set(cb))
    k=(po-pe)/(1-pe) if pe<1 else 0.0
    return {"n":n,"po":round(po,4),"pe":round(pe,4),"kappa":round(k,4)}

def main():
    if len(sys.argv)<3:
        print("usage: compute_kappa.py A.csv B.csv"); sys.exit(2)
    A=load(sys.argv[1]); B=load(sys.argv[2])
    ids=sorted(set(A)&set(B))
    three=[(A[i],B[i]) for i in ids]
    binary=[("correct" if A[i]=="correct" else "not", "correct" if B[i]=="correct" else "not") for i in ids]
    k3=kappa(three); k2=kappa(binary)
    disagree=[{"edge_id":i,"A":A[i],"B":B[i]} for i in ids if A[i]!=B[i]]
    rep={"edges":len(ids),"kappa_binary":k2,"kappa_3class":k3,"disagreements":disagree,
         "verdict_counts_A":dict(Counter(A.values())),"verdict_counts_B":dict(Counter(B.values()))}
    json.dump(rep,open("kappa_report.json","w",encoding="utf-8"),ensure_ascii=False,indent=2)
    with open("kappa_report.md","w",encoding="utf-8") as f:
        f.write("# 盲审 κ 报告\n\n")
        f.write(f"- 对齐边数：{len(ids)}\n")
        f.write(f"- 二元 κ（correct vs 非）：**{k2['kappa']}**（po={k2['po']}, pe={k2['pe']}）\n")
        f.write(f"- 三类 κ：**{k3['kappa']}**（po={k3['po']}, pe={k3['pe']}）\n")
        f.write(f"- 分歧：{len(disagree)} 条\n\n")
        for d in disagree: f.write(f"  - {d['edge_id']}: A={d['A']} / B={d['B']}\n")
    print(json.dumps({"kappa_binary":k2["kappa"],"kappa_3class":k3["kappa"],"disagreements":len(disagree)},ensure_ascii=False))

if __name__=="__main__": main()
