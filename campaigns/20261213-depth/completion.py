"""Require every scheduled case and check service restoration independently."""
def exit_code(configs, results, http_enabled, restored, error):
    if error or restored!='restored':
        return 1
    expected=set(configs)
    if http_enabled:
        expected.add('http')
    return 0 if expected and set(results)==expected and all(x=='pass' for x in results.values()) else 2
