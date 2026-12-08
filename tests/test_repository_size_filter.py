import pytest
from test_disabled_repositories import session
from analyze_github import fetch_github_data

def test_inclusive_size_floor_filters_all_aggregates_and_context():
    repos=[{'name':'tiny','size':1,'stargazers_count':99,'language':'C'},{'name':'code','size':10,'stargazers_count':3,'language':'Python'}]
    result=fetch_github_data('demo',session=session(repos),min_size_kb=10,top_repositories=5,include_filter_context=True)
    assert result['Analyzed Repositories']==1 and result['Total Stars']==3
    assert result['Language Repositories']=={'Python':1} and result['Top Repositories'][0]['name']=='code'
    assert result['Filters']['min_size_kb']==10

@pytest.mark.parametrize('value',[True,-1,'5',1.5])
def test_bad_size_floor_precedes_requests(value):
    with pytest.raises(ValueError,match='min_size_kb'):fetch_github_data('demo',min_size_kb=value)

@pytest.mark.parametrize('value',[None,True,-1,'10'])
def test_missing_or_invalid_size_metadata_is_not_silently_filtered(value):
    with pytest.raises(ValueError,match='size metadata'):fetch_github_data('demo',session=session([{'size':value}]),min_size_kb=1)
