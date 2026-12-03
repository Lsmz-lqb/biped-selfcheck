# -*- coding: utf-8 -*-
"""闭环仿真：基线（不迈步） vs 三易调度（站/迈/收 + 五脏内运）

运行：python sim.py
输出：results/balance_baseline.csv、balance_sanyi.csv、balance_*.png、metrics.md
"""

import csv
import math
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def _cjk_font(size=14):
    """Windows 上找得到的中文字体；找不到就退回默认（中文会显示成方块）。"""
    for p in (r"C:\Windows\Fonts\msyh.ttc", r"C:\Windows\Fonts\msyh.ttf",
              r"C:\Windows\Fonts\simhei.ttf", r"C:\Windows\Fonts\simsun.ttc"):
        try:
            if Path(p).exists():
                return ImageFont.truetype(p, size)
        except Exception:
            pass
    return ImageFont.load_default()

from balance import LIPM, BalanceController
from sanyi_bridge import BodySupervisor
from meridian import MeridianHealth, ROUTES, LEVEL_NAME

ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
RESULTS.mkdir(exist_ok=True)
DT = 0.01


def run(policy="sanyi", T=10.0, push1=0.8, push2=0.4, pair_act="off", fatigue=0,
        workload=0, cop=1.0, t1=2.0, t2=7.0, seed=None, emotion=True):
    body = LIPM()
    ctrl = BalanceController()
    sup = BodySupervisor() if policy in ("sanyi", "no_emotion") else None
    mh = MeridianHealth()
    rows = []
    push1_done = push2_done = False
    if seed is not None:
        rng = random.Random(seed)
        body.x += rng.uniform(-0.02, 0.02)
        t1 += rng.uniform(-0.15, 0.15)
        push1 *= rng.uniform(0.90, 1.10)

    for i in range(int(T / body.cfg.dt)):
        t = body.t
        push_flag = 0.0
        if fatigue and i == 20:
            # 上来就带着一身累：先「操劳」几次，气机降、郁结起
            for _ in range(fatigue):
                if sup:
                    sup.feed_event("操劳，思虑")
        if workload and i > 0 and i % 150 == 0 and i // 150 <= workload:
            # 连轴转：每 1.5 s 来一阵操劳，郁结一层层压上去
            if sup:
                sup.feed_event("操劳，思虑")
        if not push1_done and t >= t1:
            body.v += push1
            push1_done = True
            push_flag = 1.0
            mh.on_push(t)
            if sup and emotion:
                sup.feed_event("害怕，惊慌，受惊吓")
        if not push2_done and t >= t2:
            body.v += push2
            push2_done = True
            push_flag = 1.0
            mh.on_push(t)
            if sup and emotion:
                sup.feed_event("操劳，思虑")

        if sup:
            env = sup.envelope(body, push_flag)
            ctrl.kp, ctrl.kd = env["kp"], env["kd"]
            max_cop = env["max_cop"]
            allow_step = env["allow_step"]
            max_step = env["max_step"]
            mode = env["mode"]
            gua = env["ben_gua"]
        else:
            env = None
            ctrl.kp, ctrl.kd = 6.0, 3.0
            max_cop = body.cfg.foot_half
            allow_step = False
            max_step = 0.0
            mode = "基线"
            gua = "-"

        # 消融：只迈步、不做内运调制（看清「会迈步」本身值多少）
        if policy == "step_only":
            ctrl.kp, ctrl.kd = 6.0, 3.0
            max_cop = body.cfg.foot_half * cop
            max_step = 0.30
            allow_step = abs(body.capture() - body.support) > 0.9 * body.cfg.foot_half
            mode = "只迈步"
            gua = "-"

        # 踝/髋没劲的身体：支撑域可用的力小，ZMP 更容易顶满（cop<1 模拟）
        if sup:
            max_cop *= cop
            env["max_cop"] = max_cop
        # 表里之后怎么办：这是这一次要试的三条路
        #   off    = 体检表只看不动
        #   shrink = 吃力就收着走（步子收、迈步门槛抬）
        #   hold   = 断了一对就先站住，等稳
        margin = 0.9
        if sup and pair_act != "off":
            if mh.tense:
                ctrl.kd *= 1.05
                margin = 1.0
            if mh.broken:
                ctrl.kd *= 1.10
                margin = 1.1
            if pair_act == "shrink":
                if mh.tense:
                    max_step *= 0.90
                if mh.broken:
                    max_step *= 0.85
            if pair_act == "hold" and mh.broken:
                allow_step = False

        if allow_step and ctrl.need_step(body, margin):
            prev_support = body.support
            need = abs(body.capture() - prev_support)
            body.move_foot(body.capture(), max_step)
            ctrl.hold_until = t + 0.6
            mh.on_step(t, prev_support, body.support, max_step, need)

        p = ctrl.zmp(body, max_cop, t)
        body.step(p)

        if sup and i > 0 and i % 100 == 0:
            sup.rest(1)

        internal = sup.internal() if sup else {"total_qi": 250.0, "total_stag": 0.0,
                                               "qi": {}, "stagnation": {}}
        grades = mh.update(body, env, p, internal)
        worst = max(grades.values())
        rows.append({
            "t": round(t, 3),
            "x": round(body.x, 5),
            "v": round(body.v, 5),
            "p": round(p, 5),
            "support": round(body.support, 5),
            "steps": body.steps,
            "mode": mode,
            "gua": gua,
            "qi": round(internal["total_qi"], 3),
            "stag": round(internal["total_stag"], 3),
            "fallen": body.fallen,
            "worst": worst,
        })

        if body.fallen:
            break

    return rows, mh


def metrics(rows):
    max_dev = max(abs(r["x"] - r["support"]) for r in rows)
    fall = next((r["t"] for r in rows if r["fallen"]), None)
    late = [r for r in rows if r["t"] > 7.0]
    rec = None
    if late and not any(r["fallen"] for r in late):
        last_bad = max((r["t"] for r in late if abs(r["x"] - r["support"]) > 0.02), default=None)
        rec = last_bad
    return {
        "max_dev": round(max_dev, 3),
        "fall_t": fall,
        "recovery_t": rec,
        "steps": rows[-1]["steps"],
        "min_qi": round(min(r["qi"] for r in rows), 1),
        "max_stag": round(max(r["stag"] for r in rows), 1),
        "final_qi": rows[-1]["qi"],
        "final_stag": rows[-1]["stag"],
    }


def _sx(t, T, W=1200):
    return 80 + (W - 140) * t / max(T, 1e-6)


def _sy(y, lo, hi, top, height):
    return top + height - (y - lo) / max(hi - lo, 1e-6) * height


def plot(rows, path, title, T=10.0):
    W, H = 1200, 820
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)

    d.text((80, 18), title, fill="black")
    # panel 1: CoM / support / ZMP
    top1, h1 = 50, 320
    lo1, hi1 = -0.45, 0.45
    d.rectangle([80, top1, W - 60, top1 + h1], outline=(120, 120, 120))
    for k in range(5):
        y = lo1 + (hi1 - lo1) * k / 4
        yy = _sy(y, lo1, hi1, top1, h1)
        d.line([80, yy, W - 60, yy], fill=(235, 235, 235))
        d.text((40, yy - 6), "%+.2f" % y, fill=(90, 90, 90))
    d.text((84, top1 + 4), "CoM x / support / ZMP (m)", fill=(0, 0, 0))

    def line(key, color, width=2):
        pts = []
        for r in rows:
            pts.append((_sx(r["t"], T), _sy(r[key], lo1, hi1, top1, h1)))
        if len(pts) > 1:
            d.line(pts, fill=color, width=width)

    line("x", (30, 90, 200), 2)
    line("support", (30, 150, 60), 2)
    line("p", (220, 130, 20), 1)

    # push markers
    for px in (2.0, 7.0):
        if px > T:
            continue
        xx = _sx(px, T)
        d.line([xx, top1, xx, top1 + h1], fill=(200, 40, 40), width=1)
        d.text((xx + 3, top1 + 6), "push", fill=(200, 40, 40))

    # legend
    d.text((W - 330, top1 + 8), "blue CoM   green support   orange ZMP", fill=(60, 60, 60))

    # panel 2: total qi / stagnation
    top2, h2 = 430, 300
    lo2, hi2 = 0, 300
    d.rectangle([80, top2, W - 60, top2 + h2], outline=(120, 120, 120))
    for k in range(4):
        y = lo2 + (hi2 - lo2) * k / 3
        yy = _sy(y, lo2, hi2, top2, h2)
        d.line([80, yy, W - 60, yy], fill=(235, 235, 235))
        d.text((40, yy - 6), "%d" % y, fill=(90, 90, 90))
    d.text((84, top2 + 4), "total qi (red) / stagnation (purple)", fill=(0, 0, 0))

    def line2(key, color, width=2):
        pts = []
        for r in rows:
            pts.append((_sx(r["t"], T), _sy(r[key], lo2, hi2, top2, h2)))
        if len(pts) > 1:
            d.line(pts, fill=color, width=width)

    line2("qi", (200, 50, 50), 2)
    line2("stag", (130, 60, 180), 2)

    # x labels
    for s in range(0, int(T) + 1):
        xx = _sx(s, T)
        d.text((xx - 4, top2 + h2 + 6), "%ds" % s, fill=(90, 90, 90))

    img.save(path)


def write_csv(rows, path):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def plot_meridian(mh, path, title, T):
    """十二路病位随时间变化：一行一经，末行是表里（断开的对数）。"""
    W = 1200
    left, top, row_h = 110, 44, 24
    nrow = len(ROUTES) + 1
    H = top + row_h * nrow + 40
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    f = _cjk_font(14)
    d.text((left, 14), title, fill="black", font=f)

    colors = [(235, 245, 235), (255, 240, 170), (255, 200, 130),
              (235, 120, 100), (140, 25, 25)]
    n = max(len(mh.history), 1)
    x0, x1 = left, W - 30

    def paint(ri, label, values):
        yy = top + ri * row_h
        d.text((10, yy + 5), label, fill=(60, 60, 60), font=f)
        for ci, gv in enumerate(values):
            xa = x0 + (x1 - x0) * ci / n
            xb = x0 + (x1 - x0) * (ci + 1) / n
            d.rectangle([xa, yy, xb, yy + row_h - 2], fill=colors[min(int(gv), 4)])

    for ri, r in enumerate(ROUTES):
        paint(ri, "%s %s" % (r.organ, r.func), [g.get(r.key, 0) for g in mh.history])
    # 末行：表里断开的对数（0 对 = 绿，四对以上 = 深红）
    paint(len(ROUTES), "表里 断开的对",
          [min(4, g.get("pair", 0)) for g in mh.history])
    for s in range(0, int(T) + 1):
        xx = x0 + (x1 - x0) * (s / DT) / n if n else x0
        d.text((xx - 4, top + row_h * nrow + 6), "%ds" % s, fill=(90, 90, 90), font=f)
    d.text((x1 - 300, 14),
           "绿 平 / 黄 络 / 橙 经 / 红 腑 / 深红 脏", fill=(90, 90, 90), font=f)
    img.save(path)


def main():
    base, mh_b = run("baseline")
    sanyi, mh_s = run("sanyi")
    write_csv(base, RESULTS / "balance_baseline.csv")
    write_csv(sanyi, RESULTS / "balance_sanyi.csv")
    plot(base, RESULTS / "balance_baseline.png", "Baseline: no step (fall)", T=base[-1]["t"])
    plot(sanyi, RESULTS / "balance_sanyi.png", "Sanyi: step + internal modulation", T=10.0)
    plot_meridian(mh_b, RESULTS / "meridian_baseline.png",
                  "十二路：基线（不迈步）", T=base[-1]["t"])
    plot_meridian(mh_s, RESULTS / "meridian_sanyi.png",
                  "十二路：三易（站/迈/收）", T=10.0)

    mb = metrics(base)
    ms = metrics(sanyi)

    # 表里断了以后怎么办：同一具身体，三条路
    def ab(cop):
        out = {}
        for mode in ("off", "shrink", "hold"):
            rows_, mh_ = run("sanyi", push1=0.8, push2=0.4, cop=cop, pair_act=mode)
            out[mode] = (metrics(rows_), rows_, mh_)
        return out

    AB_N = ab(1.0)      # 好踝
    AB_W = ab(0.20)     # 踝只剩两成力（带病）

    def brk(mh):
        return max((g.get("pair", 0) for g in mh.history), default=0)

    def cell(m):
        return (m["fall_t"] if m["fall_t"] else "未摔", m["steps"], m["max_dev"])

    lines = [
        "# 平衡仿真结果",
        "",
        "| 指标 | 基线（不迈步） | 三易（站/迈/收 + 五脏） |",
        "|---|---|---|",
        "| 最大偏离 (m) | %.3f | %.3f |" % (mb["max_dev"], ms["max_dev"]),
        "| 摔倒时刻 (s) | %s | %s |" % (mb["fall_t"], ms["fall_t"] if ms["fall_t"] else "未摔"),
        "| 最晚恢复 (s) | %s | %s |" % (mb["recovery_t"], ms["recovery_t"]),
        "| 步数 | %d | %d |" % (mb["steps"], ms["steps"]),
        "| 最低总气机 | %.1f | %.1f |" % (mb["min_qi"], ms["min_qi"]),
        "| 最高郁结 | %.1f | %.1f |" % (mb["max_stag"], ms["max_stag"]),
        "",
        "> 基线：PD 站住，不迈步；2s 推 0.8 m/s 后摔。",
        "> 三易：2s 推后取象、迈步、守住；7s 再推 0.4 m/s，同时叠加“思虑”内运，仍站住。",
        "",
        "## 十二路自检（这一层是这次新加的）",
        "",
        "| 路 | 基线最差 | 三易最差 |",
        "|---|---|---|",
    ]
    for r in ROUTES:
        lines.append("| %s（%s） | %s | %s |" % (
            r.organ, r.func,
            LEVEL_NAME[mh_b.worst[r.key]], LEVEL_NAME[mh_s.worst[r.key]]))
    lines += [
        "",
        "基线：%s" % mh_b.worst_text(),
        "",
        "三易：%s" % mh_s.worst_text(),
        "",
        "> 读法：十二路各认一个功能量；0 平 / 1 络 / 2 经 / 3 腑 / 4 脏。",
        "> 基线不是输在“没劲”，是输在**胆（不启动）**——它根本没迈第一步。",
        "",
        "## 表里六对（这一层也是新加的）",
        "",
        "成对的经互为用：一经到腑以上，配对的那一经跟着受牵连（肝病了胆先不决断）。",
        "两路都到「经」= 这一对在吃力；两路都到「腑」= 这一对的闭环断了。",
        "",
        "断了以后怎么办，试了三条路：照旧、收着走、先站住。",
        "",
        "| 好踝（cop=1.0） | 照旧 | 收着走 | 先站住 |",
        "|---|---|---|---|",
        "| 摔倒 | %s | %s | %s |" % (cell(AB_N["off"][0])[0], cell(AB_N["shrink"][0])[0], cell(AB_N["hold"][0])[0]),
        "| 步数 | %d | %d | %d |" % (cell(AB_N["off"][0])[1], cell(AB_N["shrink"][0])[1], cell(AB_N["hold"][0])[1]),
        "| 最大偏离 (m) | %.3f | %.3f | %.3f |" % (cell(AB_N["off"][0])[2], cell(AB_N["shrink"][0])[2], cell(AB_N["hold"][0])[2]),
        "| 断开对数 | %d | %d | %d |" % (brk(AB_N["off"][2]), brk(AB_N["shrink"][2]), brk(AB_N["hold"][2])),
        "",
        "| 弱踝（cop=0.20） | 照旧 | 收着走 | 先站住 |",
        "|---|---|---|---|",
        "| 摔倒 | %s | %s | %s |" % (cell(AB_W["off"][0])[0], cell(AB_W["shrink"][0])[0], cell(AB_W["hold"][0])[0]),
        "| 步数 | %d | %d | %d |" % (cell(AB_W["off"][0])[1], cell(AB_W["shrink"][0])[1], cell(AB_W["hold"][0])[1]),
        "| 最大偏离 (m) | %.3f | %.3f | %.3f |" % (cell(AB_W["off"][0])[2], cell(AB_W["shrink"][0])[2], cell(AB_W["hold"][0])[2]),
        "| 断开对数 | %d | %d | %d |" % (brk(AB_W["off"][2]), brk(AB_W["shrink"][2]), brk(AB_W["hold"][2])),
        "",
        "> 结论先看第一行就够：**好踝时三条路都一样站住；踝只剩两成力时，「先站住」摔了，"
        "「照旧走」站住了。** 伤了就龟缩是错的——踝扛不住的时候，正要靠迈步把力卸出去。",
    ]
    (RESULTS / "metrics.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))
    print("\n--- 十二路明细（基线）---")
    print(mh_b.table_md())
    print("\n--- 十二路明细（三易）---")
    print(mh_s.table_md())
    print("\n--- 表里传递（基线，前 12 条）---")
    for t, a, b, g in mh_b.transfer_log[:12]:
        print("  %.2fs  %s → %s  升到 %s" % (t, a, b, LEVEL_NAME[g]))
    print("\n图：results/meridian_baseline.png, results/meridian_sanyi.png")


if __name__ == "__main__":
    main()
