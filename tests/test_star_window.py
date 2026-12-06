import pytest
from test_disabled_repositories import session
from analyze_github import fetch_github_data

def test_inclusive_star_window_applies_to_all_aggregates_and_context():
    repos=[{'name':'small','stargazers_count':2,'language':'C'},{'name':'mid','stargazers_count':5,'language':'Python'},{'name':'huge','stargazers_count':999,'language':'C'}]
    result=fetch_github_data('demo',session=session(repos),min_stars=3,max_stars=5,top_repositories=5,include_filter_context=True,star_concentration=True)
    assert result['Analyzed Repositories']==1 and result['Total Stars']==5
    assert result['Language Stars']=={'Python':5} and result['Top Repositories'][0]['name']=='mid'
    assert result['Filters']['max_stars']==5 and result['Star Concentration']['top_repository_share_percent']==100

@pytest.mark.parametrize('value',[True,-1,'3',2.5])
def test_invalid_ceiling_precedes_network(value):
    with pytest.raises(ValueError,match='max_stars'):fetch_github_data('demo',max_stars=value)

def test_reversed_bounds_fail_before_network():
    with pytest.raises(ValueError,match='max_stars'):fetch_github_data('demo',min_stars=5,max_stars=4)
