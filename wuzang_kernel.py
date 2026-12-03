# -*- coding: utf-8 -*-
"""
五脏气机内核 · 底层逻辑层（Kernel）
=====================================================

定位
----
这是整套系统的「最小内核」，只做一件事：
维护五脏气机的数值状态，并按五行生克与时间自然演化。

它不负责、也不应该负责下面这些事：
    × 不打印、不弹窗、不绘图
    × 不读写文件
    × 不延时、不等待、不依赖系统时间
    × 不解析文字、不识别情绪词
    × 不连接串口、不驱动舵机、不控制任何硬件

上面这些事情，全部交给上层（刺激层 / 传导层 / 输出层）去做。
内核只保证：输入同一组刺激与同样的 tick 数，输出永远一致。

古法框架（古语转现代话）
------------------------
    肝藏魂，属木，主怒；心藏神，属火，主喜；
    脾藏意，属土，主思；肺藏魄，属金，主悲；肾藏志，属水，主恐。
    相生：木生火，火生土，土生金，金生水，水生木。
    相克：木克土，土克水，水克火，火克金，金克木。
    七情伤脏：怒伤肝，喜伤心，思伤脾，悲伤肺，恐伤肾。
    情志由脏气而生，反过来又累脏；气平则情和，气郁则情偏。
    静养安卧，气机渐回于平；郁结积久，不能一夜尽散。

说明：本内核只模拟气机流转的「规律」，不产生真实觉知、情志与生机；
     不使用任何西医解剖、病理概念。

用法（三层结构）
----------------
    L0 内核层      wuzang_kernel.py        本文件，纯计算
    L1 刺激层      kernel_adapter.py       文字/事件 → 五脏刺激
    L2 传导层      kernel_adapter.py       五脏 → 经络 → 关节气机
    L3 输出层      上层自行实现            关节气机 → 波形包 → 串口/动画

典型调用：
    from wuzang_kernel import WuZangKernel

    k = WuZangKernel()
    k.apply("gan", +18)        # 怒动肝气
    k.advance(3)               # 三个 tick 的静养回平
    print(k.snapshot())        # 取一份可序列化的状态快照
"""

from dataclasses import dataclass, asdict, field
from typing import Dict, Optional, Any
import copy

# ---------------------------------------------------------------- 常量

# 五脏固定顺序，所有列表型输出都按这个顺序，方便上层按位取值
ZANG_ORDER = ("gan", "xin", "pi", "fei", "shen")

# 五脏属性表：名、五行、所藏、所主情志
ZANG_INFO = {
    "gan":  {"name": "肝", "element": "木", "soul": "魂", "emotion": "怒"},
    "xin":  {"name": "心", "element": "火", "soul": "神", "emotion": "喜"},
    "pi":   {"name": "脾", "element": "土", "soul": "意", "emotion": "思"},
    "fei":  {"name": "肺", "element": "金", "soul": "魄", "emotion": "悲"},
    "shen": {"name": "肾", "element": "水", "soul": "志", "emotion": "恐"},
}

# 相生：我 → 我所生
SHENG = {"gan": "xin", "xin": "pi", "pi": "fei", "fei": "shen", "shen": "gan"}

# 相克：我 → 我所克
KE = {"gan": "pi", "pi": "shen", "shen": "xin", "xin": "fei", "fei": "gan"}

# 相生链与相克链的闭环顺序，供上层做遍历使用
SHENG_CYCLE = ("gan", "xin", "pi", "fei", "shen")


# ---------------------------------------------------------------- 配置

@dataclass
class KernelConfig:
    """内核可调参数。默认值即原引擎的取值，改动会影响演化手感。"""

    baseline: float = 50.0          # 气机平和基准值，50 为平
    qi_decay: float = 0.04          # 每 tick 气机回平比例
    stag_decay: float = 0.012       # 每 tick 郁结化散比例
    sleep_qi_factor: float = 1.8    # 夜间安卧时气机回平加速倍率
    sleep_stag_factor: float = 1.5  # 夜间安卧时化郁加速倍率
    sleep_gan_relief: float = 1.0   # 卧则肝气得舒，每 tick 额外减的肝郁

    sheng_gain: float = 0.30        # 相生带动系数：我旺则所生者得助
    ke_gain: float = 0.25           # 相克乘侮系数：我亢则乘所克者
    fanwu_gain: float = 0.15        # 我虚则所克者反侮系数
    stag_gain: float = 0.35         # 刺激转郁结系数
    stag_trigger: float = 8.0       # 刺激量达到此值才累郁结

    solid: float = 65.0             # 气机高于此判为实（亢）
    weak: float = 35.0              # 气机低于此判为虚
    stag_heavy: float = 40.0        # 郁结高于此判为郁积
    stag_light: float = 20.0        # 郁结高于此判为微郁
    calm_tolerance: float = 6.0     # 偏离平和小于此值视为平和


# ---------------------------------------------------------------- 状态

@dataclass
class KernelState:
    """内核状态快照：可直接序列化，也可原样存回内核。"""

    qi: Dict[str, float] = field(default_factory=dict)
    stagnation: Dict[str, float] = field(default_factory=dict)
    tick: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "KernelState":
        return cls(
            qi={k: float(v) for k, v in data.get("qi", {}).items()},
            stagnation={k: float(v) for k, v in data.get("stagnation", {}).items()},
            tick=int(data.get("tick", 0)),
        )


# ---------------------------------------------------------------- 内核

class WuZangKernel:
    """五脏气机内核。全部方法都是纯计算，无副作用。"""

    def __init__(self, config: Optional[KernelConfig] = None):
        self.cfg = config or KernelConfig()
        self._qi: Dict[str, float] = {z: self.cfg.baseline for z in ZANG_ORDER}
        self._stag: Dict[str, float] = {z: 0.0 for z in ZANG_ORDER}
        self._tick = 0

    # ---------- 基础 ----------

    @staticmethod
    def _clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
        return lo if v < lo else (hi if v > hi else v)

    def _normalize(self) -> None:
        for z in ZANG_ORDER:
            self._qi[z] = self._clamp(self._qi[z])
            self._stag[z] = self._clamp(self._stag[z])

    # ---------- 输入：施加刺激 ----------

    def apply(self, zang: str, delta: float) -> Dict[str, float]:
        """
        对某一脏施加刺激，并按五行生克带动他脏。

        参数
            zang  : gan / xin / pi / fei / shen
            delta : 正数 = 气亢（实），负数 = 气陷（虚）
        返回
            本次刺激造成的各脏气机变化量，供上层记录或做可视化。

        规则
            1. 本体：该脏气机直接加减 delta
            2. 相生：我旺则所生者得助，我虚则所生者亦弱，系数 sheng_gain
            3. 相克：我亢则乘所克者（被克者受压）；我虚则所克者反侮，系数 ke_gain / fanwu_gain
            4. 情志偏即累脏：|delta| 达阈值时，在该脏累积郁结
        """
        if zang not in ZANG_INFO:
            raise ValueError("未知脏名：%s，可用：%s" % (zang, " / ".join(ZANG_ORDER)))

        before = dict(self._qi)

        self._qi[zang] += delta

        child = SHENG[zang]
        self._qi[child] += delta * self.cfg.sheng_gain

        overcome = KE[zang]
        if delta >= 0:
            self._qi[overcome] -= delta * self.cfg.ke_gain
        else:
            self._qi[overcome] -= delta * self.cfg.fanwu_gain

        if abs(delta) >= self.cfg.stag_trigger:
            self._stag[zang] += abs(delta) * self.cfg.stag_gain

        self._normalize()
        self._tick += 1

        return {z: round(self._qi[z] - before[z], 4) for z in ZANG_ORDER}

    def apply_vector(self, deltas: Dict[str, float]) -> Dict[str, float]:
        """一次施加多个刺激。键为脏名，值为 delta。按固定顺序依次施加。"""
        merged = {z: 0.0 for z in ZANG_ORDER}
        for z in ZANG_ORDER:
            if z in deltas and deltas[z]:
                effect = self.apply(z, float(deltas[z]))
                for k, v in effect.items():
                    merged[k] += v
        return {k: round(v, 4) for k, v in merged.items()}

    # ---------- 演化：时间流转 ----------

    def advance(self, ticks: int = 1, sleep: bool = False) -> None:
        """
        时间流转。每个 tick 气机向平和基准回一分，郁结缓慢化散。

        参数
            ticks : 推进多少个 tick。tick 是内核的抽象时间单位，
                    上层可自行约定「一 tick 对应一次交互」或「一段固定时长」。
            sleep : True 视为夜间安卧，回平与化郁都更快，肝郁额外得舒。
        """
        if ticks <= 0:
            return
        qi_d = self.cfg.qi_decay * (self.cfg.sleep_qi_factor if sleep else 1.0)
        stag_d = self.cfg.stag_decay * (self.cfg.sleep_stag_factor if sleep else 1.0)

        for _ in range(int(ticks)):
            for z in ZANG_ORDER:
                self._qi[z] -= (self._qi[z] - self.cfg.baseline) * qi_d
                self._stag[z] -= self._stag[z] * stag_d
            if sleep:
                self._stag["gan"] -= self.cfg.sleep_gan_relief
            self._normalize()
            self._tick += 1

    # ---------- 判读 ----------

    def state_of(self, zang: str) -> str:
        """单脏判读文字，如「实（亢）·郁积」。"""
        qi = self._qi[zang]
        if qi > self.cfg.solid:
            base = "实（亢）"
        elif qi < self.cfg.weak:
            base = "虚"
        else:
            base = "平"
        st = self._stag[zang]
        if st >= self.cfg.stag_heavy:
            base += "·郁积"
        elif st >= self.cfg.stag_light:
            base += "·微郁"
        return base

    def deviation(self) -> Dict[str, float]:
        """各脏气机偏离平和基准的量，带方向的绝对值。"""
        return {z: round(abs(self._qi[z] - self.cfg.baseline), 4) for z in ZANG_ORDER}

    def dominant(self) -> Optional[str]:
        """主导脏：偏离平和最远的一脏；全部接近平和时返回 None。"""
        dev = self.deviation()
        top = max(dev, key=dev.get)
        if dev[top] < self.cfg.calm_tolerance:
            return None
        return top

    def dominant_emotion(self) -> str:
        """主导情志文字，平和时返回「平和」。"""
        top = self.dominant()
        return "平和" if top is None else ZANG_INFO[top]["emotion"]

    def stagnation_notes(self) -> list:
        """郁结提示，供上层展示。"""
        notes = []
        for z in ZANG_ORDER:
            st = self._stag[z]
            if st >= self.cfg.stag_heavy:
                notes.append("%s（%s）郁积偏重，久则伤脏，宜舒解"
                             % (ZANG_INFO[z]["name"], ZANG_INFO[z]["emotion"]))
            elif st >= self.cfg.stag_light:
                notes.append("%s（%s）略有郁滞，宜静养调摄"
                             % (ZANG_INFO[z]["name"], ZANG_INFO[z]["emotion"]))
        return notes or ["五脏气机尚和，无明显伤脏之象"]

    # ---------- 数值出口（上层取值用） ----------

    def qi(self) -> Dict[str, float]:
        """五脏气机值，键为脏名。返回副本，外部改动不影响内核。"""
        return dict(self._qi)

    def stagnation(self) -> Dict[str, float]:
        """五脏郁结值，键为脏名。返回副本。"""
        return dict(self._stag)

    def total_qi(self) -> float:
        """五脏气机总和，可理解为整体气机之盛。"""
        return round(sum(self._qi.values()), 4)

    def total_stagnation(self) -> float:
        """郁结总和，用于判断整体通畅程度。"""
        return round(sum(self._stag.values()), 4)

    def left_right_bias(self) -> float:
        """
        左右偏向，归一化到约 -2 ~ +2 的区间。

        古法讲「左升右降」：肝木主升、应左；肺金主降、应右。
        升路亢而降路不及，气偏于左；降路亢而升路不及，气偏于右。

        返回正值 = 偏左（升太过或降不及），负值 = 偏右。
        上层据此决定左病右治、右病左治的补偿方向。
        """
        up = (self._qi["gan"] - self.cfg.baseline)      # 升路：肝
        down = (self._qi["fei"] - self.cfg.baseline)    # 降路：肺
        return round((up - down) / self.cfg.baseline, 4)

    def snapshot(self) -> KernelState:
        """完整状态快照，可写文件、可传网络、可存回内核。保留全精度，不丢失细节。"""
        return KernelState(
            qi={z: self._qi[z] for z in ZANG_ORDER},
            stagnation={z: self._stag[z] for z in ZANG_ORDER},
            tick=self._tick,
        )

    def restore(self, state: KernelState) -> None:
        """从快照恢复内核状态。缺失的脏补为平和。"""
        self._qi = {z: float(state.qi.get(z, self.cfg.baseline)) for z in ZANG_ORDER}
        self._stag = {z: float(state.stagnation.get(z, 0.0)) for z in ZANG_ORDER}
        self._tick = int(state.tick)
        self._normalize()

    def reset(self) -> None:
        """回到初始平和状态。"""
        self._qi = {z: self.cfg.baseline for z in ZANG_ORDER}
        self._stag = {z: 0.0 for z in ZANG_ORDER}
        self._tick = 0

    def copy(self) -> "WuZangKernel":
        """复制一份独立内核，用于仿真试算而不污染主线状态。"""
        new = WuZangKernel(copy.deepcopy(self.cfg))
        new.restore(self.snapshot())
        return new

    # ---------- 便于调试的可读输出（不打印，只返回） ----------

    def describe(self) -> Dict[str, Any]:
        """结构化描述，供上层自行排版打印。"""
        rows = {}
        for z in ZANG_ORDER:
            info = ZANG_INFO[z]
            rows[info["name"]] = {
                "五行": info["element"],
                "所藏": info["soul"],
                "主情": info["emotion"],
                "气机": round(self._qi[z], 1),
                "郁结": round(self._stag[z], 1),
                "判读": self.state_of(z),
            }
        return {
            "五脏状态": rows,
            "主导情志": self.dominant_emotion(),
            "伤脏提示": self.stagnation_notes(),
            "左右偏向": self.left_right_bias(),
            "tick": self._tick,
        }
#（注：内容由AI生成）
