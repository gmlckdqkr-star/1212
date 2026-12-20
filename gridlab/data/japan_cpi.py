"""Japan Statistics Bureau, 2025-base nationwide CPI, published year-over-year rates."""
import csv
from datetime import date
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
import io
import re
from urllib.parse import parse_qs, urlencode, urlsplit

HOST = "https://www.e-stat.go.jp"
TABLE = "中分類指数 前年同月比（1971年1月～最新月）"
LISTING = HOST + "/stat-search/files?" + urlencode({
    "cycle": "0", "layout": "datalist", "tclass1": "000001243880",
    "tclass2": "000001243881", "tclass3": "000001243883",
    "tclass4": "000001243886", "tclass5val": "0",
    "toukei": "00200573", "tstat": "000001243876",
})
SOURCE = "일본 총무성 통계국 (e-Stat · 전국 종합 CPI)"
CACHE = "japan_cpi_official_display.csv"
MONTH = re.compile(r"[0-9]{4}(0[1-9]|1[0-2])")


class Tables(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.href = None
        self.label = []
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            self.href = dict(attrs).get("href")
            self.label = []

    def handle_data(self, data):
        if self.href is not None:
            self.label.append(data)

    def handle_endtag(self, tag):
        if tag != "a" or self.href is None:
            return
        if " ".join("".join(self.label).split()) == TABLE:
            link = urlsplit(self.href)
            params = parse_qs(link.query)
            ids = params.get("stat_infid", [])
            if (not link.scheme and not link.netloc and link.path == "/stat-search/files"
                    and params.get("tclass4") == ["000001243886"]
                    and len(ids) == 1 and re.fullmatch(r"[0-9]{12}", ids[0])):
                self.ids.add(ids[0])
        self.href = None


def csv_url(html):
    parser = Tables()
    parser.feed(html)
    if len(parser.ids) != 1:
        raise ValueError("Official Japan CPI table missing or ambiguous")
    return HOST + "/stat-search/file-download?" + urlencode({
        "fileKind": "1", "statInfId": next(iter(parser.ids)),
    })


def parse_rates(payload, today):
    if not 0 < len(payload) <= 6_000_000:
        raise ValueError("Invalid Japan CPI file size")
    for encoding in ("utf-8-sig", "cp932"):
        try:
            body = payload.decode(encoding)
            break
        except UnicodeDecodeError:
            pass
    else:
        raise ValueError("Invalid Japan CPI encoding")
    rows = list(csv.reader(io.StringIO(body)))
    if (len(rows) < 7 or rows[0][:3] != ["類・品目", "総合", "生鮮食品を除く総合"]
            or rows[1][:3] != ["Group/Item", "All items", "All items, less fresh food"]
            or rows[2][:3] != ["類・品目符号(Group/Item code)", "0001", "0161"]):
        raise ValueError("Unexpected Japan CPI columns")
    seen, rates = set(), {}
    for row in rows[6:]:
        if not row or not MONTH.fullmatch(row[0]):
            continue
        period = row[0]
        if len(row) != len(rows[0]) or period in seen:
            raise ValueError("Malformed or duplicate Japan CPI month")
        seen.add(period)
        if not row[1].strip():
            continue
        try:
            rate = Decimal(row[1])
        except InvalidOperation as exc:
            raise ValueError("Invalid Japan CPI number") from exc
        if period >= today.strftime("%Y%m") or not rate.is_finite() or abs(rate) > 50:
            raise ValueError("Future or out-of-range Japan CPI observation")
        rates[period] = rate
    if not rates:
        raise ValueError("No Japan CPI observations")
    latest = max(rates)
    return date(int(latest[:4]), int(latest[4:]), 1), rates[latest]
