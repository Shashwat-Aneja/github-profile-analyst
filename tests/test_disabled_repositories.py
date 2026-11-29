from types import SimpleNamespace
import pytest
from analyze_github import fetch_github_data

def session(repos):
    class Session:
        def get(self,url,**kwargs):
            payload=repos if url.endswith('/repos') else {}
            return SimpleNamespace(raise_for_status=lambda:None,json=lambda:payload)
    return Session()

def test_disabled_filter_scopes_totals_and_ranking():
    repos=[{'name':'disabled','disabled':True,'stargazers_count':100},{'name':'active','disabled':False,'stargazers_count':5}]
    result=fetch_github_data('demo',session=session(repos),exclude_disabled=True,top_repositories=2)
    assert result['Total Stars']==5 and result['Top Repositories'][0]['name']=='active'
    assert fetch_github_data('demo',session=session(repos))['Total Stars']==105

def test_invalid_disabled_metadata_fails():
    with pytest.raises(ValueError,match='disabled'):fetch_github_data('demo',session=session([{'disabled':'false'}]),exclude_disabled=True)
