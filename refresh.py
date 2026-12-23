#!/usr/bin/python3
import concurrent.futures,csv,datetime,json,pathlib,re,subprocess,urllib.request,os
page=pathlib.Path(__file__).resolve().parent / 'public/index.html'
html=page.read_text()
import zoneinfo
today=datetime.datetime.now(zoneinfo.ZoneInfo('America/New_York')).date()
def update(item):
    key,raw=item
    old=json.loads(raw)
    try:
        url='https://fred.stlouisfed.org/graph/fredgraph.csv?id='+key+'&cosd='+str(today-datetime.timedelta(days=4400 if key.startswith('FY') else 1940))
        with urllib.request.urlopen(url,timeout=16) as response:
            reader=csv.reader(response.read().decode('utf-8-sig').splitlines())
            assert next(reader)[1]==key
            rows=[[d,float(v)] for d,v in reader if v not in ('','.') and datetime.date.fromisoformat(d)<=today]
            assert len(rows)>=min(len(old)*.85,55) and rows[-1][0]>=old[-1][0]
            merged=dict(old);merged.update(rows)
            return key,json.dumps(sorted(merged.items()),separators=(',',':'),allow_nan=False),True
    except Exception as err:
        print(key,'kept saved observations',err)
        return key,raw,False
items=re.findall(r'^([A-Z0-9]+):(\[\[.*?\]\]),$',html,re.M)
items=[a for a in items if not a[0].startswith('SEC')]
assert len(items)>=59
with concurrent.futures.ThreadPoolExecutor(4) as pool:
    results=list(pool.map(update,items))
for (key,raw),(name,new,ok) in zip(items,results):
    html=html.replace(key+':'+raw+',',key+':'+new+',')
if not any(ok for _,_,ok in results): print('::warning::All FRED feeds retained')
for key,raw,ok in results:
    if not ok: print('::warning::Saved observations retained for '+key)
msg=str(sum(ok for _,_,ok in results))+'/'+str(len(items))+' FRED feeds refreshed '+str(today)+' · '
if any(ok for _,_,ok in results):html=re.sub(r"\.textContent='[^']*FRED [ +]*SEC  /  Latest observation", ".textContent='"+msg+"FRED + SEC  /  Latest observation",html)
if any(ok for _,_,ok in results):
    html=re.sub(r"const snapshot='[0-9-]+'","const snapshot='"+str(today)+"'",html)
import urllib.parse, time, math, zoneinfo, xml.etree.ElementTree as ET, email.utils
east=zoneinfo.ZoneInfo('America/New_York')
now=datetime.datetime.now(east)
def stamp(ts):
    return datetime.datetime.fromtimestamp(ts,east)
def download(url):
    req=urllib.request.Request(url,headers={'User-Agent':'DailyDigitalDash/1.0 (public market briefing)','Accept':'*/*'})
    try:
        with urllib.request.urlopen(req,timeout=12) as res:return res.read(4000000)
    except Exception:
        if not url.startswith('https://query1.finance.yahoo.com/'):raise
        alt=urllib.request.Request(url.replace('query1.','query2.'),headers={'User-Agent':'Mozilla/5.0'})
        with urllib.request.urlopen(alt,timeout=12) as res:return res.read(4000000)
def savevolume(sym,item):
    assert item['meta']['symbol']==sym
    info=item['meta']
    ts=info['regularMarketTime']
    session=str(stamp(ts).date())
    assert ts<=time.time()+60
    series={str(stamp(t).date()):v for t,v in zip(item['timestamp'],item['indicators']['quote'][0]['volume']) if v and v>0 and str(stamp(t).date())<session}
    prior=sorted(series.items())[-20:]
    vol=info.get('regularMarketVolume')
    if not vol or vol<=0 or len(prior)<20:return
    row=dict(d=session,t=ts,v=vol,mean=sum(v for d,v in prior)/20,last=prior[-1])
    old=feed.setdefault('volume',{}).get(sym,{})
    if old.get('t',0)>ts:return
    feed['volume'][sym]=row
    try:
        intr=json.loads(download('https://query1.finance.yahoo.com/v8/finance/chart/'+sym+'?interval=5m&range=1mo'))['chart']['result'][0]
        assert intr['meta']['symbol']==sym
        cutoff=min(960,stamp(ts).hour*60+stamp(ts).minute)//5*5
        days={}
        for t,v in zip(intr['timestamp'],intr['indicators']['quote'][0]['volume']):
            dt=stamp(t);minute=dt.hour*60+dt.minute
            if 570<=minute<cutoff and v is not None and v>=0:days.setdefault(str(dt.date()),{})[minute]=v
        totals={d:sum(v.values()) for d,v in days.items() if len(v)==(cutoff-570)//5 and sum(v.values())>0}
        prev=sorted(d for d in totals if d<session)[-20:]
        if session in totals and len(prev)==20:
            row.update(pace=totals[session],bench=sum(totals[d] for d in prev)/20,until='%02d:%02d'%divmod(cutoff,60))
    except Exception:pass

def prices(ticker,intra):
    url='https://query1.finance.yahoo.com/v8/finance/chart/'+urllib.parse.quote(ticker)+'?interval='+('5m&range=5d' if intra else ('1d&range=5y' if ticker in world or ticker in tracked else '1d&range=3mo'))
    item=json.loads(download(url))['chart']['result'][0]
    series=[(t,round(x,4)) for t,x in zip(item['timestamp'],item['indicators']['quote'][0]['close']) if x and x>0 and math.isfinite(x) and t<=time.time()+60]
    if not intra:
        rows={str(stamp(t).date()):x for t,x in series}
        if ticker in ('SPY','QQQ','IWM'):
            try:savevolume(ticker,item)
            except Exception as e:print('Volume retained',ticker,str(e)[:60])
        if ticker in tracked:
            dates=sorted({str(stamp(t).date()) for t in item['timestamp'] if t<=time.time()+60})
            try:
                fast=json.loads(download('https://query1.finance.yahoo.com/v8/finance/chart/'+ticker+'?interval=5m&range=1d'))['chart']['result'][0]
                info=fast['meta']
                ts=info['regularMarketTime']; session=str(stamp(ts).date())
                assert info['symbol']==ticker and ts<=time.time()+60 and session>=max(rows)
                prior=max(d for d in dates if d<session)
                if info.get('previousClose') and info['previousClose']>0:rows[prior]=info['previousClose']
                assert 0<info['regularMarketPrice']<1e8
                rows[session]=info['regularMarketPrice']
                quotes[ticker]=ts
                bars=[[t,x] for t,x in zip(fast['timestamp'],fast['indicators']['quote'][0]['close']) if x and x>0 and str(stamp(t).date())==session and t<=time.time()+60]
                if len(bars)>1:barsBySymbol[ticker]=bars
            except Exception as err:print('Quote fallback',ticker,str(err)[:80])
        return sorted(rows.items())
    if ticker.startswith('^'):
        day=max(stamp(t).date() for t,x in series)
        return [[t,x] for t,x in series if stamp(t).date()==day and '09:30'<=stamp(t).strftime('%H:%M')<='16:00']
    return [[t,x] for t,x in series if t>time.time()-86400]
def crypto(symbol):
    a=json.loads(download('https://api.exchange.coinbase.com/products/'+symbol+'/candles?granularity=300'))
    return sorted([[r[0],r[4]] for r in a if time.time()-86400<=r[0]<=time.time() and r[4]>0])
def news(q):
    url='https://news.google.com/rss/search?q='+urllib.parse.quote(q+' when:5d')+'&hl=en-US&gl=US&ceid=US:en'
    rows=[]
    for item in ET.fromstring(download(url)).findall('./channel/item'):
        title=item.findtext('title','')
        link=item.findtext('link','')
        if title and link.startswith('https://news.google.com/'):
            rows.append([title,link,str(email.utils.parsedate_to_datetime(item.findtext('pubDate')).astimezone(east).date())])
    return sorted(rows,key=lambda x:x[2],reverse=True)[:4]
def curve(key):
    root,suffix=key.split('.')
    rows=[]
    for j in range(0,6):
        idx=now.month-1+j
        symbol=root+'FGHJKMNQUVXZ'[idx%12]+str((now.year+idx//12)%100)+'.'+suffix
        try:
            a=prices(symbol,False)
            if a and (now.date()-datetime.date.fromisoformat(a[-1][0])).days<=4:
                rows.append([symbol,*a[-1]])
            if len(rows)>=3:break
        except Exception:pass
    return rows
marker=re.search(r'^const feed=(.*);$',html,re.M)
feed=json.loads(marker[1]) if marker else {}
def releasevalues(k,rows):
    def fmt(n):
        v=rows[n][1]
        if k in ['PCEPI','PCEPILFE','CPIAUCNS','CPILFENS','PPIFIS']:
            return f'{(v/rows[n-12][1]-1)*100:.1f}% YoY'
        if k=='GDPC1':return f'{((v/rows[n-1][1])**4-1)*100:.1f}% ann.'
        if k=='PAYEMS':return f'{(v-rows[n-1][1])*1000:+,.0f} jobs'
        if k=='UNRATE':return f'{v:.1f}%'
        if k=='ICSA':return f'{v:,.0f}'
        return f'{(v/rows[n-1][1]-1)*100:+.1f}% MoM'
    return fmt(-1),fmt(-2)
for (k,old),(_,new,ok) in zip(items,results):
    if not ok or k not in 'PCEPI PCEPILFE CPIAUCNS CPILFENS PPIFIS GDPC1 PAYEMS UNRATE ICSA RSAFS INDPRO HOUST'.split():continue
    rows=json.loads(new)
    if len(rows)<15 or rows[-1][0]<=json.loads(old)[-1][0]:continue
    value,prior=releasevalues(k,rows)
    feed.setdefault('releases',[]).append(dict(key=k,period=rows[-1][0],day=str(today),value=value,prior=prior))
    feed['releases']=feed['releases'][-60:]
def task(pair):
    k,sym=pair
    try:
        if k.startswith('read'):out=news(sym)
        elif k.startswith('fut'):out=curve(sym)
        elif k.startswith('CB'):
            try:out=crypto(sym)
            except Exception:out=prices(sym,True)
        else:out=prices(sym,sym.startswith('^'))
        if len(out)<(1 if k.startswith('read') else 2):raise ValueError('insufficient observations')
        return k,out
    except Exception as e:
        print('Unavailable:',k,str(e)[:90])
        return k,None
world='VXUS EFA EEM VGK VPL EWJ EWU EWG EWQ EWC EWA MCHI INDA EWZ EWT EWY EWW'.split()
jobs={'DJIA':'^DJI','NASDAQCOM':'^IXIC','SP500':'^GSPC','CBBTCUSD':'BTC-USD','CBETHUSD':'ETH-USD','CBLTCUSD':'LTC-USD'}
jobs.update({k:k for k in 'XLC XLY XLP XLE XLF XLV XLI XLK XLB XLRE XLU SPY IWM QQQ EFA EEM TLT HYG GLD AAPL AMZN NVDA META GOOG TSLA MSFT AVGO JPM LLY ORCL AMD NFLX XOM COST WMT BAC V MA JNJ'.split()})
jobs.update({k:k for k in world})
tracked={k for k,sym in jobs.items() if k==sym}
quotes={};barsBySymbol={}
jobs['read14']='Federal Reserve monetary policy FOMC rates'
jobs['read13']='foreign exchange currencies dollar yen euro'
jobs['read12']='international equities European Asian emerging stock markets'
jobs.update({'futWTI':'CL.NYM','futGas':'NG.NYM','futBrent':'BZ.NYM'})
for n,q in enumerate(['US markets stocks bonds','S&P 500 earnings estimates','Treasury yields dollar','high yield credit spreads','oil copper commodities','bitcoin ethereum prices','private equity real estate','US inflation employment','US economic outlook leading indicators','US economic calendar releases','US fiscal deficit trade','commodity futures curve']):
    jobs['read'+str(n)]=q
with concurrent.futures.ThreadPoolExecutor(5) as pool:
    for k,rows in pool.map(task,jobs.items()):
        if not rows:continue
        if k in tracked:
            old=feed.get(k,[])
            if old and rows[-1][0]<old[-1][0]:continue
            t=quotes.get(k)
            if t and t<feed.get('asof',{}).get(k,0):continue
            if not t and rows[-1][0]==str(today) and now.hour<16:rows=[p for p in rows if p[0]!=str(today)]
            merged=dict(old);merged.update(rows)
            feed[k]=sorted(merged.items())
            if t:feed.setdefault('asof',{})[k]=t
            if k in barsBySymbol:feed.setdefault('bars',{})[k]=barsBySymbol[k]
        elif k in ('SP500','NASDAQCOM','DJIA','CBBTCUSD','CBETHUSD','CBLTCUSD'):
            if not feed.get(k) or rows[-1][0]>=feed[k][-1][0]:feed[k]=rows
        else:feed[k]=rows
try:
    days=json.loads(re.search(r'Fed:(\[[0-9,]+\])',html)[1])
    meetings=[datetime.date(2027 if m else 2026,m or 12,d) for m,d in enumerate(days) if d]
    meeting=next(d for d in meetings if d>today or (d==today and now.hour<14))
    month=(meeting.replace(day=28)+datetime.timedelta(days=5)).replace(day=1)
    if not any(d.replace(day=1)==month for d in meetings) and month.year<=2027:
        sym='ZQ'+'FGHJKMNQUVXZ'[month.month-1]+str(month.year%100)+'.CBT'
        info=json.loads(download('https://query1.finance.yahoo.com/v8/finance/chart/'+sym+'?interval=1d&range=1mo'))['chart']['result'][0]['meta']
        assert info['symbol']==sym and 75<info['regularMarketPrice']<=100 and info['regularMarketTime']<=time.time()+60
        feed['fedFuture']=dict(sym=sym,price=info['regularMarketPrice'],t=info['regularMarketTime'],meeting=str(meeting))
except Exception as err:print('::warning::Fed futures unavailable',str(err)[:90])
# Daily reference rates, quoted as units per USD. Retain existing history on outages.
def refresh_fx():
    step=datetime.timedelta(days=1)
    start=today-1850*step
    prior=feed.get('fx',{})
    records={d:{k:v for k,v in zip(prior['codes'],row) if v} for d,row in prior.get('rows',[]) if d>=str(start)}
    intervals=[]
    while start<=today:
        finish=min(today,start+89*step)
        if finish>=today-7*step or sum(str(start)<=d<=str(finish) for d in records)<(finish-start).days*.56:
            intervals.append((start,finish))
        start=finish+step
    def block(pair):
        a,b=pair
        for ext in ['.csv','']:
            try:
                url=f'https://api.frankfurter.dev/v2/rates{ext}?base=USD&from={a}&to={b}'
                req=urllib.request.Request(url,headers={'User-Agent':'DailyDigitalDash/1.0'})
                with urllib.request.urlopen(req,timeout=35) as res:
                    raw=res.read(8000000).decode('utf-8-sig')
                rows=csv.DictReader(raw.splitlines()) if ext else json.loads(raw)
                out=[(r['date'],r['quote'],float(r['rate'])) for r in rows if r['base']=='USD' and str(a)<=r['date']<=str(b) and re.fullmatch('[A-Z]{3}',r['quote']) and 0<float(r['rate'])<1e12]
                if out:return out
            except Exception as e: print('FX interval',a,b,str(e)[:90])
        return []
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        for chunk in pool.map(block,intervals):
            for d,k,v in chunk:records.setdefault(d,{})[k]=v
    if not records:return
    codes=sorted({k for d,row in records.items() if d>=str(today-14*step) for k in row})
    if len(codes)<20:return
    feed['fx']={'codes':codes,'rows':[[d,[row.get(k) for k in codes]] for d,row in sorted(records.items())]}
    print('FX coverage',len(codes),'quotes',len(records),'dates',min(records),max(records))
try:refresh_fx()
except Exception as e:print('FX retained',str(e)[:120])
print('Feed keys',list(feed))
import datetime,re,json,concurrent.futures,urllib.request
def fundpe(sym):
    url='https://stockanalysis.com/etf/'+sym.lower()+'/'
    try:
        src=subprocess.check_output(['curl','-fsSL','--max-time','12',url],timeout=14).decode()
        d=datetime.datetime.strptime(re.search(r'([A-Z][a-z]+ \d{1,2}, 20\d\d), \d+:\d\d [AP]M E[DS]T',src)[1],'%b %d, %Y').date()
        if d>today or d.weekday()>4:return
        def field(label):
            m=re.search(label+r'</td>\s*<td[^>]*>([0-9.]+)</td>',src)
            return float(m[1]) if m and 0<float(m[1])<1000 else None
        row=[str(d),field('PE Ratio'),field('Forward PE')]
        if any(row[1:]):return row
    except Exception as e: print(str(e));return
def collectpe():
    hist=feed.setdefault('fundPE',{})
    syms='SPY ONEQ DIA IWM VXUS VGK EWJ EEM MCHI INDA'.split()
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        for sym,row in zip(syms,pool.map(fundpe,syms)):
            if not row:print('P/E retained',sym);continue
            rows=hist.setdefault(sym,[])
            if rows and rows[-1][0]>row[0]:continue
            if rows and rows[-1][0]==row[0]:
                old=rows.pop()
                row=[v or old[i] for i,v in enumerate(row)]
            rows.append(row)
            hist[sym]=rows[-300:]
collectpe()

payload='const feed='+json.dumps(feed,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')+';'
if marker:html=html[:marker.start()]+payload+html[marker.end():]
else:html=html.replace('const data={',payload+'\nconst data={',1)

if html!=page.read_text():
    html=re.sub(r'name="dash-build" content="[0-9]+"',f'name="dash-build" content="{int(time.time())}"',html)
tmp=page.with_suffix('.tmp')
tmp.write_text(html)
os.replace(tmp,page)
print(msg)
