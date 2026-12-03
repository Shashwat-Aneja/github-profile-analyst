import pytest
from test_disabled_repositories import session
from analyze_github import fetch_github_data

def test_inclusive_utc_window_filters_before_all_aggregates():
    records=[{'pushed_at':'2026-12-02T01:00:00+02:00','stargazers_count':1},{'pushed_at':'2026-12-02T23:00:00Z','stargazers_count':3},{'pushed_at':'2026-12-03T00:00:00Z','stargazers_count':9}]
    result=fetch_github_data('demo',session=session(records),pushed_since='2026-12-02',pushed_before='2026-12-02',include_filter_context=True)
    assert result['Total Stars']==3 and result['Analyzed Repositories']==1
    assert result['Filters']['pushed_before']=='2026-12-02'

def test_upper_bound_alone_and_missing_timestamp():
    result=fetch_github_data('demo',session=session([{}, {'pushed_at':'2026-12-01T00:00:00Z'}]),pushed_before='2026-12-01')
    assert result['Analyzed Repositories']==1

@pytest.mark.parametrize('before',['bad','2026-02-30',True])
def test_invalid_bound_is_rejected_before_network(before):
    with pytest.raises(ValueError):fetch_github_data('demo',pushed_before=before)

def test_inverted_window_is_rejected_before_network():
    with pytest.raises(ValueError,match='cannot follow'):fetch_github_data('demo',pushed_since='2026-12-03',pushed_before='2026-12-02')
