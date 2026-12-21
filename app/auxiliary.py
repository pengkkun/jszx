"""Optional, explicitly approved AG–AK bullets / generic search term suggestions."""
import re
from .llm import chat,extract_json,AIError
import json


def suggest_auxiliary(cfg,evidence,existing_bullets,existing_terms,keyword_candidates,locale='en_GB',references=None):
    context={'evidence':evidence,'old_bullets_untrusted':existing_bullets,
             'old_search_terms_untrusted':existing_terms,'verified_keyword_candidates':keyword_candidates[:70],
             'locale':locale,'UNVERIFIED_REFERENCE_SNIPPETS_NOT_FACTS':(references or [])[:6]}
    result=extract_json(chat(cfg,[{'role':'system','content':
        'Repair optional Amazon five bullet fields and generic search keywords. '
        'Old bullet text or reference examples may be keyword-stuffed, truncated or wrong; never infer unverified material, care, '
        'season, audience or performance from old copy. Use ONLY confirmed product facts. '
        'Return JSON: {"bullet_points":[five natural accurate strings],"search_terms":"...",'
        '"uncertainties":[...]}. Search terms must be relevant, non-duplicative, no brands '
        'or forbidden claims. No markdown.'},
        {'role':'user','content':json.dumps(context,ensure_ascii=False)}],max_tokens=2000,json_mode=True))
    if not isinstance(result,dict):raise AIError('附加字段模型未返回 JSON 对象')
    bullets=result.get('bullet_points',[])
    if not isinstance(bullets,list) or len(bullets)!=5 or any(not isinstance(x,str) or not x.strip() for x in bullets):
        raise AIError('五点字段必须是 5 条非空字符串')
    terms=result.get('search_terms','')
    if not isinstance(terms,str):raise AIError('后台埋词必须是文本')
    # 249-byte budget for UTF-8 is conservative, but not every product/field
    # has the same marketplace constraints. Require user checking.
    issues=[]
    if len(terms.encode('utf-8'))>249:issues.append('错误：后台埋词超过 249 UTF-8 字节参考上限')
    if any(len(b)>500 for b in bullets):issues.append('提醒：某条五点文本较长，需按站点规则核验')
    issues+=['提醒：辅助字段必须在审核区人工核对后才能导出']
    return {'bullet_points':[s.strip() for s in bullets],'search_terms':terms.strip(),
            'uncertainties':result.get('uncertainties',[]),'issues':issues,'approved':False}
