"""Weather correction of the estimated price level (wind and sun across Germany). stdlib only.

Wind sets the German exchange price above all else, in winter almost alone; strong sun lowers
it too. Eight fixed points from the North Sea to central Germany (no household location) give
a daily wind capacity factor and mean irradiance from Open-Meteo, no API key.

The correction is a small linear regression of the shaped price model's daily-level error on
  [1, wind(day), wind(anchor)*p^k, sun(day), sun(anchor)*p^k]   per horizon k = 1..3 days,
fitted on up to 365 days of exchange prices and archived short-lead weather forecasts. It is
fitted in exchange-price space and scaled by the exact Tibber factor (Tibber = fixed + factor x
exchange, so baseline and error scale linearly). It is applied only if it also beats the plain
model on the last 60 days, fitted without them.

Backtest Sep 2024 - Nov 2026 with the forecasts really known 2-4 days ahead (hourly MAE ct):
all 3.70 -> 3.22, winter (Nov-Feb) 3.95 -> 3.12, summer 3.33 -> 3.14; temperature added nothing.
"""
import json,math
from datetime import date,datetime,timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
from forecast import TZ
from multiday import shaped_from_profiles,shaped_level

FORECAST_URL='https://api.open-meteo.com/v1/forecast'
HISTORY_URL='https://historical-forecast-api.open-meteo.com/v1/forecast'
# Wind regions of the German grid: Schleswig-Holstein, Lower Saxony coast, Brandenburg, Saxony-Anhalt,
# Mecklenburg, North Sea and Baltic offshore, central Germany.
POINTS=((54.6,9.0),(53.6,7.8),(53.0,13.0),(52.0,11.5),(53.9,12.2),(54.5,6.5),(54.8,13.8),(51.5,9.5))
HISTORY_DAYS=430
TRAIN_DAYS=365
VALIDATION_DAYS=60
MIN_ROWS=60
HORIZONS=(1,2,3)


def capacity_factor(speed):
    """Rough wind turbine power curve on hub-height wind (m/s): cut-in 3, rated 12, cut-out 25."""
    if speed is None or not math.isfinite(speed) or speed<3 or speed>=25:return 0.
    return min(1.,((speed-3)/9)**3)


def _get(url,params,timeout=60):
    with urlopen(url+'?'+urlencode(params),timeout=timeout) as response:
        return json.loads(response.read().decode())


FEATURES='points8'    # day = [mean wind cf, mean irradiance, wind cf per point...]; older caches held the first two only


def daily_features(payload):
    """{local date: [mean wind capacity factor, mean irradiance W/m2, wind cf of each point]};
    a day counts only when every point has at least 23 hours."""
    locations=payload if isinstance(payload,list) else [payload]
    per=[]
    for loc in locations:
        hourly=loc.get('hourly',{});sums={}
        for stamp,wind,sun in zip(hourly.get('time',[]),hourly.get('wind_speed_100m',[]),hourly.get('shortwave_radiation',[])):
            if wind is None or sun is None:continue
            entry=sums.setdefault(stamp[:10],[0.,0.,0])
            entry[0]+=capacity_factor(float(wind));entry[1]+=float(sun);entry[2]+=1
        per.append({d:(w/n,s/n) for d,(w,s,n) in sums.items() if n>=23})
    days=set.intersection(*(set(p) for p in per)) if per else set()
    return {d:[sum(p[d][0] for p in per)/len(per),sum(p[d][1] for p in per)/len(per)]+[p[d][0] for p in per] for d in days}


ENSEMBLE_URL='https://ensemble-api.open-meteo.com/v1/ensemble'
ENSEMBLE_MODEL='ecmwf_ifs025'    # 51 members, whole days for a week


def ensemble_spread(payload):
    """{local date: [member mean, member spread]} of the daily wind capacity factor averaged over the points.
    The spread (standard deviation across members) says how sure the weather models are."""
    locations=payload if isinstance(payload,list) else [payload]
    members={}     # (date, member) -> [sum cf, hours]
    for loc in locations:
        hourly=loc.get('hourly',{});times=hourly.get('time',[])
        for key,values in hourly.items():
            if not key.startswith('wind_speed_100m'):continue
            for stamp,wind in zip(times,values):
                if wind is None:continue
                entry=members.setdefault((stamp[:10],key),[0.,0]);entry[0]+=capacity_factor(float(wind));entry[1]+=1
    need=len(locations)*23;days={}
    for (day,_),(total,n) in members.items():
        if n>=need:days.setdefault(day,[]).append(total/n)
    out={}
    for day,values in days.items():
        if len(values)<10:continue
        mean=sum(values)/len(values)
        out[day]=[mean,math.sqrt(sum((v-mean)**2 for v in values)/len(values))]
    return out


def _params(**extra):
    return {'latitude':','.join(str(a) for a,_ in POINTS),'longitude':','.join(str(b) for _,b in POINTS),
            'hourly':'wind_speed_100m,shortwave_radiation','wind_speed_unit':'ms','timezone':'Europe/Berlin',**extra}


def load(path):
    path=Path(path)
    try:return json.loads(path.read_text()) if path.exists() else {}
    except ValueError:return {}


def save(path,state):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix('.new');temp.write_text(json.dumps(state,sort_keys=True));temp.replace(path)


def refresh(state,today,get=_get):
    """Archived short-lead forecasts up to yesterday (incremental, HISTORY_DAYS kept) and the current forecast."""
    history=dict(state.get('history',{}))
    if any(len(v)<2+len(POINTS) for v in history.values()):history={}    # cache from before the per-point features: fetch again
    first=today-timedelta(days=HISTORY_DAYS)
    start=first
    if history and min(history)<=(first+timedelta(days=2)).isoformat():
        start=max(first,date.fromisoformat(max(history))-timedelta(days=2))
    end=today-timedelta(days=1)
    if start<=end:
        history.update(daily_features(get(HISTORY_URL,_params(start_date=start.isoformat(),end_date=end.isoformat()))))
    history={d:v for d,v in history.items() if d>=first.isoformat()}
    forecast=daily_features(get(FORECAST_URL,_params(past_days=1,forecast_days=6)))
    if not forecast:raise ValueError('Empty Open-Meteo wind forecast')
    state={**state,'history':history,'forecast':{'issued_at':datetime.now(TZ).isoformat(),'days':forecast}}
    try:
        spread=ensemble_spread(get(ENSEMBLE_URL,{**_params(forecast_days=7),'hourly':'wind_speed_100m','models':ENSEMBLE_MODEL}))
        if spread:state['ensemble']={'issued_at':datetime.now(TZ).isoformat(),'days':spread}
    except Exception:
        pass     # observation only: a missing ensemble never blocks the forecast
    return state


def exchange_profiles(spot):
    """{local date: (daily mean, {hour: mean})} from exchange prices (EUR/kWh, hourly or quarter-hourly)."""
    hours={}
    for stamp,price in spot.items():
        t=datetime.fromtimestamp(float(stamp),TZ)
        hours.setdefault(t.date(),{}).setdefault(t.hour,[]).append(price)
    result={}
    for day,values in hours.items():
        if len(values)<23:continue
        hourly={h:sum(v)/len(v) for h,v in values.items()}
        result[day]=(sum(hourly.values())/len(hourly),hourly)
    return result


RIDGE=1e-2     # per-point wind needs more shrinkage; walk-forward Nov 2025-Nov 2026: 2.66 -> 2.51 ct, winter 3.91 -> 3.53 ct


def _features(weather_target,weather_anchor,k,persistence):
    decay=persistence**k
    base=[1.,weather_target[0],weather_anchor[0]*decay,weather_target[1]/100,weather_anchor[1]/100*decay]
    points=list(weather_target[2:2+len(POINTS)])
    return base+points+[0.]*(len(POINTS)-len(points))


def _solve(rows,targets,ridge=RIDGE):
    n=len(rows[0])
    m=[[sum(x[i]*x[j] for x in rows)+(ridge*len(rows) if i==j and i>0 else 0.) for j in range(n)] for i in range(n)]
    b=[sum(x[i]*y for x,y in zip(rows,targets)) for i in range(n)]
    for c in range(n):
        p=max(range(c,n),key=lambda r:abs(m[r][c]))
        if abs(m[p][c])<1e-12:raise ValueError('Singular weather regression')
        m[c],m[p]=m[p],m[c];b[c],b[p]=b[p],b[c]
        for r in range(n):
            if r!=c:
                f=m[r][c]/m[c][c];m[r]=[a-f*q for a,q in zip(m[r],m[c])];b[r]-=f*b[c]
    return [b[i]/m[i][i] for i in range(n)]


def training_rows(profiles,history,today,persistence,long_days,weekday,holidays):
    """(k, target date, features, level error) of the shaped model for past anchors; causal: only complete days."""
    rows=[]
    days=sorted(profiles)
    for anchor in days:
        if not today-timedelta(days=TRAIN_DAYS+3)<=anchor<today:continue
        if anchor.isoformat() not in history:continue
        if (anchor-days[0]).days<max(long_days,56 if weekday else 28):continue   # not enough past for the baseline
        model=shaped_from_profiles(profiles,anchor,persistence,long_days,weekday,holidays)
        for k in HORIZONS:
            target=anchor+timedelta(days=k)
            if target>=today or target not in profiles or target.isoformat() not in history:continue
            error=profiles[target][0]-shaped_level(model,target)
            rows.append((k,target,_features(history[target.isoformat()],history[anchor.isoformat()],k,persistence),error))
    return rows


def fit(spot,state,today,persistence=.3,long_days=56,weekday=True,holidays=True):
    """Coefficients per horizon plus the validation verdict. Errors in exchange EUR/kWh."""
    history=state.get('history',{})
    rows=training_rows(exchange_profiles(spot),history,today,persistence,long_days,weekday,holidays)
    split=today-timedelta(days=VALIDATION_DAYS)
    result={'fitted_on':today.isoformat(),'persistence':persistence,'rows':len(rows),'active':False,'features':FEATURES}
    early={k:[r for r in rows if r[0]==k and r[1]<split] for k in HORIZONS}
    late=[r for r in rows if r[1]>=split]
    if any(len(v)<MIN_ROWS for v in early.values()) or len(late)<20:
        return {**result,'reason':f'zu wenig Lerndaten ({len(rows)} Tage)'}
    try:early_coef={k:_solve([r[2] for r in v],[r[3] for r in v]) for k,v in early.items()}
    except ValueError:return {**result,'reason':'Regression nicht lösbar'}
    plain=sum(abs(r[3]) for r in late)/len(late)
    corrected=sum(abs(r[3]-sum(a*x for a,x in zip(early_coef[r[0]],r[2]))) for r in late)/len(late)
    result.update(validation_days=len({r[1] for r in late}),validation_error_plain=plain,validation_error_weather=corrected)
    if corrected>=plain:
        return {**result,'reason':'kein Vorteil in den letzten 60 Tagen'}
    coefficients={str(k):_solve([r[2] for r in rows if r[0]==k],[r[3] for r in rows if r[0]==k]) for k in HORIZONS}
    return {**result,'active':True,'coefficients':coefficients,'reason':'aktiv'}


def correction(state,model,factor):
    """callable(anchor date, day) -> Tibber EUR/kWh added to the daily level, or None if unknown."""
    days=(state.get('forecast') or {}).get('days',{})
    def apply(anchor,day):
        if not model or not model.get('active') or model.get('features')!=FEATURES:return None
        k=(day-anchor).days
        coef=model['coefficients'].get(str(min(max(k,1),max(HORIZONS))))
        target=days.get(day.isoformat());base=days.get(anchor.isoformat())
        if coef is None or target is None or base is None:return None
        return factor*sum(a*x for a,x in zip(coef,_features(target,base,max(k,1),model['persistence'])))
    return apply


LOG_DAYS=90


def log_forecast(path,tail,issued,spread=None):
    """Keep the estimated daily level with and without weather correction per (issue day, target day).
    The first main run of a day counts; LOG_DAYS kept. Read by the weekly report."""
    path=Path(path)
    try:log=json.loads(path.read_text()) if path.exists() else []
    except ValueError:log=[]
    levels={}
    for row,plain,weather in zip(tail.get('rows',[]),tail.get('uncorrected_prices',[]),tail.get('baseline_prices',[])):
        levels.setdefault(row['start'][:10],[]).append((plain,weather))
    seen={(e['issued'],e['target']) for e in log}
    for day,values in sorted(levels.items()):
        if len(values)<23 or (issued.isoformat(),day) in seen:continue
        entry={'issued':issued.isoformat(),'target':day,'plain':sum(p for p,_ in values)/len(values),
               'weather':sum(w for _,w in values)/len(values)}
        if spread and day in spread:entry['spread']=spread[day][1]
        log.append(entry)
    cutoff=(issued-timedelta(days=LOG_DAYS)).isoformat()
    log=[e for e in log if e['target']>=cutoff]
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix('.new');temp.write_text(json.dumps(log));temp.replace(path)
    return log


def week_errors(log,actual,start,end):
    """Mean absolute daily-level error (EUR/kWh) without and with weather for targets in [start, end).
    actual: {date iso: real daily mean Tibber price}."""
    pairs=[(abs(e['plain']-actual[e['target']]),abs(e['weather']-actual[e['target']]))
           for e in log if start.isoformat()<=e['target']<end.isoformat() and e['target'] in actual]
    if not pairs:return None
    return {'count':len(pairs),'plain':sum(p for p,_ in pairs)/len(pairs),'weather':sum(w for _,w in pairs)/len(pairs)}


# Does the ensemble spread tell which estimates go wrong? Watched first, used only with evidence.
SPREAD_MIN_DAYS=28        # at least four weeks of logged spreads
SPREAD_MIN_PAIRS=40
SPREAD_MIN_CORR=.25       # rank correlation between spread and the size of the price error
SPREAD_MIN_RATIO=1.3      # errors of the most uncertain third vs the most certain third
SPREAD_SCALE=(.5,2.5)     # the discount moves between half and two and a half times the setting


def _ranks(values):
    order=sorted(range(len(values)),key=lambda i:values[i]);ranks=[0.]*len(values);i=0
    while i<len(order):
        j=i
        while j+1<len(order) and values[order[j+1]]==values[order[i]]:j+=1
        for k in range(i,j+1):ranks[order[k]]=(i+j)/2
        i=j+1
    return ranks


def _corr(x,y):
    mx=sum(x)/len(x);my=sum(y)/len(y)
    sx=math.sqrt(sum((a-mx)**2 for a in x));sy=math.sqrt(sum((b-my)**2 for b in y))
    return sum((a-mx)*(b-my) for a,b in zip(x,y))/(sx*sy) if sx and sy else 0.


def evaluate_spread(log,actual,today):
    """Verdict on the spread from the forecast log and real daily mean prices {date iso: EUR/kWh}."""
    pairs=[(e['spread'],abs(e['weather']-actual[e['target']])) for e in log if e.get('spread') is not None and e['target'] in actual]
    first=min((e['issued'] for e in log if e.get('spread') is not None),default=None)
    days=(today-date.fromisoformat(first)).days if first else 0
    result={'pairs':len(pairs),'days':days,'active':False,'since':first,'evaluated_on':today.isoformat()}
    if days<SPREAD_MIN_DAYS or len(pairs)<SPREAD_MIN_PAIRS:
        return {**result,'reason':f'in Beobachtung ({days} von {SPREAD_MIN_DAYS} Tagen, {len(pairs)} von {SPREAD_MIN_PAIRS} Vergleichen)'}
    spreads=[s for s,_ in pairs];errors=[e for _,e in pairs]
    corr=_corr(_ranks(spreads),_ranks(errors))
    ordered=sorted(pairs);third=len(ordered)//3
    low=sum(e for _,e in ordered[:third])/third;high=sum(e for _,e in ordered[-third:])/third
    ratio=high/low if low>0 else float('inf')
    result.update(rank_corr=corr,error_certain=low,error_uncertain=high,ratio=ratio,median_spread=sorted(spreads)[len(spreads)//2])
    if corr>=SPREAD_MIN_CORR and ratio>=SPREAD_MIN_RATIO:
        return {**result,'active':True,'reason':'nachgewiesen'}
    return {**result,'reason':'kein ausreichender Zusammenhang'}


def discount_scale(evaluation,spread,days):
    """Factor for the discount on estimated prices from the spread of the estimated days; 1 without evidence."""
    if not (evaluation or {}).get('active') or not evaluation.get('median_spread'):return 1.
    values=[spread[d][1] for d in days if d in (spread or {})]
    if not values:return 1.
    lo,hi=SPREAD_SCALE
    return min(hi,max(lo,sum(values)/len(values)/evaluation['median_spread']))


def daily_actual(history):
    """{local date iso: mean price} from price rows ({start, price}); only complete days."""
    days={}
    for r in history:
        t=datetime.fromtimestamp(r['start'],TZ)
        days.setdefault(t.date().isoformat(),{}).setdefault(t.hour,[]).append(r['price'])
    return {d:sum(sum(v)/len(v) for v in h.values())/len(h) for d,h in days.items() if len(h)>=23}
