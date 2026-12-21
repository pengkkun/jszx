"""Shared, deletion-only audience derivation; never changes garment or facts."""
import re

GENDER = re.compile(r"(?<!\w)(?:women(?:['’]s|s)?|woman(?:['’]s|s)?|ladies|lady|female|men(?:['’]s|s)?|man(?:['’]s|s)?|male|girls?|boys?|damen|herren|frauen|männer|mädchen|jungen|femmes?|hommes?|mujeres?|hombres?|donne|uomini)(?!\w)",re.I)
REMOVE = re.compile(r"(?<!\w)(?:(?:for|für|pour|para|per)\s+)?"+GENDER.pattern,re.I)

def has_gender(text):
    return bool(GENDER.search(str(text or '')))

def remove_gender(text):
    text=' '.join(str(text or '').split())
    result=' '.join(REMOVE.sub(' ',text).split()).strip(' ,-')
    # Never leave an isolated country/connector in place of a genuine query.
    if not result or len(result.split())<2 or re.search(r'(?i)^(?:for|with|and|uk)$|\b(?:for|with|and|of|für|pour|para|per)$',result):return ''
    return result

def gender_variant(row):
    original=' '.join(str(row.get('phrase') or '').split())
    refs=row.get('sources') or row.get('source')
    if not refs or not has_gender(original):return None
    derived=remove_gender(original)
    if not derived or derived==original:return None
    return {**row,'phrase':derived,'audience_derivation_v132':{'original':original,'operation':'remove_gender','result':derived}}

def verify_gender_variant(row):
    info=row.get('audience_derivation_v132')
    if info is None:return True
    return isinstance(info,dict) and info.get('operation')=='remove_gender' and bool(row.get('source') or row.get('sources')) and has_gender(info.get('original')) and remove_gender(info.get('original'))==info.get('result')==row.get('phrase')

def order_gender_first(a,b):
    if not has_gender(a.get('phrase')) and has_gender(b.get('phrase')):return b,a
    return a,b

def first_tail_issues(tails):
    if not tails:return []
    t=tails[0];p=t.get('phrase','') if isinstance(t,dict) else t
    return [] if has_gender(p) else ['第一条长尾必须包含明确的性别词']
