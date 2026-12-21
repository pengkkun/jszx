"""Curated examples from user-supplied historical notes, never product evidence."""
# Keep the historical examples in their original spelling, but not as accepted long-title drafts.
EXAMPLES=(
 {'id':'hist-outer-01','branch':'outerwear','source':'总结标题规范_2026-10-14 15_11_25.md / 用户提供优秀标题组','title':'Fleece Jacket Women Full Zip Teddy Coat With Hood Winter Warm Outerwear','lesson':'两个互补入口分别突出抓绒夹克全拉链和泰迪绒连帽外套；只有外层、衣长和绒面确实符合才可使用相应品类。'},
 {'id':'hist-sleep-01','branch':'sleepwear','source':'总结标题规范_2026-10-14 15_11_25.md / 用户提供优秀标题组','title':'Plush Cosplay Animal One Piece - Halloween Pyjamas Women Comfortable','lesson':'学习造型与节日需求的互补关系；现行规则须将有依据的 Halloween 与性别移至第一条长尾。单件连体服不是两件套。'},
 {'id':'hist-sport-01','branch':'bottoms','source':'总结标题规范_2026-10-14 15_11_25.md / 用户提供优秀标题组','title':'Womens Tracksuits 2 Piece Set Long Sleeve 2Xl Wide Leg Tracksuit For Women','lesson':'两个搜索入口分别覆盖套装结构与阔腿廓形；仅学习互补搜索意图。单件裤装不得借用套装、尺码或长袖等词。'},
 {'id':'hist-hero-01','branch':'*','source':'总结标题规范_2026-10-08 17_09_14.md / 用户提供优秀标题组','title':"Hey Sister, It's Really Really Nice to Meet Ya T-Shirts Short-Sleeved Top",'lesson':'优先识别具体标语或独特图案，而非泛化 Print。现行首长尾仍须有正确性别；不得复制未经确认的标语。'},
 {'id':'hist-sweat-01','branch':'sweatshirt','source':'标题1.md / 末段 LonglineTunicSweatshirtforWomen 案例（恢复空格，历史助手稿，仅学习方法）','title':'Longline Tunic Sweatshirt for Women','lesson':'以真实长款轮廓建立精准长尾，不可因词库有 Longline Jacket 就错换商品类别。'},
 {'id':'hist-de-01','branch':'*','source':'标题2.md、标题亮点2.md / 用户提供 LRQ260810503','title':'Damenpullover mit hohem Kragen – modischer Strickpullover in Uni-Farben','lesson':'学习自然语言、两搜索入口与可见高领等辨识度；德语案例不直接作为UK词库来源。'},
)

def examples_for(branch):
    return [dict(x) for x in EXAMPLES if x['branch'] in ('*',branch)]

def reference_text(branch, *, include_titles=True):
    rows=examples_for(branch)
    prefix='历史示例仅供选词策略、Hero Feature、自然度学习；不是现行合格标题，不是当前商品事实或词库来源。旧65–75/120–125字符规则废弃；现行180–195字符、双长尾与标准循环优先。不得照搬示例的材质、尺码、性别、节日或商品类别。'
    return prefix+'\n'+'\n'.join(x['id']+' | '+(x['title']+' | ' if include_titles else '')+x['lesson'] for x in rows)
