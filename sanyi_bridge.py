# -*- coding: utf-8 -*-
"""三易 × 五脏：桥

- 身体传感器 → 九维 → 三易 -> 一卦一策 -> 平衡包络（站/迈/收、步长、ZMP 限）
- 五脏气机/郁结/左右偏向 -> 内运调制（增益、阻尼、步长、速度）
"""

from kernel_adapter import WuZangPipeline

try:
    from sanyi import SanyiKernel
except ImportError:  # 没装 sanyi-scheduler 时，回退到同仓库路径
    import pathlib
    import sys

    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[2] / "sanyi-scheduler"))
    from sanyi import SanyiKernel


class BodySupervisor:
    def __init__(self):
        self.kernel = SanyiKernel()
        self.pipe = WuZangPipeline()
        self.last = None

    # ---------- 身体 -> 九维 ----------
    def body_six(self, body, push_flag=0.0):
        """六维是判断值，不是实测；只用来取象。"""
        x = body.x - body.support
        v = body.v
        base = 70.0 if abs(x) < body.cfg.foot_half else 40.0
        cap = max(0.0, 70.0 - 50.0 * abs(x) / max(body.cfg.foot_half, 1e-6))
        dist = min(100.0, 100.0 * abs(v) / 1.2 + 50.0 * push_flag)
        limit = min(100.0, 100.0 * abs(x) / max(body.cfg.foot_half, 1e-6))
        reserve = 60.0
        block = min(100.0, 50.0 + 30.0 * self.pipe.kernel.total_stagnation() / 200.0)
        return [base, cap, dist, limit, reserve, block]

    def body_yuan(self):
        return [70.0, 60.0, 50.0]

    # ---------- 三易 + 五脏 -> 包络 ----------
    def envelope(self, body, push_flag=0.0):
        six = self.body_six(body, push_flag)
        yuan = self.body_yuan()
        r = self.kernel.decide(six, yuan)
        self.last = r

        vitality = min(1.2, self.pipe.kernel.total_qi() / 250.0)
        stag = min(1.0, self.pipe.kernel.total_stagnation() / 200.0)
        dom = self.pipe.kernel.dominant()

        kp = 4.0 * (0.7 + 0.5 * vitality - 0.2 * stag)
        kd = 3.0 * (0.8 + 0.7 * stag + (0.4 if dom == "shen" else 0.0))
        kp = max(1.5, min(6.0, kp))
        kd = max(2.0, min(6.0, kd))

        max_step = 0.30 * (0.7 + 0.5 * vitality - 0.3 * stag)
        max_step = max(0.12, min(0.32, max_step))
        max_cop = max(0.06, min(0.10, 0.10 - 0.04 * r.conserv_final))

        trait = r.trait
        if r.risk_override or trait == "阻":
            mode = "避险"
        elif trait == "藏":
            mode = "守"
        elif trait == "待":
            mode = "待"
        elif trait == "渐":
            mode = "渐"
        elif trait == "稳":
            mode = "稳"
        elif trait == "盛":
            mode = "盛"
        else:
            mode = "通"

        # 平时按卦决定让不让迈；要摔的时候，安全优先，允许应急步
        allow_step = trait in ("渐", "稳", "盛", "通") or r.risk_override
        emergency = abs(body.capture() - body.support) > body.cfg.foot_half * 1.2
        allow_step = allow_step or emergency
        if mode in ("守", "待") and not emergency:
            allow_step = False

        return {
            "six": six,
            "yuan": yuan,
            "ben_gua": r.ben_gua,
            "yuan_gua": r.yuan_gua,
            "trait": trait,
            "mode": mode,
            "kp": kp,
            "kd": kd,
            "max_step": max_step,
            "max_cop": max_cop,
            "allow_step": allow_step,
            "vitality": vitality,
            "stag": stag,
            "dominant": dom,
            "strategy": r.base_strategy,
            "note": r.modify_note,
        }

    # ---------- 内运：事件 / 静养 ----------
    def feed_event(self, text):
        return self.pipe.feed_text(text)

    def rest(self, seconds=1):
        self.pipe.rest(seconds)

    def internal(self):
        k = self.pipe.kernel
        return {
            "qi": k.qi(),
            "stagnation": k.stagnation(),
            "total_qi": k.total_qi(),
            "total_stag": k.total_stagnation(),
            "dominant": k.dominant_emotion(),
            "bias": k.left_right_bias(),
        }
