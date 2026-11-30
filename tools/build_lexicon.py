#!/usr/bin/env python3
"""lexicon.js を作るスクリプト。

IPADIC の CSV (npm の mecab-ipadic-seed に含まれる UTF-8 の CSV) から
  1. よく使う漢字入りの名詞と読み (N+7 の名詞判定・五十音順と、音数計算に使う)
  2. 漢字1字ごとの音数 (訓読み=送り仮名つき・単独のとき / 音読み=熟語の中のとき)
を抜き出し、ブラウザで読む小さな JS ファイルにする。

使い方:
  npm pack mecab-ipadic-seed && tar xzf mecab-ipadic-seed-*.tgz
  python3 tools/build_lexicon.py package/lib/dict lexicon.js
"""
import csv, sys, os, re, json
from collections import defaultdict

SRC, OUT = sys.argv[1], sys.argv[2]
KANJI = re.compile(r'[一-鿿々]')
ALLKANJI = re.compile(r'^[一-鿿々]+$')
SMALL = set('ァィゥェォャュョヮ')

def mora(kata):
    return sum(1 for c in kata if 'ァ' <= c <= 'ー' and c not in SMALL)

def hira(kata):
    return ''.join(chr(ord(c) - 0x60) if 'ァ' <= c <= 'ヶ' else c for c in kata)

def rows(name):
    with open(os.path.join(SRC, name), encoding='utf-8', errors='replace') as f:
        for r in csv.reader(f):
            if len(r) >= 12 and r[11] != '*':
                yield r

# 1. 名詞
nouns = {}
for name in ['Noun.csv', 'Noun.verbal.csv', 'Noun.adjv.csv', 'Noun.adverbal.csv']:
    for r in rows(name):
        s, cost, read = r[0], int(r[3]), r[11]
        if not KANJI.search(s) or not 1 <= len(s) <= 4:
            continue
        if s not in nouns or cost < nouns[s][0]:
            nouns[s] = (cost, read)
# 1〜3字の名詞をすべて入れる (IPADIC のコストは頻度とあまり対応しないので、絞り込まない)
MAX_LEN = int(os.environ.get('MAX_LEN', '3'))
top = sorted(((s, v) for s, v in nouns.items() if len(s) <= MAX_LEN), key=lambda kv: hira(kv[1][1]))
# 読みの五十音順に並べ、前の語と共通する読みの先頭の字数 (0-9a-z の1文字) と残りだけを書く
B36 = '0123456789abcdefghijklmnopqrstuvwxyz'
parts, prev = [], ''
for s, (cost, read) in top:
    r = hira(read)
    n = 0
    while n < min(len(r), len(prev), 35) and r[n] == prev[n]:
        n += 1
    parts.append(s + B36[n] + r[n:])
    prev = r
words = '|'.join(parts)

# 2a. 訓読み: 漢字1字+送り仮名の動詞・形容詞(基本形)と、1字の名詞
kun = {}
def offer(k, m, cost):
    if m > 0 and (k not in kun or cost < kun[k][0]):
        kun[k] = (cost, m)
for name in ['Verb.csv', 'Adj.csv']:
    for r in rows(name):
        s, cost, form, read = r[0], int(r[3]), r[9], r[11]
        mm = re.match(r'^([一-鿿])([ぁ-ゖ]+)$', s)
        if form != '基本形' or not mm:
            continue
        oku = mm.group(2)
        kata_oku = ''.join(chr(ord(c) + 0x60) for c in oku)
        if read.endswith(kata_oku):
            offer(mm.group(1), mora(read[:-len(kata_oku)]), cost)
for s, (cost, read) in nouns.items():
    if len(s) == 1 and KANJI.match(s):
        offer(s, mora(read), cost)

# 2b. 音読み: 2字熟語の読みの長さから、1字ずつの音数を交互に推定する
pairs = [(s, mora(read)) for s, (cost, read) in sorted(nouns.items(), key=lambda kv: kv[1][0])[:40000]
         if len(s) == 2 and ALLKANJI.match(s)]
on = defaultdict(lambda: 2.0)
for _ in range(8):
    acc = defaultdict(list)
    for s, m in pairs:
        a, b = s[0], s[1]
        acc[a].append(m - on[b]); acc[b].append(m - on[a])
    on = defaultdict(lambda: 2.0, {k: min(4, max(1, sum(v) / len(v))) for k, v in acc.items()})

def groups(table):
    g = defaultdict(str)
    for k, m in table.items():
        g[str(m)] += k
    return dict(g)
kun_g = groups({k: min(4, m) for k, (c, m) in kun.items()})
on_g = groups({k: int(round(v)) for k, v in on.items() if round(v) != 2})  # 既定は 2 音

data = {'w': words, 'kun': kun_g, 'on': on_g}
with open(OUT, 'w', encoding='utf-8') as f:
    f.write('/* VERSYNTH 用の軽量な読み辞書。IPADIC (mecab-ipadic 2.7.0) から tools/build_lexicon.py で生成。\n'
            '   IPADIC の利用条件は COPYING-IPADIC.txt を参照。 */\n')
    f.write('window.VERSYNTH_LEX=' + json.dumps(data, ensure_ascii=False, separators=(',', ':')) + ';\n')
print(len(top), 'words;', len(kun), 'kun;', len(on), 'on;', os.path.getsize(OUT), 'bytes')
