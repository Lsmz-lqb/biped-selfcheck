# -*- coding: utf-8 -*-
"""
sanyi_kernel.py
三义易控系统 · 纯计算内核

对应三义：
- 不易：阴阳消长、知止守中的规则恒定，写死在本内核与卦策库中。
- 变易：每轮采样六维（本卦）与三维大势（元卦），凝成当下唯一之象。
- 简易：一象一主策，元卦只做尺度修正，不并行多策。

本内核无打印、无延时、无外部 IO，可被其他模型、主控或仿真程序直接调用。
指标约定：所有输入归一化到 0~100。
"""

from dataclasses import dataclass, field
from typing import List, Optional, Dict

from sanyi_policy import (
    BASE_POLICY, YUAN_MODIFIER, HIGH_RISK_GUAS,
    GUA_UNKNOWN, YUAN_UNKNOWN,
    VALVE_MIN, VALVE_MAX,
)

# 六爻指标名（自下而上）
YAO_NAMES = ["初爻·基底存量", "二爻·承载余量", "三爻·外部扰动",
             "四爻·上限占用", "五爻·备用储备", "上爻·阻滞程度"]
# 元卦三爻名（自下而上）
YUAN_NAMES = ["元初·长期储备", "元二·阶段活跃", "元三·外部环境"]


VERSION = "1.1.0"

@dataclass
class KernelConfig:
    """阈值可现场校准；阴阳消长的公理规则不在此改动。"""
    yao_thresholds: List[float] = field(default_factory=lambda: [40, 35, 50, 80, 30, 50])
    yuan_thresholds: List[float] = field(default_factory=lambda: [40, 50, 50])
    # 防抖滞回：已判阳要跌破 thr-hyst 才回落，已判阴要涨过 thr+hyst 才升阳。
    # 0 表示关闭（一期兼容）。真机上阈值附近的抖动会让卦来回跳，建议 3~5。
    hysteresis: float = 0.0
    # 缺测策略：None 不补零，记为"未采"，整卦降级为"未知/待"。
    # "缺一维就待" 是保守默认；置 False 则允许用其余维成卦（并在 audit 里标 missing）。
    strict_missing: bool = True
    # 指标量纲：输入必须是 0~100；越界会被夹住并计数（audit.out_of_range）
    metric_min: float = 0.0
    metric_max: float = 100.0


@dataclass
class CtrlResult:
    ben_gua: str
    yuan_gua: str
    yao_bits: List[int]
    yuan_bits: List[int]
    base_valve: int
    base_solenoid: int
    base_conserv: float
    base_strategy: str
    valve_final: int
    conserv_final: float
    modify_note: str
    risk_override: bool
    trait: str
    # ---- 1.1 新增：可审计、可解释 ----
    pending: bool = False               # 缺测 → 不下判，等一次
    missing: List[int] = field(default_factory=list)   # 未采维度的下标
    audit: Dict = field(default_factory=dict)          # 输入/阈值/版本/越界/时间戳


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _judge(value, threshold: float, hyst: float = 0.0, prev=None) -> Optional[int]:
    """高于阈值记阳(1)，低于记阴(0)；缺测(None)返回 None；带滞回防抖。

    prev 是上一轮该爻的判定（None 表示首轮）。
    """
    if value is None:
        return None
    if prev is None:
        return 1 if value >= threshold else 0
    if prev == 1:
        return 1 if value >= threshold - hyst else 0
    return 1 if value >= threshold + hyst else 0


def _encode_bits(bits: List[Optional[int]]) -> Optional[int]:
    """有未采维度就返回 None（不成卦）。"""
    code = 0
    for i, b in enumerate(bits):
        if b is None:
            return None
        code |= (b << i)
    return code


# 六十四卦编码（六爻自下而上，阳=1；初爻低位，上爻高位）
# 2026-11-17 复原：按文王卦画（也是原书文王金钱课的六枚铜钱图）改正。
# 渐 = 0b110100（52）、小过 = 0b001100（12）、益 = 0b110001（49）、坎 = 0b010010（18）。
# 一期曾把渐/小过写成 49/18，是错的；现已改回。64 个码占满 0..63。
_BEN_GUA_CODE = {
    "乾": 0b111111,
    "坤": 0b000000,
    "屯": 0b010001,
    "蒙": 0b100010,
    "需": 0b010111,
    "讼": 0b111010,
    "师": 0b000010,
    "比": 0b010000,
    "小畜": 0b110111,
    "履": 0b111011,
    "泰": 0b000111,
    "否": 0b111000,
    "同人": 0b111101,
    "大有": 0b101111,
    "谦": 0b000100,
    "豫": 0b001000,
    "随": 0b011001,
    "蛊": 0b100110,
    "临": 0b000011,
    "观": 0b110000,
    "噬嗑": 0b101001,
    "贲": 0b100101,
    "剥": 0b100000,
    "复": 0b000001,
    "无妄": 0b111001,
    "大畜": 0b100111,
    "颐": 0b100001,
    "大过": 0b011110,
    "坎": 0b010010,
    "离": 0b101101,
    "咸": 0b011100,
    "恒": 0b001110,
    "遁": 0b111100,
    "大壮": 0b001111,
    "晋": 0b101000,
    "明夷": 0b000101,
    "家人": 0b110101,
    "睽": 0b101011,
    "蹇": 0b010100,
    "解": 0b001010,
    "损": 0b100011,
    "益": 0b110001,
    "夬": 0b011111,
    "姤": 0b111110,
    "萃": 0b011000,
    "升": 0b000110,
    "困": 0b011010,
    "井": 0b010110,
    "革": 0b011101,
    "鼎": 0b101110,
    "震": 0b001001,
    "艮": 0b100100,
    "渐": 0b110100,
    "归妹": 0b001011,
    "丰": 0b001101,
    "旅": 0b101100,
    "巽": 0b110110,
    "兑": 0b011011,
    "涣": 0b110010,
    "节": 0b010011,
    "中孚": 0b110011,
    "小过": 0b001100,
    "既济": 0b010101,
    "未济": 0b101010,
}
_CODE_TO_GUA = {v: k for k, v in _BEN_GUA_CODE.items()}

# 元卦三爻编码（自下而上，阳=1；元初低位，元三高位）
_YUAN_GUA_CODE = {
    "乾": 0b111, "兑": 0b011, "离": 0b101, "震": 0b001,
    "巽": 0b110, "坎": 0b010, "艮": 0b100, "坤": 0b000,
}
_YUAN_CODE_TO_GUA = {v: k for k, v in _YUAN_GUA_CODE.items()}


class SanyiKernel:
    """三义易控纯计算内核。"""

    def __init__(self, config: Optional[KernelConfig] = None):
        self.config = config or KernelConfig()
        self._last_ben = GUA_UNKNOWN
        self._last_yuan = YUAN_UNKNOWN
        self._last_bits: List[Optional[int]] = []
        self._last_yuan_bits: List[Optional[int]] = []

    # ---------- 变易层：采样成象 ----------

    def _normalize(self, metrics: List[Optional[float]]):
        """夹住越界值并计数；None 原样保留（缺测不补零）。"""
        out, oob = [], 0
        for v in metrics:
            if v is None:
                out.append(None)
                continue
            try:
                f = float(v)
            except (TypeError, ValueError):
                out.append(None)
                continue
            if f < self.config.metric_min or f > self.config.metric_max:
                oob += 1
                f = _clamp(f, self.config.metric_min, self.config.metric_max)
            out.append(f)
        return out, oob

    def _yao_bits(self, metrics, thresholds, prev_bits=None) -> List[Optional[int]]:
        prev_bits = prev_bits or []
        bits = []
        for i, thr in enumerate(thresholds):
            prev = prev_bits[i] if i < len(prev_bits) else None
            bits.append(_judge(metrics[i], thr, self.config.hysteresis, prev))
        return bits

    @staticmethod
    def _encode(bits: List[Optional[int]]) -> Optional[int]:
        return _encode_bits(bits)

    def read_ben(self, six_metrics) -> str:
        vals, _ = self._normalize(six_metrics)
        bits = self._yao_bits(vals, self.config.yao_thresholds, self._last_bits)
        code = self._encode(bits)
        return GUA_UNKNOWN if code is None else _CODE_TO_GUA.get(code, GUA_UNKNOWN)

    def read_yuan(self, yuan_metrics) -> str:
        vals, _ = self._normalize(yuan_metrics)
        bits = self._yao_bits(vals, self.config.yuan_thresholds, self._last_yuan_bits)
        code = self._encode(bits)
        return YUAN_UNKNOWN if code is None else _YUAN_CODE_TO_GUA.get(code, YUAN_UNKNOWN)

    # ---------- 简易层：卦策决策 ----------

    def decide(self, six_metrics,
               yuan_metrics: Optional[List] = None) -> CtrlResult:
        if len(six_metrics) != 6:
            raise ValueError("本卦需要六维指标，长度必须为 6")
        yuan_metrics = [None, None, None] if yuan_metrics is None else yuan_metrics
        if len(yuan_metrics) != 3:
            raise ValueError("元卦需要三维大势指标，长度必须为 3")

        six_vals, oob6 = self._normalize(six_metrics)
        yuan_vals, oob3 = self._normalize(yuan_metrics)

        yao_bits = self._yao_bits(six_vals, self.config.yao_thresholds, self._last_bits)
        yuan_bits = self._yao_bits(yuan_vals, self.config.yuan_thresholds, self._last_yuan_bits)
        missing = [i for i, b in enumerate(yao_bits) if b is None]
        missing_yuan = [i for i, b in enumerate(yuan_bits) if b is None]

        code = self._encode(yao_bits)
        ben = GUA_UNKNOWN if code is None else _CODE_TO_GUA.get(code, GUA_UNKNOWN)
        ycode = self._encode(yuan_bits)
        yuan = YUAN_UNKNOWN if ycode is None else _YUAN_CODE_TO_GUA.get(ycode, YUAN_UNKNOWN)

        # 缺测 → 不下判（保守默认）；元卦缺测只降级修正，不影响本卦
        pending = self.config.strict_missing and bool(missing)

        base = BASE_POLICY.get(ben, BASE_POLICY[GUA_UNKNOWN])
        mod = YUAN_MODIFIER.get(yuan, YUAN_MODIFIER[YUAN_UNKNOWN])

        # 高危本卦：元卦修正失效，避险优先；但缺测（待）不算高危，只是不动
        risk_override = (not pending) and ben in HIGH_RISK_GUAS
        if pending:
            amp, conserv_delta = 1.0, 0.0
            note = "缺测：第 %s 维未采 → 不下判，待下次采样（不补零）" % (
                "、".join(str(i + 1) for i in missing))
        elif risk_override:
            amp, conserv_delta, note = 1.0, 0.0, "高危工况，元卦修正失效，避险优先"
        else:
            amp, conserv_delta, note = mod["amp"], mod["conserv"], mod["modify"]

        valve_final = int(round(_clamp(base["valve"] * amp, VALVE_MIN, VALVE_MAX)))
        conserv_final = round(_clamp(base["conserv"] + conserv_delta, 0.0, 1.0), 2)

        if not pending:
            self._last_bits = yao_bits
            self._last_yuan_bits = yuan_bits
        self._last_ben, self._last_yuan = ben, yuan

        audit = {
            "version": VERSION,
            "six": six_vals,
            "yuan": yuan_vals,
            "yao_bits": yao_bits,
            "yuan_bits": yuan_bits,
            "thresholds": {
                "yao": list(self.config.yao_thresholds),
                "yuan": list(self.config.yuan_thresholds),
            },
            "hysteresis": self.config.hysteresis,
            "out_of_range": oob6 + oob3,
            "missing_yuan": missing_yuan,
        }

        return CtrlResult(
            ben_gua=ben,
            yuan_gua=yuan,
            yao_bits=yao_bits,
            yuan_bits=yuan_bits,
            base_valve=base["valve"],
            base_solenoid=base["solenoid"],
            base_conserv=base["conserv"],
            base_strategy=base["strategy"],
            valve_final=valve_final,
            conserv_final=conserv_final,
            modify_note=note,
            risk_override=risk_override,
            trait=base["trait"],
            pending=pending,
            missing=missing,
            audit=audit,
        )

    # ---------- 状态快照（供闭环记录与恢复） ----------

    def snapshot(self) -> Dict:
        return {"last_ben": self._last_ben, "last_yuan": self._last_yuan}

    def restore(self, snap: Dict) -> None:
        self._last_ben = snap.get("last_ben", GUA_UNKNOWN)
        self._last_yuan = snap.get("last_yuan", YUAN_UNKNOWN)

    def reset(self) -> None:
        self._last_ben, self._last_yuan = GUA_UNKNOWN, YUAN_UNKNOWN
        self._last_bits, self._last_yuan_bits = [], []

    def copy(self) -> "SanyiKernel":
        k = SanyiKernel(config=KernelConfig(
            yao_thresholds=list(self.config.yao_thresholds),
            yuan_thresholds=list(self.config.yuan_thresholds),
            hysteresis=self.config.hysteresis,
            strict_missing=self.config.strict_missing,
            metric_min=self.config.metric_min,
            metric_max=self.config.metric_max,
        ))
        k.restore(self.snapshot())
        return k
#（注：内容由AI生成）
