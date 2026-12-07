"""Read-only checks for release approvals recorded in a Studio journal."""
import re

from engine import answer, key, value_key


def check_release(rows, approval, day):
    def lookup(prop):
        return answer(rows, dict(approval, property=prop), day, '9999-12-31')

    def current(prop):
        records = lookup(prop)['evidence']
        return records[0] if len(records) == 1 and records[0]['decision'] != 'DISPUTED' else None

    records = {r['id']: r for r in rows}
    checks = []

    def check(label, passed, message, *sources):
        checks.append(dict(label=label, passed=bool(passed), message=message,
                           evidence=[dict(id=r['id'], source=r['source'], excerpt=r['excerpt'])
                                     for r in sources if r]))

    selected = current(approval['property'])
    check('Approval', selected and selected['id'] == approval['id'] and
          value_key(approval) == 'approved', 'Use an active, uncontested approval.', approval)
    # Typed release approvals explicitly cite both a CI result and a version policy.
    parents = [records[i] for i in approval['depends_on'] if i in records]
    policies = [r for r in parents if r['property'] == 'allowed_python_range']
    tests = [r for r in parents if r['property'] == 'compatibility']
    if (len(policies) == len(tests) == 1 and len(parents) == 2 and
        all(key(r)[::2] == key(approval)[::2] for r in parents)):
        runtime = current('python_version')
        ci = current('compatibility')
        policy = current('allowed_python_range')
        version = runtime and runtime['value']
        bounds = policy and re.fullmatch(r'(\d+(?:\.\d+){0,5})\.\.(\d+(?:\.\d+){0,5})', policy['value'])
        def parts(v):
            return tuple(int(x) for x in v.split('.')) + (0,) * (6-len(v.split('.')))
        allowed = (bounds and version and re.fullmatch(r'\d+(?:\.\d+){0,5}', version)
                   and parts(bounds[1]) <= parts(version) <= parts(bounds[2]))
        check('Version policy', allowed and policy['id'] == policies[0]['id'],
              'Check the installed version against the inclusive range on the cited policy.', runtime, policy)
        compatible = (ci and runtime and value_key(ci) == 'passed' and
                      runtime['id'] in ci['depends_on'] and not lookup('compatibility')['needs_reassessment'])
        check('Compatibility', compatible,
              'Tests cover the current runtime.' if compatible else 'Rerun the tests against the current runtime.',
              runtime, ci)
        renewed = ci and ci['id'] == tests[0]['id']
        check('Reviewer sign-off', renewed, 'The approval must cite the current test result.', approval, ci)
    else:
        check('Journal dependencies', not lookup(approval['property'])['needs_reassessment'],
              'Using the original journal reassessment rule for this approval.', *parents)
    return dict(status='Supported' if all(c['passed'] for c in checks) else 'Needs review', checks=checks)
