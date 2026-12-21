"""Conservative zero-API local length adjustment.

Only meaning-preserving separator/linker variants are proposed. Every proposal
must pass all the existing structural checks; the caller still runs the semantic
quality review. Unfixable drafts remain blocked (never pad invented claims).
"""
import re

SAFE_REPLACEMENTS={
    'en_GB':[(' - ',' '),(' – ',' '),('  ',' '),(' and ',' & '),(' & ',' and ')],
    'en_US':[(' - ',' '),(' – ',' '),('  ',' '),(' and ',' & '),(' & ',' and ')],
    'de_DE':[(' - ',' '),(' – ',' '),('  ',' '),(' und ',' & '),(' & ',' und ')],
}


def balance(title,highlight,product,assignment,validator,locale='en_GB'):
    """Return unchanged when no verifiably safe improvement exists.

    Candidate changes must not touch verbatim longtail phrases or highlight
    attributes/keywords, and must reduce the number of hard length errors.
    """
    profile=(70,75) if locale=='de_DE' else (65,75)
    targets=(profile,(120,125))
    text=[title,highlight];changes=[]
    for i,(low,high) in enumerate(targets):
        value=text[i]
        if low<=len(value)<=high or min(abs(len(value)-low),abs(len(value)-high))>5:continue
        immutable=[]
        if i==0:immutable=[str(t.get('phrase','')) for t in assignment.get('title_longtails',[])]
        else:
            for group in assignment.get('highlight_groups',[]):
                immutable.extend(str(group.get(f,'')) for f in ('attribute1','attribute2','keyword'))
        for old,new in SAFE_REPLACEMENTS.get(locale,SAFE_REPLACEMENTS['en_GB']):
            for match in list(re.finditer(re.escape(old),value,re.I)):
                start,end=match.span()
                if any(needle and any(not (end<=p or start>=p+len(needle))
                    for p in [q.start() for q in re.finditer(re.escape(needle),value,re.I)])
                    for needle in immutable):continue
                proposal=value[:start]+new+value[end:]
                if not low<=len(proposal)<=high:continue
                trial=[*text];trial[i]=proposal
                before=validator(product,text[0],text[1],assignment)
                after=validator(product,trial[0],trial[1],assignment)
                old_error={x for x in before if x.startswith('错误：') and '字符' not in x}
                new_error={x for x in after if x.startswith('错误：') and '字符' not in x}
                if new_error-old_error:continue
                text=trial;changes.append(f'{"标题" if i==0 else "亮点"}: {old!r} → {new!r}')
                break
            if low<=len(text[i])<=high:break
    return text[0],text[1],changes
