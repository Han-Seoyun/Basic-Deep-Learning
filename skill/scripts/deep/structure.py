"""Lossless presentation repairs. Never invent an ID, score, source, or asset."""
import copy
import re

CITE = re.compile(r'\[(\d+(?:\s*,\s*\d+)*)\]')
REF = re.compile(r'^\[(\d+)\](\s+.+)$')


EXPERIMENT_NOTE = "실험 과정의 시행착오와 개선 결과"


def conclusion_index(sections):
    """Find the scientific conclusion in both old and new report layouts."""
    for i in range(len(sections) - 2, -1, -1):
        if re.search(r"결론", sections[i].get("heading", "")):
            return i
    i = len(sections) - 2
    if i > 0 and EXPERIMENT_NOTE in sections[i].get("heading", ""):
        return i - 1
    return i


def _fields(data):
    """Yield mutable parent/key pairs in rendered order, excluding bibliography."""
    if 'overview' in data:
        yield data,'overview'
    for s in data.get('sections',[]):
        if s.get('heading','').strip()=='참고문헌':
            continue
        ps=s.get('paragraphs',[])
        for i in range(len(ps)+1):
            if i:
                yield ps,i-1
            for kind in ('tables','figures'):
                for item in s.get(kind,[]):
                    if item.get('after_paragraph',len(ps))!=i:
                        continue
                    for key in ('caption','interpretation'):
                        if key in item:
                            yield item,key


def _references(data, catalog):
    sections=data.get('sections',[])
    if not sections or sections[-1].get('heading','').strip()!='참고문헌':
        return
    refs=sections[-1].get('paragraphs',[])
    by_id={}
    urls=set()
    for line in refs:
        m=REF.fullmatch(line)
        hits=re.findall(r'https?://\S+',line)
        if (not m or len(hits)!=1 or hits[0] not in catalog.values() or hits[0] in urls
                or m[1] in by_id or int(m[1])<1):
            return
        by_id[m[1]]=m[2]
        urls.add(hits[0])
    fields=list(_fields(data))
    order={}
    for obj,k in fields:
        for m in CITE.finditer(obj[k]):
            for n in m[1].split(','):
                order.setdefault(n.strip(),str(len(order)+1))
    # Unknown, unused, malformed or non-prose markers need explicit review.
    if set(order)!=set(by_id) or not order:
        return
    if any(re.search(r'\[\d+[^\]]*[-–;]',obj[k]) for obj,k in fields):
        return
    if any(CITE.search(str(v)) for s in sections for t in s.get('tables',[])
           for row in [t.get('columns',[]),*t.get('rows',[])] for v in row):
        return
    for obj,k in fields:
        obj[k]=CITE.sub(lambda m:'['+', '.join(order[x.strip()] for x in m[1].split(','))+']',obj[k])
    refs[:]=['['+new+']'+by_id[old] for old,new in order.items()]


def _asset_key(path):
    folder,_,name=path.rpartition('/')
    return folder,re.sub('[-_]','',name)


def normalize(data,allowed,catalog, *, repair_figures=False, table_registry=None):
    doc=copy.deepcopy(data)
    if not isinstance(doc,dict) or not isinstance(doc.get('sections'),list):
        return doc
    # Canonicalize only an unambiguous bibliography label. Preserve the
    # original response, all citations, and any substantive section heading.
    if doc['sections']:
        last = doc['sections'][-1]
        heading = last.get('heading', '')
        if isinstance(heading, str) and re.fullmatch(
                r'\s*(?:\d+[.)]?\s*)?(?:참고\s*문헌(?:\s*\(References\))?|References)\s*',
                heading, re.I):
            last['heading'] = '참고문헌'
            # Preserve only Solar-authored prose. Move a text-only note as a unit.
            notes = [s for s in doc['sections'][:-1] if isinstance(s, dict) and
                     re.fullmatch(r"(?:\d+[.)]?\s*)?실험\s*과정의\s*시행착오와\s*개선\s*결과",
                                  str(s.get("heading", "")).strip())]
            if len(notes) == 1 and not notes[0].get("tables") and not notes[0].get("figures"):
                note = notes[0]
                note['heading'] = EXPERIMENT_NOTE
                doc['sections'].remove(note)
                doc['sections'].insert(-1, note)
    for s in doc['sections']:
        for table in s.get('tables', []):
            if 'table_id' not in table:
                continue
            key = table.pop('table_id')
            if not table_registry or not isinstance(key, str) or key not in table_registry:
                raise ValueError('Unknown evidence table')
            spec = table_registry[key]
            for field in ('columns', 'rows'):
                if field in table and table[field] != spec[field]:
                    raise ValueError('Conflicting evidence table values: '+key)
                table[field] = copy.deepcopy(spec[field])
        for f in s.get('figures',[]):
            path=f.get('path')
            if not isinstance(path,str) or path in allowed or '..' in path or '\\' in path:
                continue
            hits=[x for x in allowed if _asset_key(x)==_asset_key(path)]
            if len(hits)==1:
                f['path']=hits[0]
    for kind,label in [('tables','표'),('figures','그림')]:
        groups=[(s.get(kind,[]),len(s.get('paragraphs',[]))) for s in doc['sections']]
        if any(type(v) is not int or not min(1,n)<=v<=n
               for g,n in groups for it in g for v in [it.get('after_paragraph',n)]):
            continue
        ordered=[sorted(g,key=lambda t:t.get('after_paragraph',n)) for g,n in groups]
        fix_numbers = repair_figures if kind == 'figures' else bool(table_registry)
        if not fix_numbers and all(g==o for (g,_),o in zip(groups,ordered)):
            continue
        tags=[re.match(label+r'\s*(\d+)\s*[.]',t.get('caption','')) for group in ordered for t in group]
        if not tags or any(m is None for m in tags):
            continue
        numbers = [int(m[1]) for m in tags]
        if min(numbers) < 1 or len(set(numbers)) != len(numbers):
            continue
        if not fix_numbers and sorted(numbers) != list(range(1, len(tags)+1)):
            continue
        ids={m[1]:str(i) for i,m in enumerate(tags,1)}
        pattern=re.compile(r'(?<![가-힣A-Za-z])('+label+r'\s*)(\d+)(?!\d)')
        fields=list(_fields(doc))
        if any(m[2] not in ids for obj,key in fields for m in pattern.finditer(obj[key])):
            continue
        # A range (표 2–4) or cell cross-reference cannot be remapped safely here.
        if any(re.search(label+r'\s*\d+\s*[-~–,·]\s*\d',o[k]) for o,k in fields):
            continue
        if any(pattern.search(str(t.get('rows',[]))+str(t.get('columns',[])))
               for s in doc['sections'] for t in s.get('tables',[])):
            continue
        for (g,_),o in zip(groups,ordered):
            g[:]=o
        for obj,k in fields:
            obj[k]=pattern.sub(lambda m:m[1]+ids.get(m[2],m[2]),obj[k])
    _references(doc,catalog)
    return doc
