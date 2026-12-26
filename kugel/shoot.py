import sys,base64,time
from playwright.sync_api import sync_playwright as P
s=float(sys.argv[1]);n=int(sys.argv[2]);ts=[float(x) for x in sys.argv[3].split(',')]
with P() as p:
    b=p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist'])
    g=b.new_page();g.on('console',lambda m:print('C',m.text[:300]) if m.type in('error','warning') and 'GPU stall' not in m.text else 0);g.on('pageerror',lambda e:print('E',e))
    g.goto(f'http://localhost:8130/index.html?s={s}');g.wait_for_function('window.ready',timeout=90000)
    for t in ts:
        a=time.time();d=g.evaluate(f'frame({round(t*30)},{n})');open(f"sh_{t:05.2f}.jpg","wb") if 0 else open(f'sh_{t:05.2f}.jpg','wb').write(base64.b64decode(d.split(',')[1]));print(t,round(time.time()-a,2),flush=True)
    b.close()
