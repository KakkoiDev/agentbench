import subprocess,time,json,urllib.request,pathlib,socket
root=pathlib.Path('${EXPERIMENT}')
prompt='''Return only one Python code block defining these three functions, with no imports:
1. fibonacci(n): first n Fibonacci numbers starting at 0; n=0 gives []; negative n raises ValueError.
2. merge_intervals(intervals): merge overlapping or touching (start,end) pairs, sorted by start. Return a list of tuples, do not mutate the input. Empty input gives [].
3. parse_pairs(text): parse comma-separated key=value entries, strip whitespace, split on the first equals, last duplicate key wins. Empty text gives {}. Missing equals or an empty key raises ValueError.
'''
rows=json.loads((root/'server-comparison.json').read_text()) if (root/'server-comparison.json').exists() else []
for variant,draft in [('baseline',0),('fixed',0),('dspark3',3),('dspark7',7)]:
 if all(any(r['variant']==variant and r['repeat']==i for r in rows) for i in range(1,4)):continue
 with socket.socket() as sock:
  sock.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
  sock.bind(('127.0.0.1',18990))
 cmd=[str(root/('build/bin/llama-server' if variant=='baseline' else 'candidate-build/bin/llama-server')),'-m','${HOME}/Models/majorana-1/Majorana-1.gguf','-ngl','99','-fa','on','-t','4','-c','8192','--parallel','1','--host','127.0.0.1','--port','18990','--jinja','--reasoning','auto','--reasoning-effort','none']
 if draft:cmd+=['-md',str(root/'dspark-Inkling-2-Mini-BF16-mainline.gguf'),'--spec-type','draft-dspark','--spec-draft-n-max',str(draft),'--spec-draft-sampling','probabilistic']
 log=open(root/f'{variant}-server.log','w');server=subprocess.Popen(cmd,stdout=log,stderr=subprocess.STDOUT)
 try:
  for i in range(180):
   if server.poll() is not None:raise RuntimeError('server exited '+str(server.returncode))
   try:
    with urllib.request.urlopen('http://127.0.0.1:18990/health',timeout=1) as response:
     if response.status==200:break
   except Exception:time.sleep(.5)
  else:raise RuntimeError('startup timeout')
  for repeat in range(1,4):
   if any(r['variant']==variant and r['repeat']==repeat for r in rows):continue
   payload=dict(messages=[dict(role='user',content=prompt)],temperature=1.0,top_p=.95,top_k=40,seed=41+repeat,max_tokens=1536,cache_prompt=False,reasoning_effort="none")
   req=urllib.request.Request('http://127.0.0.1:18990/v1/chat/completions',data=json.dumps(payload).encode(),headers={'Content-Type':'application/json'})
   start=time.time()
   with urllib.request.urlopen(req,timeout=180) as response:data=json.load(response)
   row=dict(variant=variant,repeat=repeat,command=cmd,request=payload,response=data,wall_s=time.time()-start)
   rows.append(row);(root/'server-comparison.json').write_text(json.dumps(rows,indent=2))
   print(variant,repeat,'wall',round(row['wall_s'],2),'timings',data.get('timings'),'finish',data['choices'][0]['finish_reason'],flush=True)
 finally:
  server.terminate()
  try:server.wait(timeout=15)
  except subprocess.TimeoutExpired:server.kill();server.wait()
  log.close()
