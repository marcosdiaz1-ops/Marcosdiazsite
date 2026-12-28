"""Wraps a client email in Marcos's animated design. See README.md.
Usage: python3 automation/client-emails/client_email.py <header> /tmp/body.html /tmp/email.html
"""
import os,re,sys
R=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
name,src,out=sys.argv[1:4]
assert os.path.exists(f'{R}/images/email-headers/{name}.gif'),'no such header: '+name
ALT={'home-value':'Your home value update','home-calendar':'Your home calendar','assessment':'Your property assessment','anniversary':'Happy home anniversary','winter':'Winter check-in','spring':'Hello, spring','summer':'Hello, summer','fourth':'Happy Fourth of July','late-summer':'Late summer check-in','fall':'Hello, fall','thanksgiving':'Happy Thanksgiving','holidays':'Happy Holidays','hello':'Checking in'}
alt=ALT.get(name) or ALT[re.sub('-(spring|summer|fall|winter)$','',name)]
J="Jost,'Helvetica Neue',Arial,sans-serif"
b=open(src).read().strip()
bad=set(re.findall(r'<\s*([a-zA-Z0-9]+)',b))-{'p','ul','li','a','b','br','h2'}
assert not bad,f'use only p, ul, li, a, b, br, h2 (found {bad})'
b=b.replace('<p>',f'<p style="margin:0 0 16px;font:400 17px/1.6 {J};color:#1a2237">').replace('<ul>','<ul style="margin:0 0 16px;padding-left:22px">').replace('<li>',f'<li style="margin:0 0 8px;font:400 16px/1.5 {J};color:#1a2237">').replace('<h2>',"<h2 style=\"margin:22px 0 10px;font:500 25px/1.2 'Cormorant Garamond',Georgia,serif;color:#13203b\">").replace('<a ','<a style="color:#805a31" ')
h=f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><meta name="color-scheme" content="light only"></head>
<body style="margin:0;padding:0;background:#efe9e0"><table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#efe9e0"><tr><td align="center">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="width:100%;max-width:600px;background:#ffffff">
<tr><td bgcolor="#0d1730" style="background:#0d1730"><img src="https://605homesearch.com/images/email-headers/{name}.gif" width="600" alt="{alt}, from Marcos Diaz" style="display:block;width:100%;max-width:600px;height:auto;border:0;font:500 24px/1.5 {J};color:#ffffff"></td></tr>
<tr><td style="padding:32px 28px 18px">{b}
<p style="margin:26px 0 0;font:400 15px/1.7 {J};color:#1a2237"><b style="font-weight:500">Marcos Diaz</b><br>Broker Associate, Keller Williams Realty Sioux Falls<br><a href="tel:+16058389140" style="color:#805a31">605-838-9140</a> · <a href="mailto:marcosdiaz1@kw.com" style="color:#805a31">marcosdiaz1@kw.com</a><br><a href="https://605homesearch.com" style="color:#805a31">605homesearch.com</a></p></td></tr>
<tr><td style="padding:14px 28px 28px;font:400 12px/1.6 {J};color:#5a5f6e">Keller Williams Realty Sioux Falls, 6300 S Connie Ave, Sioux Falls, SD 57108. Each office is independently owned and operated.<br>Don’t want these emails? Just reply STOP.</td></tr>
</table></td></tr></table></body></html>'''
if sys.argv[4:]==['es']:
    for x,y in (('Broker Associate, Keller','Agente de bienes raíces (Broker Associate), Keller'),('Each office is independently owned and operated.','Cada oficina es de propiedad y operación independiente.'),('Don’t want these emails? Just reply STOP.','¿No desea recibir estos correos? Solo responda STOP.')):
        assert x in h;h=h.replace(x,y)
open(out,'w').write(h);print('ok',out,len(h),'characters')
