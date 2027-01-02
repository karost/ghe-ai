"""Extraction quality of the REAL local model on a small Thai gold set.

  python eval_quality.py        (needs only the chat llama-server on :8080)

Reports recall, precision, reversed edges and forbidden (negated) edges.
Extend GOLD with sentences from your own documents before trusting a score.
"""
import sys

import graphrag_improved as base
import graphrag_local as local

# (text, expected (source, target) pairs, pairs that must NOT appear)
GOLD = [
    ("สมชายเป็นพี่เลี้ยงของวิภา", [("สมชาย", "วิภา")], []),
    ("วิภาได้รับการสอนงานจากสมชาย", [("สมชาย", "วิภา")], []),
    ("ระบบบิลลิ่งเรียกใช้บริการยืนยันตัวตน", [("บิลลิ่ง", "ยืนยันตัวตน")], []),
    ("สมชายไม่ได้ดูแลโครงการเบต้า", [], [("สมชาย", "เบต้า")]),
    ("มานะดูแลโครงการอัลฟา และเขารายงานต่อสุดา",
     [("มานะ", "อัลฟา"), ("มานะ", "สุดา")], []),
]


def same(got, want):
    return want[0] in got[0] and want[1] in got[1]


def main():
    from openai import OpenAI

    rag = local.LocalGraphRAG(None, None, OpenAI(
        base_url=local.CHAT_URL, api_key="not-needed", timeout=600), None)
    expected = found = produced = correct = reversed_ = forbidden = 0
    for text, want, banned in GOLD:
        raw = rag.chat(base.EXTRACT_SYSTEM, text, json_mode=True)
        got = [(t["source"], t["target"]) for t in base.parse_triples(raw)]
        print(text, "->", got)
        expected += len(want)
        produced += len(got)
        found += sum(any(same(g, w) for g in got) for w in want)
        correct += sum(any(same(g, w) for w in want) for g in got)
        reversed_ += sum(any(same(g[::-1], w) for g in got) for w in want)
        forbidden += sum(any(same(g, b) for g in got) for b in banned)
    recall = found / expected
    precision = correct / produced if produced else 0.0
    print(f"recall={recall:.2f} precision={precision:.2f} "
          f"reversed={reversed_} forbidden={forbidden}")
    # Starting thresholds chosen for this project, not an industry standard.
    ok = recall >= 0.8 and precision >= 0.7 and not reversed_ and not forbidden
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()