"""Baut Impressum, Datenschutz, Terms, Widerruf und die Lease-PDFs.
python3 build.py SITE_DIR        -> echte Version, bricht ab wenn Angaben fehlen
python3 build.py SITE_DIR --draft -> Vorschau mit [Platzhaltern]"""
import json,sys,html,pathlib,re
H=pathlib.Path(__file__).parent;out=pathlib.Path(sys.argv[1]);draft='--draft' in sys.argv
d=json.loads((H/'legal.json').read_text())
need=['name','street','city','email','phone','withdraw_hook']
miss=[k for k in need if not d[k]]
if miss and not draft: sys.exit('Fehlt noch: '+', '.join(miss))
ph=dict(name='[VOR- UND NACHNAME]',street='[STRASSE NR.]',city='[PLZ ORT]',email='[E-MAIL]',phone='[TELEFON]')
v={k:html.escape(d[k] or ph.get(k,'')) for k in d}
v['wid']=f"<h2>Umsatzsteuer-ID / Wirtschafts-ID</h2><p>{v['vat_or_wid']}</p>" if d['vat_or_wid'] else ''
v['mail']=f"<a href=\"mailto:{v['email']}\">{v['email']}</a>" if d['email'] else v['email']
v['addr']=f"{v['name']}<br>{v['street']}<br>{v['city']}<br>{v['country']}"
v['addr1']=f"{v['name']}, {v['street']}, {v['city']}"
CSS='''<style>
:root{color-scheme:light dark;--bg:light-dark(#fff,#050505);--ink:light-dark(#0b0b0b,#f4f4f2);--mute:light-dark(#5d5d5a,#a3a29e);--soft:light-dark(#f1f1ef,#121212)}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.65 Inter,system-ui,sans-serif;overflow-wrap:break-word}
a{color:inherit}a:focus-visible,button:focus-visible,input:focus-visible{outline:2px solid var(--ink);outline-offset:3px}
nav,main,footer{max-width:760px;margin:0 auto;padding:18px max(5vw,16px)}
nav{display:flex;justify-content:space-between;align-items:center}
.logo{font:600 34px/1 "Crimson Text",serif;text-decoration:none;letter-spacing:-.02em}
h1,h2,h3{font-family:"Crimson Text",Georgia,serif;font-weight:600;line-height:1.15;letter-spacing:-.01em}
h1{font-size:clamp(36px,8vw,54px);margin:26px 0 10px}h2{font-size:26px;margin:36px 0 6px}h3{font-size:21px;margin:24px 0 4px}
p,ul,ol{margin:8px 0 12px}li{margin:4px 0}.mute{color:var(--mute);font-size:14px}
.box{border:1.5px solid var(--ink);border-radius:20px;padding:22px;margin:22px 0}
.sep{border:0;border-top:1.5px solid var(--ink);margin:56px 0 0}
label{display:block;font-weight:600;margin:14px 0 4px}
input{width:100%;font:16px Inter,sans-serif;padding:12px 14px;border:1.5px solid var(--ink);border-radius:12px;background:var(--bg);color:var(--ink)}
.btn{font:600 15px Inter,sans-serif;min-height:46px;padding:11px 22px;border-radius:999px;border:1.5px solid var(--ink);background:var(--ink);color:var(--bg);cursor:pointer;margin-top:18px;text-decoration:none;display:inline-block}
.btn.alt{background:transparent;color:var(--ink)}
footer{border-top:1.5px solid var(--ink);margin-top:56px;font-size:14px;display:flex;flex-wrap:wrap;gap:10px 20px;align-items:center;padding-bottom:40px}
</style>'''
FOOT='<a href="impressum.html">Impressum</a><a href="privacy.html">Privacy / Datenschutz</a><a href="terms.html">Terms / AGB</a><a href="withdraw.html"><b>Withdraw from contract / Vertrag widerrufen</b></a>'
for f in ('impressum','privacy','terms','withdraw'):
    t=(H/f'{f}.html').read_text()
    title,body=t.split('\n',1)
    for k,x in v.items(): body=body.replace('{{'+k+'}}',x)
    assert '{{' not in body,(f,re.findall(r'{{.*?}}',body))
    (out/f'{f}.html').write_text(f'''<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title} – josee</title>
<link rel="stylesheet" href="fonts/fonts.css">
{CSS}
</head>
<body>
<nav><a class="logo" href="./">josee</a><a href="./">Back to the beats</a></nav>
<main>
{body}
</main>
<footer>{FOOT}</footer>
</body>
</html>
''')
# Startseite: Links unten
p=out/'index.html';s=p.read_text()
old='<span>© 2026 josee · @prodbyjosee · Imprint · Privacy</span>'
if old in s:
    s=s.replace(old,'<span>© 2026 josee · @prodbyjosee</span><span class="legal">'+FOOT+'</span>')
    s=s.replace('footer .wrap{','footer .legal{display:flex;flex-wrap:wrap;gap:8px 20px}\nfooter .legal b{color:var(--ink)}\nfooter .wrap{',1)
    p.write_text(s)
assert 'withdraw.html' in s
# PDFs
from fontTools.ttLib import TTFont as FT
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate,Paragraph,Table,Spacer,HRFlowable
from reportlab.lib.styles import ParagraphStyle as PS
from reportlab.lib.colors import black
names={}
for n,fn in dict(C='crimson-text-latin-400-normal',I='inter-latin-400-normal',B='inter-latin-600-normal').items():
    f=FT(out/'fonts'/f'{fn}.woff2');f.flavor=None;f.save(f'/tmp/{n}.ttf');pdfmetrics.registerFont(TTFont(n,f'/tmp/{n}.ttf'))
b=PS('b',fontName='I',fontSize=8.6,leading=12.2,spaceAfter=3.2);h=PS('h',fontName='B',fontSize=10,leading=14,spaceBefore=8,spaceAfter=3)
L=[('MP3','$20','Untagged MP3 (320 kbps)','10,000 across all platforms','1 music video','Non-profit live performances only','Not included','Valid until the stream limit is reached'),
('WAV','$30','Untagged WAV and MP3','50,000 across all platforms','2 music videos','Paid and non-profit live performances','Not included','Valid until the stream limit is reached'),
('Unlimited','$70','Untagged WAV and MP3','Unlimited across all platforms','Unlimited music videos','Unlimited live performances, paid or not','Included','Perpetual')]
T=['Non-exclusive. The Producer keeps all rights to the Beat and may license it to others.',
'You may record one new song (vocals) on the Beat and distribute it on streaming platforms and for sale within the limits above.',
'Credit is required: "prod. by josee" in the title or description wherever the song is published.',
'You may not resell, lease, give away or register the Beat on its own (without vocals), or claim it as your own production.',
'You may not register the Beat or your song with Content ID or similar systems in a way that blocks the Producer or other licensees.',
'Songwriting and publishing: the Producer keeps 50% of the writer\'s share and 50% of the publishing share of the song. The Licensee keeps 100% of the master recording income within the limits above.',
'Upgrades: you can upgrade to a higher lease at any time by paying the difference.',
'If the Beat is sold as an exclusive later, this license stays valid under these terms.',
'If you break these terms, the Producer can ask you to fix it within 14 days. If you do not, the Producer can end this license and the song must then be removed. For serious breaches where waiting is unreasonable, the Producer can end it immediately.',
'This license is granted to you directly by the Producer. For the use of the Beat it takes priority over general license terms of the shop platform through which you paid.',
'Your statutory rights are not limited by this agreement, including your rights if the files are defective and any right of withdrawal you have as a consumer. The Producer\'s liability follows the terms at prodjosee.com/terms.html.',
'German law applies, excluding the UN sales convention. If you are a consumer, you also keep the mandatory protection of the country you live in. If one clause is invalid, the others stay valid.']
(out/'licenses').mkdir(exist_ok=True)
for n,*r in L:
    el=[Paragraph(f'{n} Lease Agreement',PS('t',fontName='C',fontSize=26,leading=30)),Paragraph('Non-exclusive beat license · prod. by josee (@prodbyjosee)',PS('s',fontName='C',fontSize=12,leading=16,spaceAfter=6)),HRFlowable(width='100%',thickness=1.2,color=black),
    Paragraph('Parties and beat',h),Paragraph(f'This agreement is between {v["name"]}, artist name josee ("Producer", address and contact at prodjosee.com/impressum.html), and the buyer named on the order receipt ("Licensee"). It covers the beat named on that receipt ("Beat"). The order receipt, sent by email at purchase, is part of this agreement and shows the date and price paid.',b),Paragraph('What you get',h)]
    el.append(Table([[Paragraph(a,PS('x',parent=b,fontName='B',spaceAfter=0)),Paragraph(c,PS('y',parent=b,spaceAfter=0))] for a,c in zip(['License fee','Files','Audio streams','Music videos','Live performances','Radio broadcasting','Term'],r)],colWidths=[130,365],style=[('LEFTPADDING',(0,0),(-1,-1),0),('TOPPADDING',(0,0),(-1,-1),1.5),('BOTTOMPADDING',(0,0),(-1,-1),1.5)]))
    el.append(Paragraph('Terms',h));el+=[Paragraph(f'{i}. {x}',b) for i,x in enumerate(T,1)]
    el+=[Spacer(1,8),Paragraph('josee — prodjosee.com',PS('e',fontName='C',fontSize=12))]
    SimpleDocTemplate(str(out/'licenses'/f'josee_{n}_Lease.pdf'),leftMargin=50,rightMargin=50,topMargin=44,bottomMargin=40,title=f'{n} Lease Agreement',author='josee').build(el)
print('ok',miss)
