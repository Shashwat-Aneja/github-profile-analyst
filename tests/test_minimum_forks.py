import pytest
from test_disabled_repositories import session
from analyze_github import fetch_github_data

def test_fork_threshold_filters_every_aggregate():
    result=fetch_github_data('demo',session=session([{'name':'a','forks_count':3,'stargazers_count':9,'language':'Python'},{'name':'b','forks_count':1,'stargazers_count':100,'language':'C'}]),min_forks=3,top_repositories=5,star_concentration=True)
    assert result['Analyzed Repositories']==1 and result['Total Stars']==9
    assert result['Language Repositories']=={'Python':1} and result['Top Repositories'][0]['name']=='a'

@pytest.mark.parametrize('count',[None,True,-1,'3'])
def test_filter_requires_trustworthy_fork_metadata(count):
    with pytest.raises(ValueError,match='forks_count'):fetch_github_data('demo',session=session([{'forks_count':count}]),min_forks=1)

@pytest.mark.parametrize('threshold',[-1,True,1.5])
def test_invalid_threshold_rejected_before_requests(threshold):
    with pytest.raises(ValueError,match='min_forks'):fetch_github_data('demo',min_forks=threshold)
