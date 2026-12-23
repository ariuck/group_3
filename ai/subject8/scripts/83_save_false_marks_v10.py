"""scripts/82 화면의 판정(Claude, 2026-12-23, 사람 확인 전)을 저장하고 모델별로 '라벨 없는 표시' 중 실제 갈변 비율을 잰다. N = 아님, A = 애매, 나머지 = 갈변."""
import collections
import csv
from pathlib import Path

R = Path(__file__).resolve().parents[1] / "reports/06_browning"
N = "6 18 19 20 21 27 28 64 88 112 121 129 159 174 194 198 202 204 219 228 235 244 247 253 255 259 278 283 289"
A = """1 4 7 11 13 16 17 26 30 32 33 34 37 44 48 57 60 62 63 70 71 75 79 83 85 86 87 92 95 99 100 102 103 104 105 109 111 114 117 125 126 130 132 133 137 138 139 142 143 144
145 146 148 152 155 156 160 162 163 168 170 171 175 179 180 181 182 183 184 187 192 193 199 200 205 206 207 211 212 213 214 215 217 221 223 224 226 227 229 230 232 233 239
241 246 248 252 254 256 258 261 262 264 269 271 275 277 279 280 281 288"""
N, A = ({int(x) for x in v.split()} for v in (N, A))
assert not N & A
rows = list(csv.DictReader(open(R / "false_marks_v10_items.csv", encoding="utf-8-sig")))
for r in rows:
    n = int(r["no"])
    r["answer"], r["reviewer"] = "아님" if n in N else "애매" if n in A else "갈변", "Claude"
with open(R / "false_marks_v10_answers.csv", "w", encoding="utf-8-sig", newline="") as f:
    w = csv.DictWriter(f, rows[0])
    w.writeheader(), w.writerows(rows)
for s in ("check_yes", "check_no", "mark"):
    print(s, dict(collections.Counter(r["answer"] for r in rows if r["source"] == s)))
for m in ("exp306", "exp315"):
    print(m, "라벨 없는 표시", dict(collections.Counter(r["answer"] for r in rows if r["source"] == "mark" and r[m])))
