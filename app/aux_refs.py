"""Retain long reference snippets from sheets such as 五大亮点 / 249字符埋词.

These are stylistic/reference materials; never treat mixed marketing text as a fact
about the current product or an approved keyword phrase.
"""
from pathlib import Path
from .excel_io import read_rows, _excel_col
from .keywords import tokens


def parse_aux_refs(path):
    refs=[]
    for sheet,rows in read_rows(path):
        kind='bullet' if ('五大亮点' in sheet or '五点' in sheet) else 'search' if '埋词' in sheet else ''
        if not kind:continue
        for r,values in enumerate(rows[1:],2):
            for c,value in enumerate(values):
                content=' '.join(str(value or '').strip().split())
                if 35<=len(content)<=600 and any(x.isalpha() for x in content):
                    refs.append({'source':f'{Path(path).name} / {sheet}!{_excel_col(c)}{r}',
                                 'kind':kind,'content':content})
    return refs


def select_refs(refs,product,max_per_kind=3):
    evidence=' '.join([product.get('category',''),
                       ' '.join(str(x) for k,x in product.get('attributes',{}).items() if not k.startswith('原'))])
    context=set(tokens(evidence))
    scored=[]
    for ref in refs:
        words=set(tokens(ref.get('content','')))
        if not words:continue
        match=len(context&words)
        if match:scored.append((match/len(words),match,ref))
    result=[]
    for kind in ('bullet','search'):
        kind_rows=[x for x in scored if x[2].get('kind')==kind]
        kind_rows.sort(key=lambda x:(-x[0],-x[1]))
        result.extend(x[2] for x in kind_rows[:max_per_kind])
    return result
