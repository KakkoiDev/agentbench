import json,re,subprocess,sys,pathlib,hashlib
root=pathlib.Path('${EXPERIMENT}')
data=json.loads((root/'server-comparison.json').read_text())
checks=r'''
checks=0

def check(actual, expected):
    global checks
    assert actual == expected, (actual, expected)
    checks+=1

def raises(fn, arg):
    global checks
    try: fn(arg)
    except ValueError: checks+=1
    else: raise AssertionError('expected ValueError')

check(fibonacci(0),[])
check(fibonacci(1),[0])
check(fibonacci(2),[0,1])
check(fibonacci(10),[0,1,1,2,3,5,8,13,21,34])
raises(fibonacci,-1)
check(merge_intervals([]),[])
check(merge_intervals([(1,3)]),[(1,3)])
check(merge_intervals([(3,4),(1,3),(7,8)]),[(1,4),(7,8)])
check(merge_intervals([(-3,1),(0,4),(8,9),(8,10)]),[(-3,4),(8,10)])
source=[(5,7),(1,2),(2,6)]
check(merge_intervals(source),[(1,7)])
check(source,[(5,7),(1,2),(2,6)])
check(parse_pairs(''),{})
check(parse_pairs('  '),{})
check(parse_pairs(' a=1 , b=2 '),{'a':'1','b':'2'})
check(parse_pairs('a=1,a=2'),{'a':'2'})
check(parse_pairs('a=x=y'),{'a':'x=y'})
check(parse_pairs('a='),{'a':''})
raises(parse_pairs,'abc')
raises(parse_pairs,'=x')
raises(parse_pairs,'a=1,broken')
print('passed',checks,'checks')
'''
results=[]
for row in data:
 slug=f"{row['variant']}-r{row['repeat']}"
 msg=row['response']['choices'][0]
 content=msg['message'].get('content','')
 blocks=re.findall(r'```(?:python)?\s*\n(.*?)```',content,re.S)
 code='\n'.join(blocks) if blocks else content
 path=root/(slug+'-quality.py')
 path.write_text(code+'\n'+checks)
 if not content or msg['finish_reason']!='stop':
  result=dict(passed=False,reason='no completed final answer',checks=0)
 else:
  try:
   run=subprocess.run([sys.executable,str(path)],capture_output=True,text=True,timeout=3)
   result=dict(passed=run.returncode==0,exit_code=run.returncode,stdout=run.stdout,stderr=run.stderr)
  except subprocess.TimeoutExpired: result=dict(passed=False,reason='quality check timeout')
 result.update(variant=row['variant'],repeat=row['repeat'],code_sha256=hashlib.sha256(code.encode()).hexdigest())
 results.append(result)
 print(slug,result)
(root/'quality.json').write_text(json.dumps(results,indent=2))
