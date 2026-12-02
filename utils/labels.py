"""Chinese display labels for values stored by the demo."""

from datetime import date

CATEGORIES = {
    "Outerwear": "户外服装",
    "Footwear": "鞋靴",
    "Camping": "露营装备",
    "Packs": "背包",
    "Accessories": "配件",
}
LOCATIONS = {
    "Reno DC": "里诺配送中心",
    "Columbus DC": "哥伦布配送中心",
    "Allentown DC": "阿伦敦配送中心",
}
PRODUCTS = {
    "Summit insulated jacket": "峰顶保暖夹克",
    "Ridge rain shell": "山脊防雨外套",
    "Fjell down vest": "菲耶尔羽绒背心",
    "Trailhead fleece": "步道抓绒衣",
    "Talus hiking boot": "岩坡徒步靴",
    "Basecamp winter boot": "营地冬靴",
    "Scree trail runner": "碎石越野跑鞋",
    "Ultralight 2P tent": "超轻双人帐篷",
    "Ember sleeping bag": "余烬睡袋",
    "Trail stove kit": "便携炉具套装",
    "Daybreak 24L daypack": "破晓 24 升日用背包",
    "Traverse 55L pack": "穿越 55 升登山背包",
    "Merino beanie": "美利奴羊毛帽",
    "Trekking poles": "登山杖",
    "Headlamp 400 lm": "400 流明头灯",
}
SUPPLIERS = {
    "Northline Textiles": "北线纺织",
    "Alder & Pine Mfg": "桤木松林制造",
    "Granite Peak Supply": "岩峰供应",
    "Bluewater Trading": "蓝水贸易",
    "Summit Gear Works": "峰顶装备",
}
REVIEWERS = {
    "Maya Lin": "玛雅·林",
    "Omar Haddad": "奥马尔·哈达德",
    "Jess Park": "杰丝·帕克",
    "Tomás Ruiz": "托马斯·鲁伊斯",
    "Guest planner": "访客计划员",
    "Cairn planning": "凯恩计划团队",
}
PRIORITIES = {"Critical": "紧急", "High": "高", "Normal": "普通"}
FLAGS = {
    "Over cap": "超金额上限",
    "Low confidence": "置信度偏低",
    "New supplier": "新供应商",
    "Demand spike": "需求激增",
    "Due today": "今日截止",
}
DECISIONS = {"approve": "批准", "hold": "暂缓", "reject": "驳回"}
OUTCOMES = {
    "Approved": "按建议批准",
    "Approved with changes": "调整后批准",
    "Rejected": "已驳回",
    "Held": "已暂缓",
}
STATUSES = {"approved": "已批准", "held": "已暂缓", "rejected": "已驳回"}
DATE_FORMAT = "M[月]D[日] HH:mm"


def month_day(value: date) -> str:
    return f"{value.month}月{value.day}日"
