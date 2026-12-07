"""Generate a reproducible synthetic journal and compare reassessment rules."""
import json
import sys
from pathlib import Path

from approval import check_release
from engine import answer
from studio import Claim, evaluate


def journal(upgrade='3.12'):
    rows = []
    def add(prop, value, day, source, deps=(), kind='observation'):
        date = f'2026-11-{day:02}'
        event = evaluate(rows, Claim(entity='R42 production server', property=prop, context='production',
            value=value, source=source, effective=date, quality='direct', depends_on=list(deps),
            kind=kind, excerpt=f'{prop} recorded as {value} on {date}.'))
        ident = str(len(rows)+1)
        rows.append(dict(event, id=ident, recorded=date+'T12:00:00Z'))
        return ident
    runtime = add('python_version','3.10',1,'Inventory')
    policy = add('allowed_python_range','3.10..3.12',2,'Release policy',[runtime])
    ci = add('compatibility','Passed',3,'Initial CI',[runtime])
    add('release_approval','Approved',4,'Initial release board',[ci,policy])
    runtime = add('python_version',upgrade,20,'Deployment log',kind='migration')
    ci = add('compatibility','Passed',21,'Fresh CI',[runtime],kind='refinement')
    add('release_approval','Approved',22,'Renewed release board',[ci,policy],kind='refinement')
    return rows


if __name__ == '__main__':
    if '--demo' in sys.argv:
        Path('static/release-demo.json').write_text(json.dumps(journal(),indent=2))
    counts = [[0,0],[0,0]]
    for version in ('3.11','3.12','3.13'):
        rows = journal(version)
        for day, index, expected in [(19,3,True),(20,3,False),(21,3,False),(22,6,version!='3.13')]:
            date = f'2026-11-{day}'
            target = rows[index]
            baseline = answer(rows,target,date,'9999-12-31')
            outcomes = [not baseline['needs_reassessment'],check_release(rows,target,date)['status']=='Supported']
            for count, actual in zip(counts,outcomes):
                if actual != expected:
                    count[int(expected)] += 1
            assert outcomes[1] == expected, (version,day,check_release(rows,target,date))
    for name, count in zip(('Existing reassessment','Approval check'), counts):
        print(name, 'missed stale approvals:',count[0], 'unnecessary reviews:',count[1], '(12 synthetic cases)')
