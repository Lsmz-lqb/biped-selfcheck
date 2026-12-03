# -*- coding: utf-8 -*-
"""气动肌肉 + 关节（降阶模型，不是整机有限元）

- McKibben 肌肉：压力 → 收缩力；长度由关节角决定。
- 对抗成对：屈肌/伸肌各一根，压差产生力矩。
- 阀：一阶滞后 + 限幅；所以动作是连续、圆滑的，不是舵机的“跳变”。
- 关节：二阶动力学 + 被动弹簧 + 阻尼 + 重力偏置。

这是“气动执行层”的可跑模型：它不替代全身多体动力学，但压力、滞后、
肌肉力、关节角都在环里。
"""

import math
from dataclasses import dataclass


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


@dataclass
class MuscleConfig:
    L0: float = 0.26          # 静息长度 m
    r: float = 0.018          # 力臂 m
    area: float = 0.00035     # 有效面积 m^2
    max_strain: float = 0.28  # 最大收缩率
    tau: float = 0.09         # 阀/气容滞后 s
    p_max: float = 300000.0   # 0.3 MPa
    p0: float = 120000.0      # 基础压 0.12 MPa
    p_amp: float = 90000.0    # 压差幅度


class McKibben:
    def __init__(self, cfg=None):
        self.cfg = cfg or MuscleConfig()

    def force(self, p, length):
        strain = (self.cfg.L0 - length) / self.cfg.L0
        if strain <= 0:
            return 0.0
        s = min(strain, self.cfg.max_strain)
        return p * self.cfg.area * (1.0 - s / self.cfg.max_strain)


class PneumaticJoint:
    def __init__(self, cfg=None, inertia=0.02, damping=0.55,
                 stiffness=0.35, rest=0.0):
        self.cfg = cfg or MuscleConfig()
        self.muscle = McKibben(self.cfg)
        self.inertia = inertia
        self.damping = damping
        self.stiffness = stiffness
        self.rest = rest
        self.theta = rest
        self.omega = 0.0
        self.pf = self.cfg.p0
        self.pe = self.cfg.p0
        self.pf_cmd = self.cfg.p0
        self.pe_cmd = self.cfg.p0

    def command(self, u):
        u = clamp(u, -1.0, 1.0)
        self.pf_cmd = clamp(self.cfg.p0 + u * self.cfg.p_amp, 0.0, self.cfg.p_max)
        self.pe_cmd = clamp(self.cfg.p0 - u * self.cfg.p_amp, 0.0, self.cfg.p_max)

    def step(self, dt, tau_ext=0.0):
        # 阀 + 气容：一阶滞后
        self.pf += (self.pf_cmd - self.pf) * dt / self.cfg.tau
        self.pe += (self.pe_cmd - self.pe) * dt / self.cfg.tau
        # 长度随关节角变化：屈肌变短、伸肌变长
        lf = self.cfg.L0 - self.cfg.r * self.theta
        le = self.cfg.L0 + self.cfg.r * self.theta
        ff = self.muscle.force(self.pf, lf)
        fe = self.muscle.force(self.pe, le)
        tau = (ff - fe) * self.cfg.r
        tau += -self.stiffness * (self.theta - self.rest) - self.damping * self.omega + tau_ext
        alpha = tau / self.inertia
        self.omega += alpha * dt
        self.theta += self.omega * dt
