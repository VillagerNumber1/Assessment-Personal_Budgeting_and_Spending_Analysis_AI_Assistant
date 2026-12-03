"""天气互动的城市码解析，不联网。"""
import unittest

import weather


class CityCodeTest(unittest.TestCase):
    def test_guangdong_with_carrier_suffix(self):
        # pconline 实际会返回「广东省江门市 移通」这种
        self.assertEqual(weather.city_code("广东省江门市 移通"), "101281101")

    def test_beijing_municipality(self):
        self.assertEqual(weather.city_code("北京市"), "101010100")

    def test_shenzhen_district_falls_back_to_city(self):
        self.assertEqual(weather.city_code("广东省深圳市南山区"), "101280601")

    def test_shanghai(self):
        self.assertEqual(weather.city_code("上海市"), "101020100")

    def test_unknown_city(self):
        self.assertIsNone(weather.city_code("不存在的地方"))
        self.assertIsNone(weather.city_code(""))


if __name__ == "__main__":
    unittest.main()
