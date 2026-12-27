"""Every word the script itself puts in front of the user, per language.

English and Simplified Chinese are built in. For any other language the agent
translates the English table once and saves it with `inm.py words --save`; it is
kept in the save folder as words-<language>.json. Standard library only.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

EN = {
    # dates: {wd} weekday, {d} day, {mon} month name, {m} month number, {y} year, {time} 24h clock
    "weekdays": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
    "months": ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    "date": "{wd} {d} {mon} {y}",
    "date_short": "{wd} {d} {mon}",
    "date_plain": "{d} {mon} {y}",
    "date_time": "{wd} {d} {mon} {y}, {time}",
    # where the stand-in is now
    "on_flight": "Flying to {city}",
    "on_train": "On the train to {city}",
    "on_bus": "On the bus to {city}",
    "on_ferry": "On the ferry to {city}",
    "on_drive": "Driving to {city}",
    "exploring": "Exploring {city}",
    "about_to_leave": "Packing in {city}",
    "resting_at_home": "Slow days in {city}",
    "based_abroad": "Lingering in {city}",
    "ready_to_plan": "Dreaming up the next trip in {city}",
    "between": "Between {a} and {b}",
    # footprint globe
    "page_title": "{name}'s footprints",
    "trip": "{n} trip", "trips": "{n} trips",
    "place": "{n} place", "places": "{n} places",
    "postcard": "{n} postcard", "postcards": "{n} postcards",
    "km": "{n} km",
    "globe": "Globe of places visited",
    "zoom_in": "Zoom in", "zoom_out": "Zoom out", "whole_globe": "Whole globe",
    "previous": "Previous", "next": "Next", "close": "Close",
    "papers": "Passport and tickets",
    # passport
    "passport": "PASSPORT", "passport_sub": "IDENTIFICATION PAGE", "photograph": "PHOTOGRAPH",
    "type": "Type", "document_no": "Document no.", "name": "Name", "home": "Home",
    "issued": "Date of issue", "expires": "Date of expiry", "authority": "Authority",
    "tile_trips": "trips", "tile_places": "places", "tile_postcards": "postcards", "tile_spent": "spent",
    # tickets
    "flight": "Flight", "train": "Train", "bus": "Bus", "ferry": "Ferry", "drive": "Drive",
    "outbound": "Outbound", "return": "Return", "leg": "Leg {n}",
    "economy": "Economy", "premium": "Premium economy", "business": "Business", "first": "First",
    "passenger": "Passenger", "seat": "Seat", "cabin": "Cabin", "gate": "Gate", "terminal": "Terminal",
    "aircraft": "Aircraft", "fare": "Fare", "from": "From", "to": "To",
    "departs": "Departs", "arrives": "Arrives", "stub": "Stub", "ref": "Ref",
    "duration": "{h}h {m}m",
}

ZH = {
    "weekdays": ["周一", "周二", "周三", "周四", "周五", "周六", "周日"],
    "months": ["1月", "2月", "3月", "4月", "5月", "6月", "7月", "8月", "9月", "10月", "11月", "12月"],
    "date": "{y}年{m}月{d}日 {wd}",
    "date_short": "{m}月{d}日 {wd}",
    "date_plain": "{y}年{m}月{d}日",
    "date_time": "{y}年{m}月{d}日 {wd} {time}",
    "on_flight": "正飞往{city}",
    "on_train": "在去{city}的火车上",
    "on_bus": "在去{city}的大巴上",
    "on_ferry": "在去{city}的渡轮上",
    "on_drive": "正开车去{city}",
    "exploring": "正在{city}闲逛",
    "about_to_leave": "在{city}收拾行李",
    "resting_at_home": "在{city}过慢日子",
    "based_abroad": "在{city}多待几天",
    "ready_to_plan": "在{city}琢磨下一站",
    "between": "{a}和{b}之间",
    "page_title": "{name}的足迹",
    "trip": "{n} 趟旅行", "trips": "{n} 趟旅行",
    "place": "{n} 个地方", "places": "{n} 个地方",
    "postcard": "{n} 张明信片", "postcards": "{n} 张明信片",
    "km": "{n} 公里",
    "globe": "去过的地方",
    "zoom_in": "放大", "zoom_out": "缩小", "whole_globe": "看整个地球",
    "previous": "上一张", "next": "下一张", "close": "关闭",
    "papers": "护照和机票",
    "passport": "护照", "passport_sub": "个人资料页", "photograph": "照片",
    "type": "类型", "document_no": "护照号", "name": "姓名", "home": "居住地",
    "issued": "签发日期", "expires": "有效期至", "authority": "签发机关",
    "tile_trips": "趟旅行", "tile_places": "个地方", "tile_postcards": "张明信片", "tile_spent": "花费",
    "flight": "航班", "train": "火车", "bus": "大巴", "ferry": "渡轮", "drive": "自驾",
    "outbound": "去程", "return": "返程", "leg": "第 {n} 程",
    "economy": "经济舱", "premium": "超级经济舱", "business": "商务舱", "first": "头等舱",
    "passenger": "乘客", "seat": "座位", "cabin": "舱位", "gate": "登机口", "terminal": "航站楼",
    "aircraft": "机型", "fare": "票价", "from": "出发地", "to": "目的地",
    "departs": "出发", "arrives": "到达", "stub": "存根", "ref": "票号",
    "duration": "{h}小时{m}分",
}

TAG = re.compile(r"^[a-zA-Z]{2,3}(-[a-zA-Z0-9]{2,8})*$")


def _file(home: Path, lang: str) -> Path:
    return home / f"words-{lang.lower()}.json"


def builtin(lang: str) -> dict | None:
    parts = lang.lower().split("-")
    if parts[0] == "en":
        return EN
    if parts[0] == "zh" and not {"tw", "hk", "mo", "hant"} & set(parts[1:]):
        return ZH
    return None


def load(home: Path, lang: str | None) -> tuple[dict, bool]:
    """The table for a language, and whether it is really in that language (else English)."""
    lang = lang or "en"
    table = builtin(lang)
    if table:
        return table, True
    try:
        saved = json.loads(_file(home, lang).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return EN, False
    if problems(saved):
        return EN, False
    return saved, True


def problems(table) -> list:
    """What is wrong with a translated table: missing keys, short lists, lost {placeholders}."""
    if not isinstance(table, dict):
        return ["not a JSON object"]
    bad = []
    for key, en in EN.items():
        value = table.get(key)
        if isinstance(en, list):
            if not (isinstance(value, list) and len(value) == len(en) and all(isinstance(v, str) and v for v in value)):
                bad.append(f"{key}: needs a list of {len(en)} words")
        elif not isinstance(value, str) or not value:
            bad.append(f"{key}: missing")
        else:
            have, want = set(re.findall(r"{(.*?)}", value)), set(re.findall(r"{(.*?)}", en))
            allowed = {"wd", "d", "mon", "m", "y", "time"} if key.startswith("date") else want
            if have - allowed or (not key.startswith("date") and want - have):
                bad.append(f"{key}: keep exactly these placeholders: {sorted(want)}")
    return bad


def save(home: Path, lang: str, table: dict):
    _file(home, lang).write_text(json.dumps({k: table[k] for k in EN}, ensure_ascii=False, indent=1), encoding="utf-8")


def when(words: dict, local: datetime, style: str = "date_time") -> str:
    """A local datetime written the way the language writes it."""
    return words[style].format(wd=words["weekdays"][local.weekday()], d=local.day, mon=words["months"][local.month - 1],
                               m=local.month, y=local.year, time=f"{local:%H:%M}")


def count(words: dict, n: int, one: str, many: str) -> str:
    return words[one if n == 1 else many].format(n=f"{n:,}")


def status(words: dict, where: dict) -> str:
    """One short line about where the stand-in is now."""
    state = where.get("state")
    if state == "in_transit":
        return words[f"on_{where.get('mode')}"].format(city=where.get("to"))
    return words[state if state in words else "ready_to_plan"].format(city=where.get("city"))


def cabin(words: dict, name: str) -> str:
    key = {"premium economy": "premium", "business class": "business", "first class": "first",
           "economy class": "economy"}.get(name.lower(), name.lower())
    return words[key] if key in ("economy", "premium", "business", "first") else name
