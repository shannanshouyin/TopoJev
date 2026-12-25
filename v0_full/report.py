import csv
from .common import ROOT,read,write,aggregate

def export():
 summary=aggregate();records=read(ROOT/'episode_results.json')
 rows=[]
 for eid,r in records.items():
  row={'episode_id':eid,**r['metrics'],**r['usage'],'episode_wall_seconds':r['episode_wall_seconds']}
  rows.append(row)
 with (ROOT/'episode_results.csv').open('w',newline='') as f:
  w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
 write(ROOT/'summary.json',summary)
if __name__=='__main__':export()
