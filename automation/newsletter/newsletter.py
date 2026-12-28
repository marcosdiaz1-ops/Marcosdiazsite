"""Builds the animated market newsletter (4 GIFs + email HTML). See README.md.
Usage: python3 automation/newsletter/newsletter.py /tmp/newsletter.json /tmp/newsletter-out.html
"""
import math,random,subprocess,io,json,sys,os,shutil,html as H_
from PIL import Image,ImageDraw,ImageFont
import cairosvg
R=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
D=json.load(open(sys.argv[1]));OUT=sys.argv[2]
MON='Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
FULL='January February March April May June July August September October November December'.split()
KEY=D['month_key'];Y_,M_=map(int,KEY.split('-'));D['month']=f'{FULL[M_-1]} {Y_}'
IMG=f'{R}/images/newsletter/{KEY}';os.makedirs(IMG,exist_ok=True)
SEASON=D.get('season') or {12:'winter',1:'winter',2:'winter',3:'spring',4:'spring',5:'spring',6:'summer',7:'summer',8:'summer',9:'fall',10:'fall',11:'fall'}[D['send_month']]
allp=json.load(open(f'{R}/automation/market-update/months.json'))
idx=lambda k:int(k[:4])*12+int(k[5:])-1
D['prices']=[(idx(k),v) for k,v in allp if idx(KEY)-11<=idx(k)<=idx(KEY)]
assert D['prices'] and D['prices'][-1][0]==idx(KEY),'months.json does not have this month yet: run the market page update first'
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

# ---- 1. winter header: snow over a street of homes ----
def hero():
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
    mid(d,600,196,'Sioux Falls market update',ser(92),IV);mid(d,600,278,D['month']+' numbers',san(38),SOFT)
    N=30;fl=[(random.uniform(0,W),random.uniform(0,H),random.choice([2,3,3,4,6]),random.uniform(6,20),random.randrange(3)) for _ in range({'winter':95,'fall':46,'spring':34,'summer':34}[SEASON])]
    fr=[]
    for n in range(N):
        f=b.copy();g=ImageDraw.Draw(f);t=n/N
        for x,y,r,a,p in fl:
            yy=(y+H*t*(1 if r<5 else 2))%H;xx=x+a*math.sin(2*math.pi*(t+p/3));
            if 140<yy<308 and 120<xx<1080:continue  # keep big flakes off the words
            if win:g.ellipse([xx-r,yy-r,xx+r,yy+r],fill=(255,255,255) if r>2 else (178,190,212))
            elif SEASON=='fall':
                an=2*math.pi*(t+p/3);q=r+5;c,s_=math.cos(an)*q,math.sin(an)*q
                g.polygon([(xx-c,yy-s_),(xx+s_*.5,yy-c*.5),(xx+c,yy+s_),(xx-s_*.5,yy+c*.5)],fill=[(214,132,52),(185,84,40),(230,176,84)][p])
            else:
                # soft lights that glow in place on spring and summer evenings
                if not 320<y<600:continue
                gl=.5+.5*math.sin(2*math.pi*(t+p/3));q=1+r*gl*.9;g.ellipse([x+a*math.sin(2*math.pi*t)-q,y-q,x+a*math.sin(2*math.pi*t)+q,y+q],fill=(255,226,150))
        fr.append(f)
    save('hero.gif',fr,[90]*N,40,40)

# ---- 2. stats that count up (first frame shows final numbers for inboxes that freeze GIFs) ----
def stats():
    W,H=1200,760;S=D['stats']
    def draw(t):
        im=Image.new('RGB',(W,H),IV);d=ImageDraw.Draw(im)
        for i,s in enumerate(S):
            x=20+(i%2)*590;y=20+(i//2)*370;w,h=570,350
            k=ease((t-i*.12)/.64)
            d.rounded_rectangle([x,y,x+w,y+h],22,fill=NAVY if i==0 else (255,255,255),outline=None if i==0 else LINE,width=3)
            v=s['from']+(s['to']-s['from'])*k
            txt=s['fmt'].format(v if '.1f' in s['fmt'] else int(round(v)))
            d.text((x+40,y+66),s['label'],font=san(38),fill=SOFT if i==0 else INK,anchor='lm')
            d.text((x+38,y+178),txt,font=med(112),fill=IV if i==0 else NAVY,anchor='lm')
            d.text((x+40,y+288),s['note'],font=med(33),fill=SOFT if i==0 else BTN,anchor='lm')
        return im
    n=26;fr=[draw(9)]+[draw(i/(n-1)*1.0) for i in range(n)]+[draw(9)]
    save('stats.gif',fr,[500]+[60]*n+[7000],40,0)

# ---- 3. price line that draws itself ----
def chart():
    W,H=1200,560;P=D['prices'];vs=[v for _,v in P];lo=min(vs)//20000*20000;hi=-(-max(vs)//20000)*20000
    if lo==min(vs):lo-=20000
    a0=P[0][0];sp=max(P[-1][0]-a0,1)
    X=lambda m:70+(m-a0)*1050/sp if len(P)>1 else 600
    Y=lambda v:470-(v-lo)/(hi-lo)*400
    pts=[(X(m),Y(v)) for m,v in P]
    def draw(t):
        im=Image.new('RGB',(W,H),(255,255,255));d=ImageDraw.Draw(im)
        for g in range(lo,hi+1,20000):
            y=Y(g);d.line([20,y,1180,y],fill=LINE,width=2)
        for m,_ in P:d.text((X(m),518),MON[m%12],font=san(31),fill=INK,anchor='mm')
        end=pts[0][0]+(pts[-1][0]-pts[0][0])*t
        path=[pts[0]]
        for a,b in zip(pts,pts[1:]):
            if end>=b[0]:path.append(b)
            else:
                if end>a[0]:k=(end-a[0])/(b[0]-a[0]);path.append((end,a[1]+(b[1]-a[1])*k))
                break
        if len(path)>1:
            d.polygon(path+[(path[-1][0],470),(path[0][0],470)],fill=(245,236,225));d.line(path,fill=COP,width=9,joint='curve')
        for i,(x,y) in enumerate(pts):
            if x<=end+.5:
                last=i==len(pts)-1;r=15 if last else 10
                d.ellipse([x-r,y-r,x+r,y+r],fill=NAVY if last else COP,outline=(255,255,255),width=3)
                up=not(0<i<len(pts)-1 and pts[i-1][1]<y and pts[i+1][1]<y)
                f=med(36 if last else 29);tx=f"${P[i][1]/1000:.0f}K" if not last else f"${P[i][1]/1000:.1f}K"
                d.text((x,y-(44 if last else 36) if up else y+36),tx,font=f,fill=NAVY,anchor='mm')
        return im
    n=30;fr=[draw(1)]+[draw(ease(i/(n-1))) for i in range(n)]+[draw(1)]
    save('chart.gif',fr,[500]+[60]*n+[7000],32,0)

# ---- 4. button with a light bar running across ----
def button():
    W,H=1040,144;fr=[];n=18
    base=Image.new('RGB',(W,H),(255,255,255));ImageDraw.Draw(base).rounded_rectangle([0,0,W-1,H-1],24,fill=BTN)
    mask=Image.new('L',(W,H),0);ImageDraw.Draw(mask).rounded_rectangle([0,0,W-1,H-1],24,fill=255)
    for i in range(n+1):
        f=base.copy()
        if i:
            x=-160+(W+320)*(i-1)/(n-1);o=Image.new('L',(W,H),0);g=ImageDraw.Draw(o)
            for w,a in((90,45),(56,85),(24,130)):g.polygon([(x-w+40,0),(x+w+40,0),(x+w-40,H),(x-w-40,H)],fill=a)
            from PIL import ImageChops
            f.paste(Image.new('RGB',(W,H),(255,240,220)),(0,0),ImageChops.multiply(o,mask))
        mid(ImageDraw.Draw(f),W/2,H/2-3,"What's my home worth?",med(52),(255,255,255));fr.append(f)
    save('button.gif',fr,[2600]+[55]*n,32,15)
hero();stats();chart();button()

# ---- the email ----
S='https://605homesearch.com';J="Jost,'Helvetica Neue',Arial,sans-serif";G="'Cormorant Garamond',Georgia,serif"
def h2(t):return f'<h2 style="margin:0 0 12px;font:500 30px/1.15 {G};color:#13203b">{t}</h2>'
def p(t):return f'<p style="margin:0 0 14px;font:400 16px/1.6 {J};color:#1a2237">{t}</p>'
def img(f,alt,w=600):return f'<img src="{S}/images/newsletter/{KEY}/{f}" width="{w}" alt="{alt}" style="display:block;width:100%;max-width:{w}px;height:auto;border:0;font:500 18px/1.5 {J};color:#13203b">'
row=lambda c,pad='34px 32px',bg='#ffffff':f'<tr><td style="padding:{pad};background:{bg}" bgcolor="{bg}" class="px">{c}</td></tr>'
E=lambda x:H_.escape(x,quote=True)
salt=E('. '.join(f"{x['label']} {x['fmt'].format(x['to'])}, {x['note'][0].lower()+x['note'][1:]}" for x in D['stats'])+'.')
calt=E('Median sale price by month: '+', '.join(f"{FULL[m%12]} ${v:,}" for m,v in D['prices'])+'.')
have={m for m,_ in D['prices']};miss=[FULL[m%12] for m in range(D['prices'][0][0],idx(KEY)) if m not in have]
v0=min(v for _,v in D['prices']);lo0=v0//20000*20000-(20000 if v0%20000==0 else 0)
cnote='City of Sioux Falls. '+(f"{' and '.join([', '.join(miss[:-1]),miss[-1]]) if len(miss)>1 else miss[0]} {'aren’t' if len(miss)>1 else 'isn’t'} shown because I don’t have a published number. " if miss else '')+f'The bottom line is ${lo0//1000}K, so changes look bigger than they are.'
blog=row(h2('New on my blog')+''.join(f'<p style="margin:0 0 14px;font:400 16px/1.5 {J};color:#1a2237"><a href="{E(x["url"])}" style="font-weight:500;color:#805a31">{E(x["title"])}</a><br>{E(x["about"])}</p>' for x in D['blog']),'30px 32px 18px','#f8f5f0') if D.get('blog') else ''
mail=f'''<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="color-scheme" content="light only">
<title>Sioux Falls market update</title>
<style>:root{{color-scheme:light only}}a{{color:#805a31}}@media(max-width:480px){{.px{{padding-left:20px!important;padding-right:20px!important}}.col{{display:block!important;width:100%!important;padding:0 0 20px!important}}}}</style></head>
<body style="margin:0;padding:0;background:#efe9e0">
<div style="display:none;max-height:0;overflow:hidden">{E(D['preheader'])}</div>
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#efe9e0"><tr><td align="center">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="width:100%;max-width:600px;background:#ffffff">
<tr><td bgcolor="#13203b" style="background:#13203b;color:#fff">{img('hero.gif','Sioux Falls market update: '+D['month']+' numbers').replace('color:#13203b','color:#ffffff')}</td></tr>
{row(p('Hi there,')+p(E(D['intro'])).replace('margin:0 0 14px','margin:0'),'30px 32px 24px')}
<tr><td bgcolor="#f8f5f0" style="background:#f8f5f0;padding:10px">{img('stats.gif',salt,580)}</td></tr>
{row(h2('Median price, month by month')+img('chart.gif',calt,536)+f'<p style="margin:10px 0 0;font:400 13px/1.5 {J};color:#5a5f6e">{cnote}</p>')}
<tr><td class="px" bgcolor="#f8f5f0" style="background:#f8f5f0;padding:34px 32px 20px"><table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>
<td class="col" width="50%" valign="top" style="padding:0 16px 14px 0">{h2('If you’re buying')}{p(E(D['buyers']))}<a href="{S}/search/" style="font:500 16px {J};color:#805a31">See homes for sale</a></td>
<td class="col" width="50%" valign="top" style="padding:0 0 14px 16px">{h2('If you’re selling')}{p(E(D['sellers']))}<a href="{S}/market/" style="font:500 16px {J};color:#805a31">Read the full report</a></td>
</tr></table></td></tr>
{row(h2('Curious what your home would sell for?')+p('Citywide numbers only tell part of the story. I’ll look at recent sales near you and show you what they mean for your plans.')+f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="margin-top:20px"><tr><td align="center"><a href="{S}/home-value/" style="display:block;max-width:520px;background:#9a6b3c;border-radius:12px;color:#ffffff;text-decoration:none">'+img('button.gif','What’s my home worth?',520).replace('color:#13203b','color:#ffffff;text-align:center;border-radius:12px')+'</a></td></tr></table>')}
{blog}
<tr><td class="px" bgcolor="#13203b" style="background:#13203b;padding:30px 32px"><p style="margin:0 0 4px;font:500 26px/1.2 {G};color:#ffffff">Marcos Diaz</p>
<p style="margin:0;font:400 15px/1.7 {J};color:#e6dccd">Broker Associate, REALTOR®<br>Keller Williams Realty Sioux Falls<br><a href="tel:+16058389140" style="color:#d7b48c">605-838-9140</a> · <a href="mailto:marcosdiaz1@kw.com" style="color:#d7b48c">marcosdiaz1@kw.com</a><br><a href="{S}" style="color:#d7b48c">605homesearch.com</a> · Se habla español</p></td></tr>
<tr><td class="px" bgcolor="#efe9e0" style="background:#efe9e0;padding:22px 32px 34px;font:400 12px/1.6 {J};color:#5a5f6e">Source: REALTOR® Association of the Sioux Empire, as reported by <a href="{E(D['source_url'])}" style="color:#5a5f6e">SiouxFalls.Business</a> ({D['month']}, city of Sioux Falls). Information is deemed reliable but not guaranteed. If your home is already listed with another broker, this is not a solicitation of that listing.<br><br>Keller Williams Realty Sioux Falls, 6300 S Connie Ave, Sioux Falls, SD 57108. Each office is independently owned and operated. Equal Housing Opportunity.<br><br>You’re getting this because you signed up for my monthly market update at 605homesearch.com. <a href="mailto:marcosdiaz1@kw.com?subject=UNSUBSCRIBE" style="color:#5a5f6e">Unsubscribe</a>, or reply UNSUBSCRIBE and I’ll take you off the list.</td></tr>
</table></td></tr></table></body></html>'''

open(OUT,'w').write(mail);
W="because you signed up for my monthly market update at 605homesearch.com.";assert mail.count(W)==1
open(OUT.replace('.html','-clients.html'),'w').write(mail.replace(W,"because we worked together on your home."))
print('email',OUT,len(mail)//1024,'KB')
