#!/usr/bin/env python3
"""site/sheets/ のシートを調べて、アプリが読む一覧 site/sheets.json と、語の表 site/words.json を作る。

  python3 tools/build.py           シートの形を確かめてから 2 つの JSON を書く（GitHub Actions も公開前にこれを実行する）
  python3 tools/build.py --check   確かめるだけ（書かない）。シートを足す PR の前に通す

シートの置き場は site/sheets/<チャンネル名>/<スラッグ>.md。フォルダ名がそのままアプリのフォルダ名
（チャンネル名）になる。sheets.json と words.json はコミットしない（Actions が毎回作る）。

words.json は「聴ける語・読める語」を数えるための、文ごとの単語（英語のシートだけ）:
  w = 語を空白でつないだもの（多く出る順） / l = 各語のレベル（1〜6 = A1〜C2）の数字を並べたもの
  s = {スラッグ: [文ごとの、w の何番目かの一覧]}

確かめること（1 つでも外れたら終了コード 1）:
  - site/sheets/ の直下ではなく、チャンネルのフォルダの中にある
  - 1 行目（空行を除く）がタイトル
  - `### 1. <英文>` の形の見出しが 1 つ以上ある
  - スラッグ（ファイル名）が他のシートと重ならない
"""
import json
import os
import re
import subprocess
import sys
from collections import Counter

import words

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = os.path.join(ROOT, "site")
SHEETS = os.path.join(SITE, "sheets")
SENT = re.compile(r"^###\s+(\d+)\.\s*(.*)$")
HAN = re.compile(r"[一-鿿]")
KANA = re.compile(r"[぀-ヿ]")


def added_date(rel):
    """そのシートが初めてコミットされた日（YYYY-MM-DD）。まだコミットしていなければ空"""
    try:
        out = subprocess.run(["git", "log", "--diff-filter=A", "--format=%cs", "--", os.path.join("site", "sheets", rel)],
                             cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    except (OSError, subprocess.CalledProcessError):
        return ""
    return out[-1] if out else ""


def read_sheet(path, rel):
    """(情報, エラーの一覧)"""
    errs = []
    parts = rel.split("/")
    if len(parts) != 2:
        errs.append("site/sheets/<チャンネル名>/<スラッグ>.md の形で置く（フォルダが無い・深すぎる）")
    text = open(path, encoding="utf-8").read().replace("\r\n", "\n")
    lines = text.split("\n")
    title = next((ln.strip() for ln in lines if ln.strip()), "")
    title = re.sub(r"^#+\s*", "", title)
    if not title or SENT.match(title) or title.startswith("---"):
        errs.append("1 行目にタイトルが無い")
    heads = [m.group(2) for m in (SENT.match(ln) for ln in lines) if m]
    if not heads:
        errs.append("`### 1. <英文>` の形の見出しが無い")
    first = heads[0] if heads else ""
    lang = "zh" if HAN.search(first) and not KANA.search(first) and not re.search(r"[A-Za-z]{4}", first) else "en"
    info = {"p": rel, "c": parts[0] if len(parts) == 2 else "", "s": os.path.splitext(parts[-1])[0],
            "t": title, "n": len(heads), "l": lang}
    return info, errs


def word_table(sheets):
    """英語のシートの、文ごとの語（原形）"""
    table, count, per = words.load(), Counter(), {}
    for s in sheets:
        if s["l"] != "en":
            continue
        with open(os.path.join(SHEETS, s["p"]), encoding="utf-8") as f:
            heads = [m.group(2) for m in map(SENT.match, f.read().replace("\r\n", "\n").split("\n")) if m]
        per[s["s"]] = [words.words_of(h, table) for h in heads]
        for ws in per[s["s"]]:
            count.update(ws)
    order = sorted(count, key=lambda w: (-count[w], w))
    num = {w: i for i, w in enumerate(order)}
    return {"w": " ".join(order), "l": "".join(str(words.LEVELS.index(table[w]) + 1) for w in order),
            "s": {k: [sorted(num[w] for w in ws) for ws in v] for k, v in per.items()}}


def main():
    check_only = "--check" in sys.argv[1:]
    sheets, bad = [], 0
    for dirpath, _dirs, files in os.walk(SHEETS):
        for name in files:
            if not name.endswith(".md"):
                continue
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, SHEETS).replace(os.sep, "/")
            info, errs = read_sheet(path, rel)
            for e in errs:
                print(f"NG  {rel}: {e}")
            bad += bool(errs)
            sheets.append(info)
    seen = {}
    for s in sheets:
        if s["s"] in seen:
            print(f"NG  {s['p']}: スラッグが {seen[s['s']]} と重なっている")
            bad += 1
        seen[s["s"]] = s["p"]
    if bad:
        print(f"{bad} 件のシートに問題がある")
        sys.exit(1)
    sheets.sort(key=lambda s: (s["c"].lower(), s["t"].lower()))
    print(f"OK  {len(sheets)} シート / {len({s['c'] for s in sheets})} チャンネル")
    if check_only:
        return
    for s in sheets:
        s["d"] = added_date(s["p"])
    with open(os.path.join(SITE, "sheets.json"), "w", encoding="utf-8") as f:
        json.dump({"sheets": sheets}, f, ensure_ascii=False, separators=(",", ":"))
    print("wrote site/sheets.json")
    data = word_table(sheets)
    with open(os.path.join(SITE, "words.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    print(f"wrote site/words.json  {len(data['l'])} 語")


if __name__ == "__main__":
    main()
