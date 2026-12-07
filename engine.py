"""Bitemporal claim evaluation. Dates use inclusive start and exclusive end."""
import re
from collections import defaultdict, deque


def norm(value):
    return re.sub(r'[\W_]+', '', str(value).casefold())


def value_key(claim):
    value = claim['value'].strip().casefold()
    # Version components and qualifiers are meaningful, including in a generic property.
    if 'version' in norm(claim['property']) or re.match(r'v?\d+\.\d+', value):
        return value
    return norm(value)


def key(row):
    return tuple(norm(row[k]) for k in ('entity', 'property', 'context'))


def related(rows, claim):
    return [r for r in rows if key(r)[:2] == key(claim)[:2]]


def covers(row, day):
    return row['effective'] <= day < (row.get('until') or '9999-12-31')


def visible(rows, day):
    eligible = [r for r in rows if covers(r, day)]
    closed = {p for r in eligible for p in r.get('closes', [])}
    # Older files predate explicit supersession links.
    closed.update(p for r in eligible if 'closes' not in r and
                  r['decision'] in ('REPLACE', 'MODIFY') for p in r['parents'])
    return [r for r in eligible if r['id'] not in closed and r['decision']
            not in ('REJECT', 'DUPLICATE', 'REVIEW', 'PLANNED')]


def active(rows, claim, day):
    return [r for r in visible(rows, day) if key(r) == key(claim)]


def descendants(rows, roots):
    children = defaultdict(list)
    for r in rows:
        for p in r.get('depends_on', []):
            children[p].append(r['id'])
    found = set()
    queue = deque(roots)
    while queue:
        for child in children[queue.popleft()]:
            if child not in found:
                found.add(child)
                queue.append(child)
    return [r for r in rows if r['id'] in found]


def evidence_withdrawals(rows):
    """Map rejected evidence and its copies to their withdrawn validity intervals."""
    by_id = {row['id']: row for row in rows}
    withdrawals = defaultdict(list)
    for review in rows:
        if review['decision'] == 'REJECT':
            withdrawals[review['id']].append((review['effective'], review.get('until') or '9999-12-31'))
            continue
        if review['decision'] != 'REVIEW':
            continue
        target = by_id.get(review.get('review_of'))
        if target is None:
            continue
        # Both Studio and earlier journals store the reviewed ID and the verdict.
        rejected = target['parents'] if review.get('verified') else [target['id']]
        interval = (review['effective'], review.get('until') or '9999-12-31')
        for ident in rejected:
            withdrawals[ident].append(interval)

    # Copies refer to earlier entries. Each inherits its source record's withdrawals.
    for row in rows:
        inherited = withdrawals.get(row.get('copied_from'))
        if inherited:
            withdrawals[row['id']].extend(inherited)
    return withdrawals


def supports_period(row, claim, withdrawals):
    """Whether any overlapping day still has eligible evidence from this record."""
    start = max(row['effective'], claim['effective'])
    end = min(row.get('until') or '9999-12-31', claim.get('until') or '9999-12-31')
    evidence_id = row.get('id') or row.get('copied_from')
    for withdrawn_from, withdrawn_until in sorted(withdrawals.get(evidence_id, ())):
        if withdrawn_from > start:
            break
        start = max(start, withdrawn_until)
    return start < end


def corroboration_bonus(origins):
    return min(.15, .075 * max(0, len(origins) - 1))


def score(rows, c, withdrawals=None):
    if withdrawals is None:
        withdrawals = evidence_withdrawals(rows)
    reviews = [r for r in rows if r['decision']=='REVIEW' and
               norm(r['source']) == norm(c['source'])]
    trust = (2 + sum(r.get('verified',False) for r in reviews))/(3+len(reviews))
    evidence = {'direct': .95, 'reported': .65, 'hearsay': .25}[c.get('quality','reported')]
    origins = set()
    cited_evidence_valid = supports_period(c, c, withdrawals)
    if cited_evidence_valid:
        origins.add(norm(c['origin']))
    claim_key, value = key(c), value_key(c)
    for r in rows:
        if (r['decision'] not in ('REJECT','REVIEW','PLANNED')
                and key(r) == claim_key and value_key(r) == value
                and supports_period(r, c, withdrawals)):
            origins.add(norm(r['origin']))
    total = min(.99, .55*evidence + .45*trust + corroboration_bonus(origins)) if cited_evidence_valid else 0.0
    return round(total,3), round(trust,3), sorted(origins)


def decide(rows,c):
    # A late record for an earlier period stops at the next confirmed migration.
    transitions = [r['effective'] for r in rows if key(r)==key(c)
                   and r.get('kind')=='migration' and r['decision'] in ('NEW','REPLACE','COEXIST')
                   and r['effective']>c['effective']]
    if transitions and min(transitions)<(c.get('until') or '9999-12-31'):
        c = dict(c,until=min(transitions))
    if any(r.get('multiple') for r in related(rows,c)):
        c = dict(c,multiple=True)
    old = active(rows,c,c['effective'])
    # Late evidence can overlap an observation that starts mid-interval.
    if c['kind'] != 'plan':
        boundaries = sorted({r['effective'] for r in related(rows,c)
                             if c['effective'] < r['effective'] < (c.get('until') or '9999-12-31')})
        for boundary in boundaries:
            for r in active(rows,c,boundary):
                if r not in old:
                    old.append(r)
    value = value_key(c)
    same = [r for r in old if value_key(r) == value]
    rivals = [r for r in old if r not in same]
    withdrawals = evidence_withdrawals(rows)
    confidence, trust, origins = score(rows,c,withdrawals)
    parents, closes = [], []
    if confidence == 0.0:
        action,reason='REJECT','The cited evidence was withdrawn for this period.'
    elif c['kind']=='plan':
        action,reason='PLANNED','Scheduled change. A completion report is needed to change the current answer.'
    elif rivals and not c.get('multiple') and confidence < .5 and max(score(rows,r,withdrawals)[0] for r in rivals)>=.78:
        action,reason='REJECT','Weak conflicting evidence against an established, stronger source.'
        parents=rivals
    elif c['kind']=='migration' and old and rivals and confidence>=.60:
        action,reason='REPLACE','A dated completion report supersedes the earlier value.'
        parents=closes=old
    elif same and c['kind'] != 'refinement' and any(
            r['effective'] <= c['effective'] and (r.get('until') or '9999-12-31')
            >= (c.get('until') or '9999-12-31') for r in same):
        action,reason='DUPLICATE','Existing value confirmed. Evidence is retained under its original source.'
        parents=same
    elif same:
        action,reason='MODIFY','Refined details version the existing claim.'
        parents=closes=same
    elif rivals and not c.get('multiple'):
        action,reason='DISPUTED','Overlapping claims disagree in the same context. Compare the sources.'
        parents=rivals
    elif related(rows,c):
        action,reason='COEXIST','The claim can coexist across contexts, periods or allowed values.'
    else:
        action,reason='NEW','First observation for this subject and property.'
    origin_labels = {norm(row['origin']): row['origin'] for row in rows}
    origin_labels[norm(c['origin'])] = c['origin']
    result=dict(c,decision=action,reason=reason,score=confidence,trust=trust,
                score_details={'quality':c.get('quality','reported'),'source_trust':trust,
                               'independent_origins':len(origins),
                               'origin_names':[origin_labels[origin] for origin in origins],
                               'corroboration_bonus':corroboration_bonus(origins) if confidence else 0.0},
                corroborating_origins=origins,parents=[r['id'] for r in parents],
                closes=[r['id'] for r in closes])
    if action=='DISPUTED':
        result['impact_roots']=result['parents']
    else:
        result['impact_roots']=result['closes']
    result['impact']=[r['id'] for r in descendants(rows,result['impact_roots'])]
    return result


def answer(rows,c,day,known):
    history=[r for r in rows if r['recorded'][:10]<=known]
    selected=active(history,c,day)
    resolved={r.get('review_of') for r in history if covers(r,day) and r['decision']=='REVIEW'}
    stale={i for r in history if covers(r,day) and r['id'] not in resolved
           for i in r.get('impact',[])}
    # Dependencies may have been recorded after the change was first detected.
    roots={p for r in history if covers(r,day) and r['id'] not in resolved
           for p in r.get('impact_roots',[])}
    stale.update(r['id'] for r in descendants(history,roots))
    values=sorted({r['value'] for r in selected})
    plans=[r for r in history if key(r)==key(c) and r['decision']=='PLANNED'
           and not any(x.get('confirms')==r['id'] and x['decision'] not in
                       ('PLANNED','REJECT','DISPUTED') for x in history)]
    return dict(values=values,evidence=selected,plans=plans,
                needs_reassessment=any(r['id'] in stale for r in selected))
