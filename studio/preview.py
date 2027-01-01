"""Join the original frames to the freshly rendered Blender animation, without audio."""
from pathlib import Path
import subprocess as sp
import cv2 as cv
import numpy as np


def compose(video, root, step=1):
    root = Path(root)
    with np.load(root/'motion.npz') as data:
        indices, fps = data['source_frame'], float(data['fps'])
    dst = root/'comparison.mp4'
    cap = cv.VideoCapture(str(video))
    pos = -1
    mint,white,sub = (205,238,105),(249,248,241),(185,171,159)
    canvas = np.full((592,984,3),(30,22,17),dtype=np.uint8)
    def label(p,text,scale,color,weight=1):
        cv.putText(canvas,text,p,cv.FONT_HERSHEY_DUPLEX,scale,color,weight,cv.LINE_AA)
    for x,number,title in [(24,"01","Source dance"),(504,"02","Retargeted motion")]:
        label((x,43),number,.55,mint)
        label((x+44,44),title,.72,white)
    label((24,566),'ACHILLES  /  MOTION STUDIO',.53,sub)
    label((827,566),f'{fps:g} FPS   /   FK',.48,sub)
    yy,xx = np.mgrid[:456,:456]
    glow = np.exp(-((xx-216)**2+(yy-175)**2)/85000)
    bg = (np.array([46,33,23])+glow[...,None]*np.array([65,56,39])).astype('uint8')
    cv.ellipse(bg,(228,409),(141,14),0,0,360,(47,35,27),-1,cv.LINE_AA)
    cv.line(bg,(0,406),(455,406),(69,55,43),1)
    proc = sp.Popen(['ffmpeg','-nostdin','-v','error','-n','-f','rawvideo',
        '-pix_fmt','bgr24','-s','984x592','-r',str(fps/step),'-i','pipe:0',
        '-an','-vcodec','libx264','-pix_fmt','yuv420p','-crf','18','-movflags','+faststart',str(dst)],
        stdin=sp.PIPE)
    try:
        with proc.stdin:
            for i in range(0,len(indices),step):
                while pos < indices[i]:
                    ok, source = cap.read()
                    if not ok:
                        raise ValueError(f"Missing video frame {pos+1}")
                    pos += 1
                h,w = source.shape[:2]
                tw,th = round(456*w/max(w,h)),round(456*h/max(w,h))
                x,y = 24+(456-tw)//2,68+(456-th)//2
                canvas[68:524,24:480] = (20,16,12)
                canvas[y:y+th,x:x+tw] = cv.resize(source,(tw,th),interpolation=cv.INTER_AREA)
                rgba = cv.imread(str(root/'frames'/f'pose_{i+1:04d}.png'),cv.IMREAD_UNCHANGED)
                if rgba is None or rgba.shape!=(456,456,4):
                    raise ValueError(f"Missing Blender frame {i+1}")
                opaque = rgba[:,:,3]>150
                if not opaque.any() or rgba[opaque,:3].mean()<1:
                    raise ValueError(f"Empty or unlit render at frame {i+1}")
                a = rgba[:,:,3:]/255.
                canvas[68:524,504:960] = rgba[:,:,:3]*a+bg*(1-a)
                canvas[549:554,357:789] = (71,60,54)
                canvas[549:554,357:357+round(432*(i+step)/len(indices))] = mint
                proc.stdin.write(canvas.tobytes())
    finally:
        cap.release()
        result = proc.wait()
    if result:
        raise RuntimeError("Comparison encode failed")
    return dst
