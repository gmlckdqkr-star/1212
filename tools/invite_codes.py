#!/usr/bin/env python3
"""초대 코드 관리 — 서버 없이 쓰는 가벼운 잠금.

site/access.json 에는 코드 원문이 아니라 코드를 섞어 만든 값(PBKDF2-SHA256)만 들어간다.
저장소가 공개라서 코드 원문은 저장소 어디에도 적지 않는다. 화면(app.js)이 같은 방식으로 섞어 비교한다.
이 잠금은 링크가 다시 퍼지는 것을 막는 용도다. 결과 파일(site/data)은 공개라 막지 못하고,
같은 코드를 두 기기에서 쓰는 것도 알아낼 수 없다(기억해 둘 서버가 없기 때문).

  python tools/invite_codes.py list               번호별 상태
  python tools/invite_codes.py off 3              3번 끄기 (그 폰은 다음에 열 때 잠김)
  python tools/invite_codes.py on 3               3번 다시 켜기
  python tools/invite_codes.py exp 3 2027-03-31   3번은 그날까지만
  python tools/invite_codes.py exp 3 none         3번 기간 없음
  python tools/invite_codes.py lock off|on        잠금 전체 끄기/켜기 (끄면 누구나 열림)
  python tools/invite_codes.py new 3              3번을 새 코드로 바꾸기 (없는 번호면 추가)
  python tools/invite_codes.py init 10            1~10번을 새로 만들기 (기존 코드는 모두 무효)

new / init 은 새 코드를 화면에 한 번만 보여 준다. 기록이 공개되는 곳(GitHub Actions)에서는 실행하지 말 것.
"""
import datetime as dt, hashlib, json, os, re, secrets, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILE = os.environ.get("ACCESS_FILE", os.path.join(ROOT, "site", "access.json"))
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"      # 헷갈리는 글자(I, L, O, 0, 1)는 뺀다
ITER = 100_000


def norm(code):
    return re.sub(r"[^A-Z0-9]", "", str(code).upper())


def digest(code, salt_hex, it):
    return hashlib.pbkdf2_hmac("sha256", norm(code).encode(), bytes.fromhex(salt_hex), int(it)).hex()


def load():
    if not os.path.exists(FILE):
        return dict(enabled=True, kdf=dict(name="PBKDF2-SHA256", iter=ITER, salt=secrets.token_hex(16)), codes=[])
    with open(FILE, encoding="utf-8") as f:
        return json.load(f)


def save(a):
    a["codes"].sort(key=lambda c: c["n"])
    with open(FILE, "w", encoding="utf-8") as f:
        json.dump(a, f, ensure_ascii=False, indent=1)
        f.write("\n")


def make(n):
    body = "".join(secrets.choice(ALPHABET) for _ in range(8))
    return f"{n}-{body[:4]}-{body[4:]}"


def entry(a, n):
    hit = [c for c in a["codes"] if c["n"] == n]
    if not hit:
        sys.exit(f"{n}번 코드가 없습니다. 있는 번호: {', '.join(str(c['n']) for c in a['codes']) or '없음'}")
    return hit[0]


def number(s):
    if not re.fullmatch(r"\d{1,3}", str(s).strip()) or int(s) < 1:
        sys.exit("번호는 1 이상의 숫자로 적어 주세요.")
    return int(s)


def show(a):
    print("잠금:", "켜짐" if a.get("enabled", True) else "꺼짐(누구나 열림)")
    for c in a["codes"]:
        print(f"  {c['n']:>2}번  {'사용 중' if c.get('on', True) else '꺼짐  '}  {'기간 없음' if not c.get('exp') else c['exp'] + '까지'}")


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return
    cmd, a = argv[0], load()
    if cmd == "list":
        return show(a)
    if cmd == "lock":
        if len(argv) < 2 or argv[1] not in ("on", "off"):
            sys.exit("lock on 또는 lock off")
        a["enabled"] = argv[1] == "on"
    elif cmd in ("on", "off"):
        entry(a, number(argv[1]))["on"] = cmd == "on"
    elif cmd == "exp":
        c = entry(a, number(argv[1]))
        d = (argv[2] if len(argv) > 2 else "").strip()
        if d in ("", "none", "없음"):
            c["exp"] = None
        else:
            try:
                c["exp"] = dt.date.fromisoformat(d).isoformat()
            except ValueError:
                sys.exit("날짜는 2027-03-31 처럼 적어 주세요.")
    elif cmd == "new":
        n = number(argv[1])
        code = make(n)
        rest = [c for c in a["codes"] if c["n"] != n]
        a["codes"] = rest + [dict(n=n, h=digest(code, a["kdf"]["salt"], a["kdf"]["iter"]), on=True, exp=None)]
        print(code)
    elif cmd == "init":
        k = number(argv[1]) if len(argv) > 1 else 10
        a = dict(enabled=True, kdf=dict(name="PBKDF2-SHA256", iter=ITER, salt=secrets.token_hex(16)), codes=[])
        for n in range(1, k + 1):
            code = make(n)
            a["codes"].append(dict(n=n, h=digest(code, a["kdf"]["salt"], ITER), on=True, exp=None))
            print(code)
    else:
        sys.exit("모르는 명령입니다. python tools/invite_codes.py help")
    save(a)
    if cmd not in ("new", "init"):
        show(a)


if __name__ == "__main__":
    main(sys.argv[1:])
