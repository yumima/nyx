# SPDX-License-Identifier: AGPL-3.0-only
"""Walk every page of a Nyx in its real window, with real presses of the mouse on each link, fold and button, and tell what is wrong: a press that leads out of Nyx or nowhere,
a thing that is covered, a page with no way back or wider than the window. python3 tests/walk.py <this folder> <address> <folder for photographs> <links|folds|buttons> <path>...
Run by tests/test_window_walked.py, on a screen nobody sees. Buttons do what they say: only on sample data."""
import ctypes, json, os, pathlib, re, sys, threading, time, traceback, urllib.parse
sys.path.insert(0, sys.argv[1]); import desktop
Gdk, GLib, Gtk, WebKit2 = desktop.toolkit()
url, out, mode, starts = sys.argv[2], pathlib.Path(sys.argv[3]), sys.argv[4], sys.argv[5:]; url, _, door = url.partition("#"); opens = "/".join(url.split("/")[:3]) + "/?door=" + door   # the address that lets the window in
out.mkdir(parents=True, exist_ok=True); WALK=float(os.environ.get("WALK","240")); LIMIT=time.monotonic()+WALK; FIRST=time.monotonic()+min(60,WALK)
x11,xtst=ctypes.CDLL("libX11.so.6"),ctypes.CDLL("libXtst.so.6"); x11.XOpenDisplay.restype=ctypes.c_void_p; scr=ctypes.c_void_p(x11.XOpenDisplay(None))
VIEW=[]; handed=[]; Gtk.show_uri_on_window=lambda w,a,t: handed.append(a)
bad=[]; done={"pages":0,"links":0,"outs":0,"folds":0,"buttons":0}; log=open(out/"log","w")
def say(*w): print(*w,file=log,flush=True)
def fault(*w):
    if w not in bad: bad.append(w); say("FAULT",*w); shot(VIEW[0],f"fault{len(bad):02}")
JS=r'''(() => { const found=[]; const take=(doc,dx,dy,frame)=>{ for (const one of doc.querySelectorAll('a[href],summary,button')) { if (!one.checkVisibility || !one.checkVisibility({visibilityProperty:true})) continue; const r=one.getBoundingClientRect(); if (r.width<2||r.height<2) continue; const f=one.closest('form'); found.push({kind:one.tagName, href:one.href&&one.href.baseVal!==undefined?new URL(one.href.baseVal,doc.baseURI).href:one.href||'', words:(one.innerText||one.getAttribute('aria-label')||one.title||'').trim().slice(0,60), action:f?f.getAttribute('action')+'|'+(one.name||'')+'='+(one.value||''):'', off:one.disabled||false, frame}); } };
take(document,0,0,-1); [...document.querySelectorAll('iframe')].forEach((f,i)=>{ try { take(f.contentDocument,0,0,i) } catch(e){} });
return JSON.stringify({all:found, title:document.title, text:document.body.innerText.slice(0,3000), wide:document.documentElement.scrollWidth-innerWidth, back:!!document.querySelector('header a[href^="/"]'), where:location.href}) })()'''
AT=r'''((want) => { const frame=want.frame, doc=frame<0?document:document.querySelectorAll('iframe')[frame].contentDocument; const href=one=>one.href&&one.href.baseVal!==undefined?new URL(one.href.baseVal,doc.baseURI).href:one.href||''; const words=one=>(one.innerText||one.getAttribute('aria-label')||one.title||'').trim().slice(0,60); const act=one=>{const f=one.closest('form'); return f?f.getAttribute('action')+'|'+(one.name||'')+'='+(one.value||''):''};
const same=[...doc.querySelectorAll('a[href],summary,button')].filter(one=>one.checkVisibility({visibilityProperty:true})&&one.getBoundingClientRect().width>=2&&one.tagName===want.kind&&href(one)===want.href&&words(one)===want.words&&(want.kind!=='BUTTON'||act(one)===want.action)); const one=same[want.nth||0]; if(!one) return 'null';
one.scrollIntoView({block:'center',behavior:'instant'}); const r=one.getClientRects()[0]; let x=r.left+Math.min(r.width/2,60),y=r.top+r.height/2; const hit=doc.elementFromPoint(x,y); const covered=!hit||!(one.contains(hit)||hit.contains(one)); if(frame>=0){const f=document.querySelectorAll('iframe')[frame].getBoundingClientRect(); x+=f.left;y+=f.top;} const d=one.closest('details'); return JSON.stringify({x,y,covered,over:hit?hit.tagName+'.'+(hit.className.baseVal??hit.className):'nothing',open:!!(d&&d.open)}) })'''
LOOKS='(document.querySelector("main,[role=main]")||document.body).outerHTML.length+"|"+document.body.innerText.length+"|"+[...document.querySelectorAll("textarea")].map(one=>one.value).join("|")+"|"+(document.activeElement||{}).tagName'
def spin(sec):
    end=time.monotonic()+sec
    while time.monotonic()<end:
        while Gtk.events_pending(): Gtk.main_iteration()
        time.sleep(.004)
def js(view,words):
    got=[]
    view.evaluate_javascript(words,-1,None,None,None,lambda v,r:got.append(v.evaluate_javascript_finish(r)) if True else None)
    end=time.monotonic()+8
    while not got and time.monotonic()<end: spin(.01)
    return got[0].to_string() if got else "null"
def settle(view,least=.12):
    spin(least); end=time.monotonic()+15
    while view.is_loading() and time.monotonic()<end: spin(.02)
    spin(.05)
def go(view,address): say("GO",address); js(view,"sessionStorage.clear()"); view.load_uri(address); settle(view)
def shot(view,name):
    spin(.15); g=view.get_window(); Gdk.pixbuf_get_from_window(g,0,0,g.get_width(),g.get_height()).savev(str(out/f"{name}.png"),"png",[],[])
def press(view,x,y):
    _,left,top=view.get_window().get_origin(); a=view.get_allocation(); xtst.XTestFakeMotionEvent(scr,-1,int(left+x),int(top+y),0)
    for d in (1,0): xtst.XTestFakeButtonEvent(scr,1,d,15)
    x11.XFlush(scr)
def read(view,where):
    told=js(view,JS); told=json.loads(told) if told!="null" else None
    if not told: fault("nothing drawn",where); return {"all":[],"where":where,"title":"","text":""}
    if not told["where"].startswith(url): fault("LEFT NYX",where,"->",told["where"])
    if not told["back"]: fault("no way back in the header",where)
    if told["wide"]>0: fault("wider than the window by",told["wide"],where)
    if re.search(r"not found: this page|Traceback|refused: this page|None None",told["text"]): fault("error page",where,told["text"][:160].replace("\n"," "))
    return told
def short(a): return a.replace(url,"") or "/"
def shape(address):
    """What makes one page the same as another: neither which application it is of nor which is chosen beside it, nor what was answered last or which folder is looked in."""
    path, _, asked = address.replace("another", "example").partition("?")
    told = {name: words for name, words in urllib.parse.parse_qsl(asked) if name not in ("did", "said", "about", "in", "app")}
    if set(told) & {"item", "ask", "view", "box"}: told.pop("only", None)
    return path, tuple(sorted(told.items()))
def walk(view):
    VIEW.append(view)
    queue,seen,pressed=list(starts),set(),set(); later=[]
    while queue and time.monotonic()<LIMIT:
        path=queue.pop(0)
        if shape(path) in seen: continue
        seen.add(shape(path)); go(view,url+path); told=read(view,path); real=short(told["where"]).split("#")[0]
        if real!=path:
            if shape(real) not in seen: queue.insert(0,real)
            continue
        counts={}
        for one in told["all"]:
            k=(one["kind"],one["href"],one["words"],one["action"] if one["kind"]=="BUTTON" else ""); one["nth"]=counts.get(k,0); counts[k]=one["nth"]+1
        done["pages"]+=1; name=f"{done['pages']:03}"; say("PAGE",name,path,"|",told["title"]); shot(view,name)
        seq={}
        for one in told["all"]:
            n=seq.get(one["frame"],0); seq[one["frame"]]=n+1
            if time.monotonic()>LIMIT: break
            href=one["href"]; inside=href.startswith(url)
            if one["kind"]=="BUTTON":
                later.append((path,n,one)); continue
            if mode!=("folds" if one["kind"]=="SUMMARY" else "links"):   # the buttons are pressed at the end; what is not pressed is still followed
                if inside and shape(short(href).split("#")[0]) not in seen: queue.append(short(href).split("#")[0])
                continue
            key=(one["kind"],shape(short(href)) if inside else (path,href),"" if inside else one["words"])
            if one["kind"]=="SUMMARY": key=("S",re.sub(r"\d+","",one["words"]),shape(path)[0],tuple(k for k,_ in shape(path)[1]))
            if key in pressed: continue
            pressed.add(key)
            if one['kind']!='SUMMARY' or short(js(view,"location.href"))!=path: go(view,url+path)
            state=js(view,LOOKS); at=json.loads(js(view,AT+"("+json.dumps(one)+")"))
            if not at: fault("vanished",path,one["words"]); continue
            if at["covered"]: fault("covered by "+at["over"],path,one["kind"],one["words"]); continue
            js(view,"window.arrived=0; for (const one of [document,...[...document.querySelectorAll('iframe')].map(f=>f.contentDocument)]) one&&one.addEventListener('click',()=>window.arrived++,true); 1"); before=len(handed); press(view,at["x"],at["y"]); settle(view,.15 if one["kind"]=="SUMMARY" else .25)
            now=js(view,"location.href")
            if one["kind"]=="SUMMARY":
                done["folds"]+=1; after=json.loads(js(view,AT+"("+json.dumps(one)+")")); until=time.monotonic()+5
                while after and after.get("open")==at.get("open") and time.monotonic()<until: settle(view,.1); after=json.loads(js(view,AT+"("+json.dumps(one)+")"))   # a busy computer opens it later
                if after and after.get("open")==at.get("open"): fault("fold does not move",path,one["words"],"clicks that arrived: "+js(view,"window.arrived"))
                read(view,path+" with "+one["words"]+" open"); go(view,url+path)
            elif inside:
                done["links"]+=1; read(view,path+" -> "+one["words"])
                if len(handed)!=before: fault("a page of Nyx sent out",path,href)
                if now==url+path and href.split("#")[0]!=url+path and js(view,LOOKS)==state:   # what a press does in its place is seen in the page
                    fault("press led nowhere",path,one["words"],short(href))
                p=short(href).split("#")[0]
                if shape(p) not in seen: queue.append(p)
            else:
                done["outs"]+=1
                if handed[before:]!=[href] and [h.rstrip("/") for h in handed[before:]]!=[href.rstrip("/")]: fault("not handed to the browser once",path,href,handed[before:])
                if now!=url+path: fault("the window moved",path,now)
    done["left"]=len([q for q in queue if shape(q) not in seen]); say("pages left unwalked",done["left"])
    kinds=set()
    if mode=="buttons":
        later.sort(key=lambda l: (l[2]['words'].startswith('Pause '), l[2]['words']=='Reject'))
        for path,n,one in later:
            if time.monotonic()>LIMIT: done["left"]+=1; say("buttons cut short"); break
            key=(re.sub(r"[0-9a-f]{6,}|\d+","",one["action"]),one["words"])
            if key in kinds or one["off"]: continue
            go(view,url+path); told=read(view,path); one=dict(one,nth=0); kinds.add(key); at=json.loads(js(view,AT+"("+json.dumps(one)+")"))
            if not at: say('button gone',path,one['words']); continue   # an answer before it took it away
            if at["covered"]: fault("button covered",path,one["words"],(at or {}).get("over")); continue
            press(view,at["x"],at["y"]); settle(view,.5); done["buttons"]+=1; now=read(view,path+" -> ["+one["words"]+"]"); say("BUTTON",path,"|",one["words"],"|",one["action"],"->",short(now["where"])); shot(view,f"b{done['buttons']:02}")
    else: say("buttons not pressed:",sorted({o["words"] for _,_,o in later}))
def ended():
    print(json.dumps({"done":done,"handed":sorted(set(handed)),"bad":bad})); sys.stdout.flush(); os._exit(0)
def cut():
    say("STUCK in",*traceback.format_stack(sys._current_frames()[threading.main_thread().ident])); bad.append(("the walk was stuck in one step",)); ended()
def begin():
    w=next(x for x in Gtk.Window.list_toplevels() if hasattr(x.get_child(),"get_uri"))
    if w.get_child().is_loading() or not (w.get_child().get_uri() or "").startswith(url):
        if time.monotonic()<FIRST: return True
        say("FAULT the first page never loaded"); bad.append(("the first page never loaded",)); ended()   # not by fault(): there is no view yet to photograph
    try: spin(.5); walk(w.get_child())
    except Exception as err:
        say(traceback.format_exc()); bad.append(("the walk broke",repr(err)))
    ended()
late=threading.Timer(WALK+15,cut); late.daemon=True; late.start()
say("BEGUN",mode,url); GLib.timeout_add(500,begin);desktop.web_view(opens,out/"profile",None)
