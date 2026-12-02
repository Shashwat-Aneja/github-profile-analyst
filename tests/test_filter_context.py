import pytest
from test_disabled_repositories import session
from analyze_github import fetch_github_data

def test_filter_context_describes_normalized_selection_without_token():
    result=fetch_github_data('demo',session=session([]),languages=[' Python ','PYTHON'],topics=['AI'],exclude_repositories=[' z* ','a*','z*'],token='secret-test-token',include_filter_context=True)
    assert result['Filters']['languages']==['python'] and result['Filters']['topics']==['ai']
    assert result['Filters']['exclude_repositories']==['a*','z*']
    assert 'secret-test-token' not in repr(result) and 'token' not in result['Filters']
    assert 'Filters' not in fetch_github_data('demo',session=session([]))

def test_context_flag_requires_boolean_before_requests():
    with pytest.raises(ValueError,match='include_filter_context'):fetch_github_data('demo',include_filter_context='yes')
