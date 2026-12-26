# Fetches MET Norway forecasts for Korean cities and writes one small weather.json for the app.
# MET Norway asks every client to give a contact. The repository owner sets it as the variable MET_CONTACT.
import json, math, os, sys, time, datetime, urllib.request
CITY = {'서울':(37.57,126.98),'인천':(37.46,126.71),'수원':(37.26,127.03),'성남':(37.42,127.13),'용인':(37.24,127.18),'고양':(37.66,126.83),'안양':(37.39,126.95),'안산':(37.32,126.83),'부천':(37.50,126.77),'화성':(37.20,126.83),'평택':(36.99,127.11),'의정부':(37.74,127.03),'파주':(37.76,126.78),'춘천':(37.88,127.73),'원주':(37.34,127.92),'강릉':(37.75,128.88),'속초':(38.21,128.59),'대전':(36.35,127.38),'세종':(36.48,127.29),'청주':(36.64,127.49),'충주':(36.99,127.93),'천안':(36.82,127.11),'서산':(36.78,126.45),'전주':(35.82,127.15),'군산':(35.97,126.74),'광주':(35.16,126.85),'목포':(34.81,126.39),'여수':(34.76,127.66),'순천':(34.95,127.49),'대구':(35.87,128.60),'포항':(36.02,129.34),'구미':(36.12,128.34),'안동':(36.57,128.73),'경주':(35.86,129.22),'부산':(35.18,129.08),'울산':(35.54,129.31),'창원':(35.23,128.68),'진주':(35.18,128.11),'제주':(33.50,126.53),'서귀포':(33.25,126.56),'울릉':(37.48,130.90)}
BASE = os.environ.get('MET_BASE', 'https://api.met.no/weatherapi/locationforecast/2.0/compact')
GAP = float(os.environ.get('MET_GAP', '1'))
HOURS = 96

def kind(code):
    c = code.lower()
    if 'thunder' in c: return 'thunder'
    if 'snow' in c or 'sleet' in c: return 'snow'
    if 'rain' in c: return 'rain'
    if 'fog' in c: return 'fog'
    if c.startswith(('clearsky', 'fair')): return 'clear'
    return 'cloudy'

def is_day(t, lat, lon):
    d = datetime.datetime.fromtimestamp(t, datetime.timezone.utc); n = d.timetuple().tm_yday
    h = d.hour + d.minute / 60; g = 2 * math.pi / 365 * (n - 1 + (h - 12) / 24)
    eq = 229.18*(0.000075+0.001868*math.cos(g)-0.032077*math.sin(g)-0.014615*math.cos(2*g)-0.040849*math.sin(2*g))
    dec = 0.006918-0.399912*math.cos(g)+0.070257*math.sin(g)-0.006758*math.cos(2*g)+0.000907*math.sin(2*g)-0.002697*math.cos(3*g)+0.00148*math.sin(3*g)
    ha = math.radians((h * 60 + eq + 4 * lon) / 4 - 180); la = math.radians(lat)
    return math.degrees(math.asin(math.sin(la)*math.sin(dec) + math.cos(la)*math.cos(dec)*math.cos(ha))) > -0.83

def rows(j, lat, lon, now):
    ts = []
    for e in j['properties']['timeseries']:
        t = int(datetime.datetime.fromisoformat(e['time'].replace('Z', '+00:00')).timestamp()); d = e['data']
        s = d.get('next_1_hours') or d.get('next_6_hours') or d.get('next_12_hours')
        ts.append((t, d['instant']['details']['air_temperature'], kind(s['summary']['symbol_code']) if s else None))
    out = []
    for i, (t, a, k) in enumerate(ts):
        if k is None: continue
        n = ts[i + 1] if i + 1 < len(ts) else (t + 3600, a, k)
        for h in range(max(1, min(12, (n[0] - t) // 3600))):
            x = t + h * 3600
            if now - 7200 <= x <= now + HOURS * 3600:
                out.append([x, k, round(a + (n[1] - a) * h * 3600 / max(3600, n[0] - t)), int(is_day(x, lat, lon))])
    return out

def main():
    who = os.environ.get('MET_CONTACT', '').strip()
    if not who: sys.exit('::error::Set the repository variable MET_CONTACT (a website or e-mail MET Norway can reach you at).')
    now = int(time.time()); old = {}
    try: old = json.load(open('weather.json', encoding='utf-8'))['c']
    except Exception: pass
    c = {}; bad = 0
    for name, (lat, lon) in CITY.items():
        try:
            q = urllib.request.Request(f'{BASE}?lat={lat}&lon={lon}', headers={'User-Agent': 'WordAlarm/1.2 ' + who})
            with urllib.request.urlopen(q, timeout=30) as r: got = rows(json.load(r), lat, lon, now)
            if len(got) < 24: raise ValueError('too few hours')
            c[name] = got
        except Exception as e:
            bad += 1; print('failed:', name, e)
            keep = [x for x in old.get(name, []) if x[0] >= now - 7200]
            if keep: c[name] = keep
        time.sleep(GAP)
    if bad == len(CITY): sys.exit('::error::No city could be fetched; weather.json was left unchanged.')
    json.dump({'v': 1, 'at': now, 'src': 'MET Norway, CC BY 4.0, adapted', 'c': c}, open('weather.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('ok', len(c), 'cities,', bad, 'failed,', os.path.getsize('weather.json'), 'bytes')
if __name__ == '__main__': main()
