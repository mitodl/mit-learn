import type { AppRoutes } from "../../.next/types/routes"

/**
 * Registry of URL query params the app is allowed to read.
 *
 * Fastly keys its cache for this app on a whitelist of query params
 * (ol-infrastructure: .../mit_learn/snippets/cache_key_query_whitelist.vcl).
 * A param NOT in that whitelist does not distinguish cache entries: if the
 * server's output depended on it, users would receive whichever variant was
 * cached first. This registry makes reads of unregistered params a type
 * error, so every param the app can read is one the CDN keys on.
 * See https://github.com/mitodl/hq/issues/12925.
 *
 * There are two ways a query param can influence server rendering:
 *
 * 1. Read in a server component — the `searchParams` prop of a page.tsx or
 *    generateMetadata. Un-keyed, this is the severe case: the wrong variant
 *    is baked into the cached HTML/RSC payload and never corrects.
 * 2. Read in a client component via useSearchParams. The app is
 *    force-dynamic, so client components also render once on the server for
 *    the initial HTML ("client component" really means "client AND
 *    server"). Un-keyed, this self-heals at hydration — the client router
 *    re-reads window.location — at the cost of a wrong first paint and a
 *    hydration error.
 *
 * Some type-2 reads never reach the server-rendered HTML at all, e.g. a
 * param only consumed inside an effect (`account_action_status`). Those
 * could be left un-keyed, but we register ALL readable params anyway:
 * "readable ⇔ cache-keyed" is the simple rule, params like that cost
 * little fragmentation, and nothing would catch a later refactor moving an
 * effect-only read into render. The fragmentation this whitelist fights
 * comes from truly irrelevant params (`utm_*`, stale crawler params),
 * which stay unreadable and un-keyed.
 *
 * To use a new query param: add it to the Fastly whitelist in
 * ol-infrastructure FIRST, then to SERVER_KEYED_PARAMS here.
 *
 * (`_rsc`, the remaining Fastly whitelist entry, is framework-managed and
 * never read by app code, so it is deliberately not registered.)
 *
 * Known exception: `resource_title`, `syllabus`, `syllabus_only`, and
 * `recommender` are read via ol-components' RoutedDrawer (exempt from the
 * useSearchParams import ban) without being registered or cache-keyed.
 * Like the effect-only case above, that is safe only while drawer content
 * renders nothing during SSR (RoutedDrawer mounts closed and opens in an
 * effect, with no `keepMounted`). If drawers ever SSR their content, these
 * params must be added to the Fastly whitelist and this registry.
 *
 * Known exception: `enroll` and `run`, the marker a product page's sign-up
 * redirect returns with (app-pages/ProductPages/enrollResume.ts). They are read
 * from window.location inside an effect, not through useAppSearchParams, so a
 * refactor moving the read into render would fail on the server rather than
 * silently vary cached output.
 */

const SERVER_KEYED_PARAMS = [
  // Search facet params — Object.keys(resourceSearchValidators) from
  // @mitodl/course-search-utils, pinned by searchParams.test.ts. Sorted.
  "aggregations",
  "certification",
  "certification_type",
  "content_file_score_weight",
  "course_feature",
  "delivery",
  "department",
  "dev_mode",
  "free",
  "id",
  "level",
  "limit",
  "max_incompleteness_penalty",
  "min_score",
  "ocw_topic",
  "offered_by",
  "offset",
  "platform",
  "professional",
  "q",
  "resource_category",
  "resource_type",
  "resource_type_group",
  "search_mode",
  "show_ocw_files",
  "slop",
  "sortby",
  "topic",
  "yearly_decay_percent",
  // Vector search admin params -- VECTOR_SCORE_TUNING_PARAMS in
  // page-components/SearchDisplay/vectorSearchParams.ts. Sorted.
  "completeness_penalty",
  "program_boost",
  "score_cutoff",
  "score_cutoff_ratio",
  "staleness_horizon_years",
  "staleness_penalty",
  // Application params.
  "resource",
  "page",
  "vector_search",
  "playlist",
  "t",
  "token",
  "error_code",
  "content_type",
  "next",
  "enrollment_status",
  "error_type",
  "enrollment_title",
  "enrollment_org_id",
  "order_status",
  "order_id",
  "account_action",
  "account_action_status",
  "is_new_user",
  "status",
  "modules",
  "show",
] as const

type ServerSearchParam = (typeof SERVER_KEYED_PARAMS)[number]

/** A route's resolved `searchParams`, narrowed to the cache-key whitelist. */
type ServerSearchParams = Partial<Record<ServerSearchParam, string | string[]>>

/**
 * Read-only view of URL query params whose named lookups (`get`/`getAll`/
 * `has`) accept registered params only. Use this as the parameter type of
 * any helper that reads params by name: it prevents the helper body from
 * reading unregistered names, while still accepting the useAppSearchParams
 * result AND plain URLSearchParams values (whose lookups take any string).
 */
interface RegisteredSearchParams {
  get(name: ServerSearchParam): string | null
  getAll(name: ServerSearchParam): string[]
  has(name: ServerSearchParam): boolean
  keys(): Iterable<string>
  toString(): string
}

/**
 * Drop-in replacement for Next's global `PageProps` that narrows
 * `searchParams` to the cache-key whitelist. Enforced within `main/src` by
 * the `@typescript-eslint/no-restricted-types` ban on `PageProps`.
 */
type AppPageProps<Route extends AppRoutes> = Omit<
  // eslint-disable-next-line @typescript-eslint/no-restricted-types -- the one sanctioned PageProps reference; this is the wrapper
  PageProps<Route>,
  "searchParams"
> & {
  searchParams: Promise<ServerSearchParams>
}

export { SERVER_KEYED_PARAMS }
export type {
  ServerSearchParam,
  ServerSearchParams,
  RegisteredSearchParams,
  AppPageProps,
}
