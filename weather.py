# Builds one weather.json for all districts of Korea.
# Uses the Korea Meteorological Administration when the secret KMA_KEY is set, otherwise MET Norway.
import json, math, os, sys, time, datetime, urllib.request, urllib.parse
KST = datetime.timezone(datetime.timedelta(hours=9)); HOURS = 96
KMA = os.environ.get('KMA_BASE', 'https://apis.data.go.kr/1360000/VilageFcstInfoService_2.0/getVilageFcst')
MET = os.environ.get('MET_BASE', 'https://api.met.no/weatherapi/locationforecast/2.0/compact')
GAP = float(os.environ.get('GAP', '1'))
KEY = os.environ.get('KMA_KEY', '').strip(); WHO = os.environ.get('MET_CONTACT', '').strip()
# One character per hour. Must match ALPH in app.js.
ALPH = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz!#$%&()*+,-./:;=?@[]^_{|}'
def enc(v): return ALPH[max(0, min(len(ALPH) - 1, int(round(v))))]

def get(url, head={}):
    with urllib.request.urlopen(urllib.request.Request(url, headers=head), timeout=30) as r: return json.load(r)

def grid(lat, lon):
    R = 6371.00877 / 5.0; D = math.pi / 180; s1, s2, ol, oa = 30*D, 60*D, 126*D, 38*D
    t = lambda a: math.tan(math.pi / 4 + a / 2)
    sn = math.log(math.cos(s1) / math.cos(s2)) / math.log(t(s2) / t(s1)); sf = t(s1)**sn * math.cos(s1) / sn
    ro = R * sf / t(oa)**sn; ra = R * sf / t(lat*D)**sn; th = (lon*D - ol) * sn
    return int(ra * math.sin(th) + 43 + .5), int(ro - ra * math.cos(th) + 136 + .5)

def kma(nx, ny, now):
    b = datetime.datetime.fromtimestamp(now, KST) - datetime.timedelta(minutes=15)
    b = b.replace(minute=0) - datetime.timedelta(hours=(b.hour - 2) % 3)
    k = KEY if '%' in KEY else urllib.parse.quote(KEY, safe=''); got = {}; page = 1
    while True:
        j = get(f'{KMA}?serviceKey={k}&pageNo={page}&numOfRows=1000&dataType=JSON&base_date={b:%Y%m%d}&base_time={b:%H}00&nx={nx}&ny={ny}')['response']
        if j['header']['resultCode'] != '00': raise ValueError('KMA ' + str(j['header']['resultCode']) + ' ' + str(j['header'].get('resultMsg')))
        y = j['body']
        for i in y['items']['item']:
            t = int(datetime.datetime.strptime(i['fcstDate'] + i['fcstTime'], '%Y%m%d%H%M').replace(tzinfo=KST).timestamp()); got.setdefault(t, {})[i['category']] = i['fcstValue']
        if page * 1000 >= int(y['totalCount']) or page >= 5: break
        page += 1
    out = {}
    for t, v in got.items():
        if 'TMP' not in v: continue
        p = v.get('PTY', '0'); s = v.get('SKY', '1')
        k1 = {'1': 'R', '4': 'R', '2': 'S', '3': 'S'}.get(p) or {'1': 'C', '3': 'P'}.get(s, 'O')
        out[t] = (k1, float(v['TMP']), float(v['POP']) if 'POP' in v else None, float(v['REH']) if 'REH' in v else None, float(v['WSD']) if 'WSD' in v else None)
    return out

def met(lat, lon, now):
    out = {}
    def kind(c):
        c = c.lower()
        for w, k in (('thunder', 'T'), ('snow', 'S'), ('sleet', 'S'), ('rain', 'R'), ('fog', 'F'), ('clearsky', 'C'), ('fair', 'C'), ('partly', 'P')):
            if w in c: return k
        return 'O'
    for e in get(f'{MET}?lat={lat:.2f}&lon={lon:.2f}', {'User-Agent': 'WordAlarm/1.3 ' + WHO})['properties']['timeseries']:
        t = int(datetime.datetime.fromisoformat(e['time'].replace('Z', '+00:00')).timestamp()); d = e['data']; i = d['instant']['details']
        s = d.get('next_1_hours') or d.get('next_6_hours')
        if s: out[t] = (kind(s['summary']['symbol_code']), i['air_temperature'], None, i.get('relative_humidity'), i.get('wind_speed'))
    return out

def pack(src, t0):
    """Hourly strings from t0; short gaps are filled from the previous entry."""
    T = sorted(src); k = t = p = h = w = ''; j = -1
    for n in range(HOURS):
        x = t0 + n * 3600
        while j + 1 < len(T) and T[j + 1] <= x: j += 1
        if j < 0 and T and T[0] - x <= 3 * 3600: a = src[T[0]]; tv = a[1]
        elif j >= 0 and x - T[j] <= 6 * 3600:
            a = src[T[j]]; tv = a[1]
            if j + 1 < len(T) and T[j + 1] - T[j] <= 6 * 3600: tv += (src[T[j + 1]][1] - tv) * (x - T[j]) / (T[j + 1] - T[j])
        else: break
        k += a[0]; t += enc(tv + 40); p += '~' if a[2] is None else enc(a[2] / 5); h += '~' if a[3] is None else enc(a[3] / 2); w += '~' if a[4] is None else enc(a[4] * 2)
    return [k, t, p, h, w]

def shift(old, o0, t0):
    n = (t0 - o0) // 3600
    return [s[n:] for s in old] if n >= 0 else None

def main():
    if not KEY and not WHO: sys.exit('::error::Set the secret KMA_KEY, or the variable MET_CONTACT (a website or e-mail MET Norway can reach you at).')
    now = int(time.time()); t0 = now // 3600 * 3600; reg = json.load(open('regions.json', encoding='utf-8'))['list']
    old = {}; o0 = t0
    try:
        o = json.load(open('weather.json', encoding='utf-8'))
        if o.get('v') == 2: old, o0 = o['c'], o['t0']
    except Exception: pass
    c = {}; cache = {}; used = set(); miss = 0; kbad = 0
    for code, lat, lon in reg:
        r = None
        if KEY and kbad < 6:
            g = grid(lat, lon)
            try:
                if g not in cache: cache[g] = pack(kma(*g, now), t0); time.sleep(GAP / 4)
                r = cache[g] if len(cache[g][0]) >= 24 else None
                if r: used.add('KMA'); kbad = 0
            except Exception as e:
                kbad += 1; print('KMA', code, type(e).__name__, str(e)[:80].replace(KEY, '***'))
                if kbad == 6: print('::warning::KMA is not answering; using MET Norway for the rest.')
        if not r and WHO:
            try:
                r = pack(met(lat, lon, now), t0); time.sleep(GAP)
                if len(r[0]) < 24: r = None
                else: used.add('MET')
            except Exception as e: print('MET', code, type(e).__name__, str(e)[:80])
        if not r and code in old:
            r = shift(old[code], o0, t0); miss += 1
        if r and r[0]: c[code] = r
        else: miss += 1
    if not used: sys.exit('::error::No forecast could be fetched; weather.json was left unchanged.')
    json.dump({'v': 2, 'at': now, 't0': t0, 'src': sorted(used), 'c': c}, open('weather.json', 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
    print('ok', len(c), 'districts from', '+'.join(sorted(used)) + ',', miss, 'missed,', os.path.getsize('weather.json'), 'bytes')
if __name__ == '__main__': main()
