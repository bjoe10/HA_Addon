import json,random,tempfile,unittest
from datetime import date,datetime,timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import price_weather
from calendar_de import easter,day_type
from multiday import shaped_from_profiles,shaped_level
TZ=ZoneInfo('Europe/Berlin')


class CalendarTests(unittest.TestCase):
    def test_easter_and_holiday_day_types(self):
        self.assertEqual(easter(2026),date(2026,4,5));self.assertEqual(easter(2027),date(2027,3,28))
        self.assertEqual(day_type(date(2026,12,25)),6)        # Christmas: like Sunday
        self.assertEqual(day_type(date(2026,12,24)),5)        # Christmas Eve: like Saturday
        self.assertEqual(day_type(date(2026,4,3)),6)          # Good Friday
        self.assertEqual(day_type(date(2026,11,18)),2)        # ordinary Wednesday
        self.assertEqual(day_type(date(2026,12,25),False),4)

    def test_holiday_uses_sunday_offset(self):
        profiles={}
        for i in range(100):     # Sundays cheap, all other days expensive
            d=date(2026,9,15)+timedelta(days=i);level=.10 if d.weekday()==6 else .30
            profiles[d]=(level,{h:level for h in range(24)})
        anchor=max(profiles)
        with_holidays=shaped_from_profiles(profiles,anchor,.3,56,True,True)
        plain=shaped_from_profiles(profiles,anchor,.3,56,True,False)
        christmas=date(2026,12,25)     # a Friday
        self.assertLess(shaped_level(with_holidays,christmas),shaped_level(plain,christmas)-.1)


def weather_payload(days,wind,sun=lambda d:100.,points=8):
    out=[]
    for _ in range(points):
        times=[];w=[];s=[]
        for d in days:
            for h in range(24):
                times.append(f'{d.isoformat()}T{h:02d}:00');w.append(wind(d));s.append(sun(d))
        out.append({'hourly':{'time':times,'wind_speed_100m':w,'shortwave_radiation':s}})
    return out


def synthetic(days=420,effect=-.08,noise=.01,seed=1):
    """Exchange prices whose daily level drops with wind; weather history with the matching wind."""
    rng=random.Random(seed);today=date(2026,11,17);first=today-timedelta(days=days)
    wind={};spot={};history={}
    for i in range(days+5):
        d=first+timedelta(days=i);cf=rng.random();wind[d]=cf
        history[d.isoformat()]=[cf,100.]+[cf]*8
        level=.12+effect*cf+rng.gauss(0,noise)
        for h in range(24):
            t=datetime.combine(d,datetime.min.time(),TZ).replace(hour=h).timestamp()
            spot[t]=level+(.02 if 17<=h<=20 else 0.)
    return today,spot,{'history':history}


class FitTests(unittest.TestCase):
    def test_capacity_factor_and_daily_features(self):
        self.assertEqual(price_weather.capacity_factor(2.),0.);self.assertEqual(price_weather.capacity_factor(12.),1.)
        self.assertEqual(price_weather.capacity_factor(30.),0.)
        days=[date(2026,11,18),date(2026,11,19)]
        features=price_weather.daily_features(weather_payload(days,lambda d:12.,lambda d:50.))
        self.assertEqual(features['2026-11-18'],[1.,50.]+[1.]*8)
        partial=weather_payload(days,lambda d:12.)
        for loc in partial:
            for key in ('time','wind_speed_100m','shortwave_radiation'):loc['hourly'][key]=loc['hourly'][key][:30]
        self.assertNotIn('2026-11-19',price_weather.daily_features(partial))     # incomplete day skipped

    def test_fit_learns_wind_effect_and_passes_validation(self):
        today,spot,state=synthetic()
        model=price_weather.fit(spot,state,today)
        self.assertTrue(model['active'],model.get('reason'))
        self.assertLess(model['validation_error_weather'],model['validation_error_plain'])
        self.assertLess(sum(model['coefficients']['2'][i] for i in [1]+list(range(5,13))),-.05)   # windy target day: cheaper
        state['forecast']={'days':{'2026-11-18':[.5,100.]+[.5]*8,'2026-11-20':[1.,100.]+[1.]*8}}
        corr=price_weather.correction(state,model,1.19)
        windy=corr(date(2026,11,18),date(2026,11,20));calm_unknown=corr(date(2026,11,18),date(2026,11,21))
        self.assertLess(windy,0);self.assertIsNone(calm_unknown)

    def test_fit_without_weather_effect_stays_off(self):
        today,spot,state=synthetic(effect=0.,noise=.02,seed=3)
        model=price_weather.fit(spot,state,today)
        if model['active']:     # pure noise may pass by chance; then the effect must be small
            self.assertLess(abs(model['coefficients']['1'][1]),.02)
        self.assertIsNone(price_weather.correction({},model,1.19)(date(2026,11,18),date(2026,11,19)))

    def test_too_little_history_is_not_active(self):
        today,spot,state=synthetic(days=90)
        model=price_weather.fit(spot,state,today)
        self.assertFalse(model['active']);self.assertIn('zu wenig',model['reason'])

    def test_refresh_is_incremental_and_bounded(self):
        calls=[]
        def fake(url,params,timeout=60):
            calls.append((url,params))
            if 'start_date' in params:
                s=date.fromisoformat(params['start_date']);e=date.fromisoformat(params['end_date'])
                days=[s+timedelta(days=i) for i in range((e-s).days+1)]
            else:days=[date(2026,11,16)+timedelta(days=i) for i in range(7)]
            return weather_payload(days,lambda d:8.)
        state=price_weather.refresh({},date(2026,11,17),get=fake)
        self.assertEqual(calls[0][1]['start_date'],(date(2026,11,17)-timedelta(days=price_weather.HISTORY_DAYS)).isoformat())
        self.assertIn('2026-11-16',state['history']);self.assertIn('2026-11-20',state['forecast']['days'])
        state=price_weather.refresh(state,date(2026,11,18),get=fake)
        self.assertEqual(calls[3][1]['start_date'],'2026-11-14')
        self.assertGreaterEqual(min(state['history']),(date(2026,11,18)-timedelta(days=price_weather.HISTORY_DAYS)).isoformat())
        self.assertEqual(calls[0][1]['latitude'].count(','),len(price_weather.POINTS)-1)


class LogTests(unittest.TestCase):
    def test_log_and_week_errors(self):
        rows=[{'start':(datetime(2026,11,19,tzinfo=TZ)+timedelta(hours=h)).isoformat()} for h in range(48)]
        tail={'rows':rows,'uncorrected_prices':[.40]*48,'baseline_prices':[.36]*24+[.38]*24}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'log.json'
            price_weather.log_forecast(path,tail,date(2026,11,17))
            log=price_weather.log_forecast(path,{**tail,'baseline_prices':[0.]*48},date(2026,11,17))   # second run same day ignored
        self.assertEqual(len(log),2);self.assertAlmostEqual(log[0]['weather'],.36)
        errors=price_weather.week_errors(log,{'2026-11-19':.35,'2026-11-20':.40},date(2026,11,16),date(2026,11,23))
        self.assertEqual(errors['count'],2)
        self.assertAlmostEqual(errors['plain'],.025);self.assertAlmostEqual(errors['weather'],.015)
        self.assertIsNone(price_weather.week_errors(log,{},date(2026,11,16),date(2026,11,23)))


class SpreadTests(unittest.TestCase):
    def test_ensemble_spread_per_day(self):
        times=[f'2026-11-23T{h:02d}:00' for h in range(24)]
        hourly={'time':times,'wind_speed_100m':[8.]*24}
        for m in range(1,21):hourly[f'wind_speed_100m_member{m:02d}']=[3.+m*.4]*24     # members disagree
        spread=price_weather.ensemble_spread([{'hourly':hourly}]*8)
        mean,sd=spread['2026-11-23'];self.assertGreater(sd,.1)
        calm={'time':times,**{f'wind_speed_100m_member{m:02d}':[12.]*24 for m in range(1,21)}}
        self.assertAlmostEqual(price_weather.ensemble_spread([{'hourly':calm}]*8)['2026-11-23'][1],0.)
        self.assertEqual(price_weather.ensemble_spread([{'hourly':{'time':times,'wind_speed_100m':[8.]*24}}]),{})   # too few members

    def log(self,n,related=True,start=date(2026,11,22)):
        rng=random.Random(5);out={};actual={}
        log=[]
        for i in range(n):
            issued=start+timedelta(days=i//2);target=(issued+timedelta(days=2+i%2)).isoformat()
            spread=rng.random()*.2;err=(spread*.5 if related else rng.random()*.1)+rng.random()*.01
            actual[target+str(i)]=.40
            log.append({'issued':issued.isoformat(),'target':target+str(i),'plain':.40,'weather':.40+err,'spread':spread})
        return log,actual

    def test_evaluation_waits_then_decides(self):
        log,actual=self.log(70)
        early=price_weather.evaluate_spread(log,actual,date(2026,12,10))
        self.assertFalse(early['active']);self.assertIn('Beobachtung',early['reason'])
        done=price_weather.evaluate_spread(log,actual,date(2026,12,22))
        self.assertTrue(done['active'],done);self.assertGreater(done['rank_corr'],.5)
        log,actual=self.log(70,related=False)
        none=price_weather.evaluate_spread(log,actual,date(2026,12,22))
        self.assertFalse(none['active']);self.assertIn('rank_corr',none)

    def test_discount_scale_only_with_evidence(self):
        spread={'2026-12-24':[.3,.10],'2026-12-25':[.3,.10]}
        ev={'active':True,'median_spread':.05}
        self.assertAlmostEqual(price_weather.discount_scale(ev,spread,['2026-12-24','2026-12-25']),2.)
        self.assertEqual(price_weather.discount_scale(ev,{'2026-12-24':[.3,.5]},['2026-12-24']),2.5)    # capped
        self.assertEqual(price_weather.discount_scale({'active':False},spread,['2026-12-24']),1.)
        self.assertEqual(price_weather.discount_scale(ev,{},['2026-12-24']),1.)

    def test_daily_actual_needs_whole_days(self):
        base=datetime(2026,11,20,tzinfo=TZ).timestamp()
        rows=[{'start':base+900*i,'price':.4} for i in range(96)]+[{'start':base+86400+900*i,'price':.3} for i in range(40)]
        got=price_weather.daily_actual(rows);self.assertEqual(list(got),['2026-11-20']);self.assertAlmostEqual(got['2026-11-20'],.4)

    def test_old_model_is_not_applied_to_new_features(self):
        model={'active':True,'persistence':.3,'coefficients':{'1':[0.]*5,'2':[0.]*5,'3':[0.]*5}}
        state={'forecast':{'days':{'2026-11-23':[.5,50.]+[.5]*8,'2026-11-24':[.5,50.]+[.5]*8}}}
        self.assertIsNone(price_weather.correction(state,model,1.19)(date(2026,11,23),date(2026,11,24)))


if __name__=='__main__':unittest.main()
