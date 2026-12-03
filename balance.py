# -*- coding: utf-8 -*-
"""LIPM 平衡：2D 线性倒立摆 + 支撑域 + 迈步

坐标：x 为前后方向（米），支撑中心为当前脚中心。
不是整机动力学，是最小平衡模型；用于验证「三易调度 + 五脏内运」能不能
在扰动下决定“站 / 迈 / 收”。
"""

import math
from dataclasses import dataclass


@dataclass
class BodyConfig:
    z0: float = 0.8          # 质心高度
    g: float = 9.81
    dt: float = 0.01
    foot_half: float = 0.10  # 脚掌前后半长（支撑域 ±）
    max_step: float = 0.30   # 单步最大
    fall_margin: float = 0.35
    mass: float = 60.0


class LIPM:
    def __init__(self, cfg=None):
        self.cfg = cfg or BodyConfig()
        self.omega = math.sqrt(self.cfg.g / self.cfg.z0)
        self.x = 0.0
        self.v = 0.0
        self.support = 0.0
        self.steps = 0
        self.fallen = False
        self.t = 0.0

    def capture(self):
        return self.x + self.v / self.omega

    def com_accel(self, p):
        return self.omega ** 2 * (self.x - p)

    def step(self, p):
        a = self.com_accel(p)
        self.v += a * self.cfg.dt
        self.x += self.v * self.cfg.dt
        self.t += self.cfg.dt
        if abs(self.x - self.support) > self.cfg.fall_margin:
            self.fallen = True

    def move_foot(self, target, max_step=None):
        max_step = self.cfg.max_step if max_step is None else max_step
        lo = self.support - max_step
        hi = self.support + max_step
        self.support = min(hi, max(lo, target))
        self.steps += 1


class BalanceController:
    def __init__(self, kp=4.0, kd=3.0):
        self.kp = kp
        self.kd = kd
        self.hold_until = -1.0

    def zmp(self, body, max_cop, t):
        if t < self.hold_until:
            p = body.support
        else:
            p = body.x + (self.kp * (body.x - body.support) + self.kd * body.v) / (body.omega ** 2)
        return max(body.support - max_cop, min(body.support + max_cop, p))

    def need_step(self, body, margin=0.9):
        return abs(body.capture() - body.support) > body.cfg.foot_half * margin
