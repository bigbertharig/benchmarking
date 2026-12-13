from night2 import *
def run_http():
    check()
    ctl('renew-claim',claim,'--owner',claim,'--ttl','3600')
    event('http-start')
    reply=ssh('bash http.sh',timeout=420)
    ok=json.loads(Path('raw/http/result.json').read_text())
    write('receipts/http.json',ok)
    event('http-end',status=ok['status'])
    return {'http':ok['status']}
