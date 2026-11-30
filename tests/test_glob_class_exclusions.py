from test_disabled_repositories import session
from analyze_github import fetch_github_data

def test_case_expansion_does_not_change_glob_character_classes():
    result=fetch_github_data('demo',session=session([{'name':'s','stargazers_count':5}]),exclude_repositories=['[ß]'])
    assert result['Analyzed Repositories']==1 and result['Total Stars']==5

def test_ascii_case_insensitive_globs_keep_their_meaning():
    result=fetch_github_data('demo',session=session([{'name':'Web-Site','stargazers_count':100},{'name':'cli','stargazers_count':5}]),exclude_repositories=['WEB-*'])
    assert result['Total Stars']==5
