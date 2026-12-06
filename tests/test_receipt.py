"""小票 OCR 的**校验层**：模型给什么都要当不可信输入。

这里不打网络（read_image 要真 key），只测收尾那一步：
金额范围、日期真实存在、时刻不越界、文字怎么拼。
"""
import unittest

import helpers  # noqa: F401
import receipt


class ReceiptValidateTest(unittest.TestCase):
    def test_normal_receipt(self):
        d = receipt._validate({"amount": 14.5, "date": "2026-11-20",
                               "time": "18:32", "merchant": "全家便利店",
                               "items": "矿泉水、面包"})
        self.assertEqual(d["amount_cents"], 1450)
        self.assertEqual(d["date"], "2026-11-20")
        self.assertEqual(d["time"], "18:32")
        self.assertEqual(d["text"], "全家便利店 · 矿泉水、面包")

    def test_bad_values_are_dropped(self):
        d = receipt._validate({"amount": -5, "date": "2026-02-30",
                               "time": "25:99", "merchant": 123})
        self.assertIsNone(d["amount_cents"])
        self.assertIsNone(d["date"])
        self.assertIsNone(d["time"])
        self.assertIsNone(d["merchant"])

    def test_amount_upper_bound(self):
        """超过 100 万跟 llm 那边同一个上限，不收。"""
        self.assertIsNone(receipt._validate({"amount": 2_000_000})["amount_cents"])
        self.assertEqual(receipt._validate({"amount": 1_000_000})["amount_cents"], 100_000_000)

    def test_text_fallback(self):
        self.assertEqual(receipt._validate({"amount": 1})["text"], "小票消费")
        self.assertEqual(receipt._validate({"amount": 1, "merchant": "便利店"})["text"], "便利店")


class ReceiptParseTest(unittest.TestCase):
    """模型回复的容错：围栏、废话、空串、思考内容。

    这层是 2026-12-06 现学的：deepseek-flash 的思考 token 也算在 max_tokens 里，
    复杂的真实小票能把预算想光，content 回来是空串，旧代码直接 JSONDecodeError。
    """

    def test_plain_json(self):
        self.assertEqual(receipt._extract_json('{"amount": 1}'), {"amount": 1})

    def test_json_fence(self):
        self.assertEqual(receipt._extract_json('```json\n{"amount": 1}\n```'), {"amount": 1})

    def test_json_with_chatter(self):
        self.assertEqual(receipt._extract_json('读到了：{"amount": 1} 以上'), {"amount": 1})

    def test_empty_and_garbage(self):
        self.assertIsNone(receipt._extract_json(""))
        self.assertIsNone(receipt._extract_json("   "))
        self.assertIsNone(receipt._extract_json("抱歉，这张图看不清"))
        self.assertIsNone(receipt._extract_json(None))

    def test_reply_parts_prefers_content(self):
        data = {"choices": [{"message": {"content": '{"a": 1}',
                                         "reasoning_content": "thinking..."},
                             "finish_reason": "stop"}]}
        content, reasoning, finish = receipt._reply_parts(data)
        self.assertEqual(content, '{"a": 1}')
        self.assertEqual(reasoning, "thinking...")
        self.assertEqual(finish, "stop")


class ReceiptMultiTest(unittest.TestCase):
    """一屏多笔：一张图能读出一条或多条草稿（不打网络，把 _ask 换掉）。"""

    def _run(self, response):
        real = receipt._ask
        receipt._ask = lambda prompt, url, key, max_tokens: response
        try:
            return receipt.read_receipts(b"x" * 100, ".png", "sk-test")
        finally:
            receipt._ask = real

    def test_array_is_split(self):
        drafts = self._run({"receipts": [
            {"amount": 32.5, "date": "2026-12-01", "time": "08:12", "merchant": "美团外卖"},
            {"amount": 14.5, "date": "2026-12-02", "merchant": "全家便利店"},
            {"amount": None, "date": "2026-12-03"},        # 没金额：丢
            {"unreadable": True},                          # 明确读不懂：丢
        ]})
        self.assertEqual(len(drafts), 2)
        self.assertEqual(drafts[0]["amount_cents"], 3250)
        self.assertEqual(drafts[0]["time"], "08:12")
        self.assertEqual(drafts[1]["amount_cents"], 1450)

    def test_single_object_without_array_is_accepted(self):
        drafts = self._run({"amount": 10, "merchant": "便利店"})
        self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0]["amount_cents"], 1000)

    def test_nothing_readable(self):
        self.assertIsNone(self._run({"receipts": [], "unreadable": True}))
        self.assertIn("没读懂", receipt.LAST_ERROR)
        self.assertIsNone(self._run({"receipts": [{"amount": None}]}))
        self.assertIn("金额", receipt.LAST_ERROR)


if __name__ == "__main__":
    unittest.main()
