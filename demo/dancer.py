"""An original 12-beat step-touch. Only its rendered pixels go to the tracker."""
import sys
import subprocess
from pathlib import Path
import cv2 as cv
import numpy as np
from math import sin, cos, pi, sqrt

SIZE, FPS = 600, 24
skin, shade, shirt, pants = (99,154,209), (72,112,161), (77,70,227), (74,47,38)


def draw(t):
    y = np.linspace(0, 1, SIZE)[:,None,None]
    img = np.tile(((1-y)*[204,192,174]+y*[245,241,234]).astype('uint8'), (1,SIZE,1))
    img[503:] = (215,211,198)
    img[501:504] = (166,162,150)
    def pt(v):
        return tuple(np.rint(v).astype(int))
    def oval(p, a,b, color, angle=0):
        cv.ellipse(img,pt(p),(int(a),int(b)),angle,0,360,color,-1,cv.LINE_AA)
    def bar(a,b,width,color):
        cv.line(img,pt(a),pt(b),color,width,cv.LINE_AA)
    def poly(verts, color):
        cv.fillConvexPoly(img,np.array(verts).astype('int32'),color,cv.LINE_AA)
    def segment(a,b,r,s,color):
        delta = np.asarray(b)-a
        n = delta[::-1]*[1,-1]/max(np.linalg.norm(delta),1)
        poly([a+r*n,b+s*n,b-s*n,a-r*n],color)
        oval(a,r,r,color)
        oval(b,s,s,color)

    p = pi*t
    sway = sin(p)
    beat = .5-.5*cos(2*p)
    hips = np.array([300+41*sway,316+10*cos(2*p)])
    shoulder = hips+[14*sin(p-.4),-119]
    turn = .57*sin(p+.2)
    head = shoulder+[10*turn,-53]
    oval((300,550),144,11,(173,172,160))
    for side in (-1,1):
        lift = max(0.,-side*sway)**2
        foot = np.array([300+side*(64-17*lift),527-55*lift])
        knee = (hips+foot)/2+[side*(9+25*lift),-19*lift]
        hip = hips+[side*20,0]
        segment(hip,knee,24,16,pants)
        segment(knee,foot,16,10,pants)
        segment(foot-[0,14],foot,10,10,(245,243,235))
        end = foot+[side*22,10]
        segment(foot,end,13,10,pants)
        bar(foot+[-10*side,16],end+[side*8,6],6,(252,249,245))
        bar(foot+[0,4],foot+[side*10,3],4,shirt)
    oval(hips,44,26,pants)
    segment(shoulder+[0,-7],head,14,15,shade)
    for side in (-1,1):
        a = shoulder+[side*46*cos(turn),side*6*sway]
        high = (.5+.5*side*sin(p-.34))
        if 2 <= t < 4:
            high = .5-.42*cos(2*p)
        if t>=4:
            high = .7+.24*side*sin(2*p)
        ang = .28+1.93*high
        fore = .55+2.35*high
        b = a + 76*np.array([side*sin(ang),cos(ang)])
        hand = b+66*np.array([side*sin(fore),cos(fore)])
        segment(a,b,17,12,skin)
        segment(a,a+.43*(b-a),21,18,shirt)
        segment(b,hand,13,8,skin)
        bar(hand,hand-.12*(hand-b),18,pants)
        oval(hand+.21*(hand-b),11,16,skin,-side*fore*180/pi)
        oval(hand+.14*(hand-b)+[-side*8,-2],5,7,skin)
    poly([shoulder+[-52,1],shoulder+[-20,-14],shoulder+[20,-14],
          shoulder+[52,1],hips+[39,4],hips+[-39,4]],shirt)
    segment(shoulder+[0,-10],shoulder,15,13,skin)
    x = 25*turn
    bar(shoulder+[x-13,28],shoulder+[x+10,28],6,(248,245,236))
    bar(shoulder+[x-12,39],shoulder+[x+2,39],4,(248,245,236))
    oval(head+[0,-5],32,39,pants)
    for s in (-1,1):
        oval(head+[29*s,3],6,9,shade)
    oval(head+[0,3],29,34,skin)
    oval(head+[-4,-25],31,13,pants,-8)
    oval(head+[12,-31],18,12,pants,20)
    for s in (-1,1):
        eye = head+[s*11+turn*12,1]
        oval(eye,3,4,pants)
        bar(eye+[-4,-8],eye+[4,-9],3,pants)
    cv.ellipse(img,pt(head+[turn*12,14]),(10,6),0,15,165,pants,2,cv.LINE_AA)
    return img


def make(dst):
    proc = subprocess.Popen(['ffmpeg','-nostdin','-v','error','-n','-f','rawvideo',
        '-pix_fmt','bgr24','-s',f'{SIZE}x{SIZE}','-r',str(FPS),'-i','pipe:0',
        '-an','-vcodec','libx264','-pix_fmt','yuv420p','-crf','16',str(dst)],stdin=subprocess.PIPE)
    with proc.stdin:
        for i in range(6*FPS):
            proc.stdin.write(draw(i/FPS).tobytes())
    if proc.wait():
        raise RuntimeError("Demo encoding failed")


if __name__ == '__main__':
    make(Path(sys.argv[1]))
