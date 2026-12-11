/**
 * Validate the environment variables we use throughout the app.
 *
 * This only validates them. It does not transform them (e.g., into a boolean).
 * NEXT_PUBLIC_* vars should still be accessed via the env()/requiredEnv()
 * helpers (src/env.ts); server-only vars via process.env directly.
 *
 * The `.required()` fields below are the single source of truth for "which
 * vars must be present." validateEnv() is consumed by:
 *  - next.config.js (local-dev check at `next build` / `next start`)
 *  - src/instrumentation-node.ts (server startup check in Kubernetes pods)
 */
// eslint-disable-next-line @typescript-eslint/no-var-requires
const yup = require("yup")

const schema = yup.object().shape({
  // Server-only env vars
  MITOL_NOINDEX: yup.string().oneOf(["true", "false"]),
  POSTHOG_SECRET_KEY: yup.string(),
  // Tuning for the server's flag evaluation; see src/common/serverFeatureFlags.ts
  POSTHOG_SERVER_FLAGS_WAIT_MS: yup
    .string()
    .matches(/^\d+$/, { excludeEmptyString: true }),
  POSTHOG_SERVER_FLAGS_POLLING_INTERVAL_MS: yup
    .string()
    .matches(/^\d+$/, { excludeEmptyString: true }),
  // Required client/server vars — must be present in local dev and at runtime.
  NEXT_PUBLIC_ORIGIN: yup
    .string()
    .required()
    .test(
      "is-http-url",
      "NEXT_PUBLIC_ORIGIN must be an absolute http(s) URL (e.g. https://learn.mit.edu)",
      (value) => {
        if (!value) return true // absence is .required()'s error to report
        try {
          const url = new URL(value)
          return url.protocol === "http:" || url.protocol === "https:"
        } catch {
          return false
        }
      },
    ),
  NEXT_PUBLIC_MITOL_API_BASE_URL: yup.string().required(),
  NEXT_PUBLIC_SITE_NAME: yup.string().required(),
  NEXT_PUBLIC_MITOL_SUPPORT_EMAIL: yup.string().required(),
  NEXT_PUBLIC_CSRF_COOKIE_NAME: yup.string().required(),
  NEXT_PUBLIC_MITX_ONLINE_LEGACY_BASE_URL: yup.string().required(),
  NEXT_PUBLIC_MITX_ONLINE_BASE_URL: yup.string().required(),
  NEXT_PUBLIC_MITX_ONLINE_CSRF_COOKIE_NAME: yup.string().required(),
  // Optional client or server vars
  NEXT_PUBLIC_APPZI_URL: yup.string(),
  // CDN TTL for HTML pages; see getCacheSMaxageSeconds in src/common/config.ts
  NEXT_PUBLIC_CACHE_S_MAXAGE_SECONDS: yup
    .string()
    .matches(/^\d+$/, { excludeEmptyString: true }),
  NEXT_PUBLIC_MITOL_AXIOS_WITH_CREDENTIALS: yup
    .string()
    .oneOf(["true", "false"]),
  // Server-readable half of the hybrid search kill switch; see
  // src/common/hybridSearch.ts. Unset means hybrid search, the default.
  NEXT_PUBLIC_DISABLE_HYBRID_SEARCH: yup.string().oneOf(["true", "false"]),
  NEXT_PUBLIC_POSTHOG_API_KEY: yup.string(),
  NEXT_PUBLIC_POSTHOG_FEATURE_PREFIX: yup.string(),
  NEXT_PUBLIC_POSTHOG_API_HOST: yup.string(),
  NEXT_PUBLIC_POSTHOG_UI_HOST: yup.string(),
  NEXT_PUBLIC_HUBSPOT_PORTAL_ID: yup.string(),
  NEXT_PUBLIC_VERSION: yup.string(),
  NEXT_PUBLIC_RECAPTCHA_SITE_KEY: yup.string(),
  // HubSpot form backing the /organizational-learning lead form. Optional: the
  // form area reports itself unavailable rather than rendering when unset.
  NEXT_PUBLIC_ORG_LEARNING_HUBSPOT_FORM_ID: yup.string(),
  // Form behind the /educator "Share your story" CTA. Optional: the Share
  // panel is not rendered when unset.
  NEXT_PUBLIC_EDUCATOR_SHARE_STORY_URL: yup.string(),
  // Form behind the /support "Share your story" CTAs. Optional: those CTAs are
  // not rendered when unset.
  NEXT_PUBLIC_SUPPORT_SHARE_STORY_URL: yup.string(),
  NEXT_PUBLIC_SENTRY_DSN: yup.string(),
  NEXT_PUBLIC_SENTRY_ENV: yup.string(),
  NEXT_PUBLIC_SENTRY_PROFILES_SAMPLE_RATE: yup.string(),
  NEXT_PUBLIC_SENTRY_TRACES_SAMPLE_RATE: yup.string(),
  // Base URL of the OL Analytics API (ol-analytics-api). Optional: environments
  // without an analytics deployment simply do not surface the org analytics
  // dashboard — see isAnalyticsConfigured() in api/runtime.
  NEXT_PUBLIC_ANALYTICS_API_BASE_URL: yup.string(),
  NEXT_PUBLIC_LEARN_AI_RECOMMENDATION_ENDPOINT: yup.string(),
  NEXT_PUBLIC_LEARN_AI_SYLLABUS_ENDPOINT: yup.string(),
  NEXT_PUBLIC_LEARN_AI_CSRF_COOKIE_NAME: yup.string(),
  NEXT_PUBLIC_LEARN_AI_SEARCH_SUMMARY_ENDPOINT: yup.string(),
  NEXT_PUBLIC_LEARN_AI_SUPPORT_ENDPOINT: yup.string(),
  NEXT_PUBLIC_PODCASTS_FEATURED_LIST_LEARNINGPATH_ID: yup
    .string()
    .matches(/^\d+$/, { excludeEmptyString: true }),
  // The learning path whose items the redesigned home page's Explore, Learn
  // and Earn cards feature. Unset, the cards show no items.
  NEXT_PUBLIC_HOME_FEATURED_LIST_LEARNINGPATH_ID: yup
    .string()
    .matches(/^\d+$/, { excludeEmptyString: true }),
  GOOGLE_MAPS_API_KEY: yup.string(),
})

/**
 * Validate process.env against the schema. `abortEarly: false` collects every
 * problem into a single ValidationError (see `.errors`) so a misconfigured pod
 * reports all bad vars at once rather than one per restart.
 */
const validateEnv = () =>
  schema.validateSync(process.env, { abortEarly: false })

module.exports = { validateEnv, schema }
