#!/usr/bin/python3
import concurrent.futures,csv,datetime,json,pathlib,re,subprocess,urllib.request,os
page=pathlib.Path(__file__).resolve().parent / 'public/index.html'
html=page.read_text()
today=datetime.date.today()
def update(item):
    key,raw=item
    old=json.loads(raw)
    try:
        url='https://fred.stlouisfed.org/graph/fredgraph.csv?id='+key+'&cosd='+str(today-datetime.timedelta(days=1940))
        with urllib.request.urlopen(url,timeout=16) as response:
            reader=csv.reader(response.read().decode('utf-8-sig').splitlines())
            assert next(reader)[1]==key
            rows=[[d,float(v)] for d,v in reader if v not in ('','.') and datetime.date.fromisoformat(d)<=today]
            assert len(rows)>=min(len(old)*.9,55) and rows[-1][0]>=old[-1][0]
            return key,json.dumps(rows,separators=(',',':'),allow_nan=False),True
    except Exception as err:
        print(key,'kept saved observations',err)
        return key,raw,False
items=re.findall(r'^([A-Z0-9]+):(\[\[.*?\]\]),$',html,re.M)
items=[a for a in items if not a[0].startswith('SEC')]
assert len(items)==59
with concurrent.futures.ThreadPoolExecutor(4) as pool:
    results=list(pool.map(update,items))
for (key,raw),(name,new,ok) in zip(items,results):
    html=html.replace(key+':'+raw+',',key+':'+new+',')
if not any(ok for _,_,ok in results): raise RuntimeError('All feeds failed. Keeping existing deployment.')
for key,raw,ok in results:
    if not ok: print('::warning::Saved observations retained for '+key)
msg=str(sum(ok for _,_,ok in results))+'/59 FRED feeds refreshed '+str(today)+' · '
html=re.sub(r"\.textContent='[^']*FRED [ +]*SEC  /  Latest observation", ".textContent='"+msg+"FRED + SEC  /  Latest observation",html)
if any(ok for _,_,ok in results):
    html=re.sub(r"const snapshot='[0-9-]+'","const snapshot='"+str(today)+"'",html)
tmp=page.with_suffix('.tmp')
tmp.write_text(html)
os.replace(tmp,page)
print(msg)
