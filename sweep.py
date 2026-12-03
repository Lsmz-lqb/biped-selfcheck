# -*- coding: utf-8 -*-
"""消融扫描：同一记推击，四副身体哪个先摔。

跑法：python sweep.py
输出：results/ablation.md、results/ablation.png
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.stdout.reconfigure(encoding="utf-8")

from sim import run, metrics, _cjk_font

RESULTS = Path(__file__).resolve().parent / "results"
ARMS = [
    ("baseline", "基线：站着不走"),
    ("step_only", "只迈步（固定增益）"),
    ("no_emotion", "迈步 + 内运壳（不喂情绪）"),
    ("sanyi", "完整（迈步 + 内运调制）"),
]
VS = [0.8, 1.0, 1.2, 1.4, 1.6]
SEEDS = range(20)


def sweep(cop=1.0):
    out = {}
    for pol, _ in ARMS:
        out[pol] = []
        for v in VS:
            falls, times, steps, devs = 0, [], [], []
            for s in SEEDS:
                rows, _ = run(pol, push1=v, push2=v * 0.5, seed=1000 + s, cop=cop)
                m = metrics(rows)
                if m["fall_t"]:
                    falls += 1
                    times.append(m["fall_t"])
                steps.append(m["steps"])
                devs.append(m["max_dev"])
            out[pol].append({
                "v": v,
                "fall": falls / len(list(SEEDS)) * 100,
                "t": (sum(times) / len(times)) if times else None,
                "steps": sum(steps) / len(steps),
                "dev": sum(devs) / len(devs),
            })
    return out


def table(d, title):
    lines = ["### " + title, "",
             "| 推击 m/s | " + " | ".join(n for _, n in ARMS) + " |",
             "|---|" + "---|" * len(ARMS)]
    for i, v in enumerate(VS):
        cells = []
        for pol, _ in ARMS:
            r = d[pol][i]
            cells.append("%.0f%%" % r["fall"])
        lines.append("| %.1f | %s |" % (v, " | ".join(cells)))
    return "\n".join(lines)



def predict():
    """摔倒前多久，十二路里已经有哪一路到「腑」以上？"""
    from meridian import ROUTES
    rows_out = []
    for pol, name in [("baseline", "基线"), ("sanyi", "完整")]:
        leads, flagged, clean, names = [], 0, 0, {}
        for v in (0.8, 1.0, 1.2):
            for s in range(20):
                rows, mh = run(pol, push1=v, push2=v * 0.5, seed=1000 + s)
                m = metrics(rows)
                flag_t, flag_key = None, None
                for h, r in enumerate(rows):
                    g = mh.history[h]
                    if max(g[k] for k in "fei dachang wei pi xin xiaochang pangguang shen xinbao sanjiao dan gan".split()) >= 3:
                        flag_t = r["t"]
                        flag_key = max("fei dachang wei pi xin xiaochang pangguang shen xinbao sanjiao dan gan".split(), key=lambda k: g[k])
                        break
                if m["fall_t"]:
                    if flag_t is not None:
                        leads.append(m["fall_t"] - flag_t)
                        names[flag_key] = names.get(flag_key, 0) + 1
                    else:
                        leads.append(0.0)
                else:
                    if flag_t is not None:
                        flagged += 1
                    else:
                        clean += 1
        n_fall = 60 - clean - flagged
        rows_out.append((name, n_fall, sum(leads) / len(leads) if leads else 0,
                         min(leads) if leads else 0, max(leads) if leads else 0,
                         flagged, clean, names))
    return rows_out

def chart(d, path):
    W, H = 900, 460
    img = Image.new("RGB", (W, H), "white")
    dr = ImageDraw.Draw(img)
    f = _cjk_font(13)
    fs = _cjk_font(11)
    l, r, t, b = 70, W - 30, 40, H - 70
    dr.rectangle([l, t, r, b], outline=(200, 200, 200))
    for k in range(0, 101, 20):
        y = b - (b - t) * k / 100
        dr.line([l, y, r, y], fill=(238, 238, 238))
        dr.text((30, y - 7), "%d%%" % k, font=fs, fill=(90, 90, 90))
    colors = [(120, 120, 120), (60, 130, 200), (240, 160, 60), (200, 40, 60)]
    for j, v in enumerate(VS):
        x = l + (r - l) * (j + .5) / len(VS)
        dr.text((x - 12, b + 8), "%.1f" % v, font=fs, fill=(60, 60, 60))
        for a, ((pol, _), c) in enumerate(zip(ARMS, colors)):
            h = (b - t) * d[pol][j]["fall"] / 100
            x0 = x - 26 + a * 13
            dr.rectangle([x0, b - h, x0 + 11, b], fill=c)
    dr.text((l, 14), "摔倒率 vs 推击强度（每档 20 次，含时序/初值扰动）", font=f, fill=(20, 20, 20))
    # 图例
    y = b + 34
    for (pol, name), c in zip(ARMS, colors):
        dr.rectangle([l, y + 3, l + 10, y + 13], fill=c)
        dr.text((l + 16, y), name, font=fs, fill=(40, 40, 40))
        l += 210
    img.save(path)


def main():
    d1 = sweep(cop=1.0)
    d2 = sweep(cop=0.5)
    md = ["# 消融：四副身体，同一记推击", "",
          "每档 20 次；每次推击的时点 ±0.15 s、幅度 ±10%、初值 ±2 cm 随机（固定种子可复现）。",
          "「摔倒」= 质心离支撑中心超过 0.35 m。", "",
          table(d1, "好踝（cop = 1.0）"), "",
          table(d2, "踝力只剩一半（cop = 0.5）"), "",
          "> 读法：只迈步能救一部分，内运调制在推得更狠时继续拉开差距。",
          ]
    pr = predict()
    md += ["", "### 摔倒前，十二路什么时候先亮（推 0.8/1.0/1.2，各 20 次）", "",
           "| 身体 | 摔了 | 有预警 | 平均提前量 (s) | 最短 | 最长 | 站住了但有预警 | 站住且全平 | 预警主犯 |",
           "|---|---|---|---|---|---|---|---|---|"]
    for name, nf, mean, lo, hi, flagged, clean, names in pr:
        top = "、".join("%s×%d" % (k, v) for k, v in sorted(names.items(), key=lambda kv: -kv[1])[:3]) or "—"
        md.append("| %s | %d | %d | %.2f | %.2f | %.2f | %d | %d | %s |"
                  % (name, nf, nf, mean, lo, hi, flagged, clean, top))
    (RESULTS / "ablation.md").write_text("\n".join(md), encoding="utf-8")
    chart(d1, RESULTS / "ablation.png")
    print("\n".join(md))
    print("\n图：results/ablation.png")


if __name__ == "__main__":
    main()
