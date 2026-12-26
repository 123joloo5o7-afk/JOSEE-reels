import cv2,numpy as np,subprocess,os,sys
O='/mnt/user-data/outputs/josee_kugel_reel.mp4'
p=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s','1080x1920','-r','30','-i','-','-i','mix.wav','-map','0:v','-map','1:a','-c:v','libx264','-preset','medium','-crf','17','-maxrate','16M','-bufsize','32M','-pix_fmt','yuv420p','-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-c:a','aac','-b:a','256k','-movflags','+faststart','-shortest','/tmp/k.mp4'],stdin=subprocess.PIPE)
for n in range(597):
    g=cv2.imread(f'out/{n:04d}.jpg',0);k=min(1,max(0,(n-186)/5))
    s=cv2.resize(g,(270,480),interpolation=cv2.INTER_AREA);s=cv2.subtract(s,150);s=cv2.addWeighted(cv2.GaussianBlur(s,(0,0),3),.9,cv2.GaussianBlur(s,(0,0),14),1.1,0)
    if k: g=cv2.addWeighted(g,1,cv2.resize(s,(1080,1920),interpolation=cv2.INTER_CUBIC),.75*k,0)
    if n>581: g=cv2.convertScaleAbs(g,alpha=(597-n)/15)
    p.stdin.write(cv2.cvtColor(g,cv2.COLOR_GRAY2RGB).tobytes())
p.stdin.close();assert p.wait()==0;os.replace('/tmp/k.mp4',O) if 0 else __import__('shutil').move('/tmp/k.mp4',O)
