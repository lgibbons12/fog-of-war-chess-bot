import sys,json,glob,math
rows=[json.loads(l) for f in glob.glob('/tmp/bs/m4/res_seed*.jsonl') for l in open(f)]
s=0
for r in rows:
    w = r['result']=='1-0'; b = r['result']=='0-1'
    s += 1 if (w and r['a_color']=='white') or (b and r['a_color']=='black') else (0.5 if r['result'].startswith('1/2') else 0)
n=len(rows); p=s/n if n else 0
z=1.96; d=1+z*z/n; c=(p+z*z/(2*n))/d; h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/d
print(f"msf_om4 vs msf_om2 (both with castling fix): {s}/{n} = {p:.3f} [{c-h:.3f}, {c+h:.3f}]; max think {max(r['a_think_max'] for r in rows):.1f}s")
