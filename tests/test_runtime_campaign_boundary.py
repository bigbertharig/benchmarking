import importlib.util
import json
from pathlib import Path
import sys
import pytest
ROOT=Path(__file__).parents[1]
SPEC=importlib.util.spec_from_file_location('runtime_campaign',ROOT/'scripts/experiments/runtime_campaign.py')
campaign=importlib.util.module_from_spec(SPEC);SPEC.loader.exec_module(campaign)


def test_validate_all_cases_before_claim(tmp_path):
    case = dict(id="a", profile_id="p", gpu_ids=[0], spec={"model":"m"},
                prompt="test",endpoint="http://localhost/v1")
    for changed in [dict(id="b",workers=65),dict(id="b",gpu_ids=[0,0]),dict(id="a")]:
        config = dict(schema="benchmark-runtime-campaign/1",controller="x",cases=[case,{**case,**changed}])
        with pytest.raises(ValueError):
            campaign.run(config,tmp_path/"out",control=lambda *a, **kw:pytest.fail("claimed hardware"))
        assert not (tmp_path/"out").exists()


def test_matched_runtime_checks_depth_and_cleanup(tmp_path,monkeypatch):
    import io
    case = dict(id="reference", profile_id="a", gpu_ids=[0], spec={"model":"m"},
                prompt="test",endpoint="http://localhost/v1", repeats=1)
    candidate = dict(case,id="candidate",profile_id="b",baseline="reference")
    config = dict(schema="benchmark-runtime-campaign/1",controller="x",cases=[case,candidate])
    candidate["workers"] = 2
    with pytest.raises(ValueError,match="workers"):
        campaign.validate(config)
    candidate["workers"] = 1
    tokens = iter([64000,32000])
    def respond(*args,**kwargs):
        return io.BytesIO(json.dumps(dict(choices=[{"message":{"content":"ok"}}],
                                           usage=dict(prompt_tokens=next(tokens)))).encode())
    monkeypatch.setattr(campaign,"urlopen",respond)
    calls = []
    def control(command,op,owner,**kw):
        calls.append(op)
        return {"ok":True}
    receipt=campaign.run(config,tmp_path/"out",control=control)
    assert receipt["review"] and calls.count("stop")==2
    assert receipt["cases"][1]["matched_depth"] is False


@pytest.mark.parametrize("count,workers",[(1,4),(7,2),(5,5)])
def test_each_sample_runs_once(count,workers):
    results = []
    campaign.sample_batch(lambda i:i, count, workers, results.append)
    assert sorted(results) == list(range(count))


def test_no_extra_samples_after_failure():
    seen=[]
    def fail(index):
        seen.append(index)
        raise RuntimeError("failure")
    with pytest.raises(RuntimeError):
        campaign.sample_batch(fail,100,1,pytest.fail)
    assert seen == [0]


def test_campaign_preserves_failure_and_cleans_up_owned_profile(tmp_path,monkeypatch):
    operations=[]
    def control(command,operation,controller,**fields):
        operations.append(operation)
        return {'schema':'rig-lifecycle/1','ok':True,'operation':operation}
    def fail(*args,**kwargs):raise OSError('fixture provider unavailable')
    monkeypatch.setattr(campaign,'urlopen',fail)
    config={'schema':'benchmark-runtime-campaign/1','controller':'operator','runtime_command':['rig'],
            'cases':[{'id':'split','profile_id':'mine','spec':{'model':'m'},'gpu_ids':[0],
                      'prompt':'hi','endpoint':'http://localhost/v1','repeats':1}]}
    with pytest.raises(OSError): campaign.run(config,tmp_path/'out',control=control)
    assert operations==['controller.claim','profile.register','load','stop']
    receipt=json.loads((tmp_path/'out/receipt.json').read_text())
    assert receipt['state']=='failed' and receipt['finished_at']
    assert receipt['cases'][0]['telemetry'] is None


def test_managed_lease_refuses_missing_controller(monkeypatch):
    sys.path.insert(0,str(ROOT/'scripts/integration'))
    import managed_lease
    monkeypatch.delenv('BENCHMARK_CONTROLLER',raising=False)
    with pytest.raises(ValueError,match='CONTROLLER'):managed_lease.main(['acquire','0','owner','run'])


def test_search_campaign_uses_installed_provider(monkeypatch):
    import types
    sys.path.insert(0,str(ROOT/'scripts/experiments'))
    import search_provider_benchmark as search
    module=types.ModuleType('rig_search.duckduckgo')
    module.search=lambda query,limit:{'results':[{'url':'https://example.test'}],'rate_limit_signal':False}
    monkeypatch.setitem(sys.modules,'rig_search',types.ModuleType('rig_search'))
    monkeypatch.setitem(sys.modules,'rig_search.duckduckgo',module)
    assert search.ddg_search('test',1)[0]==[{'url':'https://example.test'}]


def test_recovery_refuses_live_owner(tmp_path):
    sys.path.insert(0,str(ROOT/'scripts/experiments'))
    import recover_runtime_campaign as recovery
    path = tmp_path / "receipt.json"
    path.write_text("{}")
    with campaign.runtime_owner(tmp_path), pytest.raises(TimeoutError):
        recovery.run(path,control=lambda *a, **kw:pytest.fail("touched active job"))


def test_interrupted_power_campaign_recovery_restores_then_stops(tmp_path):
    import importlib.util
    import sys
    sys.path.insert(0,str(ROOT/'scripts/experiments'))
    import recover_runtime_campaign as recovery
    path=tmp_path/'receipt.json'
    path.write_text(json.dumps({'schema':'benchmark-runtime-campaign-receipt/1','state':'running',
        'config':{'schema':'benchmark-runtime-campaign/1','controller':'orchestration',
                  'runtime_command':['rig'],'cases':[{'id':'one','profile_id':'small','gpu_ids':[0]}]},
        'cases':[{'id':'one'}],
        'requests':[{'operation':'profile.register','fields':{'profile_id':'small'},'state':'completed'},
                    {'operation':'load','fields':{'profile_id':'small'},'state':'completed'},
                    {'operation':'power.set','request_id':'set-one','fields':{'gpu_id':0},'state':'completed'}]}))
    calls=[]
    def control(command,operation,controller,**fields):
        calls.append((operation,fields));return {'ok':True}
    result=recovery.run(path,control=control)
    assert result['state']=='complete'
    assert calls[0][0]=='power.restore' and calls[0][1]['power_session_id']=='set-one'
    assert calls[1][0]=='stop' and calls[1][1]['profile_id']=='small'
    assert recovery.run(path,control=control)==result
    assert len(calls)==2
