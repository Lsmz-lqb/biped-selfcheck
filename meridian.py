# -*- coding: utf-8 -*-
"""十二经 → 十二子系统：这具身体的「十二路自检」

每一路只认一个功能量、一条判据，五档：0 平 / 1 络 / 2 经 / 3 腑 / 4 脏。

判据不是从书上抄的，是从「正常站立」跑出来的带，再往两头放宽；
改带子只改这里，别去改 sim。

用法（sim.py 已经接好）：
    mh = MeridianHealth()
    mh.on_push(t)                       # 受扰
    mh.on_step(t, prev, new, max_step)  # 迈步
    mh.update(body, env, p, internal)   # 每 tick
    mh.summary()                        # 十二路现状
    mh.table_md()                       # 表格
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass, field
from typing import Optional

# 正常站立时，脚掌前后半长（与 balance.BodyConfig.foot_half 同步）
FH = 0.10
DT = 0.01


def grade_high(v, cuts):
    """越高越坏。cuts: [(上限, 级别), ...] 从小到大。"""
    lvl = 0
    for lim, l in cuts:
        if v > lim:
            lvl = l
    return lvl


def grade_low(v, cuts):
    """越低越坏。cuts: [(下限, 级别), ...] 从大到小。"""
    lvl = 0
    for lim, l in cuts:
        if v < lim:
            lvl = l
    return lvl


LEVEL_NAME = {0: "平", 1: "络", 2: "经", 3: "腑", 4: "脏"}

# 表里六对：互为用 —— 一经病，配对的另一经先受牵连（不是「顶上」，是同一条线上一起坏）
PAIRS = [
    ("fei", "dachang"),      # 肺 ↔ 大肠
    ("xin", "xiaochang"),    # 心 ↔ 小肠
    ("pi", "wei"),           # 脾 ↔ 胃
    ("gan", "dan"),          # 肝 ↔ 胆
    ("shen", "pangguang"),   # 肾 ↔ 膀胱
    ("xinbao", "sanjiao"),   # 心包 ↔ 三焦
]


@dataclass
class Route:
    key: str
    organ: str      # 经名
    func: str       # 功能量
    unit: str
    note: str       # 这一路病了会怎样


ROUTES = [
    Route("fei",   "肺",     "支撑域内位置",   "×脚长", "站不站得住：重心离支撑中心还差多少"),
    Route("dachang","大肠",  "回中时间",       "s",     "回不回得来：受扰后多久回到半脚长以内"),
    Route("wei",   "胃",     "摄入峰值",       "m/s",   "吃了多大冲击：这一轮受扰的峰值速度"),
    Route("pi",    "脾",     "步长利用率",     "×max",  "分不分配：该迈的步迈没迈出去"),
    Route("xin",   "心",     "控制占用",       "×cop",  "主泵顶没顶满：ZMP 用到支撑域的几成"),
    Route("xiaochang","小肠","扰动后峰值偏离", "×脚长", "分不分得开：受扰一秒内的最大偏离"),
    Route("pangguang","膀胱","郁结累积",       "0-100", "堵不堵：内运攒下的郁结还剩多少没化"),
    Route("shen",  "肾",     "总气机",         "0-250", "底仓够不够：五脏气机总量"),
    Route("xinbao","心包",   "饱和率",         "比例",  "保护层多忙：ZMP 顶满的时间占比"),
    Route("sanjiao","三焦",  "落点差",         "×脚长", "供不供得上：下一步该落的地方离支撑多远"),
    Route("dan",   "胆",     "首步延迟",       "s",     "启不启动：受扰后多久迈出第一步"),
    Route("gan",   "肝",     "加速度峰值",     "m/s^2", "限不限得住：这一轮最大的质心加速度"),
]

KEY2ROUTE = {r.key: r for r in ROUTES}


class MeridianHealth:
    """十二路状态。只读身体量，不改控制；判断在 sanyi，执行在 balance。"""

    def __init__(self, dt: float = DT):
        self.dt = dt
        self.t = 0.0
        self.history: list[dict[str, int]] = []

        # 受扰窗口
        self.push_t: Optional[float] = None
        self.pending = False
        self.recovered = False
        self.dev_t: Optional[float] = None
        self.recov_t: Optional[float] = None
        self.low_run = 0
        self.first_step: Optional[float] = None
        self.step_util: Optional[float] = None
        self.peak_v = 0.0
        self.peak_a = 0.0
        self.peak_r = 0.0

        # 心：饱和率的窗口（1 秒）
        self.sat = deque(maxlen=max(1, int(1.0 / dt)))
        # 三易的参考（只用于报告，不用来决策）
        self.last_env: Optional[dict] = None

        self.worst = {r.key: 0 for r in ROUTES}
        self.first_bad = {r.key: None for r in ROUTES}
        self.worst_val = {r.key: None for r in ROUTES}
        self.last_val = {r.key: None for r in ROUTES}
        self.broken = 0
        self.tense = 0
        self.transfer_log: list[tuple[float, str, str, int]] = []
        self._prev_grades: dict[str, int] = {}

        # 迈步后的支撑带：新旧两只脚都在地上，
        # 这 0.5 s 内重心落在两脚之间算「还在支撑面里」，不判肺病。
        self.zone: Optional[tuple[float, float]] = None
        self.zone_until = -1.0

    # ---------- 事件 ----------
    def on_push(self, t: float):
        self.push_t = t
        self.pending = True
        self.recovered = False
        self.dev_t = None
        self.recov_t = None
        self.low_run = 0
        self.first_step = None
        self.step_util = None
        self.peak_v = 0.0
        self.peak_a = 0.0
        self.peak_r = 0.0

    def on_step(self, t: float, prev: float, new: float, max_step: float, need: float):
        if self.first_step is None and self.push_t is not None:
            self.first_step = t - self.push_t
        self.zone = (min(prev, new), max(prev, new))
        self.zone_until = t + 0.5
        # 步长利用率：迈出去的 / 本该迈的（need 为迈之前 capture 与支撑的距离）
        if need > 1e-6:
            self.step_util = min(1.0, abs(new - prev) / need)
        else:
            self.step_util = 1.0

    # ---------- 每 tick ----------
    def update(self, body, env, p, internal):
        self.t = getattr(body, "t", self.t + self.dt)
        fh = getattr(body.cfg, "foot_half", FH)
        x = body.x
        if self.zone is not None and self.t <= self.zone_until:
            lo, hi = self.zone
            e = (x - lo) if x < lo else (x - hi if x > hi else 0.0)
        else:
            e = x - body.support
        r_e = abs(e) / fh
        v = body.v
        capture = body.capture()
        if self.zone is not None and self.t <= self.zone_until:
            lo, hi = self.zone
            dc = (capture - lo) if capture < lo else (capture - hi if capture > hi else 0.0)
        else:
            dc = capture - body.support
        r_cap = abs(dc) / fh
        max_cop = env["max_cop"] if env else fh
        sat = 1.0 if abs(p - body.support) >= max_cop - 1e-9 else 0.0
        a = body.omega ** 2 * (body.x - p)

        self.sat.append(sat)
        sat_rate = sum(self.sat) / len(self.sat)

        # 受扰窗口：峰值量只在 5 s 内统计
        if self.pending and self.push_t is not None and self.t - self.push_t > 5.0:
            self.pending = False
        # 回中：先真被推离（超过半脚长），再连续 0.12 s 回到带内才算回来
        if r_e > 0.5:
            self.low_run = 0
            if self.dev_t is None and self.push_t is not None:
                self.dev_t = self.t
        elif self.dev_t is not None and self.recov_t is None:
            self.low_run += 1
            if self.low_run >= 12:
                self.recov_t = self.t - self.dev_t
        self.peak_v = max(self.peak_v, abs(v))
        self.peak_a = max(self.peak_a, abs(a))
        self.peak_r = max(self.peak_r, r_e)

        qi = internal.get("total_qi", 250.0) if internal else 250.0
        stag = internal.get("total_stag", 0.0) if internal else 0.0

        # 回中时间：从「真被推离」算起，到回到半脚长以内
        if self.dev_t is not None and self.recov_t is not None:
            dachang = self.recov_t
        elif self.dev_t is not None:
            dachang = self.t - self.dev_t
        else:
            dachang = None

        vals = {
            "fei": r_e,
            "dachang": dachang,
            "fallen": bool(getattr(body, "fallen", False)),
            "wei": self.peak_v,
            "pi": self.step_util,
            "xin": abs(p - body.support) / max(max_cop, 1e-9),
            "xiaochang": self.peak_r,
            "pangguang": stag,
            "shen": qi,
            "xinbao": sat_rate,
            "sanjiao": r_cap,
            "dan": self.first_step,
            "gan": self.peak_a,
        }
        grades = self._grade(vals, has_push=self.push_t is not None)
        grades, tense, broken = self._transfer(grades)
        self.tense = tense
        self.broken = broken
        self.history.append(dict(grades, pair=broken, tense=tense))
        self.last_env = env
        self.last_val = vals

        for k, g in grades.items():
            if g > self.worst[k]:
                self.worst[k] = g
                self.worst_val[k] = vals[k]
                self.first_bad[k] = round(self.t, 2)
        return grades

    def _transfer(self, g):
        """表里：一经到腑以上，配对的那一经跟着上一档（受牵连）。

        人的身体不是「另一路顶上去救」，是同一条线上一起坏：
        肝病了，胆先不决断；肺病了，大肠先不通。

        返回（判级, 紧张的对数, 断开的对数）：
        - 两路都到「经」= 这一对在吃力，身体要收着走；
        - 两路都到「腑」= 这一对闭环断了。
        """
        raw = dict(g)
        caused = {}
        for a, b in PAIRS:
            ra, rb = raw[a], raw[b]
            if ra >= 3 and g[b] < ra - 1:
                g[b] = ra - 1
                caused[b] = a
            if rb >= 3 and g[a] < rb - 1:
                g[a] = rb - 1
                caused[a] = b
        # 只在「这一路真的比上一帧更重」时记一笔，否则每 10ms 刷一条
        for k, src in caused.items():
            if g[k] > self._prev_grades.get(k, 0):
                self.transfer_log.append((round(self.t, 2), src, k, g[k]))
        self._prev_grades = dict(g)
        tense = sum(1 for a, b in PAIRS if g[a] >= 2 and g[b] >= 2)
        broken = sum(1 for a, b in PAIRS if g[a] >= 3 and g[b] >= 3)
        return g, tense, broken

    def _grade(self, vals, has_push: bool) -> dict[str, int]:
        g = {}
        g["fei"] = grade_high(vals["fei"], [(0.6, 1), (1.0, 2), (1.5, 3), (2.5, 4)])
        # 回中：被推离了却没回来（尤其已经摔了）= 脏
        if vals["dachang"] is None:
            g["dachang"] = 0
        elif vals.get("fallen") and self.recov_t is None:
            g["dachang"] = 4
        else:
            g["dachang"] = grade_high(vals["dachang"], [(0.5, 1), (1.2, 2), (2.5, 3), (5.0, 4)])
        g["wei"] = grade_high(vals["wei"], [(0.6, 1), (1.0, 2), (1.5, 3), (2.5, 4)])
        # 步长利用率：没迈过步不判；迈了但用得少 = 分配不足
        if vals["pi"] is None:
            g["pi"] = 0
        elif vals["pi"] < 0.2:
            g["pi"] = 2
        elif vals["pi"] < 0.4:
            g["pi"] = 1
        else:
            g["pi"] = 0
        g["xin"] = grade_high(vals["xin"], [(0.8, 1), (0.95, 2), (1.0, 3)])
        g["xiaochang"] = grade_high(vals["xiaochang"], [(0.8, 1), (1.2, 2), (2.0, 3), (3.0, 4)])
        g["pangguang"] = grade_high(vals["pangguang"], [(40, 1), (80, 2), (120, 3), (160, 4)])
        g["shen"] = grade_low(vals["shen"], [(240, 1), (200, 2), (150, 3), (100, 4)])
        g["xinbao"] = grade_high(vals["xinbao"], [(0.1, 1), (0.25, 2), (0.5, 3), (0.8, 4)])
        g["sanjiao"] = grade_high(vals["sanjiao"], [(1.5, 1), (3.0, 2), (5.0, 3), (8.0, 4)])
        # 胆：受扰后没迈步 = 没启动
        if vals["dan"] is None:
            g["dan"] = 4 if (has_push and self.first_step is None) else 0
        else:
            g["dan"] = grade_high(vals["dan"], [(0.2, 1), (0.5, 2), (1.0, 3), (2.0, 4)])
        g["gan"] = grade_high(vals["gan"], [(1.5, 1), (3.0, 2), (5.0, 3), (8.0, 4)])
        return g

    # ---------- 报告 ----------
    def summary(self) -> list[dict]:
        rows = []
        for r in ROUTES:
            rows.append({
                "经": r.organ,
                "功能量": r.func,
                "单位": r.unit,
                "当前": self.last_val.get(r.key),
                "最差": self.worst[r.key],
                "最差值": self.worst_val[r.key],
                "首次入病(s)": self.first_bad[r.key],
                "这句话": r.note,
            })
        return rows

    def table_md(self) -> str:
        lines = [
            "| 经 | 功能量 | 单位 | 最差 | 首次入病 | 这一路病了会怎样 |",
            "|---|---|---|---|---|---|",
        ]
        for row in self.summary():
            w = LEVEL_NAME.get(row["最差"], "?")
            fb = row["首次入病(s)"]
            val = row["最差值"]
            cur = "—" if val is None else ("%.3f" % val)
            lines.append("| %s | %s | %s | %s(%s) | %s | %s |" % (
                row["经"], row["功能量"], row["单位"], w, cur,
                "—" if fb is None else "%.2f" % fb, row["这句话"]))
        return "\n".join(lines)

    def worst_text(self) -> str:
        bad = [(k, g) for k, g in self.worst.items() if g > 0]
        bad.sort(key=lambda kv: -kv[1])
        if not bad:
            return "十二路全平"
        return "，".join("%s%s" % (KEY2ROUTE[k].organ, LEVEL_NAME[g]) for k, g in bad)
