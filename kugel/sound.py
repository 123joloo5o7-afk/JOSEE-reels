import subprocess,numpy as np,json
from scipy.signal import butter,sosfilt
from scipy.io import wavfile
SR=44100;HIT=6.2;B=240/140;END=HIT+8*B
x=np.frombuffer(subprocess.run("ffmpeg -v error -i /mnt/user-data/uploads/9fcbb8bb-140_BPM_Sample_WEB.mp3 -ac 2 -ar 44100 -f f32le -".split(),capture_output=True).stdout,np.float32).reshape(-1,2)
n=int(END*SR);y=np.zeros((n,2));rng=np.random.default_rng(1)
bp=lambda s,a,b:sosfilt(butter(2,[a,b],'bandpass',fs=SR,output='sos'),s)
# Rollen der Kugel auf Metall
m=int(5.78*SR);t=np.arange(m)/SR;w=rng.normal(size=m)
near=np.where(t<2,1.0,np.where(t<4.6,.45,.95));near=np.convolve(near,np.ones(3000)/3000,'same')
roll=bp(w,250,900)*.6+bp(w,2200,5200)*.16
roll*=(.8+.2*np.sin(2*np.pi*(3+t*.8)*t))*near*np.clip(t/.15,0,1)*np.clip((5.78-t)/.03,0,1)
tick=np.zeros(m);p=0
while p<5.7:
    i=int(p*SR);l=min(2600,m-i);q=np.arange(l)/SR
    tick[i:i+l]+=(np.sin(2*np.pi*3150*q)+.6*np.sin(2*np.pi*5230*q))*np.exp(-q*160)*near[i]
    p+=.21-.012*p
s=roll*.10+tick*.035
y[:m]+=s[:,None]
# Klick auf den Knopf
i=int(HIT*SR);l=int(.35*SR);q=np.arange(l)/SR
c=np.sin(2*np.pi*(62*q+38*(1-np.exp(-q*40))/40*3))*np.exp(-q*16)*.5+bp(rng.normal(size=l),1500,7000)*np.exp(-q*220)*.7+np.sin(2*np.pi*2480*q)*np.exp(-q*45)*.10
y[i:i+l]+=c[:,None]*.8
a=int(B*SR);seg=x[a:a+n-i].copy();seg*=.8/np.abs(seg).max();k=int(.7*SR);seg[-k:]*=np.linspace(1,0,k)[:,None]
y[i:i+len(seg)]+=seg
y/=max(1,np.abs(y).max()/.97);wavfile.write('mix.wav',SR,(y*32767).astype(np.int16))
mono=np.pad(seg.mean(1),(0,SR));low=sosfilt(butter(2,150,'low',fs=SR,output='sos'),mono)
def env(z):
    e=[];v=0
    for f in range(int(8*B*30)+2):
        j=int(f/30*SR);r=np.sqrt((z[max(0,j-300):j+1200]**2).mean());v=max(r,v*.86);e.append(v)
    e=np.array(e);return np.clip(e/np.percentile(e,96),0,1.2)
json.dump(dict(low=env(low).round(3).tolist(),all=env(mono).round(3).tolist(),hit=HIT,bar=B,end=END),open('env.json','w'))
print(END,int(END*30))
