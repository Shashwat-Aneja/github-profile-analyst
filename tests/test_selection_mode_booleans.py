import pytest
from test_disabled_repositories import session
from analyze_github import fetch_github_data

@pytest.mark.parametrize('flag',['exclude_forks','exclude_archived'])
@pytest.mark.parametrize('value',['false',0,None,[]])
def test_mode_values_cannot_silently_change_selected_population(flag,value,monkeypatch):
    import analyze_github as m
    monkeypatch.setattr(m.requests,'get',lambda *a,**kw:pytest.fail('reject before requests'))
    with pytest.raises(ValueError,match=flag):fetch_github_data('demo',**{flag:value})

def test_real_booleans_preserve_selection_semantics():
    records=[{'fork':True,'archived':False},{'fork':False,'archived':True},{'fork':False,'archived':False}]
    assert fetch_github_data('demo',session=session(records),exclude_forks=False,exclude_archived=False)['Analyzed Repositories']==3
    assert fetch_github_data('demo',session=session(records),exclude_forks=True,exclude_archived=True)['Analyzed Repositories']==1
