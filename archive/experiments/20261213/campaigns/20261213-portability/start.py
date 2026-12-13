from night2 import *
def status():
    s=json.loads(ctl('status','--json'))
    if s['claims'] or not s['guard']['fresh'] or not s['guard']['loads_admitted'] or not s['controller']['in_control']:sys.exit('busy')
    return s['leases']
leases=status()
if {l['run_id'] for l in leases}!={'model-qwen3.8-27b-g0','model-qwen4-35b-a3b-g1-2-3-4-5'} or any(l['metadata']['requested_by']!='post-reboot-mixed-accelerator-test' for l in leases):sys.exit('different owners')
if Path('terminal.json').exists() or Path('STOP').exists() or not os.path.ismount('/media/bryan/shared'):sys.exit('hold')
event('prepare')
for l in leases:
    if l['lease_id'] not in [x['lease_id'] for x in status()]:sys.exit('changed')
    event('unload',profile=l['run_id'][6:],reply=ctl('unload',l['run_id'][6:])[:140])
    for _ in range(60):
        if l['lease_id'] not in [x['lease_id'] for x in status()]:break
        time.sleep(2)
    else:sys.exit('unload timeout')
if status():sys.exit('busy')
ctl('claim',claim,'--gpus','0,1,2,3,4,5,3816,5864','--owner',claim,'--ttl','3600','--purpose','chat-portability')
os.execv(sys.executable,[sys.executable,'-Bu','paired.py'])
