# -*- coding: utf-8 -*-
"""
sanyi_policy.py
三义易控系统 · 卦策库（一期六卦 + 元卦八修正）

分层约定：
- 不易层：卦策的根本取向恒定，不随外部输入改变。
- 本卦策：六维指标凝成一象后，对应的基础动作（蓄藏/缓进/流通/盛满/阻滞/震荡）。
- 元卦修正：大势层只做尺度修正，不另起一套冲突策略。

本文件只存策略表与修正规则，不含任何 IO、延时、打印，可被其他模型或主控直接复用。
"""

# 阀位归一化区间：0 ~ 1000
VALVE_MIN = 0
VALVE_MAX = 1000

# 一期六个核心卦
GUA_KUN = "坤"        # 蓄藏
GUA_JIAN = "渐"       # 缓进
GUA_TAI = "泰"        # 流通
GUA_QIAN = "乾"       # 盛满知止
GUA_PI = "否"         # 阻滞收敛（高危）
GUA_XIAOGUO = "小过"  # 震荡削峰
GUA_UNKNOWN = "未知"

# 高危本卦：当下遇险，元卦修正失效，避险优先
HIGH_RISK_GUAS = {GUA_PI}

# 基础卦策表
# valve      : 调压阀目标占空（0~1000）
# solenoid   : 执行阀 0=关 1=开
# conserv    : 保守度 0~1，越高越收敛
# strategy   : 主策略文字（供上层展示/记录）
BASE_POLICY = {
    "乾": {
        "valve": 550,
        "solenoid": 1,
        "conserv": 0.55,
        "strategy": "盛满知止，持续监测，临近上限主动收敛（亢龙有悔）",
        "trait": "盛",
    },
    GUA_KUN: {
        "valve": 100,
        "solenoid": 0,
        "conserv": 0.90,
        "strategy": "蓄藏养气，优先储能，不主动向外输出",
        "trait": "藏",
    },
    "屯": {
        "valve": 250,
        "solenoid": 0,
        "conserv": 0.88,
        "strategy": "四大难卦之一，初难勿妄动；凡事打绞，先结人。",
        "trait": "藏",
    },
    "蒙": {
        "valve": 250,
        "solenoid": 0,
        "conserv": 0.88,
        "strategy": "蒙蔽小耗，先启蒙正念；不贪不义之财。",
        "trait": "待",
    },
    "需": {
        "valve": 400,
        "solenoid": 0,
        "conserv": 0.70,
        "strategy": "待时饮宴，谋望有成；知险待时，不冒进。",
        "trait": "待",
    },
    "讼": {
        "valve": 250,
        "solenoid": 0,
        "conserv": 0.90,
        "strategy": "二人争路，好事难成；避讼，不争闲气。",
        "trait": "阻",
    },
    "师": {
        "valve": 250,
        "solenoid": 0,
        "conserv": 0.88,
        "strategy": "马到成功，百般凑巧；容民畜众，论功行赏。",
        "trait": "阻",
    },
    "比": {
        "valve": 400,
        "solenoid": 1,
        "conserv": 0.68,
        "strategy": "船得顺风，管保恭喜；亲附择善，同忧相亲。",
        "trait": "通",
    },
    "小畜": {
        "valve": 400,
        "solenoid": 1,
        "conserv": 0.68,
        "strategy": "密云不雨，暂且从容；小步积蓄，不猛冲。",
        "trait": "渐",
    },
    "履": {
        "valve": 420,
        "solenoid": 1,
        "conserv": 0.65,
        "strategy": "履者礼也，谦逊自重；安守本分，不进不退。",
        "trait": "稳",
    },
    GUA_TAI: {
        "valve": 500,
        "solenoid": 1,
        "conserv": 0.50,
        "strategy": "阴阳相交，稳态流通，进出平衡",
        "trait": "通",
    },
    GUA_PI: {
        "valve": 150,
        "solenoid": 0,
        "conserv": 0.95,
        "strategy": "阻滞收敛，回收占用，疏通堵点，不持续加压",
        "trait": "阻",
    },
    "同人": {
        "valve": 480,
        "solenoid": 1,
        "conserv": 0.55,
        "strategy": "众志成城，团结有获；大同不以私。",
        "trait": "通",
    },
    "大有": {
        "valve": 540,
        "solenoid": 1,
        "conserv": 0.52,
        "strategy": "天上有火，大有所得；得人心，盛而知止。",
        "trait": "盛",
    },
    "谦": {
        "valve": 450,
        "solenoid": 1,
        "conserv": 0.58,
        "strategy": "地中有山，谦虚谨慎；善始善终，不被害。",
        "trait": "通",
    },
    "豫": {
        "valve": 480,
        "solenoid": 1,
        "conserv": 0.55,
        "strategy": "雷出地奋，乐而有节；过乐则破运，不溺。",
        "trait": "盛",
    },
    "随": {
        "valve": 450,
        "solenoid": 1,
        "conserv": 0.60,
        "strategy": "随时顺人，改故鼎新；随善不从私。",
        "trait": "通",
    },
    "蛊": {
        "valve": 380,
        "solenoid": 1,
        "conserv": 0.70,
        "strategy": "山下有风，腐败惑乱；大刀阔斧，惩弊治乱。",
        "trait": "渐",
    },
    "临": {
        "valve": 470,
        "solenoid": 1,
        "conserv": 0.55,
        "strategy": "泽上有地，督导监视；临民以宽，居官升进。",
        "trait": "通",
    },
    "观": {
        "valve": 400,
        "solenoid": 0,
        "conserv": 0.70,
        "strategy": "风行地上，静观洞悉；先观后动，风调雨顺。",
        "trait": "待",
    },
    "噬嗑": {
        "valve": 420,
        "solenoid": 1,
        "conserv": 0.65,
        "strategy": "火雷交融，去梗则通；宽严结合，刚柔相济。",
        "trait": "稳",
    },
    "贲": {
        "valve": 400,
        "solenoid": 1,
        "conserv": 0.68,
        "strategy": "山下有火，表面风光；文质彬彬，饰不过质。",
        "trait": "稳",
    },
    "剥": {
        "valve": 200,
        "solenoid": 0,
        "conserv": 0.92,
        "strategy": "山附于地，衰势已成；顺止守藏，剥极则复。",
        "trait": "藏",
    },
    "复": {
        "valve": 380,
        "solenoid": 1,
        "conserv": 0.70,
        "strategy": "一阳复起，失而复得；静养待长，反复其道。",
        "trait": "渐",
    },
    "无妄": {
        "valve": 400,
        "solenoid": 1,
        "conserv": 0.68,
        "strategy": "飞鸟落笼，只宜守本；至诚不妄，不贪不求。",
        "trait": "稳",
    },
    "大畜": {
        "valve": 420,
        "solenoid": 1,
        "conserv": 0.65,
        "strategy": "阵势得开，百事和顺；知止蓄德，放开阵脚。",
        "trait": "渐",
    },
    "颐": {
        "valve": 380,
        "solenoid": 1,
        "conserv": 0.70,
        "strategy": "渭水访贤，大利大吉；养正自求，得贤而兴。",
        "trait": "渐",
    },
    "大过": {
        "valve": 350,
        "solenoid": 1,
        "conserv": 0.75,
        "strategy": "夜梦金银，事做不着；非常之时，忍耐守本。",
        "trait": "稳",
    },
    "坎": {
        "valve": 200,
        "solenoid": 0,
        "conserv": 0.92,
        "strategy": "水中捞月，求名不遂；重险守静，不投机。",
        "trait": "阻",
    },
    "离": {
        "valve": 420,
        "solenoid": 1,
        "conserv": 0.65,
        "strategy": "明两作照，月令皆喜；附丽中正，灾消疾散。",
        "trait": "通",
    },
    "咸": {
        "valve": 460,
        "solenoid": 1,
        "conserv": 0.58,
        "strategy": "山上有泽，感应以正；持恒相感，无有不亨。",
        "trait": "通",
    },
    "恒": {
        "valve": 460,
        "solenoid": 1,
        "conserv": 0.60,
        "strategy": "雷风相与，持之以恒；立不易方，守正。",
        "trait": "通",
    },
    "遁": {
        "valve": 380,
        "solenoid": 0,
        "conserv": 0.70,
        "strategy": "天下有山，阳道渐衰；及时退避，守正保身。",
        "trait": "藏",
    },
    "大壮": {
        "valve": 540,
        "solenoid": 1,
        "conserv": 0.52,
        "strategy": "工师得木，出门吉利；壮而知止，非礼勿履。",
        "trait": "盛",
    },
    "晋": {
        "valve": 540,
        "solenoid": 1,
        "conserv": 0.52,
        "strategy": "锄地得金，出门见喜；进德不息，自昭明德。",
        "trait": "渐",
    },
    "明夷": {
        "valve": 250,
        "solenoid": 0,
        "conserv": 0.90,
        "strategy": "过河拆桥，凡事当心；用晦而明，艰贞内守。",
        "trait": "藏",
    },
    "家人": {
        "valve": 460,
        "solenoid": 1,
        "conserv": 0.60,
        "strategy": "风火相生，家和业兴；言行有常，齐家以正。",
        "trait": "通",
    },
    "睽": {
        "valve": 380,
        "solenoid": 0,
        "conserv": 0.72,
        "strategy": "火泽相背，二女同居；大事非吉，沟通和合。",
        "trait": "阻",
    },
    "蹇": {
        "valve": 200,
        "solenoid": 0,
        "conserv": 0.92,
        "strategy": "山阻水险，反身修德；见险而止，待援。",
        "trait": "阻",
    },
    "解": {
        "valve": 460,
        "solenoid": 1,
        "conserv": 0.58,
        "strategy": "雷雨作解，赦过宥罪；解难宜宽宜早。",
        "trait": "通",
    },
    "损": {
        "valve": 380,
        "solenoid": 0,
        "conserv": 0.72,
        "strategy": "山下有泽，惩忿窒欲；损上益下。",
        "trait": "稳",
    },
    "益": {
        "valve": 520,
        "solenoid": 1,
        "conserv": 0.52,
        "strategy": "风雷激荡，见善则迁；损上益下，与时偕行。",
        "trait": "通",
    },
    "夬": {
        "valve": 540,
        "solenoid": 1,
        "conserv": 0.52,
        "strategy": "泽决于天，健而说决；决而不过，防小人。",
        "trait": "盛",
    },
    "姤": {
        "valve": 350,
        "solenoid": 0,
        "conserv": 0.75,
        "strategy": "天下风行，施命诰四；遇而慎，防女壮。",
        "trait": "阻",
    },
    "萃": {
        "valve": 420,
        "solenoid": 1,
        "conserv": 0.65,
        "strategy": "泽聚于地，除戎器戒；聚而有防，不虞。",
        "trait": "通",
    },
    "升": {
        "valve": 500,
        "solenoid": 1,
        "conserv": 0.54,
        "strategy": "地中生木，积小高大；柔顺渐进。",
        "trait": "渐",
    },
    "困": {
        "valve": 200,
        "solenoid": 0,
        "conserv": 0.92,
        "strategy": "泽中无水，致命遂志；困而不失其正。",
        "trait": "阻",
    },
    "井": {
        "valve": 420,
        "solenoid": 1,
        "conserv": 0.65,
        "strategy": "木上有水，养民不穷；井养而不穷，修己。",
        "trait": "通",
    },
    "革": {
        "valve": 480,
        "solenoid": 1,
        "conserv": 0.55,
        "strategy": "水火相息，治历明时；革而信，顺天应人。",
        "trait": "盛",
    },
    "鼎": {
        "valve": 520,
        "solenoid": 1,
        "conserv": 0.52,
        "strategy": "木助火烹，正位凝命；鼎新养贤。",
        "trait": "通",
    },
    "震": {
        "valve": 420,
        "solenoid": 1,
        "conserv": 0.65,
        "strategy": "重雷相叠，恐惧修省；动而慎，不丧匕鬯。",
        "trait": "稳",
    },
    "艮": {
        "valve": 380,
        "solenoid": 0,
        "conserv": 0.70,
        "strategy": "双山重叠，时止则止；止而安，不随。",
        "trait": "稳",
    },
    GUA_JIAN: {
        "valve": 350,
        "solenoid": 1,
        "conserv": 0.65,
        "strategy": "缓进，逐步放开，循序渐进，禁止猛冲",
        "trait": "渐",
    },
    "归妹": {
        "valve": 350,
        "solenoid": 0,
        "conserv": 0.75,
        "strategy": "泽上有雷，永终知敝；婚嫁以正，慎终。",
        "trait": "阻",
    },
    "丰": {
        "valve": 540,
        "solenoid": 1,
        "conserv": 0.52,
        "strategy": "雷电皆至，折狱致刑；丰盛知止，防日中则昃。",
        "trait": "盛",
    },
    "旅": {
        "valve": 350,
        "solenoid": 0,
        "conserv": 0.78,
        "strategy": "山上有火，明慎用刑；旅而守正，不留。",
        "trait": "阻",
    },
    "巽": {
        "valve": 440,
        "solenoid": 1,
        "conserv": 0.60,
        "strategy": "随风申命，申命行事；柔顺入，不卑。",
        "trait": "通",
    },
    "兑": {
        "valve": 460,
        "solenoid": 1,
        "conserv": 0.58,
        "strategy": "丽泽讲习，朋友讲习；悦而正，不谄。",
        "trait": "通",
    },
    "涣": {
        "valve": 450,
        "solenoid": 1,
        "conserv": 0.60,
        "strategy": "风行水上，享帝立庙；涣散而聚人心。",
        "trait": "通",
    },
    "节": {
        "valve": 400,
        "solenoid": 1,
        "conserv": 0.68,
        "strategy": "泽上有水，制数度德；节而有度，不苦。",
        "trait": "稳",
    },
    "中孚": {
        "valve": 470,
        "solenoid": 1,
        "conserv": 0.55,
        "strategy": "泽上有风，信及豚鱼；诚信中正。",
        "trait": "通",
    },
    GUA_XIAOGUO: {
        "valve": 400,
        "solenoid": 1,
        "conserv": 0.70,
        "strategy": "震荡削峰，守中纠偏，不跟随脉冲剧烈切换",
        "trait": "稳",
    },
    "既济": {
        "valve": 500,
        "solenoid": 1,
        "conserv": 0.55,
        "strategy": "水火相交，思患预防；既济守成，防乱。",
        "trait": "通",
    },
    "未济": {
        "valve": 460,
        "solenoid": 1,
        "conserv": 0.60,
        "strategy": "火水未交，慎辨物方；未济慎处，各安其位。",
        "trait": "通",
    },
    GUA_UNKNOWN: {
        "valve": 300,
        "solenoid": 0,
        "conserv": 0.80,
        "strategy": "维持原状，静观观测",
        "trait": "待",
    },
}

# 元卦八卦（三爻，自下而上）
YUAN_QIAN = "乾"
YUAN_DUI = "兑"
YUAN_LI = "离"
YUAN_ZHEN = "震"
YUAN_XUN = "巽"
YUAN_KAN = "坎"
YUAN_GEN = "艮"
YUAN_KUN = "坤"
YUAN_UNKNOWN = "未知"

# 元卦修正规则：
# amp      : 幅度系数，乘到基础阀位上（>1 放开，<1 收敛）
# conserv  : 保守度加成，叠加到基础保守度上
# modify   : 修正取向文字
# 高危本卦下，本表不生效。
YUAN_MODIFIER = {
    YUAN_QIAN: {"amp": 1.15, "conserv": -0.10, "modify": "顺而助之：大势兴盛，可适度放开余量"},
    YUAN_DUI: {"amp": 1.05, "conserv": -0.05, "modify": "和悦轻放：通路轻松，小幅放开"},
    YUAN_LI:  {"amp": 1.00, "conserv": 0.00, "modify": "依附稳态：依托稳定基底微调"},
    YUAN_ZHEN:{"amp": 1.00, "conserv": 0.05, "modify": "随动守基：稳住基底，不跟随冲击震荡"},
    YUAN_XUN: {"amp": 0.95, "conserv": 0.00, "modify": "渗透缓调：轻柔持续，不用猛力"},
    YUAN_KAN: {"amp": 0.80, "conserv": 0.20, "modify": "守静自保：收敛收缩，保留实力"},
    YUAN_GEN: {"amp": 0.70, "conserv": 0.30, "modify": "宜止早退：逐步退藏，及早收手"},
    YUAN_KUN: {"amp": 0.75, "conserv": 0.25, "modify": "慎而收之：蓄养阶段，保守守藏，不冒进"},
    YUAN_UNKNOWN: {"amp": 1.00, "conserv": 0.00, "modify": "守常不变：不做修正"},
}

# 周文王序六十四卦名（供二期扩充匹配表使用，一期策略只填上述六卦）
SIXTY_FOUR_NAMES = [
    "乾", "坤", "屯", "蒙", "需", "讼", "师", "比",
    "小畜", "履", "泰", "否", "同人", "大有", "谦", "豫",
    "随", "蛊", "临", "观", "噬嗑", "贲", "剥", "复",
    "无妄", "大畜", "颐", "大过", "坎", "离", "咸", "恒",
    "遁", "大壮", "晋", "明夷", "家人", "睽", "蹇", "解",
    "损", "益", "夬", "姤", "萃", "升", "困", "井",
    "革", "鼎", "震", "艮", "渐", "归妹", "丰", "旅",
    "巽", "兑", "涣", "节", "中孚", "小过", "既济", "未济",
]
#（注：内容由AI生成）
