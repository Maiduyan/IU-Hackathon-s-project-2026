"""Generate deterministic edge cases from CORE_BUILD_REPORT.md section 8."""
import json
import math
from pathlib import Path

root=Path(__file__).resolve().parents[1]/'tests'/'synthetic'
root.mkdir(parents=True,exist_ok=True)


def write(group,i,pieces,L=1200,W=500):
    (root/f'{group}_{i:03}.json').write_text(json.dumps({'L':L,'W':W,'pieces':pieces},separators=(',',':')),encoding='utf-8')


def rect(pid,w,h,quantity=1):
    return {'id':pid,'quantity':quantity,'vertices':[[0,0],[w,0],[w,h],[0,h]]}


for i in range(30):
    r=[1,5,15,50,100][i%5]
    pieces=[{'id':'circle','quantity':1+i%4,'radius':r}]
    if i%3==0:pieces.append(rect('rectangle',40+i,30+i//2))
    if i%7==0:pieces.append({'id':'circle2','quantity':2,'radius':r+3})
    write('circle',i,pieces,L=300,W=200)

for i in range(20):
    w=3+(i%3);h=90+15*i
    write('thin',i,[rect('strip',w,h,2),rect('square',35,35)])

for i in range(5):
    side=510+10*i
    write('oversize',i,[rect('oversize',side,side)])

for i in range(10):
    d=15+i
    Lshape={'id':'L','quantity':2,'vertices':[[0,0],[100,0],[100,d],[d,d],[d,100],[0,100]]}
    write('concave',i,[Lshape,rect('inside_notch',20,20,2)])

for i in range(10):
    if i<3:
        pieces=[rect('one',10+i,20+i,1)]
        write('boundary',i,pieces,L=50+i*10,W=30+i*10)
    elif i<6:
        pieces=[rect('many',5+i,10+i,20)]
        write('boundary',i,pieces,L=150,W=100)
    else:
        n=256
        poly=[[50+40*math.cos(2*math.pi*k/n),50+40*math.sin(2*math.pi*k/n)] for k in range(n)]
        write('boundary',i,[{'id':'v256','quantity':1,'vertices':poly}],L=200,W=150)
print(f'generated {len(list(root.glob("*.json")))} cases in {root}')
