from night2 import *
prev=Path('../20261213-paired')
while not (prev/'terminal.json').exists():
    time.sleep(10)
t=json.loads((prev/'terminal.json').read_text())
if t['restoration']!='held' or t['error'] or (prev/'STOP').exists() or Path('STOP').exists() or list((prev/'raw').glob('*/STOP')):sys.exit('prior campaign hold')
time.sleep(12)
s=json.loads(ctl('status','--json'))
if not s['guard']['loads_admitted'] or not s['guard']['fresh'] or not s['controller']['in_control'] or s['leases'] or s['claims']:sys.exit('not clear')
if ssh('docker ps -q --filter name=bbpaired-').strip():sys.exit('prior container active')
ctl('claim',claim,'--gpus','0,1,2,3,4,5,3816,5864','--owner',claim,'--ttl','3600','--purpose','byte-balanced-74b')
if t['results']!={'pair64':'pass','pair2048':'pass','pair256':'pass'}:
    write('terminal.json',dict(exit=2,error='prior case failed',restoration=restore(),finish=now()))
    sys.exit(2)
os.execv(sys.executable,[sys.executable,'-Bu','bolt.py'])

