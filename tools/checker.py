"""Independent output checker for the public input/output contract."""
import json
import math
import sys
from collections import Counter


def cross(a, b, c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def point_segment_sq(p, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    den = dx*dx+dy*dy
    t = max(0, min(1, ((p[0]-a[0])*dx+(p[1]-a[1])*dy)/den)) if den else 0
    return (p[0]-a[0]-t*dx)**2+(p[1]-a[1]-t*dy)**2


def on_segment(p, a, b):
    return abs(cross(a,b,p)) < 1e-8 and min(a[0],b[0])-1e-8 <= p[0] <= max(a[0],b[0])+1e-8 and min(a[1],b[1])-1e-8 <= p[1] <= max(a[1],b[1])+1e-8


def inside(p, poly):
    hit = False
    for a,b in zip(poly, poly[1:]+poly[:1]):
        if on_segment(p,a,b):
            return True
        if (a[1] > p[1]) != (b[1] > p[1]) and p[0] < a[0]+(b[0]-a[0])*(p[1]-a[1])/(b[1]-a[1]):
            hit = not hit
    return hit


def segments_intersect(a,b,c,d):
    x,y,z,w = cross(a,b,c),cross(a,b,d),cross(c,d,a),cross(c,d,b)
    return ((x>0) != (y>0) and (z>0) != (w>0) and x*y < 0 and z*w < 0) or any((on_segment(p,u,v) for p,u,v in ((c,a,b),(d,a,b),(a,c,d),(b,c,d))))


def close(a,b):
    gap = 1.0-1e-7
    A,B = a['box'],b['box']
    dx = max(0, A[0]-B[2], B[0]-A[2])
    dy = max(0, A[1]-B[3], B[1]-A[3])
    if dx >= gap or dy >= gap:
        return False
    if a['circle'] and b['circle']:
        return math.dist(a['center'],b['center']) < a['radius']+b['radius']+gap
    if a['circle'] or b['circle']:
        c,p = (a,b) if a['circle'] else (b,a)
        return inside(c['center'],p['vertices']) or any(point_segment_sq(c['center'],u,v) < (c['radius']+gap)**2 for u,v in zip(p['vertices'],p['vertices'][1:]+p['vertices'][:1]))
    P,Q = a['vertices'],b['vertices']
    if inside(P[0],Q) or inside(Q[0],P):
        return True
    for u,v in zip(P,P[1:]+P[:1]):
        for w,x in zip(Q,Q[1:]+Q[:1]):
            if max(0,min(u[0],v[0])-max(w[0],x[0]),min(w[0],x[0])-max(u[0],v[0])) >= gap:
                continue
            if max(0,min(u[1],v[1])-max(w[1],x[1]),min(w[1],x[1])-max(u[1],v[1])) >= gap:
                continue
            if segments_intersect(u,v,w,x) or min(point_segment_sq(u,w,x),point_segment_sq(v,w,x),point_segment_sq(w,u,v),point_segment_sq(x,u,v)) < gap*gap:
                return True
    return False


def rigid(source,target):
    if len(source) != len(target):
        raise ValueError('vertex count')
    px = sum(x for x,y in source)/len(source)
    py = sum(y for x,y in source)/len(source)
    qx = sum(x for x,y in target)/len(target)
    qy = sum(y for x,y in target)/len(target)
    re = sum((x-px)*(u-qx)+(y-py)*(v-qy) for (x,y),(u,v) in zip(source,target))
    im = sum((x-px)*(v-qy)-(y-py)*(u-qx) for (x,y),(u,v) in zip(source,target))
    angle = math.atan2(im,re)
    c,s = math.cos(angle),math.sin(angle)
    tx,ty = qx-c*px+s*py,qy-s*px-c*py
    fitted = [[c*x-s*y+tx,s*x+c*y+ty] for x,y in source]
    if max(math.dist(u,v) for u,v in zip(fitted,target)) > 1e-6:
        raise ValueError('non-rigid placement')
    return fitted


def check(problem, solution):
    if set(solution) != {'placements'} or not isinstance(solution['placements'],list):
        raise ValueError('output keys')
    pieces = {p['id']:p for p in problem['pieces']}
    counts = Counter()
    shapes = []
    ids = set()
    for v in solution['placements']:
        sid,pid = v['set_id'],v['piece_id']
        if not isinstance(sid,int) or sid < 1 or pid not in pieces:
            raise ValueError('invalid ids')
        ids.add(sid)
        counts[sid,pid] += 1
        t = pieces[pid]
        if 'radius' in t:
            if set(v) != {'set_id','piece_id','center'}:
                raise ValueError('circle fields')
            x,y = v['center'];r = t['radius']
            shape = {'circle':True,'center':(x,y),'radius':r,'box':(x-r,y-r,x+r,y+r)}
        else:
            if set(v) != {'set_id','piece_id','vertices'}:
                raise ValueError('polygon fields')
            poly = rigid(t['vertices'],v['vertices'])
            xs,ys = zip(*poly)
            shape = {'circle':False,'vertices':poly,'box':(min(xs),min(ys),max(xs),max(ys))}
        x0,y0,x1,y1 = shape['box']
        if x0 < -1e-7 or y0 < -1e-7 or x1 > problem['L']+1e-7 or y1 > problem['W']+1e-7:
            raise ValueError('fabric bounds')
        shapes.append(shape)
    if ids != set(range(1,len(ids)+1)):
        raise ValueError('non-consecutive set ids')
    for sid in ids:
        for pid,t in pieces.items():
            if counts[sid,pid] != t['quantity']:
                raise ValueError('incomplete set')
    cell = 100
    grid = {}
    for i,a in enumerate(shapes):
        x0,y0,x1,y1 = a['box']
        cells = [(x,y) for x in range(math.floor((x0-1)/cell),math.floor((x1+1)/cell)+1) for y in range(math.floor((y0-1)/cell),math.floor((y1+1)/cell)+1)]
        for j in set(k for c in cells for k in grid.get(c,())):
            if close(a,shapes[j]):
                raise ValueError(f'clearance at {j},{i}')
        for c in cells:
            grid.setdefault(c,[]).append(i)
    return len(ids)


if __name__ == '__main__':
    with open(sys.argv[1],encoding='utf-8') as f: problem=json.load(f)
    with open(sys.argv[2],encoding='utf-8') as f: solution=json.load(f)
    print(f'valid n={check(problem,solution)}')
