# -*- coding: utf-8 -*-
"""
内核适配层（Adapter）
====================

本文件不是内核。它是内核与外部世界之间的三个转接件：

    L1 刺激层  StimulusParser   文字 → 五脏刺激（只做归类，不改内核数值）
    L2 传导层  MeridianRouter   五脏 → 奇经缓冲 → 经络分配 → 关节气机（含左病右治）
    L3 输出层  WavePacket      关节气机 → 波形包（振幅/频率/波形）

内核本身不认字、不认关节、不认串口，这三件事全部在这里完成。
换一种展示方式（手办舵机 / 数字人动画 / 屏幕可视化），只需要换输出层，
内核与传导层不必改动。

古法依据（古语转现代话）
------------------------
    五脏为根，十二经为传导之路，奇经八脉为蓄调之库。
    经络不是独立管线，是五脏之力向外布散的通路：
    某脏气盛，则其经所过之处气力偏强；某经阻滞，则其脏之气送不到四肢。
    奇经八脉蓄溢：五脏之气过盛，余气暂存于奇经，缓缓释放，不使动作骤然失控。
    督主升、任主降、冲为十二经之海、带束腰约束躯干。
    治法取「左病右治、右病左治」：一侧气滞，不强行硬拉本侧，
    而借对侧通路带动螺旋环流，使左右复归均匀。
"""

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from wuzang_kernel import WuZangKernel, ZANG_ORDER, ZANG_INFO

# ---------------------------------------------------------------- L1 刺激层


# 情志词表：词 → (脏, 方向)。方向 up 为气亢，down 为气陷。
# 上层可随时扩充这张表，不必改动内核。
STIMULUS_MAP: Dict[str, Tuple[str, str]] = {
    # 肝 · 怒
    "怒": ("gan", "up"), "发火": ("gan", "up"), "争执": ("gan", "up"),
    "憋屈": ("gan", "up"), "急躁": ("gan", "up"), "烦": ("gan", "up"),
    # 心 · 喜
    "喜": ("xin", "up"), "欢喜": ("xin", "up"), "狂喜": ("xin", "up"),
    "兴奋": ("xin", "up"),
    # 脾 · 思
    "思虑": ("pi", "up"), "纠结": ("pi", "up"), "想太多": ("pi", "up"),
    "操劳": ("pi", "up"), "食欲不振": ("pi", "down"),
    # 肺 · 悲
    "悲": ("fei", "down"), "哀伤": ("fei", "down"), "难过": ("fei", "down"),
    "哭": ("fei", "down"), "失落": ("fei", "down"),
    # 肾 · 恐
    "恐惧": ("shen", "down"), "害怕": ("shen", "down"),
    "惊慌": ("shen", "down"), "受惊吓": ("shen", "down"),
}

DEFAULT_DELTA = 18.0      # 命中一次情志词的刺激量
MAX_DELTA = 30.0          # 单次输入对同一脏的刺激上限，防止一句话连中数词而跌到底
IDLE_DELTA = 4.0          # 未命中任何词时，微动脾意
IDLE_TARGET = "pi"


class StimulusParser:
    """把一段文字归类成若干条五脏刺激。只归类和计数，不碰内核数值。"""

    def __init__(self, stimulus_map: Optional[Dict[str, Tuple[str, str]]] = None,
                 delta: float = DEFAULT_DELTA,
                 idle_delta: float = IDLE_DELTA,
                 max_delta: float = MAX_DELTA):
        self.map = stimulus_map or STIMULUS_MAP
        self.delta = delta
        self.idle_delta = idle_delta
        self.max_delta = max_delta

    def parse(self, text: str) -> Dict[str, float]:
        """
        返回 {脏名: delta}。命中多个词时同脏叠加，但同一次输入
        对同一脏的净刺激不超过 max_delta，避免「一句话三个词」把该脏直接拉到底。
        """
        result: Dict[str, float] = {}
        hits: List[Tuple[str, str, str]] = []

        for kw, (zang, direction) in self.map.items():
            if kw in text:
                d = self.delta if direction == "up" else -self.delta
                result[zang] = result.get(zang, 0.0) + d
                hits.append((kw, zang, direction))

        if not hits:
            result[IDLE_TARGET] = self.idle_delta
        else:
            for zang in result:
                result[zang] = max(-self.max_delta, min(self.max_delta, result[zang]))

        return result

    def explain(self, text: str) -> List[str]:
        """返回命中说明，供上层做展示或调试。"""
        out = []
        for kw, (zang, direction) in self.map.items():
            if kw in text:
                out.append("%s → %s（%s，%s）" % (
                    kw, ZANG_INFO[zang]["name"], ZANG_INFO[zang]["emotion"],
                    "气亢" if direction == "up" else "气陷"))
        if not out:
            out.append("寻常言语 → 脾（微动脾意）")
        return out


# ---------------------------------------------------------------- L2 传导层


# 五脏 → 关节的传导权重。数值代表「该脏之气有多大比例布散到这个关节」。
# 依据经络循行：肝主升、走胁与下肢外侧；心走臂；脾走股前；肺走肩胸；肾走下焦与足跟。
JOINT_WEIGHT: Dict[str, Dict[str, float]] = {
    "gan":  {"l_shoulder": 0.30, "r_shoulder": 0.40, "l_hip": 0.40, "r_hip": 0.50, "neck": 0.20},
    "xin":  {"l_shoulder": 0.50, "r_shoulder": 0.50, "neck": 0.40},
    "pi":   {"l_hip": 0.60, "r_hip": 0.60, "l_knee": 0.40, "r_knee": 0.40},
    "fei":  {"l_shoulder": 0.60, "r_shoulder": 0.60, "neck": 0.30},
    "shen": {"l_hip": 0.30, "r_hip": 0.30, "l_knee": 0.60, "r_knee": 0.60},
}

JOINTS = ("l_shoulder", "r_shoulder", "l_hip", "r_hip", "l_knee", "r_knee", "neck")

# 左右对称关节配对，供左病右治使用
LEFT_RIGHT_PAIRS = (
    ("l_shoulder", "r_shoulder"),
    ("l_hip", "r_hip"),
    ("l_knee", "r_knee"),
)


class QiJingBuffer:
    """奇经八脉缓冲：蓄五脏溢出之气，按 tick 缓慢释放，避免动作骤然失控。"""

    def __init__(self, capacity: float = 40.0, overflow_at: float = 80.0):
        self.capacity = capacity        # 单脉蓄气上限
        self.overflow_at = overflow_at  # 五脏气机总和超过此值开始外溢
        self.du = 0.0       # 督脉：主升
        self.ren = 0.0      # 任脉：主降
        self.chong = 0.0    # 冲脉：十二经之海，主螺旋交叉
        self.dai = 0.0      # 带脉：束腰，约束躯干扭转

    def absorb(self, qi_values: Dict[str, float]) -> None:
        """五脏之气过盛时，按比例收入奇经。"""
        total = sum(qi_values.values())
        overflow = total - self.overflow_at
        if overflow > 0:
            self.chong += overflow * 0.40
            self.du += overflow * 0.30
            self.ren += overflow * 0.20
            self.dai += overflow * 0.10
        self._cap()

    def _cap(self) -> None:
        self.du = min(self.du, self.capacity)
        self.ren = min(self.ren, self.capacity)
        self.chong = min(self.chong, self.capacity)
        self.dai = min(self.dai, self.capacity)

    def release(self) -> Dict[str, float]:
        """释放一小部分蓄气，供本次传导使用。"""
        out = {
            "du": self.du * 0.08,
            "ren": self.ren * 0.08,
            "chong": self.chong * 0.08,
            "dai": self.dai * 0.05,
        }
        self.du *= 0.92
        self.ren *= 0.92
        self.chong *= 0.92
        self.dai *= 0.95
        return out


class MeridianRouter:
    """经络分配：五脏气机 → 各关节气机，并执行左病右治、带脉约束。"""

    def __init__(self,
                 joint_weight: Optional[Dict[str, Dict[str, float]]] = None,
                 bias_threshold: float = 12.0,
                 cross_gain: float = 1.0,
                 joint_cap: float = 100.0):
        self.weight = joint_weight or JOINT_WEIGHT
        self.bias_threshold = bias_threshold
        self.cross_gain = cross_gain
        self.joint_cap = joint_cap

    def route(self, qi_values: Dict[str, float],
              qijing_out: Optional[Dict[str, float]] = None) -> Dict[str, float]:
        """
        把五脏气机分配到关节。返回 {关节名: 气机强度 0~100}。

        采用加权平均而非加权求和：平和状态（五脏皆 50）时，
        各关节同样落在 50 附近，不会因为权重累加而一开局就顶到上限。
        """
        qijing_out = qijing_out or {"chong": 0.0, "dai": 0.0}
        joint_qi = {j: 0.0 for j in JOINTS}
        norm = {j: 0.0 for j in JOINTS}

        for zang, qi_val in qi_values.items():
            for jn, ratio in self.weight.get(zang, {}).items():
                joint_qi[jn] += qi_val * ratio
                norm[jn] += ratio

        for j in JOINTS:
            if norm[j] > 0:
                joint_qi[j] = joint_qi[j] / norm[j]

        self._apply_cross_correction(joint_qi, qijing_out.get("chong", 0.0))

        for j in joint_qi:
            joint_qi[j] = min(joint_qi[j], self.joint_cap)

        return {k: round(v, 3) for k, v in joint_qi.items()}

    def _apply_cross_correction(self, joint_qi: Dict[str, float], cross_qi: float) -> None:
        """左病右治、右病左治：一侧偏滞，给对侧加增益，借对侧带动螺旋环流。"""
        gain = cross_qi * self.cross_gain
        if gain <= 0:
            return

        for left, right in LEFT_RIGHT_PAIRS:
            bias = abs(joint_qi[left] - joint_qi[right])
            if bias <= self.bias_threshold:
                continue
            # 弱的一侧不硬拉，加在强的一侧的对侧通路，形成交叉牵引
            if joint_qi[left] < joint_qi[right]:
                joint_qi[right] += gain
            else:
                joint_qi[left] += gain

    def bias_report(self, joint_qi: Dict[str, float]) -> Dict[str, float]:
        """各左右配对的差值，供上层判断是否已复归中正。"""
        return {("%s~%s" % (l, r)): round(joint_qi[l] - joint_qi[r], 3)
                for l, r in LEFT_RIGHT_PAIRS}


# ---------------------------------------------------------------- L3 输出层


@dataclass
class WavePacket:
    """发给执行端的一帧波形包。字段与旧版串口协议保持一致。"""

    amplitude: float        # 振幅 0~100 → 动作幅度、灯光亮度
    freq: float             # 频率 → 动作快慢
    wave_type: str          # sharp / slow_drag / shaky / sine
    joints: Dict[str, float]  # 各关节独立气机，做细腻螺旋用

    def to_line(self) -> str:
        """全局三字段串口行，兼容最简执行端。"""
        return "%.1f,%.1f,%s" % (self.amplitude, self.freq, self.wave_type)

    def to_joint_lines(self) -> List[str]:
        """逐关节串口行，格式：关节名,气机值。用于多舵机执行端。"""
        return ["%s,%.1f" % (j, self.joints.get(j, 0.0)) for j in JOINTS]


WAVE_FREQ = {"sharp": 6.5, "shaky": 9.0, "slow_drag": 2.2, "sine": 3.0}


def decide_wave(kernel: WuZangKernel) -> str:
    """
    由内核状态判断主导波形。先看哪一脏偏离平和最远，再由该脏决定波形：

        肝偏（怒）→ sharp      急促绷紧、短促顿挫
        肾偏（恐）→ shaky      细碎震颤
        脾偏、肺偏（思、悲）→ slow_drag  沉缓下拖
        心偏（喜）→ sine       顺滑摆动
        无明显偏（平和）→ sine

    之所以先取主导脏再由它定波，是为了避免相克链造成的连带偏移
    （如思虑过度、土乘水而肾气一时偏弱）抢走主导波形。
    """
    top = kernel.dominant()
    if top is None:
        return "sine"
    return {
        "gan": "sharp",
        "shen": "shaky",
        "pi": "slow_drag",
        "fei": "slow_drag",
        "xin": "sine",
    }.get(top, "sine")


def build_packet(kernel: WuZangKernel,
                 router: MeridianRouter,
                 qijing: Optional[QiJingBuffer] = None) -> WavePacket:
    """一口气完成 L0 取值 → L2 传导 → L3 打包。"""
    qi_values = kernel.qi()

    if qijing is not None:
        qijing.absorb(qi_values)
        qijing_out = qijing.release()
    else:
        qijing_out = {"chong": 0.0, "dai": 0.0}

    joints = router.route(qi_values, qijing_out)

    total_stag = kernel.total_stagnation()
    amplitude = min(95.0, 30.0 + total_stag * 1.2)

    wave_type = decide_wave(kernel)
    freq = WAVE_FREQ[wave_type]

    return WavePacket(
        amplitude=round(amplitude, 1),
        freq=freq,
        wave_type=wave_type,
        joints=joints,
    )


# ---------------------------------------------------------------- 便捷组合


class WuZangPipeline:
    """
    把内核、刺激层、传导层串成一条默认管线，方便直接调用。
    需要更细控制时，可以不用这个类，自行组合上面三个部件。
    """

    def __init__(self, config=None):
        self.kernel = WuZangKernel(config)
        self.parser = StimulusParser()
        self.qijing = QiJingBuffer()
        self.router = MeridianRouter()

    def feed_text(self, text: str) -> Dict[str, float]:
        """输入一句话，内部完成解析与施加。返回本次刺激量。"""
        deltas = self.parser.parse(text)
        return self.kernel.apply_vector(deltas)

    def rest(self, ticks: int = 1, sleep: bool = False) -> None:
        self.kernel.advance(ticks, sleep=sleep)

    def packet(self) -> WavePacket:
        return build_packet(self.kernel, self.router, self.qijing)

    def describe(self) -> Dict:
        return self.kernel.describe()
#（注：内容由AI生成）
