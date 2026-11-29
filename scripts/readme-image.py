# /// script
# dependencies = ["pillow"]
# ///
"""README の画像（docs/screenshots.png）の材料を作り、撮った画面を1枚に並べる。

使い方: scripts/readme-image.sh から呼ぶ。
  uv run scripts/readme-image.py fixtures <書き出し先のフォルダ>
      架空の記録（JSON）を5件と、聞き取り中の画面に出す記録（replay.json）を書き出す。
  uv run scripts/readme-image.py compose <出力先> <画面1.png> <画面2.png> <画面3.png>
      シミュレータで撮った画面を角丸にして、灰色の面に左から並べる。
"""
import json
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

JST = timezone(timedelta(hours=9))

# 画面に出る中身はすべて架空の講演。実在の会話・字幕・人名は入れない。
REPLAY_CARDS = [
    # 新しい順。先頭が「直近5分」に出る
    ("人の承認が要る操作は、最初に線を引いておく", [
        "お金と削除に関わる操作は、必ず人が確認する",
        "線は設定として外に出し、あとから変えられるようにする",
        "承認待ちの間も、ほかの作業は止めない",
    ]),
    ("評価は本番の記録から作り、変更のたびに回す", [
        "うまくいかなかった会話を集めて、試験の問題にする",
        "指示文を変えたら、全部の問題を自動で流し直す",
    ]),
    ("エージェントが止まる原因の多くは、道具の側にある", [
        "道具の呼び出しは小さく分ける",
        "失敗したら自動でやり直し、3回続いたら人に知らせる",
    ]),
]

REPLAY_LINES = [
    ("Most agent failures come from the tools, not the model.", "エージェントが止まる原因の多くは、モデルではなく道具の側にあります。"),
    ("So we started by splitting tool calls into small pieces.", "原因は道具の側です。そこで、道具の呼び出しを小さく分けることから始めました。"),
    ("If a call fails, it retries, and after three failures it tells a human.", "失敗したら自動でやり直し、3回続いたら人に知らせます。"),
    ("Next is evaluation. We build test cases from real conversations that went wrong.", "次は評価です。うまくいかなかった実際の会話から、試験の問題を作っています。"),
    ("Every time we change the prompt, we rerun all of them.", "指示文を変えるたびに、すべての問題を流し直します。"),
    ("Finally, decide up front which actions need a human.", "最後に、人の承認が要る操作を最初に決めておくことです。"),
    ("Anything that moves money or deletes data always waits for a person.", "お金が動く操作とデータを消す操作は、必ず人を待ちます。"),
]

# 起動画面の一覧に並ぶ記録。（何日前、開始時刻、分、文の数、題）
SESSIONS = [
    (0, "13:30", 38, 64, None),  # 聞き取り中の画面と同じ記録
    (0, "10:00", 55, 81, "開会のあいさつと、今年の3つのテーマの紹介"),
    (7, "15:00", 42, 58, "小さなチームで検索の品質を上げた1年の振り返り"),
    (8, "11:00", 31, 47, "社内の問い合わせ窓口を、半分だけ自動にした話"),
    (9, "16:30", 24, 36, "長い会議の記録から、決まったことだけを拾う"),
]

FILLER = ("This is a sample sentence for the screenshot.", "画面の見本のための架空の文です。")


def iso(at: datetime) -> str:
    return at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def line(english: str, japanese: str, at: datetime) -> dict:
    return {"id": str(uuid.uuid4()).upper(), "english": english, "japanese": japanese,
            "stage": "cloud", "heardAgain": False, "at": iso(at)}


def card(overview: str, points: list[str], at: datetime) -> dict:
    return {"id": str(uuid.uuid4()).upper(), "at": iso(at), "overview": overview, "points": points}


def record(start: datetime, minutes: int, count: int, title: str | None) -> dict:
    step = timedelta(minutes=minutes) / max(count, 1)
    if title is None:
        # 画面に見えるのは末尾の字幕なので、講演の文を最後に置く
        head = count - len(REPLAY_LINES)
        lines = [line(*FILLER, start + step * i) for i in range(head)]
        lines += [line(e, j, start + step * (head + i)) for i, (e, j) in enumerate(REPLAY_LINES)]
        cards = [card(o, p, start + timedelta(minutes=minutes - 5 * i)) for i, (o, p) in enumerate(REPLAY_CARDS)]
    else:
        lines = [line(*FILLER, start + step * i) for i in range(count)]
        cards = [card(title, [], start + timedelta(minutes=5))]
    return {"startedAt": iso(start), "endedAt": iso(start + timedelta(minutes=minutes)),
            "lines": lines, "cards": cards, "metrics": [], "settings": {}, "timings": {}}


def fixtures(folder: str) -> None:
    out = Path(folder)
    out.mkdir(parents=True, exist_ok=True)
    today = datetime.now(JST).replace(second=0, microsecond=0)
    for days, clock, minutes, count, title in SESSIONS:
        hour, minute = map(int, clock.split(":"))
        start = (today - timedelta(days=days)).replace(hour=hour, minute=minute)
        data = record(start, minutes, count, title)
        name = start.strftime("%Y-%m-%d_%H%M")
        (out / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False, indent=2))
        if title is None:
            (out / "replay.json").write_text(json.dumps(data, ensure_ascii=False, indent=2))
    print(out)


# 並べ方。旧画像（2400×1350、端末3台、上下の余白80px）と同じ寸法にそろえる
CANVAS = (2400, 1350)
BACKGROUND = (240, 240, 242)
PHONE_HEIGHT = 1190
GAP = 92
BORDER = (214, 214, 220)


def phone(path: str) -> Image.Image:
    shot = Image.open(path).convert("RGB")
    width = round(shot.width * PHONE_HEIGHT / shot.height)
    shot = shot.resize((width, PHONE_HEIGHT), Image.LANCZOS)
    radius = round(width * 0.135)  # 端末の角の丸み（画面幅に対する割合）
    mask = Image.new("L", shot.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width - 1, PHONE_HEIGHT - 1), radius, fill=255)
    framed = Image.new("RGBA", shot.size, (0, 0, 0, 0))
    framed.paste(shot, (0, 0), mask)
    ImageDraw.Draw(framed).rounded_rectangle((0, 0, width - 1, PHONE_HEIGHT - 1), radius, outline=BORDER, width=3)
    return framed


def compose(output: str, shots: list[str]) -> None:
    phones = [phone(p) for p in shots]
    total = sum(p.width for p in phones) + GAP * (len(phones) - 1)
    left = (CANVAS[0] - total) // 2
    top = (CANVAS[1] - PHONE_HEIGHT) // 2
    canvas = Image.new("RGBA", CANVAS, BACKGROUND + (255,))
    shadow = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
    x = left
    for p in phones:
        alpha = p.getchannel("A").point(lambda a: int(a * 0.18))
        shadow.paste(Image.new("RGBA", p.size, (0, 0, 0, 255)), (x, top + 16), alpha)
        x += p.width + GAP
    canvas = Image.alpha_composite(canvas, shadow.filter(ImageFilter.GaussianBlur(28)))
    x = left
    for p in phones:
        canvas.alpha_composite(p, (x, top))
        x += p.width + GAP
    canvas.convert("RGB").save(output, optimize=True)
    print(output, canvas.size, f"left={left} top={top} phone={phones[0].width}x{PHONE_HEIGHT}")


if __name__ == "__main__":
    if sys.argv[1] == "fixtures":
        fixtures(sys.argv[2])
    elif sys.argv[1] == "compose":
        compose(sys.argv[2], sys.argv[3:])
    else:
        sys.exit(__doc__)
