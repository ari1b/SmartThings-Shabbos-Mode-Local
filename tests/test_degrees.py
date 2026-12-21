"""Degree-based end time (havdalahMethod = degrees), e.g. 8.5 degrees
(three small stars; used by many calendars, e.g. Hebcal's nightfall option).
Developer-only: pip install lupa zmanim
Run: python tests/test_degrees.py

Reference: the zmanim package (Python port of KosherJava), sunset_offset_by_degrees,
which uses a geometric zenith (no refraction/elevation) for depression angles.
"""
from datetime import date, timedelta, datetime, timezone
from pathlib import Path
import json
from lupa.lua53 import LuaRuntime
from zmanim.util.geo_location import GeoLocation
from zmanim.zmanim_calendar import ZmanimCalendar

ROOT = Path(__file__).resolve().parents[1]
lua = LuaRuntime(unpack_returned_tuples=True)
src = (ROOT / 'driver' / 'src').as_posix()
lua.execute(f'package.path = {json.dumps(src + "/?.lua;")} .. package.path')
cal = lua.eval('require("calendar")')
solar = lua.eval('require("solar")')
sched = lua.eval('require("schedule")')

PLACES = [
    ('Monsey NY', 41.111, -74.068, 'America/New_York'),
    ('Crown Heights NY', 40.669, -73.942, 'America/New_York'),
    ('Los Angeles', 34.05, -118.25, 'America/Los_Angeles'),
    ('Miami', 25.76, -80.19, 'America/New_York'),
    ('London', 51.51, -0.13, 'Europe/London'),
    ('Jerusalem', 31.778, 35.235, 'Asia/Jerusalem'),
    ('Melbourne', -37.81, 144.96, 'Australia/Melbourne'),
]


def settings(**kwargs):
    return sched.settings(lua.table_from(kwargs))


def main():
    # 1. depression() against KosherJava/zmanim, every 3rd day of 2027-2028.
    worst = 0
    count = 0
    for name, lat, lon, tz in PLACES:
        geo = GeoLocation(name, lat, lon, tz, elevation=0)
        d = date(2027, 1, 1)
        while d < date(2029, 1, 1):
            ref = ZmanimCalendar(geo_location=geo, date=d).sunset_offset_by_degrees(98.5)
            ours = solar.depression(cal.gregorian_ordinal(d.year, d.month, d.day), lat, lon, 8.5)
            diff = abs(ours - ref.timestamp())
            worst = max(worst, diff)
            count += 1
            d += timedelta(days=3)
    assert worst < 60, worst
    print(f'PASS: {count:,} 8.5-degree times vs zmanim/KosherJava; largest difference {worst:.1f} seconds')

    # 2. In degrees mode every OFF event is the 8.5-degree time; ON events are unchanged.
    lat, lon = 41.111, -74.068
    base = dict(latitude=str(lat), longitude=str(lon), candleMinutes=18, havdalahMinutes=72)
    minutes = settings(**base)
    degrees = settings(**base, havdalahMethod='degrees', havdalahDegrees='8.5')
    checked = 0
    now = int(datetime(2027, 1, 1, tzinfo=timezone.utc).timestamp())
    while now < int(datetime(2029, 1, 1, tzinfo=timezone.utc).timestamp()):
        a = list(sched.events(now, minutes).values())
        b = list(sched.events(now, degrees).values())
        assert len(a) == len(b)
        for x, y in zip(a, b):
            assert x.state == y.state and x.date == y.date
            if x.state == 'on':
                assert x.at == y.at
            else:
                yy, mm, dd = (int(v) for v in y.date.split('-'))
                expect = solar.depression(cal.gregorian_ordinal(yy, mm, dd), lat, lon, 8.5)
                assert y.at == int(expect + 0.5), (y.date, y.at, expect)
                checked += 1
        now += 20 * 86400
    print(f'PASS: {checked} OFF events use the degree time; ON events identical to minutes mode')

    # 3. Elevation moves sunset/candle lighting but not the degree-based end.
    high = settings(**base, havdalahMethod='degrees', elevationMeters=500)
    t = int(datetime(2027, 3, 1, tzinfo=timezone.utc).timestamp())
    for x, y in zip(list(sched.events(t, degrees).values()), list(sched.events(t, high).values())):
        if x.state == 'off':
            assert x.at == y.at
        else:
            assert y.at > x.at
    print('PASS: elevation affects candle lighting only, not the degree-based end')

    # 4. Far north in summer the sun never reaches 8.5 degrees: fall back to minutes.
    north = dict(latitude='59.9', longitude='10.75', havdalahMinutes=72)
    t = int(datetime(2027, 6, 15, tzinfo=timezone.utc).timestamp())
    a = list(sched.events(t, settings(**north)).values())
    b = list(sched.events(t, settings(**north, havdalahMethod='degrees')).values())
    assert [(x.state, x.at) for x in a] == [(x.state, x.at) for x in b]
    result = solar.depression(cal.gregorian_ordinal(2027, 6, 19), 59.9, 10.75, 8.5)
    assert isinstance(result, tuple) and result[0] is None, result
    print('PASS: 59.9N in June falls back to fixed minutes instead of failing')

    # 5. Defaults and validation.
    assert settings().havdalah_method == 'minutes'
    assert settings(havdalahMethod='bogus').havdalah_method == 'minutes'
    for bad in ('0', '25', 'abc', 'nan'):
        try:
            settings(havdalahMethod='degrees', havdalahDegrees=bad)
        except Exception:
            pass
        else:
            raise AssertionError(f'Invalid degrees accepted: {bad}')
    print('PASS: default stays fixed minutes; invalid degree values rejected')


if __name__ == '__main__':
    main()
