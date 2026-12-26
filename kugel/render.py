import sys,base64,os
from playwright.sync_api import sync_playwright as P
o=int(sys.argv[1])
with P() as p:
    b=p.chromium.launch(executable_path='/usr/bin/google-chrome',args=['--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist'])
    g=b.new_page();g.goto('http://localhost:8130/index.html?s=1');g.wait_for_function('window.ready',timeout=120000)
    for n in range(o,597,2):
        f=f'out/{n:04d}.jpg'
        if os.path.exists(f): continue
        d=g.evaluate(f'frame({n},{7 if 138<=n<237 else 5})');open(f+'.t','wb').write(base64.b64decode(d.split(',')[1]));os.rename(f+'.t',f)
    b.close()
