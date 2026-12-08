import argparse
from datetime import date, datetime, timezone
import tempfile
from pathlib import Path
import json
import os
import re
import math
from fnmatch import translate

import requests

USERNAME = "Shashwat-Aneja"
USERNAME_PATTERN = re.compile(r"^(?!.*--)[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
API_TIMEOUT_SECONDS = 10
REPOSITORIES_PER_PAGE = 100
MAX_REPOSITORY_PAGES = 1000


def validate_username(username):
    """Reject values that cannot be GitHub account logins before making a request."""
    if not isinstance(username, str) or not USERNAME_PATTERN.fullmatch(username):
        raise ValueError(
            "GitHub username must be 1-39 characters, use letters, digits, or single hyphens, "
            "and cannot start or end with a hyphen."
        )
    return username


def _validate_repository_page(payload, page):
    """Validate GitHub repository records before aggregating profile statistics."""
    if not isinstance(payload, list):
        raise ValueError(f"GitHub repositories response on page {page} was not a JSON array.")

    if len(payload) > REPOSITORIES_PER_PAGE:
        raise ValueError(f"GitHub repositories response on page {page} exceeded the requested page size.")
    for index, repository in enumerate(payload, start=1):
        if not isinstance(repository, dict):
            raise ValueError(
                f"GitHub repository entry {index} on page {page} must be a JSON object."
            )
        repository_id = repository.get("id")
        if repository_id is not None and (isinstance(repository_id, bool) or not isinstance(repository_id, int) or repository_id < 1):
            raise ValueError(f"GitHub repository entry {index} on page {page} has an invalid id.")
        stars = repository.get("stargazers_count", 0)
        if isinstance(stars, bool) or not isinstance(stars, int) or stars < 0:
            raise ValueError(
                f"GitHub repository entry {index} on page {page} has an invalid stargazers_count."
            )
        fork = repository.get("fork", False)
        if not isinstance(fork, bool):
            raise ValueError(
                f"GitHub repository entry {index} on page {page} has an invalid fork flag."
            )
        if "archived" in repository and not isinstance(repository["archived"], bool):
            raise ValueError(f"GitHub repository entry {index} on page {page} has an invalid archived flag.")
        if "topics" in repository and (not isinstance(repository["topics"], list) or any(not isinstance(topic, str) or not topic.strip() for topic in repository["topics"])):
            raise ValueError(f"GitHub repository entry {index} on page {page} has invalid topics.")
        language = repository.get("language")
        if language is not None and not isinstance(language, str):
            raise ValueError(
                f"GitHub repository entry {index} on page {page} has an invalid language."
            )

    return payload


def request_with_retry(client, url, **options):
    """Retry transient, read-only API failures once; do not retry auth/rate limits."""
    for attempt in range(2):
        try:
            response = client.get(url, **options)
            response.raise_for_status()
            return response
        except (requests.Timeout, requests.ConnectionError):
            if attempt:
                raise
        except requests.HTTPError as exc:
            status = getattr(exc.response, "status_code", None)
            if attempt or status not in {500, 502, 503, 504}:
                raise


def fetch_github_data(username, session=None, exclude_forks=False, exclude_archived=False, token=None, min_stars=0, languages=None, topics=None, top_repositories=0, licenses=None, max_pages=None, timeout_seconds=API_TIMEOUT_SECONDS, exclude_repositories=None, pushed_since=None, exclude_disabled=False, star_concentration=False, min_forks=0, include_filter_context=False, pushed_before=None, max_stars=None, min_size_kb=0):
    """Fetch profile statistics and all public repositories with bounded requests."""
    if not isinstance(include_filter_context, bool):
        raise ValueError("include_filter_context must be a boolean.")
    for name, value in (("exclude_forks", exclude_forks), ("exclude_archived", exclude_archived)):
        if not isinstance(value, bool):
            raise ValueError(f"{name} must be a boolean.")
    validate_username(username)
    if isinstance(min_forks, bool) or not isinstance(min_forks, int) or min_forks < 0:
        raise ValueError("min_forks must be a non-negative integer.")
    if not isinstance(star_concentration, bool):
        raise ValueError("star_concentration must be a boolean.")
    if not isinstance(exclude_disabled, bool):
        raise ValueError("exclude_disabled must be a boolean.")
    cutoff = None
    if pushed_since is not None:
        if not isinstance(pushed_since, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", pushed_since):
            raise ValueError("pushed_since must be a YYYY-MM-DD date.")
        cutoff = date.fromisoformat(pushed_since)
    upper_cutoff = None
    if pushed_before is not None:
        if not isinstance(pushed_before, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", pushed_before):
            raise ValueError("pushed_before must be a YYYY-MM-DD date.")
        upper_cutoff = date.fromisoformat(pushed_before)
    if cutoff is not None and upper_cutoff is not None and cutoff > upper_cutoff:
        raise ValueError("pushed_since cannot follow pushed_before.")
    if not isinstance(min_stars, int) or isinstance(min_stars, bool) or min_stars < 0:
        raise ValueError("min_stars must be a non-negative integer.")
    if isinstance(min_size_kb, bool) or not isinstance(min_size_kb, int) or min_size_kb < 0:
        raise ValueError("min_size_kb must be a non-negative integer.")
    if max_stars is not None and (isinstance(max_stars, bool) or not isinstance(max_stars, int) or max_stars < min_stars):
        raise ValueError("max_stars must be an integer at least min_stars.")
    if languages is not None and (not isinstance(languages, (list, tuple, set)) or any(not isinstance(value, str) or not value.strip() for value in languages)):
        raise ValueError("languages must be a collection of non-empty language names.")
    selected_languages = {value.strip().casefold() for value in languages or []}
    if topics is not None and (not isinstance(topics, (list, tuple, set)) or any(not isinstance(value, str) or not value.strip() for value in topics)):
        raise ValueError("topics must be a collection of non-empty names.")
    selected_topics = {value.strip().casefold() for value in topics or []}
    if isinstance(top_repositories, bool) or not isinstance(top_repositories, int) or not 0 <= top_repositories <= 100:
        raise ValueError("top_repositories must be an integer from 0 to 100.")
    if licenses is not None and (not isinstance(licenses, (list, tuple, set)) or any(not isinstance(value, str) or not value.strip() for value in licenses)):
        raise ValueError("licenses must be a collection of non-empty SPDX identifiers.")
    selected_licenses = {value.strip().casefold() for value in licenses or []}
    if max_pages is None:
        max_pages = MAX_REPOSITORY_PAGES
    if isinstance(max_pages, bool) or not isinstance(max_pages, int) or not 1 <= max_pages <= MAX_REPOSITORY_PAGES:
        raise ValueError("max_pages must be an integer from 1 to 1000.")
    try:
        timeout = float(timeout_seconds)
    except (ValueError, TypeError, OverflowError) as exc:
        raise ValueError("timeout_seconds must be a finite duration from 0 exclusive to 120 seconds.") from exc
    if isinstance(timeout_seconds, bool) or not math.isfinite(timeout) or not 0 < timeout <= 120:
        raise ValueError("timeout_seconds must be a finite duration from 0 exclusive to 120 seconds.")
    if exclude_repositories is not None and (not isinstance(exclude_repositories, (list, tuple, set)) or len(exclude_repositories) > 100 or any(not isinstance(pattern, str) or not pattern.strip() or len(pattern) > 200 for pattern in exclude_repositories)):
        raise ValueError("exclude_repositories must contain at most 100 non-empty name patterns of up to 200 characters.")
    excluded_names = [re.compile(translate(pattern.strip()), re.IGNORECASE) for pattern in exclude_repositories or []]
    client = session or requests
    api_url = f"https://api.github.com/users/{username}"
    repos_url = f"{api_url}/repos"

    request_options = {"timeout": timeout}
    if token is not None:
        if not isinstance(token, str) or not token.strip() or any(char.isspace() for char in token):
            raise ValueError("GitHub token must be a non-empty token without whitespace.")
        request_options["headers"] = {"Authorization": f"Bearer {token}"}
    profile_response = request_with_retry(client, api_url, **request_options)
    user_data = profile_response.json()
    if not isinstance(user_data, dict):
        raise ValueError("GitHub profile response was not a JSON object.")
    for field in ("public_repos", "followers", "following"):
        if field in user_data:
            count = user_data[field]
            if isinstance(count, bool) or not isinstance(count, int) or count < 0:
                raise ValueError(f"GitHub profile field {field} must be a non-negative integer.")

    repos_data = []
    seen_repository_ids = set()
    page = 1
    while True:
        if page > max_pages:
            raise ValueError("GitHub repository pagination exceeded the safety page limit.")
        response = request_with_retry(
            client, repos_url,
            params={"per_page": REPOSITORIES_PER_PAGE, "page": page, "type": "owner", "sort": "full_name", "direction": "asc"},
            **request_options,
        )
        page_repositories = _validate_repository_page(response.json(), page)
        for repository in page_repositories:
            repository_id = repository.get("id")
            if repository_id is not None:
                if repository_id in seen_repository_ids:
                    raise ValueError("GitHub repository pagination returned a duplicate repository id.")
                seen_repository_ids.add(repository_id)
        repos_data.extend(page_repositories)
        if len(page_repositories) < REPOSITORIES_PER_PAGE:
            break
        page += 1

    if exclude_forks:
        repos_data = [repository for repository in repos_data if not repository.get("fork", False)]
    if exclude_disabled:
        if any(not isinstance(repository.get("disabled", False), bool) for repository in repos_data):
            raise ValueError("Repository disabled metadata must be boolean.")
        repos_data = [repository for repository in repos_data if not repository.get("disabled", False)]
    if exclude_archived:
        repos_data = [repository for repository in repos_data if not repository.get("archived", False)]
    repos_data = [repo for repo in repos_data if repo.get("stargazers_count", 0) >= min_stars]
    if max_stars is not None:
        repos_data = [repo for repo in repos_data if repo.get("stargazers_count", 0) <= max_stars]
    if min_size_kb:
        if any(isinstance(repo.get("size"), bool) or not isinstance(repo.get("size"), int) or repo["size"] < 0 for repo in repos_data):
            raise ValueError("Repository size filtering requires non-negative integer size metadata.")
        repos_data = [repo for repo in repos_data if repo["size"] >= min_size_kb]
    if min_forks:
        if any(isinstance(repo.get("forks_count"), bool) or not isinstance(repo.get("forks_count"), int) or repo["forks_count"] < 0 for repo in repos_data):
            raise ValueError("Minimum-fork filtering requires non-negative integer forks_count metadata.")
        repos_data = [repo for repo in repos_data if repo["forks_count"] >= min_forks]
    if selected_languages:
        repos_data = [repo for repo in repos_data if (repo.get("language") or "").casefold() in selected_languages]
    if selected_topics:
        repos_data = [repo for repo in repos_data if selected_topics.intersection(topic.casefold() for topic in repo.get("topics", []))]
    if selected_licenses:
        selected = []
        for repo in repos_data:
            license_info = repo.get("license")
            if license_info is None:
                continue
            if not isinstance(license_info, dict) or not isinstance(license_info.get("spdx_id"), str) or not license_info["spdx_id"].strip():
                raise ValueError("Repository license metadata must contain an SPDX identifier.")
            if license_info["spdx_id"].casefold() in selected_licenses:
                selected.append(repo)
        repos_data = selected
    if excluded_names:
        if any(not isinstance(repo.get("name"), str) or not repo["name"].strip() for repo in repos_data):
            raise ValueError("Repository name exclusions require non-empty repository names.")
        repos_data = [repo for repo in repos_data if not any(pattern.fullmatch(repo["name"]) for pattern in excluded_names)]
    if cutoff is not None or upper_cutoff is not None:
        selected = []
        for repo in repos_data:
            stamp = repo.get("pushed_at")
            if stamp is None:
                continue
            if not isinstance(stamp, str):
                raise ValueError("Repository pushed_at must be an offset-aware timestamp.")
            try:
                instant = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            except ValueError as exc:
                raise ValueError("Repository pushed_at must be an offset-aware timestamp.") from exc
            if instant.tzinfo is None or instant.utcoffset() is None:
                raise ValueError("Repository pushed_at must include a UTC offset.")
            pushed_date = instant.astimezone(timezone.utc).date()
            if (cutoff is None or pushed_date >= cutoff) and (upper_cutoff is None or pushed_date <= upper_cutoff):
                selected.append(repo)
        repos_data = selected
    total_stars = sum(repo.get("stargazers_count", 0) for repo in repos_data)
    forked_repositories = sum(1 for repo in repos_data if repo.get("fork") is True)
    original_repositories = len(repos_data) - forked_repositories
    languages = {}
    for repo in repos_data:
        language = repo.get("language")
        if language:
            languages[language] = languages.get(language, 0) + 1

    language_stars = {}
    unspecified_stars = 0
    unspecified_count = 0
    for repo in repos_data:
        language = repo.get("language")
        if language:
            language_stars[language] = language_stars.get(language, 0) + repo.get("stargazers_count", 0)
        else:
            unspecified_stars += repo.get("stargazers_count", 0)
            unspecified_count += 1
    most_used_language = min(languages, key=lambda language: (-languages[language], language)) if languages else "Not available"
    summary = {
        "Username": username,
        "Name": user_data.get("name") or "Not available",
        "Public Repositories": user_data.get("public_repos", "Not available"),
        "Analyzed Repositories": len(repos_data),
        "Language Repositories": dict(sorted(languages.items())),
        "Language Stars": dict(sorted(language_stars.items())),
        "Unspecified Language Stars": unspecified_stars,
        "Unspecified Language Repositories": unspecified_count,
        "Original Repositories": original_repositories,
        "Forked Repositories": forked_repositories,
        "Followers": user_data.get("followers", "Not available"),
        "Following": user_data.get("following", "Not available"),
        "Total Stars": total_stars,
        "Most Used Language": most_used_language,
    }

    if star_concentration:
        counts = [repo.get("stargazers_count", 0) for repo in repos_data]
        top_stars = max(counts, default=0)
        summary["Star Concentration"] = {"top_repository_stars": top_stars,
            "top_repository_share_percent": top_stars / total_stars * 100 if total_stars else None,
            "starred_repositories": sum(value > 0 for value in counts),
            "zero_star_repositories": sum(value == 0 for value in counts)}
    if top_repositories:
        if any(not isinstance(repo.get("name"), str) or not repo["name"].strip() for repo in repos_data):
            raise ValueError("Repository ranking requires non-empty repository names.")
        ranked = sorted(repos_data, key=lambda repo: (-repo.get("stargazers_count", 0), repo["name"].casefold(), repo["name"]))
        summary["Top Repositories"] = [
            {"name": repo["name"], "stars": repo.get("stargazers_count", 0),
             "language": repo.get("language"), "url": repo.get("html_url")}
            for repo in ranked[:top_repositories]
        ]
    if include_filter_context:
        summary["Filters"] = {"exclude_forks": exclude_forks, "exclude_archived": exclude_archived,
            "exclude_disabled": exclude_disabled, "min_stars": min_stars, "min_forks": min_forks,
            "languages": sorted(selected_languages), "topics": sorted(selected_topics),
            "licenses": sorted(selected_licenses), "exclude_repositories": sorted({pattern.strip() for pattern in exclude_repositories or []}),
            "pushed_since": pushed_since, "pushed_before": pushed_before}
    if include_filter_context and max_stars is not None:
        summary["Filters"]["max_stars"] = max_stars
    if include_filter_context and min_size_kb:
        summary["Filters"]["min_size_kb"] = min_size_kb
    return summary


def safe_terminal_text(value):
    """Render control characters visibly while preserving printable Unicode."""
    return "".join(char if char.isprintable() else repr(char)[1:-1] for char in str(value))


def display_data(data):
    print("\n=== GitHub Profile Analysis ===")
    for key, value in data.items():
        print(f"{safe_terminal_text(key)}: {safe_terminal_text(value)}")
    print("================================\n")


def export_profile_json(stats, destination):
    destination = Path(destination).expanduser()
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=destination.parent, delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(stats, handle, ensure_ascii=False, allow_nan=False, indent=2)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description="Summarize a public GitHub profile.")
    parser.add_argument("username", nargs="?", default=USERNAME, help="GitHub username to analyze")
    parser.add_argument("--json", action="store_true", help="Print only a JSON profile summary")
    parser.add_argument("--exclude-forks", action="store_true", help="Exclude forks from repository metrics")
    parser.add_argument("--exclude-archived", action="store_true", help="Exclude archived repositories from metrics")
    parser.add_argument("--min-stars", type=int, default=0, help="Include only repositories with at least this many stars")
    parser.add_argument("--language", action="append", default=[], help="Restrict repository metrics to a primary language (repeatable, case-insensitive)")
    parser.add_argument("--output", help="Atomically save the profile summary as JSON")
    parser.add_argument("--topic", action="append", default=[], help="Include repositories matching any selected topic (repeatable)")
    parser.add_argument("--top-repositories", type=int, default=0, help="Include up to 100 repositories ranked by stars (0 disables)")
    parser.add_argument("--license", action="append", default=[], help="Include repositories matching an SPDX license ID (repeatable, case-insensitive)")
    parser.add_argument("--max-pages", type=int, default=MAX_REPOSITORY_PAGES, help="Bound repository page requests (1–1000); incomplete pagination fails without publishing partial metrics")
    parser.add_argument("--timeout-seconds", type=float, default=API_TIMEOUT_SECONDS, help="Per-request network timeout, greater than zero and at most 120 seconds")
    parser.add_argument("--exclude-repository", action="append", default=[], help="Exclude matching short repository names using case-insensitive fnmatch (repeatable)")
    parser.add_argument("--pushed-since", help="Include repositories pushed on or after this UTC date (YYYY-MM-DD)")
    parser.add_argument("--exclude-disabled", action="store_true", help="Exclude repositories disabled by GitHub from selected metrics")
    parser.add_argument("--star-concentration", action="store_true", help="Disclose top-repository star share and starred/zero-star population")
    parser.add_argument("--min-forks", type=int, default=0, help="Include only repositories with at least N forks")
    parser.add_argument("--include-filter-context", action="store_true", help="Disclose normalized selection filters alongside profile metrics")
    parser.add_argument("--pushed-before", help="Include repositories pushed on or before this inclusive UTC date")
    parser.add_argument("--max-stars", type=int, help="Include repositories at or below this inclusive star ceiling, at least --min-stars")
    parser.add_argument("--min-size-kb", type=int, default=0, help="Include repositories at least this GitHub-reported size in KB")
    args = parser.parse_args(argv)
    if not args.json:
        print("Fetching GitHub data...")
    try:
        options = {}
        if args.min_size_kb:
            options["min_size_kb"] = args.min_size_kb
        if args.max_stars is not None:
            options["max_stars"] = args.max_stars
        if args.pushed_before is not None:
            options["pushed_before"] = args.pushed_before
        if args.include_filter_context:
            options["include_filter_context"] = True
        if args.min_forks:
            options["min_forks"] = args.min_forks
        if args.star_concentration:
            options["star_concentration"] = True
        if args.exclude_disabled:
            options["exclude_disabled"] = True
        if args.pushed_since is not None:
            options["pushed_since"] = args.pushed_since
        if os.environ.get("GITHUB_TOKEN"):
            options["token"] = os.environ["GITHUB_TOKEN"]
        if args.exclude_forks:
            options["exclude_forks"] = True
        if args.exclude_archived:
            options["exclude_archived"] = True
        if args.min_stars:
            options["min_stars"] = args.min_stars
        if args.language:
            options["languages"] = args.language
        if args.exclude_repository:
            options["exclude_repositories"] = args.exclude_repository
        if args.timeout_seconds != API_TIMEOUT_SECONDS:
            options["timeout_seconds"] = args.timeout_seconds
        if args.max_pages != MAX_REPOSITORY_PAGES:
            options["max_pages"] = args.max_pages
        if args.license:
            options["licenses"] = args.license
        if args.topic:
            options["topics"] = args.topic
        if args.top_repositories:
            options["top_repositories"] = args.top_repositories
        stats = fetch_github_data(args.username, **options)
    except (requests.RequestException, ValueError) as exc:
        parser.exit(1, f"Error fetching GitHub profile: {exc}\n")
    if args.output:
        try:
            export_profile_json(stats, args.output)
        except (OSError, ValueError) as exc:
            parser.exit(1, f"Error saving profile summary: {exc}\n")
    if args.json:
        print(json.dumps(stats, ensure_ascii=False))
    else:
        display_data(stats)


if __name__ == "__main__":
    main()
