"""main utilities"""

import asyncio
import datetime
import json
import logging
import os
import threading
from collections.abc import Callable
from enum import Flag, auto
from functools import wraps
from hashlib import md5
from itertools import batched, islice
from urllib.parse import unquote, urljoin, urlparse

import markdown2
import requests
from asgiref.sync import sync_to_async
from bs4 import BeautifulSoup
from django.conf import settings
from django.core.cache import caches
from django.db import close_old_connections
from django.http import HttpResponse
from nh3 import nh3
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

from main.cache_policy import CachePolicy, set_cache_policy
from main.constants import ALLOWED_HTML_ATTRIBUTES, ALLOWED_HTML_TAGS

log = logging.getLogger(__name__)

# This is the Django ImageField max path size
IMAGE_PATH_MAX_LENGTH = 100


def _sorted_query_string(query_dict):
    """Build a sorted query string for consistent cache keys."""
    items = []
    for key in sorted(query_dict.keys()):
        # Sort values within each key for consistent cache keys
        # (topic=a&topic=b and topic=b&topic=a should match)
        items.extend(f"{key}={value}" for value in sorted(query_dict.getlist(key)))
    return "&".join(items)


def _needs_negotiated_response(request) -> bool:
    """
    Whether the request needs content-negotiated rendering (e.g. the
    browsable API) rather than raw cached JSON bytes.
    """
    renderer = getattr(request, "accepted_renderer", None)
    if renderer is not None:
        # DRF negotiated the renderer in initial(); raw bytes only serve JSON
        return renderer.format != "json"
    return "text/html" in request.headers.get("Accept", "")


def _cached_response(request, cached_data):
    """
    Build a response from a cache entry (rendered JSON bytes or legacy dict).

    JSON requests get the cached bytes as-is, skipping re-rendering. Requests
    wanting another format (e.g. the browsable API) get a DRF Response so
    content negotiation still applies.
    """
    if not isinstance(cached_data, bytes):
        return Response(cached_data)
    if _needs_negotiated_response(request):
        return Response(json.loads(cached_data))
    return HttpResponse(cached_data, content_type="application/json")


def _mark_shared(request, response, *, shared: bool):
    """
    Stamp a response that the view cache will serve to any user.

    Only `cache_page_for_all_users` qualifies. `cache_page_for_anonymous_users`
    bypasses its cache entirely for authenticated users, so those responses are
    computed per request and may carry user-specific fields; a request taken by
    the `bypass` predicate is likewise uncached. Both must stay private, which
    is why this is driven by `only_anonymous` rather than applied wholesale.

    Only the JSON representation is user-independent. The same cached data
    rendered by DRF's browsable API comes out as HTML carrying the signed-in
    user's identity and a CSRF token, on the hit path as well as the miss, so a
    negotiated response is left unstamped and falls through to the middleware's
    private default.

    The stamp is read by CachePolicyMiddleware. It never enters the cache —
    only rendered bytes are stored — so it is re-applied on every hit.
    """
    if shared and not _needs_negotiated_response(request):
        set_cache_policy(response, CachePolicy.SHARED)
    return response


def _cache_response_json(cache_backend, cache_key, cache_timeout, response):
    """
    Cache the response's rendered JSON bytes.

    Piggybacks on the response's own render pass so a cache miss doesn't render
    the payload twice. Only a non-JSON renderer (the browsable API) needs a
    separate JSON render.
    """

    def store(rendered):
        content = (
            rendered.content
            if rendered.accepted_renderer.format == "json"
            else JSONRenderer().render(rendered.data)
        )
        cache_backend.set(cache_key, content, cache_timeout)

    if hasattr(response, "add_post_render_callback"):
        response.add_post_render_callback(store)
    else:
        cache_backend.set(
            cache_key, JSONRenderer().render(response.data), cache_timeout
        )


def _resolve_cache_timeout(timeout: int | None) -> int:
    """Resolve a cache timeout, deferring to settings when no timeout is given."""
    if timeout is None:
        return settings.REDIS_VIEW_CACHE_DURATION
    return timeout


def _cache_page_ignoring_cookies(  # noqa: C901
    timeout: int | None = None,
    cache: str = "default",
    key_prefix: str = "",
    *,
    only_anonymous: bool = False,
    bypass: Callable | None = None,
) -> Callable:
    """
    Build cache key from URL path + query params only, so users share the same
    cached response regardless of session/auth state.

    Unlike Django's cache_page which respects Vary headers (including Cookie),
    this decorator creates a consistent cache key regardless of session/auth state.

    Args:
        timeout: Cache timeout in seconds. If None, settings.REDIS_VIEW_CACHE_DURATION
            is read at request time. If <= 0, caching is skipped entirely.
        cache: Name of the cache backend to use.
        key_prefix: Prefix for the cache key.
        only_anonymous: If True, only cache for anonymous users; authenticated
            users bypass the cache entirely.
        bypass: Optional callable(request, *args, **kwargs) -> bool. When it
            returns True the view runs uncached (e.g. for privileged users who
            must see live data).
    """

    def inner_decorator(func):  # noqa: C901
        from asgiref.sync import iscoroutinefunction

        if iscoroutinefunction(func):

            @wraps(func)
            async def inner_function(request, *args, **kwargs):
                cache_timeout = _resolve_cache_timeout(timeout)
                if cache_timeout <= 0:
                    return await func(request, *args, **kwargs)

                if only_anonymous and request.user.is_authenticated:
                    return await func(request, *args, **kwargs)

                if bypass is not None and bypass(request, *args, **kwargs):
                    return await func(request, *args, **kwargs)

                query_string = _sorted_query_string(request.GET)
                raw_key = f"{key_prefix}:{request.path}:{query_string}"
                url_hash = md5(raw_key.encode()).hexdigest()  # noqa: S324
                cache_key = (
                    f"views.decorators.cache.cache_page.{key_prefix}.GET.{url_hash}"
                )

                cache_backend = caches[cache]

                cached_data = await cache_backend.aget(cache_key)
                if cached_data is not None:
                    return _mark_shared(
                        request,
                        _cached_response(request, cached_data),
                        shared=not only_anonymous,
                    )

                response = await func(request, *args, **kwargs)

                if response.status_code == 200:  # noqa: PLR2004
                    # Cache rendered JSON bytes so cache hits skip
                    # DRF serialization entirely
                    _cache_response_json(
                        cache_backend, cache_key, cache_timeout, response
                    )
                    _mark_shared(request, response, shared=not only_anonymous)

                return response

            return inner_function

        @wraps(func)
        def inner_function(request, *args, **kwargs):
            # Skip caching entirely if timeout is 0 or negative
            cache_timeout = _resolve_cache_timeout(timeout)
            if cache_timeout <= 0:
                return func(request, *args, **kwargs)

            # Skip caching for authenticated users if only_anonymous is set
            if only_anonymous and request.user.is_authenticated:
                return func(request, *args, **kwargs)

            # Skip caching when the bypass predicate opts this request out
            if bypass is not None and bypass(request, *args, **kwargs):
                return func(request, *args, **kwargs)

            # Build cache key from path + sorted query string (ignore cookies)
            query_string = _sorted_query_string(request.GET)
            raw_key = f"{key_prefix}:{request.path}:{query_string}"
            url_hash = md5(raw_key.encode()).hexdigest()  # noqa: S324
            cache_key = f"views.decorators.cache.cache_page.{key_prefix}.GET.{url_hash}"

            cache_backend = caches[cache]

            # Try to get from cache
            cached_data = cache_backend.get(cache_key)
            if cached_data is not None:
                return _mark_shared(
                    request,
                    _cached_response(request, cached_data),
                    shared=not only_anonymous,
                )

            # Execute view
            response = func(request, *args, **kwargs)

            # Only cache successful responses. Cache rendered JSON bytes so
            # cache hits skip DRF serialization entirely
            if response.status_code == 200:  # noqa: PLR2004
                _cache_response_json(cache_backend, cache_key, cache_timeout, response)
                _mark_shared(request, response, shared=not only_anonymous)

            return response

        return inner_function

    return inner_decorator


def path_surrogate_key(url: str) -> str:
    """
    Return the `path:` Surrogate-Key tag the Next.js proxy gives the page at
    `url`: `path:` plus the decoded path, without the query string.

    Every cached variant of the page shares this tag, so purging it covers
    each whitelisted query-param variant and the RSC payload, which a URL
    purge of the bare page misses.
    """
    return f"path:{unquote(urlparse(url).path)}"


def call_fastly_purge_surrogate_keys(surrogate_keys, timeout=30):
    """
    Hard-purge every Fastly-cached response tagged with any of the keys.

    Uses the bulk purge-by-key API (POST /service/<id>/purge, keys in the
    Surrogate-Key header, up to 256 per request) rather than the single-key
    endpoint, which takes the key in its URL path: `path:` keys contain
    slashes.

    Args:
        - surrogate_keys  The surrogate keys to purge
        - timeout         Timeout in seconds for the request (default: 30)
    Returns:
        - Dict of the response (resp.json)
    Raises:
        - HTTPError if the API returns an error status code
        - RequestException for network/timeout errors
    """
    if not settings.FASTLY_API_KEY:
        log.info("Skipping Fastly purge for %s (dev environment)", surrogate_keys)
        return {"status": "ok", "skipped": True}
    if not settings.FASTLY_SERVICE_ID:
        # Error, not info: with an API key configured this is a deployed
        # environment, where a missing service ID means no page is ever purged.
        log.error(
            "FASTLY_SERVICE_ID is not set; skipping Fastly purge for %s",
            surrogate_keys,
        )
        return {"status": "ok", "skipped": True}

    api_url = urljoin(
        settings.FASTLY_URL, f"/service/{settings.FASTLY_SERVICE_ID}/purge"
    )
    headers = {
        "fastly-key": settings.FASTLY_API_KEY,
        "Surrogate-Key": " ".join(surrogate_keys),
    }
    log.info("Purging Fastly surrogate keys %s", surrogate_keys)

    try:
        resp = requests.post(api_url, headers=headers, timeout=timeout)
        resp.raise_for_status()
    except requests.HTTPError:
        log.exception(
            "Fastly surrogate key purge failed: %s %s", resp.status_code, resp.reason
        )
        raise
    except requests.RequestException:
        log.exception("Fastly API network/timeout error for %s", api_url)
        raise

    log.info("Fastly returned: %s", resp.text)
    return resp.json()


def cache_page_for_anonymous_users(
    timeout: int | None = None, cache: str = "default", key_prefix: str = ""
) -> Callable:
    """
    Cache decorator for anonymous users only, ignoring Vary headers.

    Args:
        timeout: Cache timeout in seconds. If None, settings.REDIS_VIEW_CACHE_DURATION
            is read at request time. If <= 0, caching is skipped entirely.
        cache: Name of the cache backend to use.
        key_prefix: Prefix for the cache key.
    """
    return _cache_page_ignoring_cookies(
        timeout, cache=cache, key_prefix=key_prefix, only_anonymous=True
    )


def cache_page_for_all_users(
    timeout: int | None = None,
    cache: str = "default",
    key_prefix: str = "",
    bypass: Callable | None = None,
) -> Callable:
    """
    Cache decorator that ignores authentication and Vary headers.

    Builds cache key from URL path + query params only, so all users
    (anonymous or authenticated) share the same cached response.

    Unlike Django's cache_page which respects Vary headers (including Cookie),
    this decorator creates a consistent cache key regardless of session/auth state.

    Args:
        timeout: Cache timeout in seconds. If None, settings.REDIS_VIEW_CACHE_DURATION
            is read at request time. If <= 0, caching is skipped entirely.
        cache: Name of the cache backend to use.
        key_prefix: Prefix for the cache key.
        bypass: Optional callable(request, *args, **kwargs) -> bool. When it
            returns True the view runs uncached (e.g. for privileged users).
    """
    return _cache_page_ignoring_cookies(
        timeout,
        cache=cache,
        key_prefix=key_prefix,
        only_anonymous=False,
        bypass=bypass,
    )


class FeatureFlag(Flag):
    """
    FeatureFlag enum

    Members should have values of increasing powers of 2 (1, 2, 4, 8, ...)

    """

    EXAMPLE_FEATURE = auto()


def is_near_now(time):
    """
    Returns true if time is within five seconds or so of now
    Args:
        time (datetime.datetime):
            The time to test
    Returns:
        bool:
            True if near now, false otherwise
    """  # noqa: D401
    now = datetime.datetime.now(tz=datetime.UTC)
    five_seconds = datetime.timedelta(0, 5)
    return now - five_seconds < time < now + five_seconds


def now_in_utc():
    """
    Get the current time in UTC
    Returns:
        datetime.datetime: A datetime object for the current time
    """
    return datetime.datetime.now(tz=datetime.UTC)


def normalize_to_start_of_day(dt):
    """
    Normalizes a datetime value to the start of it's day

    Args:
        dt (datetime.datetime): the datetime to normalize

    Returns:
        datetime.datetime: the normalized datetime
    """  # noqa: D401
    return dt.replace(hour=0, minute=0, second=0, microsecond=0)


def db_sync_to_async(func):
    """Offload sync DB work to the thread pool, with per-call connection cleanup."""

    def wrapper(*args, **kwargs):
        close_old_connections()
        try:
            return func(*args, **kwargs)
        finally:
            close_old_connections()

    return sync_to_async(wrapper, thread_sensitive=False)


_worker_loop = None
_worker_loop_lock = threading.Lock()
_worker_loop_pid = None


def run_on_worker_loop(coro):
    """
    Run a coroutine on this process's long-lived event loop.

    Not `asyncio.run` (nor `async_to_sync`, which has the same defect): both
    create a loop per call and close it on return, and the clients these
    coroutines reach are `@cache`d and bind to whichever loop was alive when
    they were built. The second call in a process would then drive a cached
    gRPC channel onto a closed loop, causing content retrieval and credential
    generation to be skipped. One loop per process instead, so every call
    sees the loop its cached clients were built on.

    The loop is created lazily rather than at import, so that a prefork Celery
    child builds its own instead of inheriting the parent's -- an inherited
    loop shares its epoll fd with every sibling and is unusable. It is never
    closed: the process outliving it is the point, and
    CELERY_WORKER_MAX_MEMORY_PER_CHILD recycles the child, dropping the loop
    and the clients bound to it together.

    Args:
        coro (Coroutine): the coroutine to run

    Returns:
        Any: whatever the coroutine returns
    """
    global _worker_loop, _worker_loop_pid  # noqa: PLW0603

    pid = os.getpid()
    with _worker_loop_lock:
        # The pid check covers the fork itself: a child that inherited a
        # parent's loop object must not use it.
        if _worker_loop is None or _worker_loop_pid != pid:
            _worker_loop = asyncio.new_event_loop()
            _worker_loop_pid = pid
        # Run inside the lock: one loop cannot be re-entered, so a second
        # caller in this process has to wait rather than race. Celery's
        # prefork worker runs one task per child at a time, so nothing
        # contends in practice.
        return _worker_loop.run_until_complete(coro)


def chunks(iterable, *, chunk_size=20):
    """
    Yields chunks of an iterable as sub lists each of max size chunk_size.

    Args:
        iterable (iterable): iterable of elements to chunk
        chunk_size (int): Max size of each sublist

    Yields:
        list: List containing a slice of list_to_chunk
    """  # noqa: D401
    chunk_size = max(1, chunk_size)
    iterable = iter(iterable)
    chunk = list(islice(iterable, chunk_size))

    while len(chunk) > 0:
        yield chunk
        chunk = list(islice(iterable, chunk_size))


def merge_strings(list_or_str):
    """
    Recursively go through through nested lists of strings and merge into a flattened list.

    Args:
        list_or_str (any): A list of strings or a string

    Returns:
        list of str: A list of strings
    """  # noqa: E501

    list_to_return = []
    _merge_strings(list_or_str, list_to_return)
    return list_to_return


def _merge_strings(list_or_str, list_to_return):
    """
    Recursively go through through nested lists of strings and merge into a flattened list.

    Args:
        list_or_str (any): A list of strings or a string
        list_to_return (list of str): The list the strings will be added to
    """  # noqa: E501
    if isinstance(list_or_str, list):
        for item in list_or_str:
            _merge_strings(item, list_to_return)
    elif list_or_str is not None:
        list_to_return.append(list_or_str)


def filter_dict_keys(orig_dict, keys_to_keep, *, optional=False):
    """
    Returns a copy of a dictionary filtered by a collection of keys to keep

    Args:
        orig_dict (dict): A dictionary
        keys_to_keep (iterable): Keys to filter on
        optional (bool): If True, ignore keys that don't exist in the dict. If False, raise a KeyError.
    """  # noqa: D401, E501
    return {
        key: orig_dict[key] for key in keys_to_keep if not optional or key in orig_dict
    }


def filter_dict_with_renamed_keys(orig_dict, key_rename_dict, *, optional=False):
    """
    Returns a copy of a dictionary with keys renamed according to a provided dictionary

    Args:
        orig_dict (dict): A dictionary
        key_rename_dict (dict): Mapping of old key to new key
        optional (bool): If True, ignore keys that don't exist in the dict. If False, raise a KeyError.
    """  # noqa: D401, E501
    return {
        new_key: orig_dict[key]
        for key, new_key in key_rename_dict.items()
        if not optional or key in orig_dict
    }


def html_to_plain_text(html_str):
    """
    Takes an HTML string and returns text with HTML tags removed and line breaks replaced with spaces

    Args:
        html_str (str): A string containing HTML tags

    Returns:
        str: Plain text
    """  # noqa: D401, E501
    soup = BeautifulSoup(html_str, features="html.parser")
    return soup.get_text().replace("\n", " ")


def markdown_to_plain_text(markdown_str):
    """
    Takes a string and returns text with Markdown elements removed and line breaks
    replaced with spaces

    Args:
        markdown_str (str): A string containing Markdown

    Returns:
        str: Plain text
    """  # noqa: D401
    html_str = markdown2.markdown(markdown_str)
    return html_to_plain_text(html_str).strip()


def prefetched_iterator(query, chunk_size=2000):
    """
    This is a prefetch_related-safe version of what iterator() should do.
    It will sort and batch on the default django primary key

    Args:
        query (QuerySet): the django queryset to iterate
        chunk_size (int): the size of each chunk to fetch

    """  # noqa: D401
    # walk the records in ascending id order
    base_query = query.order_by("id")

    def _next(greater_than_id):
        """Returns the next batch"""  # noqa: D401
        return base_query.filter(id__gt=greater_than_id)[:chunk_size]

    batch = _next(0)

    while batch:
        item = None
        # evaluate each batch query here
        for item in batch:
            yield item

        # next batch starts after the last item.id
        batch = _next(item.id) if item is not None else None


def generate_filepath(filename, directory_name, suffix, prefix):
    """
    Generate and return the filepath for an uploaded image

    Args:
        filename(str): The name of the image file
        directory_name (str): A directory name
        suffix(str): 'small', 'medium', or ''
        prefix (str): A directory name to use as a prefix

    Returns:
        str: The filepath for the uploaded image.
    """
    name, ext = os.path.splitext(filename)  # noqa: PTH122
    timestamp = now_in_utc().replace(microsecond=0)
    path_format = "{prefix}/{directory_name}/{name}-{timestamp}{suffix}{ext}"

    path_without_name = path_format.format(
        timestamp=timestamp.strftime("%Y-%m-%dT%H%M%S"),
        prefix=prefix,
        directory_name=directory_name,
        suffix=suffix,
        ext=ext,
        name="",
    )
    if len(path_without_name) >= IMAGE_PATH_MAX_LENGTH:
        msg = f"path is longer than max length even without name: {path_without_name}"
        raise ValueError(msg)

    max_name_length = IMAGE_PATH_MAX_LENGTH - len(path_without_name)
    return path_format.format(
        name=name[:max_name_length],
        timestamp=timestamp.strftime("%Y-%m-%dT%H%M%S"),
        prefix=prefix,
        directory_name=directory_name,
        suffix=suffix,
        ext=ext,
    )


def extract_values(obj, key):
    """
    Pull all values of specified key from nested JSON.

    Args:
        obj(dict): The JSON object
        key(str): The JSON key to search for and extract

    Returns:
        list of matching key values

    """
    array = []

    def extract(obj, array, key):
        """Recursively search for values of key in JSON tree."""
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k == key:
                    array.append(v)
                if isinstance(v, dict | list):
                    extract(v, array, key)
        elif isinstance(obj, list):
            for item in obj:
                extract(item, array, key)
        return array

    return extract(obj, array, key)


def write_to_file(filename, contents):
    """
    Write content to a file in binary mode, creating directories if necessary

    Args:
        filename (str): The full-path filename to write to.
        contents (bytes): What to write to the file.

    """
    if not os.path.exists(os.path.dirname(filename)):  # noqa: PTH110, PTH120
        os.makedirs(os.path.dirname(filename))  # noqa: PTH103, PTH120
    if os.path.exists(filename):  # noqa: PTH110
        with open(filename, "rb") as infile:  # noqa: PTH123
            if infile.read() == contents:
                return
    with open(filename, "wb") as infile:  # noqa: PTH123
        infile.write(contents)


def write_x509_files():
    """Write the x509 certificate and key to files"""
    write_to_file(settings.MIT_WS_CERTIFICATE_FILE, settings.MIT_WS_CERTIFICATE)
    write_to_file(settings.MIT_WS_PRIVATE_KEY_FILE, settings.MIT_WS_PRIVATE_KEY)


def frontend_absolute_url(relative_path: str) -> str:
    """
    Create an absolute url to the frontend

    Args:
        relative_path(str): path relative to the frontend root

    Returns:
        str: absolute url path to the frontend
    """
    return urljoin(settings.APP_BASE_URL, relative_path)


def clean_data(data: str, tags=None, attributes=None) -> str:
    """Remove unwanted html tags from text"""
    if tags is None:
        tags = ALLOWED_HTML_TAGS
    if attributes is None:
        attributes = ALLOWED_HTML_ATTRIBUTES
    if data:
        return nh3.clean(data, tags=tags, attributes=attributes)
    return ""


def clear_views_cache(key_prefix: str | None = None) -> int:
    """
    Clear cached view responses from Redis.

    Args:
        key_prefix: If given, only clear responses cached under this key_prefix
            (as passed to the cache_page_* decorators). Otherwise clear all.
    """
    cache = caches["redis"]
    pattern = (
        f"views.decorators.cache.cache_page.{key_prefix}.*" if key_prefix else "views.*"
    )

    if hasattr(cache, "delete_pattern"):
        # itersize is the SCAN COUNT: django-redis defaults it to 10, so a
        # delete_pattern over a large shared keyspace (this cache shares its
        # Redis with the Celery broker + result backend) needs ~keyspace/10
        # round-trips. Raising it ~100x cuts a multi-second scan to a fraction.
        return cache.delete_pattern(pattern, itersize=1000)
    # Backends without SCAN-based pattern deletion (DummyCache in tests,
    # LocMemCache) can't clear selectively -- flush everything instead.
    cache.clear()
    return 0


# Fastly's bulk purge takes at most 256 keys per request.
FASTLY_PURGE_BATCH_SIZE = 128
FASTLY_PURGE_TIMEOUT_SECONDS = 5


def clear_views_caches_and_purge_pages(key_prefixes, page_urls):
    """
    Clear the Redis view caches under each key prefix, then hard-purge the
    pages from Fastly.

    Pages are purged by their `path:` surrogate keys, which cover each
    query-param variant of a page and its RSC payload. A page listed twice is
    purged once, and keys go in batches of `FASTLY_PURGE_BATCH_SIZE`.
    Best-effort: a failed Redis clear or purge batch is logged and the rest
    still run, so the caller's save still succeeds.
    """
    for key_prefix in key_prefixes:
        try:
            clear_views_cache(key_prefix=key_prefix)
        except Exception:
            log.exception("Failed to clear the %s view cache", key_prefix)
    keys = list(dict.fromkeys(path_surrogate_key(url) for url in page_urls))
    for batch in batched(keys, FASTLY_PURGE_BATCH_SIZE):
        try:
            call_fastly_purge_surrogate_keys(
                list(batch), timeout=FASTLY_PURGE_TIMEOUT_SECONDS
            )
        except requests.RequestException:
            log.exception("Fastly purge failed for %s", batch)


def checksum_for_content(content: str) -> str:
    """
    Generate a checksum based on the provided content string
    """
    hasher = md5()  # noqa: S324
    if content:
        hasher.update(content.encode("utf-8"))
        return hasher.hexdigest()
    return None
