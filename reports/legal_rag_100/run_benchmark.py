"""法律法规知识库 RAG 100 题真实模型评测器。

每题通过运行中的 /api/chat/ask 调用真实 qwen3:8b，采用独立会话并在记录结果后删除测试会话。
评分：关键要点 50 分、目标法律检索 20 分、引用可追溯 20 分、服务与回答格式 10 分。
"""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
import re
import time
import unicodedata

import requests


BASE = "http://127.0.0.1:5000"
KNOWLEDGE_BASE_ID = 2
HERE = Path(__file__).resolve().parent
CASES_FILE = HERE / "cases.json"
RESULTS_FILE = HERE / "results.jsonl"

AP = "中华人民共和国行政处罚法"
AL = "中华人民共和国行政许可法_20190423"
LIT = "中华人民共和国行政诉讼法_20170627"
AC = "中华人民共和国行政强制法_20110630"
AR = "中华人民共和国行政复议法_20230901"


def case(code, law, article, difficulty, question, *groups):
    """构造一道带标准答案关键词组的测试用例。"""
    return {
        "id": code,
        "law": law,
        "article": article,
        "difficulty": difficulty,
        "question": question,
        "required_groups": [list(group) for group in groups],
    }


CASES = [
    # 行政处罚法 20 题
    case("AP-01", AP, "第九条", "基础", "行政处罚法规定的行政处罚种类有哪些？", ["警告", "通报批评"], ["罚款", "没收违法所得"], ["暂扣许可证件", "降低资质等级", "吊销许可证件"], ["限制开展生产经营活动", "责令停产停业", "责令关闭", "限制从业"], ["行政拘留"], ["其他行政处罚"]),
    case("AP-02", AP, "第十条", "基础", "限制人身自由的行政处罚只能由什么设定？", ["法律设定", "法律"]),
    case("AP-03", AP, "第五十一条", "基础", "行政处罚简易程序在什么情况下可以适用？", ["违法事实确凿", "事实确凿"], ["法定依据"], ["二百元以下", "200元以下", "200元"], ["三千元以下", "3000元以下", "3000元"], ["警告"]),
    case("AP-04", AP, "第六十四条", "基础", "当事人要求行政处罚听证的，应当在什么期限内提出？", ["五日", "5日", "五天内", "5天内"]),
    case("AP-05", AP, "第六十四条", "基础", "行政机关举行行政处罚听证，应当提前几日通知当事人？", ["七日", "7日", "七天", "7天"]),
    case("AP-06", AP, "第六十条", "基础", "行政处罚案件立案后，行政机关一般应在多长时间内作出处罚决定？", ["九十日", "90日", "九十天", "90天"]),
    case("AP-07", AP, "第七条", "基础", "当事人对行政处罚不服，可以通过哪些法律途径维权？", ["行政复议"], ["行政诉讼"]),
    case("AP-08", AP, "第五十二条", "中等", "执法人员当场作出行政处罚决定时，应当向当事人履行哪些程序？", ["出示执法证件", "执法证件"], ["填写", "预定格式"], ["当场交付", "当场交付当事人"]),
    case("AP-09", AP, "第四十一条", "中等", "行政机关利用电子技术监控设备收集违法事实，对设备有什么要求？", ["法制和技术审核", "审核"], ["设置地点", "地点"], ["向社会公布", "社会公布"]),
    case("AP-10", AP, "第三十条", "基础", "不满十四周岁的未成年人有违法行为，应如何处理？", ["十四周岁", "十四岁", "14周岁", "14岁"], ["不予行政处罚", "不予处罚"], ["监护人", "管教"]),
    case("AP-11", AP, "第三十六条", "基础", "违法行为一般几年内未被发现不再给予行政处罚？涉及公民生命健康安全、金融安全且有危害后果的呢？", ["二年", "2年", "两年"], ["五年", "5年", "五年"]),
    case("AP-12", AP, "第三十二条", "基础", "当事人受他人胁迫或者诱骗实施违法行为，处罚时应当如何处理？", ["从轻"], ["减轻"]),
    case("AP-13", AP, "第三十三条", "基础", "违法行为轻微并及时改正，没有造成危害后果的，是否给予行政处罚？", ["不予行政处罚", "不予处罚"]),
    case("AP-14", AP, "第二十九条", "基础", "对当事人的同一个违法行为，能否给予两次以上罚款？", ["不得给予两次以上罚款", "不得给予两次以上的罚款", "不得两次以上罚款", "不得重复罚款", "不能给予两次以上罚款"]),
    case("AP-15", AP, "第五十一条", "基础", "行政处罚简易程序中，对公民和对法人分别适用多少罚款额度？", ["公民", "二百元", "200元", "二百", "200"], ["法人", "其他组织", "三千元", "3000元", "三千", "3000"]),
    case("AP-16", AP, "第五十八条", "中等", "重大公共利益、疑难复杂等案件作出处罚决定前，未经什么程序不得作出决定？", ["法制审核"], ["不得作出", "不得作出决定"]),
    case("AP-17", AP, "第六十一条", "基础", "行政处罚决定书当事人不在场时，行政机关应在多少日内送达？", ["七日", "7日", "七天", "7天"]),
    case("AP-18", AP, "第三十条", "基础", "已满十四周岁不满十八周岁的未成年人违法，应当如何处罚？", ["十四周岁", "十四岁", "14周岁", "14岁"], ["十八周岁", "十八岁", "18周岁", "18岁"], ["从轻"], ["减轻"]),
    case("AP-19", AP, "第四十二条", "基础", "行政处罚执法人员一般不得少于几人？", ["不得少于两人", "不得少于2人", "两人以上", "2人以上", "不少于两人", "不少于2人"]),
    case("AP-20", AP, "第四十八条", "中等", "具有社会影响的行政处罚决定被变更、撤销或确认违法后，应在几日内撤回信息？", ["三日", "3日", "三天", "3天"]),

    # 行政许可法 20 题
    case("AL-01", AL, "第二条", "基础", "行政许可法所称的行政许可，是如何定义的？", ["申请"], ["依法审查", "审查"], ["准予", "特定活动"]),
    case("AL-02", AL, "第五条", "基础", "设定和实施行政许可应当遵循哪些基本原则？", ["公开"], ["公平"], ["公正"], ["非歧视"]),
    case("AL-03", AL, "第九条", "基础", "依法取得的行政许可能否转让？", ["不得转让", "不能转让"]),
    case("AL-04", AL, "第十五条", "中等", "省级政府规章设定的临时性行政许可实施满几年需要继续实施的，应提请制定地方性法规？", ["一年", "1年", "满一年", "满1年"]),
    case("AL-05", AL, "第十七条", "基础", "除法律、行政法规、地方性法规和省级政府规章外，其他规范性文件能否设定行政许可？", ["不得设定", "一律不得", "不能设定"]),
    case("AL-06", AL, "第二十九条", "基础", "申请人是否可以委托代理人提出行政许可申请？", ["可以委托代理人", "可以委托", "委托代理人"]),
    case("AL-07", AL, "第三十二条", "基础", "行政许可申请材料存在可以当场更正的错误，行政机关应如何处理？", ["当场更正", "允许当场更正"]),
    case("AL-08", AL, "第三十二条", "基础", "申请材料不齐全或者不符合法定形式，行政机关最迟应在几日内一次性告知补正内容？", ["五日内", "5日内", "五日", "5日", "五天", "5天"], ["一次性告知", "一次告知", "全部内容"]),
    case("AL-09", AL, "第四十二条", "基础", "除当场决定外，行政机关一般应在受理后多少日内作出行政许可决定？经负责人批准最多延长多少日？", ["二十日", "20日", "二十天", "20天"], ["十日", "10日", "十天", "10天"]),
    case("AL-10", AL, "第四十二条", "中等", "行政许可采取统一办理、联合办理或集中办理的，办理时间一般不得超过多少日？", ["四十五日", "45日", "四十五天", "45天"]),
    case("AL-11", AL, "第四十四条", "基础", "行政机关作出准予行政许可决定后，应在多少日内颁发、送达许可证件？", ["十日", "10日", "十天", "10天"]),
    case("AL-12", AL, "第四十五条", "中等", "行政许可决定依法需要听证、检验、检测、专家评审的，所需时间是否计入法定办理期限？", ["不计算", "不计入", "不包括"]),
    case("AL-13", AL, "第四十七条", "中等", "行政许可听证中，申请人应在被告知听证权利后几日内提出申请？行政机关应在几日内组织听证？", ["五日", "5日", "五天内", "5天内"], ["二十日", "20日", "二十天内", "20天内"]),
    case("AL-14", AL, "第四十八条", "基础", "行政机关举行行政许可听证，应提前几日通知申请人、利害关系人？", ["七日", "7日", "七天", "7天"]),
    case("AL-15", AL, "第五十条", "中等", "被许可人需要延续行政许可有效期，应在有效期届满多少日前提出申请？行政机关逾期未作决定如何处理？", ["三十日", "30日", "三十天", "30天"], ["视为准予延续", "视为准予", "准予延续"]),
    case("AL-16", AL, "第五十八条", "基础", "行政机关实施行政许可原则上能否收取费用？", ["不得收取任何费用", "不得收取费用", "不得收费", "原则上不收费"]),
    case("AL-17", AL, "第五十七条", "中等", "有数量限制的行政许可，多个申请均符合法定条件时，行政机关应按什么顺序决定？", ["受理行政许可申请的先后顺序", "受理申请的先后顺序", "先后顺序", "先来后到"]),
    case("AL-18", AL, "第七十八条", "中等", "申请人隐瞒情况或提供虚假材料，取得公共安全、人身健康等许可的，几年内不得再次申请？", ["一年内", "1年内", "一年", "1年"]),
    case("AL-19", AL, "第七十九条", "中等", "被许可人以欺骗、贿赂取得直接关系公共安全、人身健康的行政许可，几年内不得再次申请？", ["三年内", "3年内", "三年", "3年"]),
    case("AL-20", AL, "第七十条", "基础", "行政许可有效期届满未延续的，行政机关应当依法办理什么手续？", ["注销"]),

    # 行政诉讼法 20 题
    case("LIT-01", LIT, "第四十六条", "基础", "公民、法人直接向人民法院提起行政诉讼，一般应在知道或应当知道行政行为之日起几个月内提出？", ["六个月", "6个月", "六个月内", "6个月内"]),
    case("LIT-02", LIT, "第四十五条", "基础", "不服行政复议决定，应在收到复议决定书之日起多少日内向法院起诉？", ["十五日", "15日", "十五天内", "15天内"]),
    case("LIT-03", LIT, "第四十五条", "中等", "复议机关逾期不作决定，申请人可在复议期满之日起多少日内起诉？", ["十五日", "15日", "十五天内", "15天内"]),
    case("LIT-04", LIT, "第四十六条", "基础", "因不动产提起诉讼，自行政行为作出之日起超过多少年法院不予受理？", ["二十年", "20年"]),
    case("LIT-05", LIT, "第二十条", "基础", "因不动产提起的行政诉讼，由哪里的法院管辖？", ["不动产所在地"]),
    case("LIT-06", LIT, "第十九条", "中等", "对限制人身自由的行政强制措施不服起诉，哪些地方的法院有管辖权？", ["被告所在地"], ["原告所在地"]),
    case("LIT-07", LIT, "第三十四条", "基础", "行政诉讼中，被诉行政行为的举证责任原则上由谁承担？", ["被告"], ["举证责任"]),
    case("LIT-08", LIT, "第三十五条", "基础", "行政诉讼过程中，被告及其诉讼代理人能否自行向原告、第三人和证人收集证据？", ["不得自行", "不能自行", "不得", "不能"]),
    case("LIT-09", LIT, "第六十条", "中等", "人民法院审理行政案件是否适用调解？哪些案件可以调解？", ["不适用调解"], ["行政赔偿", "赔偿"], ["补偿"], ["自由裁量权", "自由裁量"]),
    case("LIT-10", LIT, "第十四条", "基础", "第一审行政案件原则上由哪一级人民法院管辖？", ["基层人民法院", "基层法院"]),
    case("LIT-11", LIT, "第十五条", "基础", "海关处理的第一审行政案件由哪一级法院管辖？", ["中级人民法院", "中级法院"]),
    case("LIT-12", LIT, "第五十八条", "基础", "被告经传票传唤无正当理由拒不到庭，或未经许可中途退庭的，法院可以如何处理？", ["缺席判决"]),
    case("LIT-13", LIT, "第五十八条", "基础", "原告经传票传唤无正当理由拒不到庭，或未经许可中途退庭的，法院可以如何处理？", ["按撤诉处理", "按照撤诉处理", "视为撤诉"]),
    case("LIT-14", LIT, "第五十一条", "基础", "法院当场不能判定是否符合起诉条件的，应在几日内决定是否立案？", ["七日", "7日", "七天内", "7天内"]),
    case("LIT-15", LIT, "第六十七条", "中等", "法院应在立案后几日内将起诉状副本发送被告？被告应在收到后几日内提交证据和答辩状？", ["五日", "5日", "五天内", "5天内"], ["十五日", "15日", "十五天内", "15天内"]),
    case("LIT-16", LIT, "第八十一条", "基础", "人民法院一般应在立案之日起多少个月内作出第一审判决？", ["六个月", "6个月", "六个月内", "6个月内"]),
    case("LIT-17", LIT, "第八十三条", "中等", "适用简易程序审理的第一审行政案件，应在立案之日起多少日内审结？", ["四十五日", "45日", "四十五天", "45天"]),
    case("LIT-18", LIT, "第八十五条", "基础", "不服第一审行政判决和裁定，上诉期限分别是多少日？", ["判决", "十五日", "15日", "十五天内", "15天内"], ["裁定", "十日", "10日", "十天内", "10天内"]),
    case("LIT-19", LIT, "第八十八条", "基础", "人民法院审理上诉行政案件，一般应在收到上诉状之日起几个月内作出终审判决？", ["三个月", "3个月", "三个月内", "3个月内"]),
    case("LIT-20", LIT, "第一百零二条", "基础", "行政诉讼的诉讼费用原则上由谁承担？", ["败诉方", "败诉一方", "败诉"]),

    # 行政强制法 20 题
    case("AC-01", AC, "第二条", "基础", "行政强制法所称的行政强制包括哪两类？", ["行政强制措施", "强制措施"], ["行政强制执行", "强制执行"]),
    case("AC-02", AC, "第九条", "基础", "行政强制措施包括哪些种类？", ["限制公民人身自由", "限制人身自由"], ["查封"], ["扣押"], ["冻结存款", "冻结汇款", "冻结存款、汇款"]),
    case("AC-03", AC, "第十二条", "基础", "行政强制执行有哪些主要方式？", ["加处罚款", "滞纳金"], ["划拨存款", "划拨"], ["拍卖"], ["排除妨碍", "恢复原状"], ["代履行"]),
    case("AC-04", AC, "第十条", "基础", "行政强制措施应当由什么层级的规范设定？", ["法律设定", "由法律", "法律"]),
    case("AC-05", AC, "第十三条", "基础", "行政强制执行由什么设定？法律没有规定行政机关强制执行时，行政机关应如何处理？", ["法律设定", "由法律规定", "法律"], ["申请人民法院", "人民法院强制执行"]),
    case("AC-06", AC, "第十九条", "基础", "情况紧急当场实施行政强制措施后，执法人员应在多少小时内向负责人报告并补办批准手续？", ["二十四小时", "24小时", "二十四小时内", "24小时内"]),
    case("AC-07", AC, "第二十五条", "基础", "查封、扣押的期限一般不得超过多少日？情况复杂经批准最多可延长多少日？", ["三十日", "30日", "三十天", "30天"], ["延长", "延长期限", "可以延长"]),
    case("AC-08", AC, "第三十二条", "中等", "冻结存款、汇款后，行政机关一般应在多少日内作出处理或解除冻结决定？情况复杂最多延长多少日？", ["三十日", "30日", "三十天", "30天"], ["延长", "延长期限", "可以延长"]),
    case("AC-09", AC, "第三十一条", "基础", "作出冻结存款、汇款决定后，行政机关应在几日内向当事人交付冻结决定书？", ["三日", "3日", "三天", "3天"]),
    case("AC-10", AC, "第二十三条", "基础", "行政机关能否查封、扣押公民个人及其所扶养家属的生活必需品？", ["不得查封", "不得扣押", "不得查封、扣押", "不能查封", "不能扣押"], ["生活必需品"]),
    case("AC-11", AC, "第二十三条", "基础", "当事人的场所、设施或财物已被其他国家机关依法查封的，行政机关能否再次查封？", ["不得重复查封", "不能重复查封", "不得再次查封", "不得重复"]),
    case("AC-12", AC, "第二十六条", "中等", "因查封、扣押发生的保管费用由谁承担？", ["行政机关承担", "由行政机关", "行政机关"]),
    case("AC-13", AC, "第三十五条", "基础", "行政机关作出强制执行决定前，应当事先对当事人采取什么措施？应采用什么形式？", ["催告"], ["书面形式", "书面"]),
    case("AC-14", AC, "第四十三条", "基础", "行政机关能否在夜间或者法定节假日实施行政强制执行？何种情况例外？", ["不得", "不能"], ["夜间"], ["法定节假日"], ["情况紧急", "紧急情况"]),
    case("AC-15", AC, "第四十三条", "基础", "行政机关能否对居民生活采取停止供水、供电、供热、供燃气等方式迫使履行行政决定？", ["不得", "不能"], ["居民生活"], ["停止供水", "供水", "供电", "供热", "供燃气"]),
    case("AC-16", AC, "第四十五条", "基础", "行政机关加处罚款或者滞纳金的数额有什么上限？", ["不得超出", "不得超过", "不能超出", "不能超过", "不超过"], ["金钱给付义务", "本金", "罚款或者滞纳金"]),
    case("AC-17", AC, "第五十三条", "基础", "没有行政强制执行权的行政机关申请法院强制执行，应自期限届满之日起几个月内提出？", ["三个月", "3个月", "三个月内", "3个月内"]),
    case("AC-18", AC, "第五十四条", "中等", "行政机关申请法院强制执行前应催告，催告书送达多少日后仍不履行才能申请？", ["十日", "10日", "十天后", "10天后"]),
    case("AC-19", AC, "第五十二条", "中等", "需要立即清除道路、河道、航道或公共场所的遗洒物、障碍物、污染物，当事人不能清除时，行政机关可以如何处理？", ["立即实施代履行", "立即代履行", "立即代履行"]),
    case("AC-20", AC, "第四十二条", "中等", "行政强制执行中，行政机关能否与当事人达成执行协议？可以约定哪些内容或措施？", ["执行协议"], ["分阶段履行"], ["减免", "减少", "减免加处罚款", "减免滞纳金"]),

    # 行政复议法 20 题
    case("AR-01", AR, "第二十条", "基础", "公民、法人申请行政复议的一般期限是多少日？", ["六十日", "60日", "六十天内", "60天内"]),
    case("AR-02", AR, "第二十一条", "基础", "因不动产提出的行政复议申请，自行政行为作出之日起超过多少年不予受理？", ["二十年", "20年"]),
    case("AR-03", AR, "第三十条", "基础", "行政复议机关收到行政复议申请后，应在几日内进行审查并决定是否受理？", ["五日", "5日", "五天内", "5天内"]),
    case("AR-04", AR, "第三十一条", "中等", "行政复议材料不齐需补正的，复议机关应在几日内书面通知？申请人应在收到通知后几日内补正？", ["五日", "5日", "五天内", "5天内"], ["十日", "10日", "十天内", "10天内"]),
    case("AR-05", AR, "第十二条", "基础", "对行政机关就民事纠纷作出的调解不服，能否申请行政复议？", ["不属于行政复议范围", "不属于", "不能申请", "不可以申请", "不能申请行政复议", "不可以申请行政复议"]),
    case("AR-06", AR, "第二十三条", "中等", "对当场作出的行政处罚决定不服，是否必须先申请行政复议才能起诉？", ["先申请行政复议", "先向行政复议机关", "应先申请行政复议", "应当先", "复议前置"]),
    case("AR-07", AR, "第六十二条", "基础", "普通程序审理的行政复议案件，一般应在受理后多少日内作出决定？情况复杂最多延长多少日？", ["六十日", "60日", "六十天", "60天"], ["延长", "延长期限", "可以适当延长"]),
    case("AR-08", AR, "第六十二条", "基础", "适用简易程序审理的行政复议案件，应在受理之日起多少日内作出行政复议决定？", ["三十日", "30日", "三十天内", "30天内"]),
    case("AR-09", AR, "第五十三条", "中等", "哪些情形可以适用行政复议简易程序？", ["当场作出"], ["警告", "通报批评"], ["三千元以下", "3000元以下", "三千元", "3000元"], ["政府信息公开"]),
    case("AR-10", AR, "第五十一条", "基础", "行政复议机构组织听证，应于举行听证几日前书面通知当事人？", ["五日", "5日", "五日前", "5日前", "五天", "5天"]),
    case("AR-11", AR, "第四十八条", "中等", "普通程序行政复议中，复议机构应在受理后几日内把申请书副本送被申请人？被申请人应在收到后几日内书面答复？", ["七日", "7日", "七天内", "7天内"], ["十日", "10日", "十天内", "10天内"]),
    case("AR-12", AR, "第五十四条", "中等", "简易程序行政复议中，复议机构应在受理后几日内发送申请书副本？被申请人应在收到后几日内答复？", ["三日", "3日", "三天", "3天"], ["五日", "5日", "五天内", "5天内"]),
    case("AR-13", AR, "第四十二条", "基础", "行政复议期间，被申请行政行为是否停止执行？", ["不停止执行", "原则上不停止", "不停止"]),
    case("AR-14", AR, "第四十四条", "基础", "行政复议中，被申请人对行政行为的哪些方面承担举证责任？", ["被申请人"], ["合法性"], ["适当性"], ["举证责任"]),
    case("AR-15", AR, "第八十七条", "基础", "行政复议机关受理行政复议申请，能否向申请人收取费用？", ["不得", "不能"], ["收取任何费用", "收取费用", "收费"]),
    case("AR-16", AR, "第八十八条", "中等", "行政复议法关于三日、五日、七日、十日的规定，是自然日还是工作日？是否包含法定休假日？", ["工作日"], ["不含法定休假日", "不含法定节假日", "不包括法定休假日", "不包括法定节假日"]),
    case("AR-17", AR, "第七十五条", "基础", "行政复议决定书何时发生法律效力？", ["一经送达", "送达", "送达之日"], ["发生法律效力", "生效", "法律效力"]),
    case("AR-18", AR, "第七十三条", "中等", "行政复议调解书具备什么条件后具有法律效力？", ["签字", "签章"], ["行政复议机关", "印章"], ["法律效力", "生效"]),
    case("AR-19", AR, "第七十六条", "中等", "行政复议意见书发出后，有关机关应在收到之日起多少日内报送纠正情况？", ["六十日", "60日", "六十天内", "60天内"]),
    case("AR-20", AR, "第九十条", "基础", "现行中华人民共和国行政复议法自什么时候起施行？", ["2024年1月1日", "2024年一月一日", "2024-01-01"]),
]


LAWS = [AP, AL, LIT, AC, AR]


def normalize(text: str) -> str:
    """统一全角半角、大小写并去掉空白标点，降低模型措辞变化对关键词判定的影响。"""
    text = unicodedata.normalize("NFKC", text or "").lower()
    return re.sub(r"[\s，。；、：:,.!?！？“”\"'（）()《》〈〉\-—_…]+", "", text)


def evaluate(case_item: dict, response: dict | None, http_status: int, wall_seconds: float) -> dict:
    """按要点、检索、引用和格式四维评分，并给出可审计的失败原因。"""
    data = response or {}
    answer = data.get("answer") or ""
    normalized_answer = normalize(answer)
    group_results = []
    for synonyms in case_item["required_groups"]:
        normalized_synonyms = [normalize(item) for item in synonyms]
        matched = next((item for item in normalized_synonyms if item and item in normalized_answer), None)
        group_results.append({"synonyms": synonyms, "matched": bool(matched), "matched_by": matched})
    matched_count = sum(1 for item in group_results if item["matched"])
    all_groups = matched_count == len(group_results)

    sources = data.get("sources") or []
    titles = [item.get("title", "") for item in sources]
    expected = case_item["law"]
    source_hit = expected in titles
    top1_hit = bool(titles) and titles[0] == expected
    retrieval_score = 20 if top1_hit else 12 if source_hit else 0
    correctness_score = round(50 * matched_count / max(1, len(group_results)), 1)

    citations = [int(value) for value in re.findall(r"\[资料(\d+)\]", answer)]
    grounded = any(1 <= value <= len(sources) and sources[value - 1].get("title") == expected for value in citations)
    citation_score = 20 if grounded else 0
    answered_by = data.get("answered_by") or ""
    model_ok = http_status == 200 and answered_by == "qwen3:8b" and bool(answer.strip())
    format_score = 10 if model_ok else 0
    total_score = round(correctness_score + retrieval_score + citation_score + format_score, 1)
    refusal = any(normalize(phrase) in normalized_answer for phrase in ("没有找到足够", "暂时没有找到", "未找到相关信息", "无法回答", "没有可检索的资料"))
    passed = bool(model_ok and all_groups and source_hit and grounded and not refusal)

    failures = []
    if not model_ok:
        failures.append("模型/接口异常")
    if refusal:
        failures.append("错误拒答")
    if not all_groups:
        failures.append("要点缺失或错误")
    if not source_hit:
        failures.append("未召回目标法律")
    elif not top1_hit:
        failures.append("目标法律非第一来源")
    if not grounded:
        failures.append("引用未落到目标法律")

    return {
        "id": case_item["id"],
        "law": expected,
        "article": case_item["article"],
        "difficulty": case_item["difficulty"],
        "question": case_item["question"],
        "http_status": http_status,
        "wall_seconds": round(wall_seconds, 2),
        "latency_ms": data.get("latency_ms"),
        "answered_by": answered_by,
        "answer": answer,
        "sources": sources,
        "citations": citations,
        "group_results": group_results,
        "groups_matched": matched_count,
        "groups_total": len(group_results),
        "all_groups": all_groups,
        "source_hit": source_hit,
        "top1_hit": top1_hit,
        "grounded_citation": grounded,
        "refusal": refusal,
        "model_ok": model_ok,
        "scores": {"correctness": correctness_score, "retrieval": retrieval_score, "citation": citation_score, "format": format_score, "total": total_score},
        "passed": passed,
        "failures": failures,
    }


def main():
    """生成题库、顺序执行真实问答并增量保存 JSONL，支持从已完成题号继续。"""
    parser = argparse.ArgumentParser()
    parser.add_argument("--delay", type=float, default=0.3, help="between-request cooldown seconds")
    args = parser.parse_args()
    assert len(CASES) == 100, len(CASES)
    assert len({item["id"] for item in CASES}) == 100
    assert all(sum(1 for item in CASES if item["law"] == law) == 20 for law in LAWS)
    CASES_FILE.write_text(json.dumps(CASES, ensure_ascii=False, indent=2), encoding="utf-8")

    session = requests.Session()
    login = session.post(BASE + "/api/auth/login", json={"username": "user", "password": "123456"}, timeout=20)
    login.raise_for_status()
    token = login.json()["data"]["token"]
    headers = {"Authorization": f"Bearer {token}"}
    done = {}
    if RESULTS_FILE.exists():
        for line in RESULTS_FILE.read_text(encoding="utf-8").splitlines():
            if line.strip():
                item = json.loads(line)
                done[item["id"]] = item
    print(f"BENCHMARK_START total={len(CASES)} resumed={len(done)}", flush=True)
    for index, case_item in enumerate(CASES, 1):
        if case_item["id"] in done:
            continue
        started = time.perf_counter()
        http_status, payload, error = 0, None, ""
        try:
            response = session.post(BASE + "/api/chat/ask", headers=headers, json={"question": case_item["question"], "knowledge_base_id": KNOWLEDGE_BASE_ID}, timeout=300)
            http_status = response.status_code
            try:
                payload = response.json()
            except ValueError:
                payload = None
            if http_status == 200 and payload:
                data = payload["data"]
                # 立即删除该次独立测试会话，保持真实用户历史干净。
                session.delete(BASE + f"/api/chat/conversations/{data['conversation_id']}", headers=headers, timeout=20)
            else:
                error = json.dumps(payload, ensure_ascii=False)[:500] if payload else response.text[:500]
        except Exception as exc:
            error = repr(exc)
        wall_seconds = time.perf_counter() - started
        result = evaluate(case_item, payload.get("data") if isinstance(payload, dict) and payload.get("code") == 0 else None, http_status, wall_seconds)
        if error:
            result["error"] = error
        with RESULTS_FILE.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(result, ensure_ascii=False) + "\n")
        status = "PASS" if result["passed"] else "FAIL"
        print(f"[{index:03d}/100] {case_item['id']} {status} score={result['scores']['total']:.1f} groups={result['groups_matched']}/{result['groups_total']} top1={int(result['top1_hit'])} cite={int(result['grounded_citation'])} {wall_seconds:.1f}s", flush=True)
        if args.delay:
            time.sleep(args.delay)
    print("BENCHMARK_COMPLETE", flush=True)


if __name__ == "__main__":
    main()

