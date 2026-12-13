"""Mutation checks for both validators; requires the built solver binary."""
import json
import os
import subprocess
import tempfile
from pathlib import Path
from checker import check

solver=Path(__file__).resolve().parents[1]/'build'/('solver.exe' if os.name=='nt' else 'solver')
poly=[[0,0],[10,0],[10,10],[0,10]]
problem={'L':100,'W':100,'pieces':[{'id':'square','quantity':2,'vertices':poly}]}


def placement(x,y):
    return {'set_id':1,'piece_id':'square','vertices':[[u+x,v+y] for u,v in poly]}


cases={
    'valid':{'placements':[placement(0,0),placement(20,0)]},
    'valid_gap':{'placements':[placement(0,0),placement(11.01,0)]},
    'overlap':{'placements':[placement(0,0),placement(5,0)]},
    'short_gap':{'placements':[placement(0,0),placement(10.99,0)]},
    'incomplete':{'placements':[placement(0,0)]},
    'outside':{'placements':[placement(-1,0),placement(20,0)]},
    'nonrigid':{'placements':[placement(0,0),placement(20,0)]},
}
cases['nonrigid']['placements'][0]['vertices'][1][0]=10.1

with tempfile.TemporaryDirectory() as d:
    d=Path(d)
    inp=d/'input.json';inp.write_text(json.dumps(problem),encoding='utf-8')
    for name,solution in cases.items():
        out=d/f'{name}.json';out.write_text(json.dumps(solution),encoding='utf-8')
        proc=subprocess.run([str(solver),'--input',str(inp),'--verify-only',str(out)],capture_output=True,text=True)
        cpp_ok=proc.returncode==0
        try:
            check(problem,solution);py_ok=True
        except ValueError:
            py_ok=False
        expected=name in ('valid','valid_gap')
        assert cpp_ok==expected and py_ok==expected,(name,cpp_ok,py_ok,proc.stderr)
    mixed={'L':100,'W':100,'pieces':[{'id':'square','quantity':1,'vertices':poly},
                                     {'id':'disc','quantity':1,'radius':5}]}
    inp.write_text(json.dumps(mixed),encoding='utf-8')
    for center,expected in ((15.5,False),(16.2,True)):
        solution={'placements':[{'set_id':1,'piece_id':'square','vertices':poly},
                                {'set_id':1,'piece_id':'disc','center':[center,5]}]}
        out.write_text(json.dumps(solution),encoding='utf-8')
        proc=subprocess.run([str(solver),'--input',str(inp),'--verify-only',str(out)],capture_output=True,text=True)
        cpp_ok=proc.returncode==0
        try:
            check(mixed,solution);py_ok=True
        except ValueError:
            py_ok=False
        assert cpp_ok==expected and py_ok==expected,(center,cpp_ok,py_ok,proc.stderr)
print(f'{len(cases)+2} mutation cases passed in both validators')
