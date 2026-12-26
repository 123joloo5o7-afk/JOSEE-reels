# deckt private Teile ab (Name, Pfad, Sample-Liste) und setzt Rose + Logo in das Browser-Feld
import sys,numpy as np,cv2
sys.path.insert(0,'/home/claude/josee-reels/render')
import ornament
from PIL import Image,ImageDraw
W,H=2200,1382;k=2200/1900
def r(x0,y0,x1,y1): return [int(v) for v in (x0*k,(y0-42.66)*k,x1*k,(y1-42.66)*k)]
g=Image.new('LA',(W,H),(0,0));d=ImageDraw.Draw(g)
d.rounded_rectangle(r(5,100,384,146),8,fill=(44,255))
d.rounded_rectangle(r(1170,100,1384,146),8,fill=(44,255))
d.rectangle(r(0,226,262,1236),fill=(34,255))
im=np.array(g)
lg=cv2.imread('/home/claude/josee-reels/assets/logo.png',cv2.IMREAD_UNCHANGED)[...,3]
ref=cv2.imread('/tmp/archenoa_d04.png',0)
rose=ref[478:560,300:362] if False else ref[474:572,262:362]
rose=rose.copy();rose[66:,82:]=0
rose=cv2.resize(rose,None,fx=2.4,fy=2.4,interpolation=cv2.INTER_CUBIC)
def put(a,cx,cy):
    h,w=a.shape;x=int(cx*k-w/2);y=int((cy-42.66)*k-h/2);im[y:y+h,x:x+w,0]=np.maximum(im[y:y+h,x:x+w,0],(a*.96).astype(np.uint8))
put(rose,131,620)
lw=230;put(cv2.resize(lg,(lw,int(lg.shape[0]*lw/lg.shape[1])),interpolation=cv2.INTER_AREA),131,790)
Image.fromarray(im).save('mask.png')
