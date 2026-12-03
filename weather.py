"""看板娘天气互动：IP 定位城市 + 免费天气接口。

数据源（都是免 key 的公开接口）：
    城市：https://whois.pconline.com.cn/ip.jsp     返回 GBK 的「省 + 市」
    天气：http://t.weather.itboy.net/api/weather/city/{code}

城市码表 `city_codes.json` 提取自 TrafficMonitorPlugins（MIT）的
`Plugins/Weather/CityCode.h`，共 2504 条「城市名 → 101xxxxxx」。

设计原则：这是装饰，失败就安静地返回 ok=False，前端退回原来的随机台词，
绝不让天气接口拖慢或弄坏记账主流程。
"""
import json
import re
import threading
import time
from pathlib import Path

import requests

from config import BASE_DIR

CITY_CODES = json.loads((BASE_DIR / "city_codes.json").read_text(encoding="utf-8"))
IP_URL = "https://whois.pconline.com.cn/ip.jsp"
WEATHER_URL = "http://t.weather.itboy.net/api/weather/city/{code}"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/120.0 Safari/537.36")

TTL_OK = 60 * 60          # 成功后 1 小时再刷新
TTL_FAIL = 60             # 失败 1 分钟后就允许重试，直到成功

_cache = {"at": 0.0, "data": None}
_lock = threading.Lock()


def _clean(text: str) -> str:
    return " ".join(str(text or "").split())


def _lookup(name: str) -> str | None:
    """城市名 → 天气码。码表里的名字大多不带「市/县/区」，所以逐个去后缀试。"""
    if not name:
        return None
    candidates = [name]
    for suffix in ("特别行政区", "自治州", "地区", "盟", "市", "县", "区"):
        if name.endswith(suffix) and len(name) > len(suffix):
            candidates.append(name[:-len(suffix)])
    if len(name) > 1:
        candidates.append(name[:-1])
    for candidate in candidates:
        code = CITY_CODES.get(candidate)
        if code:
            return code
    return None


def city_code(raw: str) -> str | None:
    """从「广东省江门市 移通」这种文本里找城市码。"""
    text = _clean(raw)
    if not text:
        return None
    text = text.split()[0]                     # 去掉运营商后缀
    for sep in ("自治区", "省"):                # 去掉省级前缀
        index = text.find(sep)
        if index >= 0:
            text = text[index + len(sep):]
            break

    city, county = "", ""
    index = text.find("市")
    if index >= 0:
        city, rest = text[:index + 1], text[index + 1:]
    else:
        city, rest = text, ""
    for sep in ("县", "市"):
        index = rest.find(sep)
        if index >= 0:
            county = rest[:index + 1]
            break

    # 区/县优先（更精确），找不到再退回市
    return _lookup(county) or _lookup(city)


def _num(value) -> int | None:
    match = re.search(r"-?\d+(?:\.\d+)?", str(value or ""))
    return round(float(match.group())) if match else None


def _fetch() -> dict:
    ip_resp = requests.get(IP_URL, headers={"User-Agent": UA}, timeout=4)
    ip_resp.raise_for_status()
    ip_resp.encoding = "gbk"                   # pconline 返回 GBK
    raw_city = _clean(ip_resp.text)
    code = city_code(raw_city)
    if not code:
        raise RuntimeError(f"城市没认出来：{raw_city[:20]}")

    weather_resp = requests.get(WEATHER_URL.format(code=code),
                                headers={"User-Agent": UA}, timeout=6)
    weather_resp.raise_for_status()
    payload = weather_resp.json()
    if int(payload.get("status") or 0) != 200:
        raise RuntimeError("天气接口返回异常")

    info = payload.get("cityInfo") or {}
    data = payload.get("data") or {}
    forecast = (data.get("forecast") or [{}])[0] or {}
    return {
        "ok": True,
        "city": info.get("city") or "",
        "type": forecast.get("type") or "",
        "temp": _num(data.get("wendu")),
        "low": _num(forecast.get("low")),
        "high": _num(forecast.get("high")),
        "quality": data.get("quality") or "",
        "notice": forecast.get("notice") or "",
        "updated": info.get("updateTime") or "",
    }


def current(force: bool = False) -> dict:
    """拿天气；任何失败都返回 {ok: False}，调用方自己决定要不要说话。"""
    now = time.time()
    with _lock:
        cached, at = _cache["data"], _cache["at"]
    if cached and not force:
        ttl = TTL_OK if cached.get("ok") else TTL_FAIL
        if now - at < ttl:
            return cached

    try:
        data = _fetch()
    except Exception as exc:                   # 网络、解析、城市认不出，全兜住
        data = {"ok": False, "error": str(exc)[:120]}
    with _lock:
        _cache.update(at=now, data=data)
    return data
