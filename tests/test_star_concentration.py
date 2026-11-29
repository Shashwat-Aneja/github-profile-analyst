from test_disabled_repositories import session
from analyze_github import fetch_github_data

def test_concentration_follows_selected_population():
    result=fetch_github_data('demo',session=session([{'stargazers_count':6},{'stargazers_count':2},{'stargazers_count':0}]),star_concentration=True)
    assert result['Star Concentration']=={'top_repository_stars':6,'top_repository_share_percent':75,'starred_repositories':2,'zero_star_repositories':1}
    empty=fetch_github_data('demo',session=session([]),star_concentration=True)
    assert empty['Star Concentration']['top_repository_share_percent'] is None
