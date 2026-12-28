"""Makes the animated headers for client emails. Already built in images/email-headers/; only rerun to add or change one."""
import math,random,subprocess,io,sys,os,shutil
from PIL import Image,ImageDraw,ImageFont
import cairosvg
R=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))));IMG=R+'/images/email-headers'
GS=os.environ.get('GIFSICLE') or shutil.which('gifsicle')
NAVY=(19,32,59);DEEP=(13,23,48);COP=(185,139,92);SOFT=(215,180,140);IV=(248,245,240);BTN=(154,107,60);INK=(26,34,55);LINE=(226,216,202)
F=lambda n,s:ImageFont.truetype(f'{R}/tools/fonts/{n}.ttf',s)
ser=lambda s:F('cormorant-garamond-latin-500-normal',s);san=lambda s:F('jost-latin-400-normal',s);med=lambda s:F('jost-latin-500-normal',s)
def save(name,frames,durs,colors=48,lossy=25):
    # one shared palette so colours do not flicker
    w,h=frames[0].size;pick=[frames[0],frames[len(frames)//2],frames[-1]]
    sheet=Image.new('RGB',(w,h*3));[sheet.paste(f,(0,h*i)) for i,f in enumerate(pick)]
    pal=sheet.quantize(colors,dither=0);pp=pal.getpalette()[:colors*3];pp+=[0]*(colors*3-len(pp))
    used=set()
    for c in EX:
        i=min((q for q in range(colors) if q not in used),key=lambda i:sum((pp[i*3+k]-c[k])**2 for k in range(3)))
        if sum((pp[i*3+k]-c[k])**2 for k in range(3))<900:pp[i*3:i*3+3]=c;used.add(i)
    pal.putpalette(pp);pal.load()
    q=[f.quantize(palette=pal,dither=0) for f in frames]
    q[0].save('/tmp/raw.gif',save_all=True,append_images=q[1:],duration=durs,loop=0,optimize=False,disposal=1)
    name=f'{IMG}/{name}';subprocess.run([GS,'-O3',f'--lossy={lossy}','/tmp/raw.gif','-o',name],check=True) if GS else shutil.copy('/tmp/raw.gif',name)
    print(name,os.path.getsize(name)//1024,'KB',len(frames),'frames')
EX=[(255,255,255),IV,NAVY,BTN,DEEP]
ease=lambda t:1-(1-min(max(t,0),1))**3
mid=lambda d,x,y,t,f,c:d.text((x,y),t,font=f,fill=c,anchor='mm')

def hero(name,title,SEASON,fx):
    W,H=1200,680;win=SEASON=='winter'
    GR={'winter':(238,241,246),'spring':(98,132,84),'summer':(84,122,74),'fall':(150,112,62)}[SEASON]
    b=Image.new('RGB',(W,H),DEEP);d=ImageDraw.Draw(b)
    for i,c in enumerate([(13,23,48),(16,28,54),(20,34,63),(26,42,74)]):d.rectangle([0,i*150,W,H],fill=c)
    d.polygon([(0,520),(200,470),(430,505),(700,455),(960,500),(1200,460),(1200,H),(0,H)],fill=(34,52,88))
    random.seed(9)
    def house(x,w,h,roof,wall,lit):
        y=610;d.rectangle([x,y-h,x+w,y],fill=wall)
        d.polygon([(x-18,y-h),(x+w/2,y-h-roof),(x+w+18,y-h)],fill=(232,236,243) if win else tuple(int(v*.72) for v in wall))
        d.polygon([(x-4,y-h),(x+w/2,y-h-roof+16),(x+w+4,y-h)],fill=tuple(int(v*.72) for v in wall))
        n=max(2,w//62);g=w/n
        for k in range(n):
            wx=x+g*k+g/2
            if k==n//2:d.rectangle([wx-14,y-58,wx+14,y],fill=BTN)
            else:
                d.rectangle([wx-16,y-h+30,wx+16,y-h+66],fill=(255,214,140) if (k+lit)%3 else (90,106,140))
                d.line([wx,y-h+30,wx,y-h+66],fill=wall,width=3)
    def tree(x,s):
        for k in range(3):
            y=612-k*s*.42;w=s*(.42-k*.09);d.polygon([(x-w,y),(x,y-s*.62),(x+w,y)],fill={'fall':(168,92,40)}.get(SEASON,(27,60,66)))
            if win:d.polygon([(x-w*.42,y-s*.36),(x,y-s*.62),(x+w*.42,y-s*.36)],fill=(226,232,240))
    house(70,190,92,76,(62,79,117),0);house(320,150,118,70,(96,74,58),1);house(560,230,96,84,(74,92,130),2);house(860,150,126,72,(110,84,62),0);house(1060,170,90,70,(62,79,117),1)
    for x,s in((30,120),(292,140),(515,110),(826,150),(1035,120)):tree(x,s)
    d.polygon([(0,606),(300,596),(640,612),(940,598),(1200,608),(1200,H),(0,H)],fill=GR)
    lg=Image.open(io.BytesIO(cairosvg.svg2png(url=f'{R}/images/logo.svg',output_width=96))).convert('RGBA');b.paste(lg,(552,34),lg)
    mid(d,600,196,title,ser(100),IV);mid(d,600,302,'from Marcos Diaz',san(38),SOFT)

    SK=[(13,23,48),(16,28,54),(20,34,63),(26,42,74),(34,52,88)]
    mask=Image.new('L',(W,H),0);px=b.load();mp=mask.load()
    for yy in range(H):
        for xx in range(W):
            if px[xx,yy] in SK:mp[xx,yy]=255
    N=36;random.seed(4)
    fl=[(random.uniform(0,W),random.uniform(0,H),random.choice([2,3,3,4]),random.uniform(6,18),random.randrange(3)) for _ in range({'snow':90,'leaves':46,'confetti':80,'lights':34,'fireworks':0}[fx])]
    # x, y, size, start in the loop, colour
    BU=[(150,150,125,.62,(255,214,140)),(1050,150,130,.70,(236,170,104)),(330,372,88,.12,(255,240,220)),(880,380,92,.28,(255,214,140)),(600,392,80,.45,(236,170,104)),(70,345,75,.86,(255,240,220)),(1135,350,80,.96,(255,214,140))]
    fr=[]
    for n in range(N):
        t=n/N;sky=b.copy();g=ImageDraw.Draw(sky)
        for x,y,R_,st,c in (BU if fx=='fireworks' else []):
            u=((t-st)%1)/.42
            if u>1:continue
            e=1-(1-u)**3;fade=max(0,1-u**2.2)
            for ring,k in((1,18),(.62,12)):
                for i in range(k):
                    an=2*math.pi*i/k+ring;dx,dy=math.cos(an),math.sin(an);q=R_*ring*e;q0=q*.72;drop=26*u*u
                    col=tuple(int(DEEP[j]+(c[j]-DEEP[j])*fade) for j in range(3))
                    g.line([x+dx*q0,y+dy*q0+drop*.6,x+dx*q,y+dy*q+drop],fill=col,width=4)
                    r=4*fade+1;g.ellipse([x+dx*q-r,y+dy*q+drop-r,x+dx*q+r,y+dy*q+drop+r],fill=col)
        # keep houses, trees and words in front of the fireworks
        f=b.copy();f.paste(sky,(0,0),mask)
        g=ImageDraw.Draw(f)
        for x,y,r,a,p in fl:
            yy=(y+H*t)%H;xx=x+a*math.sin(2*math.pi*(t+p/3))
            if fx=='lights':
                if not 330<y<600:continue
                q=1+r*1.1*(.5+.5*math.sin(2*math.pi*(t+p/3)));g.ellipse([xx-q,y-q,xx+q,y+q],fill=(255,226,150));continue
            if 130<yy<336 and 90<xx<1110:continue
            if fx=='snow':g.ellipse([xx-r,yy-r,xx+r,yy+r],fill=(255,255,255))
            else:
                an=2*math.pi*(t+p/3);q=r+5;c,s_=math.cos(an)*q,math.sin(an)*q
                pal=[(214,132,52),(185,84,40),(230,176,84)] if fx=='leaves' else [(215,180,140),(248,245,240),(236,170,104)]
                g.polygon([(xx-c,yy-s_),(xx+s_*.5,yy-c*.5),(xx+c,yy+s_),(xx-s_*.5,yy+c*.5)],fill=pal[p])
        fr.append(f)
    if fx=='fireworks':k=int(.72*N)+4;fr=fr[k%N:]+fr[:k%N]
    save(name+'.gif',fr,[80]*N,48,40)


HEADERS=[('home-value','Your home value update','winter','snow'),('home-value-spring','Your home value update','spring','lights'),('home-value-summer','Your home value update','summer','lights'),('home-value-fall','Your home value update','fall','leaves'),
('home-calendar','Your home calendar','winter','snow'),('assessment','Your property assessment','spring','lights'),('anniversary','Happy home anniversary','summer','confetti'),
('winter','Winter check-in','winter','snow'),('spring','Hello, spring','spring','lights'),('summer','Hello, summer','summer','lights'),('fourth','Happy Fourth of July','summer','fireworks'),('late-summer','Late summer check-in','summer','lights'),('fall','Hello, fall','fall','leaves'),('thanksgiving','Happy Thanksgiving','fall','leaves'),('holidays','Happy Holidays','winter','snow'),('hello-spring','Checking in','spring','lights'),('hello-summer','Checking in','summer','lights'),('hello-fall','Checking in','fall','leaves'),('hello-winter','Checking in','winter','snow')]
if __name__=='__main__':
    for h in HEADERS:
        if len(sys.argv)<2 or h[0] in sys.argv[1:]:hero(*h)
