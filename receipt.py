r"""小票 / 截图 OCR：一张图 -> 一条账目草稿（**不直接入库**）。

跟 lib/ 那一套的分工：
    llm.py      把「一句话」翻译成字段
    receipt.py  把「一张图」里的字读成字段
    两者都只负责「读」，读出来的金额仍然要过 app 那层校验，入库前还要用户点一次确认。

用的是 DeepSeek 的多模态接口（同一个 key、同一个端点，`deepseek-flash` 支持图片输入）。
图片走 base64 内联，不落盘：小票上有商户、卡号后四位，没必要留副本。

三条规矩，跟主链路一致：
    1. 读不出金额就说读不出，**绝不按商品单价自己算一个数**
    2. 「实付」和「原价」同时出现时取实付，取不到就老实报没读懂
    3. 模型返回的字段一律当不可信输入，日期/时刻/金额都要过白名单和范围检查
"""
import base64
import json
import re
from datetime import date

import requests

from config import DEEPSEEK_API_KEY
from llm import ENDPOINT, MODEL

# 跟背景图那条一致：8 MB 对一张小票照片绰绰有余
MAX_BYTES = 8 * 1024 * 1024
SUFFIX_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
}

# 编辑框「做了什么」上限是 100 字，这里也按这个截，免得送进去还要被砍
MAX_TEXT_LEN = 100

# 一张图最多认多少笔：账单列表截图一屏几十笔是有的，再多就不该靠 OCR 了
MAX_RECEIPTS = 50

LAST_ERROR = ""

PROMPT = """你在读消费截图：可能是单张小票、单笔支付详情，也可能是一屏多笔的账单列表
（微信/支付宝的账单页、银行流水截图、外卖订单列表）。

只输出一个 JSON 对象，不要任何解释。格式固定为：
{{"receipts": [ {{"amount": 数字, "date": "YYYY-MM-DD" 或 null,
                 "time": "HH:MM" 或 null, "merchant": 商户名或 null,
                 "items": 买了什么，一句话不超过 20 字，或 null}} ]}}

规矩：
- **一屏里有多笔互不相关的交易，就输出多个对象**；同一笔交易的多行商品只算一笔，不要拆
- 每笔只填一个「实付 / 合计 / 支付金额 / 已付款」的金额；
  **不是**原价、不是优惠金额、不是找零、不是余额、不是余额宝收益
- 金额必须是图里读到的，不许按商品单价自己加起来算
- 同时有「原价」和「实付」时取实付
- 图里不是账单、或者金额完全看不清：{{"receipts": [], "unreadable": true}}
- 一屏最多读 50 笔；读不清的宁可少读，也不要编
- 图里的字可能是竖排、歪的、带水印的，按你看到的写
今天是 {today}。"""


class _HttpError(Exception):
    """接口层面的失败：非 200、或者 200 但body 不是 JSON。"""


def _extract_json(text) -> dict | None:
    """从模型回复里抠出 JSON 对象。

    模型偶尔会包一层 ```json 围栏，或者在 JSON 前后多嘴一句；
    这里三种都试：整段、去围栏、取第一个 { 到最后一个 }。
    """
    if not isinstance(text, str):
        return None
    text = text.strip()
    if not text:
        return None

    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1).strip()

    try:
        value = json.loads(text)
    except ValueError:
        pass
    else:
        return value if isinstance(value, dict) else None

    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        try:
            value = json.loads(text[start:end + 1])
        except ValueError:
            return None
        return value if isinstance(value, dict) else None
    return None


def _call(payload: dict, key: str) -> dict:
    """POST 一次视觉接口，返回解析后的响应。失败一律抛 _HttpError。"""
    resp = requests.post(
        ENDPOINT,
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        json=payload,
        timeout=45,                       # 读图比读字慢，给足时间
    )
    if resp.status_code != 200:
        body = resp.text
        # 接口的单边上限是 8192px：整页账单截图（一万多像素高）会撞在这
        if "too large" in body or "must each be at most" in body:
            raise _HttpError("这张图太大或太长，接口读不了。单张小票可以，整页账单请导 CSV")
        raise _HttpError(f"视觉接口 HTTP {resp.status_code}：{body[:120]}")
    try:
        return resp.json()
    except ValueError as exc:
        # 200 但 body 是空的 / 是 HTML：网关或代理偶尔这样，重试一次基本就好
        raise _HttpError("视觉接口返回了空响应（不是 JSON），再点一次通常就好") from exc


def _reply_parts(data: dict) -> tuple[str, str, str | None]:
    """拆出 (content, reasoning_content, finish_reason)。"""
    choices = data.get("choices") or []
    choice = choices[0] if choices else {}
    message = choice.get("message") or {}
    content = message.get("content") or ""
    reasoning = message.get("reasoning_content") or ""
    return content, reasoning, choice.get("finish_reason")


def _prepare(raw: bytes, suffix: str, api_key: str | None) -> tuple[str, str] | None:
    """公共入口校验：key、后缀、大小。返回 (key, data_url)，失败返回 None（原因在 LAST_ERROR）。"""
    global LAST_ERROR
    LAST_ERROR = ""

    key = (api_key or DEEPSEEK_API_KEY or "").strip()
    if not key:
        LAST_ERROR = "没有配置 API Key，读不了图"
        return None

    mime = SUFFIX_MIME.get((suffix or "").lower())
    if not mime:
        LAST_ERROR = "只认 png / jpg / webp / gif 的图片"
        return None
    if not raw:
        LAST_ERROR = "图片是空的"
        return None
    if len(raw) > MAX_BYTES:
        LAST_ERROR = "图片太大了（上限 8 MB）"
        return None
    return key, f"data:{mime};base64,{base64.b64encode(raw).decode()}"


def _ask(prompt: str, data_url: str, key: str, max_tokens: int) -> dict | None:
    """发一张图问模型，返回能解析成 dict 的 JSON；失败把原因写进 LAST_ERROR 并返回 None。"""
    global LAST_ERROR

    payload = {
        "model": MODEL,
        "messages": [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                # detail=high：小票金额的字很小，缩到 512 就看不清了
                {"type": "image_url", "image_url": {"url": data_url, "detail": "high"}},
            ],
        }],
        "response_format": {"type": "json_object"},
        "temperature": 0,
        # deepseek-flash 是带思考的模型，思考 token 也算在 max_tokens 里。
        # 真实的复杂小票能把预算全用在「想」上，content 回来是空字符串，
        # 上层就只能看到 JSONDecodeError: Expecting value: line 1 column 1 (char 0)。
        # 读小票不需要长推理：先关掉思考，再给一个够用的预算。
        "thinking": {"type": "disabled"},
        "max_tokens": max_tokens,
    }
    # 兜底：万一接口不认 thinking 字段（或者思考又默认开了），
    # 去掉它、把预算加大再问一次，并允许从 reasoning_content 里捡 JSON。
    fallback = {k: v for k, v in payload.items() if k != "thinking"}
    fallback["max_tokens"] = max_tokens * 2

    raw_json = None
    last_finish = None
    last_len = 0
    errors: list[str] = []
    for attempt in (payload, fallback):
        # 第一次失败就换第二次：接口偶尔会不认 thinking 字段、或者网络抽一下，
        # 不能因为一次失败就把整张图判死刑。
        try:
            data = _call(attempt, key)
        except _HttpError as exc:
            errors.append(str(exc))
            continue
        except Exception as exc:
            errors.append(f"{type(exc).__name__}: {exc}")
            continue
        content, reasoning, last_finish = _reply_parts(data)
        last_len = len(content)
        raw_json = _extract_json(content) or _extract_json(reasoning)
        if raw_json is not None:
            break

    if raw_json is None:
        # 别再只甩一个 JSONDecodeError——把接口实际给了什么说出来
        if errors:
            LAST_ERROR = errors[-1]
        else:
            LAST_ERROR = (f"模型这次没给出结果（finish_reason={last_finish}，"
                          f"正文 {last_len} 字），再点一次或换张更清楚的图试试")
        return None
    return raw_json


def read_receipts(raw: bytes, suffix: str,
                  api_key: str | None = None) -> list[dict] | None:
    """读一张图，返回**一张或多张**草稿。读不懂返回 None，原因在 LAST_ERROR 里。

    一屏多笔（微信/支付宝账单列表、银行流水截图）会返回多条；
    单张小票通常只有一条。每条草稿形如：
        {"amount_cents": 1450, "date": "2026-11-20", "time": "18:32",
         "merchant": "全家便利店", "items": "矿泉水、面包", "text": "全家便利店 · 矿泉水、面包"}
    """
    global LAST_ERROR

    prepared = _prepare(raw, suffix, api_key)
    if prepared is None:
        return None
    key, data_url = prepared

    raw_json = _ask(PROMPT.format(today=date.today().isoformat()),
                    data_url, key, max_tokens=2000)
    if raw_json is None:
        return None

    entries = raw_json.get("receipts")
    if not isinstance(entries, list):
        # 模型偶尔会忘记包一层，直接给单条：照单条收下
        entries = [raw_json] if isinstance(raw_json.get("amount"), (int, float)) else []

    drafts: list[dict] = []
    for entry in entries:
        if not isinstance(entry, dict) or entry.get("unreadable") is True:
            continue
        draft = _validate(entry)
        # 金额是这一条的唯一硬门槛：没有它，后面填什么都是猜
        if draft["amount_cents"] is not None:
            drafts.append(draft)

    if not drafts:
        if raw_json.get("unreadable") is True:
            reason = str(raw_json.get("reason") or "").strip()
            LAST_ERROR = "这张图没读懂" + (f"（{reason}）" if reason else "") + "，手动记一笔吧"
        else:
            LAST_ERROR = "图里没找到能确认的金额，手动记一笔吧"
        return None
    return drafts[:MAX_RECEIPTS]


def read_image(raw: bytes, suffix: str, api_key: str | None = None) -> dict | None:
    """读一张图，只取第一条草稿（旧接口，保留给单张小票的调用方）。

    需要「一张图多笔」时用 read_receipts()。
    """
    drafts = read_receipts(raw, suffix, api_key)
    return drafts[0] if drafts else None


def _validate(raw: dict) -> dict:
    """模型给的字段一律当不可信输入：金额范围、日期真实存在、时刻不越界。"""
    result = {"amount_cents": None, "date": None, "time": None,
              "merchant": None, "items": None, "text": ""}

    amount = raw.get("amount")
    if isinstance(amount, (int, float)) and not isinstance(amount, bool):
        cents = round(float(amount) * 100)
        if 0 < cents <= 1_000_000 * 100:          # 跟 llm 那边同一个上限
            result["amount_cents"] = cents

    day = raw.get("date")
    if isinstance(day, str):
        try:
            parsed = date.fromisoformat(day.strip()[:10])
        except ValueError:
            parsed = None
        if parsed and 1970 <= parsed.year <= 2100:
            result["date"] = parsed.isoformat()

    clock = raw.get("time")
    if isinstance(clock, str):
        m = re.fullmatch(r"(\d{1,2}):(\d{2})", clock.strip())
        if m and 0 <= int(m.group(1)) <= 23 and 0 <= int(m.group(2)) <= 59:
            result["time"] = f"{int(m.group(1)):02d}:{m.group(2)}"

    for key in ("merchant", "items"):
        value = raw.get(key)
        if isinstance(value, str) and value.strip():
            result[key] = value.strip()[:40]

    result["text"] = _compose_text(result["merchant"], result["items"])
    return result


def _compose_text(merchant: str | None, items: str | None) -> str:
    """商户 · 买了什么。两个都读不到就退到「小票消费」，别给个空标题。"""
    parts: list[str] = []
    for value in (merchant, items):
        value = (value or "").strip()
        if value and value not in parts:
            parts.append(value)
    return (" · ".join(parts) or "小票消费")[:MAX_TEXT_LEN]
