import { NextRequest } from "next/server"
import { isPageRoute, mitxonlineSurrogateKey, proxy } from "./proxy"
import { CSP_HEADER, contentSecurityPolicy } from "@/common/csp"

describe("isPageRoute", () => {
  test.each([
    "/",
    "/about",
    "/search",
    // Course/program readable ids legitimately contain dots and can end in a
    // dotted suffix (e.g. 5.601x). These are HTML pages, not static assets.
    "/courses/course-v1:MITxT+5.601x",
    "/programs/program-v1:MITxT+18.01x",
    // Sitemaps are dynamically generated and tagged for purge-on-deploy.
    "/sitemaps/resources/sitemap/0.xml",
    "/sitemaps/sitemap-index.xml",
    // The OCW course sitemap index has to sit at the site root, not under
    // /sitemaps/, to list the sitemaps under /courses/o/.
    "/sitemap-index-courses-o.xml",
  ])("treats %s as a page route", (pathname) => {
    expect(isPageRoute(pathname)).toBe(true)
  })

  test.each([
    // JSON healthcheck
    "/healthcheck",
    // Static assets served as immutable files
    "/favicon.ico",
    "/images/mit-dome-2.jpg",
    "/static/app.css",
    // Only the known sitemap index is a page among root .xml files.
    "/sitemap-index-other.xml",
    // Anything under the Next.js internals tree, regardless of extension —
    // including extensionless endpoints like the image optimizer.
    "/_next/static/chunk.js",
    "/_next/image",
  ])("treats %s as a non-page route", (pathname) => {
    expect(isPageRoute(pathname)).toBe(false)
  })
})

describe("mitxonlineSurrogateKey", () => {
  describe("course pages — /courses/:readable_id", () => {
    it("returns mitxonline:course key", () => {
      expect(
        mitxonlineSurrogateKey("/courses/course-v1:MITx+6.00.1x+3T2019"),
      ).toBe("mitxonline:course:course-v1:MITx+6.00.1x+3T2019")
    })

    it("handles URL-encoded readable_id", () => {
      const encoded = encodeURIComponent("course-v1:MITx+6.00.1x+3T2019")
      expect(mitxonlineSurrogateKey(`/courses/${encoded}`)).toBe(
        "mitxonline:course:course-v1:MITx+6.00.1x+3T2019",
      )
    })
  })

  describe("program pages — /programs/:readable_id and /courses/p/:readable_id", () => {
    it("returns mitxonline:program key for /programs/:readable_id", () => {
      expect(mitxonlineSurrogateKey("/programs/program-v1:MITx+SDS")).toBe(
        "mitxonline:program:program-v1:MITx+SDS",
      )
    })

    it("returns mitxonline:program key for /courses/p/:readable_id (ProgramAsCoursePage)", () => {
      // /courses/p/ renders ProgramAsCoursePage — the readable_id belongs to a
      // program, so the surrogate key must use the program namespace so that
      // MITxOnline's program-save signal purges this page correctly.
      expect(mitxonlineSurrogateKey("/courses/p/program-v1:MITx+SDS")).toBe(
        "mitxonline:program:program-v1:MITx+SDS",
      )
    })
  })

  describe("non-product pages", () => {
    it.each(["/", "/search", "/about", "/courses", "/programs"])(
      "returns null for %s",
      (pathname) => {
        expect(mitxonlineSurrogateKey(pathname)).toBeNull()
      },
    )
  })

  describe("hostile URL segments — regression: Headers.set() crash on control characters", () => {
    it("returns null without throwing on malformed percent-encoding in course path", () => {
      // %GG is not valid percent-encoding — decodeURIComponent would throw URIError
      expect(() => mitxonlineSurrogateKey("/courses/%GG")).not.toThrow()
      expect(mitxonlineSurrogateKey("/courses/%GG")).toBeNull()
    })

    it("returns null without throwing on malformed percent-encoding in program path", () => {
      expect(() => mitxonlineSurrogateKey("/programs/%GG")).not.toThrow()
      expect(mitxonlineSurrogateKey("/programs/%GG")).toBeNull()
    })

    it("returns null on CRLF in course path (%0D%0A decodes to \\r\\n)", () => {
      // Without safeDecodeSegment, passing this to Headers.set() would throw TypeError
      expect(() =>
        mitxonlineSurrogateKey("/courses/foo%0D%0AX-Injected%3A+yes"),
      ).not.toThrow()
      expect(
        mitxonlineSurrogateKey("/courses/foo%0D%0AX-Injected%3A+yes"),
      ).toBeNull()
    })

    it("returns null on CRLF in program path", () => {
      expect(() =>
        mitxonlineSurrogateKey("/programs/foo%0D%0AX-Injected%3A+yes"),
      ).not.toThrow()
      expect(
        mitxonlineSurrogateKey("/programs/foo%0D%0AX-Injected%3A+yes"),
      ).toBeNull()
    })

    it("returns null on null byte in course path", () => {
      expect(() => mitxonlineSurrogateKey("/courses/foo%00bar")).not.toThrow()
      expect(mitxonlineSurrogateKey("/courses/foo%00bar")).toBeNull()
    })

    it("returns null on null byte in program path", () => {
      expect(() => mitxonlineSurrogateKey("/programs/foo%00bar")).not.toThrow()
      expect(mitxonlineSurrogateKey("/programs/foo%00bar")).toBeNull()
    })
  })
})

describe("proxy", () => {
  const makeRequest = (pathname: string) =>
    new NextRequest(new URL(pathname, "https://learn.mit.edu"))

  const S_MAXAGE_SECONDS = 7200
  const originalEnv = process.env

  beforeEach(() => {
    process.env = {
      ...originalEnv,
      NEXT_PUBLIC_CACHE_S_MAXAGE_SECONDS: String(S_MAXAGE_SECONDS),
    }
  })
  afterEach(() => {
    process.env = originalEnv
  })

  test("tags generic page routes with Cache-Control and html-pages and path Surrogate-Keys", () => {
    const response = proxy(makeRequest("/about"))
    expect(response.headers.get("Surrogate-Key")).toBe("html-pages path:/about")
    // s-maxage is in seconds, and comes from the configured CDN TTL.
    expect(response.headers.get("Cache-Control")).toBe(
      `s-maxage=${S_MAXAGE_SECONDS}, stale-if-error=86400, stale-while-revalidate=86400`,
    )
  })

  test("caches the OCW course sitemap index like a page", () => {
    const response = proxy(makeRequest("/sitemap-index-courses-o.xml"))
    expect(response.headers.get("Cache-Control")).toBe(
      `s-maxage=${S_MAXAGE_SECONDS}, stale-if-error=86400, stale-while-revalidate=86400`,
    )
    expect(response.headers.get("Surrogate-Key")).toBe(
      "html-pages path:/sitemap-index-courses-o.xml",
    )
  })

  test("appends per-item surrogate key for MITxOnline course pages", () => {
    const response = proxy(makeRequest("/courses/course-v1:MITxT+5.601x"))
    expect(response.headers.get("Surrogate-Key")).toBe(
      "html-pages path:/courses/course-v1:MITxT+5.601x mitxonline:course:course-v1:MITxT+5.601x",
    )
  })

  test("tags every query variant of a page with the same decoded path key", () => {
    const plain = proxy(makeRequest("/c/unit/mit%3Axpro"))
    const filtered = proxy(makeRequest("/c/unit/mit%3Axpro?page=2&_rsc=x"))
    expect(plain.headers.get("Surrogate-Key")).toBe(
      "html-pages path:/c/unit/mit:xpro",
    )
    expect(filtered.headers.get("Surrogate-Key")).toBe(
      plain.headers.get("Surrogate-Key"),
    )
  })

  test("appends per-item surrogate key for MITxOnline program pages (/programs/)", () => {
    const response = proxy(makeRequest("/programs/program-v1:MITxT+18.01x"))
    expect(response.headers.get("Surrogate-Key")).toBe(
      "html-pages path:/programs/program-v1:MITxT+18.01x mitxonline:program:program-v1:MITxT+18.01x",
    )
  })

  test("appends mitxonline:program surrogate key for /courses/p/ (ProgramAsCoursePage)", () => {
    const response = proxy(makeRequest("/courses/p/program-v1:MITxT+18.01x"))
    expect(response.headers.get("Surrogate-Key")).toBe(
      "html-pages path:/courses/p/program-v1:MITxT+18.01x mitxonline:program:program-v1:MITxT+18.01x",
    )
  })

  test("keeps program letters out of the shared cache", () => {
    // A revoked letter must stop being served right away, and nothing purges
    // a letter's cached HTML.
    const response = proxy(
      makeRequest("/program_letter/5de96fc0-449e-4668-be89-a119dbdcab79/view"),
    )
    expect(response.headers.get("Cache-Control")).toBe("private, no-store")
    expect(response.headers.get("Surrogate-Key")).toBeNull()
  })

  test("leaves non-page routes untagged", () => {
    const response = proxy(makeRequest("/healthcheck"))
    expect(response.headers.get("Surrogate-Key")).toBeNull()
    expect(response.headers.get("Cache-Control")).toBeNull()
  })

  test("does not throw on CRLF in course path and falls back to html-pages only", () => {
    // Regression: without safeDecodeSegment, Headers.set() would throw TypeError
    // when the decoded segment contains \r\n (%0D%0A).
    expect(() =>
      proxy(makeRequest("/courses/foo%0D%0AX-Injected%3A+yes")),
    ).not.toThrow()
    const response = proxy(makeRequest("/courses/foo%0D%0AX-Injected%3A+yes"))
    expect(response.headers.get("Surrogate-Key")).toBe("html-pages")
  })

  test("does not throw on a path that decodes outside ASCII and falls back to html-pages only", () => {
    // Headers.set() throws on characters above U+00FF, such as an en dash.
    const response = proxy(makeRequest("/c/topic/%E2%80%93"))
    expect(response.headers.get("Surrogate-Key")).toBe("html-pages")
  })

  describe("Content-Security-Policy", () => {
    test.each([
      ["/", "site"],
      ["/search", "site"],
      ["/video/123", "site"],
      ["/video/embed/123", "embed"],
      ["/podcast/embed/137277", "embed"],
    ] as const)("serves the %s policy on %s", (pathname, group) => {
      const response = proxy(makeRequest(pathname))
      expect(response.headers.get(CSP_HEADER)).toBe(
        contentSecurityPolicy(group),
      )
    })

    /**
     * /program_letter/ returns early from proxy() to send `private, no-store`,
     * and before the CSP was hoisted above that branch it returned without a
     * policy at all. The failure is invisible in both directions: a page that
     * sends no policy reports no violations during the soak, and at enforce it
     * is the one page carrying a learner's name with no frame-ancestors.
     */
    test("uncached page routes still get a policy", () => {
      const response = proxy(makeRequest("/program_letter/abc123"))
      expect(response.headers.get(CSP_HEADER)).toBe(
        contentSecurityPolicy("site"),
      )
      // ...without disturbing the no-store that branch exists to send.
      expect(response.headers.get("Cache-Control")).toBe("private, no-store")
      expect(response.headers.get("Surrogate-Key")).toBeNull()
    })

    test("leaves Next.js internals and the healthcheck alone", () => {
      for (const pathname of ["/healthcheck", "/_next/static/chunk.js"]) {
        expect(proxy(makeRequest(pathname)).headers.get(CSP_HEADER)).toBeNull()
      }
    })

    /**
     * isPageRoute() treats an asset-like suffix as a static file, which is
     * right for caching but would leave these documents without a policy:
     * /video/embed/abc.js renders the embed not-found page and
     * /games/arithmix/<x>.js matches the game's catch-all page. A page that
     * sends no policy reports no violations, so the gap would be invisible.
     */
    test.each([
      ["/video/embed/abc.js", "embed"],
      ["/games/arithmix/example.js", "site"],
    ] as const)(
      "serves a policy on %s despite its asset-like suffix",
      (pathname, group) => {
        const response = proxy(makeRequest(pathname))
        expect(response.headers.get(CSP_HEADER)).toBe(
          contentSecurityPolicy(group),
        )
        // Caching is still decided by isPageRoute(), unchanged.
        expect(response.headers.get("Cache-Control")).toBeNull()
        expect(response.headers.get("Surrogate-Key")).toBeNull()
      },
    )

    test("does not disturb Cache-Control or Surrogate-Key on embed routes", () => {
      const response = proxy(makeRequest("/video/embed/123"))
      expect(response.headers.get("Surrogate-Key")).toBe(
        "html-pages path:/video/embed/123",
      )
      expect(response.headers.get("Cache-Control")).toBe(
        `s-maxage=${S_MAXAGE_SECONDS}, stale-if-error=86400, stale-while-revalidate=86400`,
      )
    })

    /**
     * Cache safety, asserted rather than watched on a metric afterwards.
     * learn.mit.edu HTML is cached per-URL at Fastly, so a policy that varied
     * by request header would need a Vary and would wreck the hit ratio the
     * whole design exists to protect. The branch keys on pathname only.
     */
    test("is byte-identical for the same path regardless of request headers", () => {
      const withHeaders = (headers: Record<string, string>) =>
        proxy(
          new NextRequest(new URL("/search", "https://learn.mit.edu"), {
            headers,
          }),
        ).headers.get(CSP_HEADER)

      const baseline = withHeaders({})
      expect(baseline).not.toBeNull()
      const variants: Record<string, string>[] = [
        { Referer: "https://example.com/" },
        { Cookie: "sessionid=abc123" },
        { "Sec-Fetch-Dest": "iframe" },
        // The three above are the obvious ones. These are the headers a CDN
        // is most likely to be keyed on, so they are the ones whose influence
        // would actually cost a hit ratio.
        { Host: "qa.learn.mit.edu" },
        { "X-Forwarded-Host": "qa.learn.mit.edu" },
        { "X-Forwarded-Proto": "http" },
        { "User-Agent": "Mozilla/5.0 (compatible; Googlebot/2.1)" },
        { "Accept-Language": "fr-FR" },
      ]
      for (const headers of variants) {
        expect(withHeaders(headers)).toBe(baseline)
      }
    })
  })

  /**
   * Regression: the image optimizer fetches local images by routing an
   * internal request through proxy with no Host or X-Forwarded-Proto header.
   * In Oct 2025 an https redirect in the old middleware.ts answered those with
   * a 301, so every local image failed with "isn't a valid image ... received
   * null". That redirect only ran when NODE_ENV was "production", so this
   * test sets it.
   */
  describe("image optimizer's internal fetches", () => {
    beforeEach(() => {
      process.env = { ...process.env, NODE_ENV: "production" }
    })

    test.each([
      "/images/hero/hero-1.png",
      "/static/images/hero/hero-1.png",
      "/_next/static/media/graduate.05tvlwc2-um9z.png",
    ])("passes %s through without redirecting", (pathname) => {
      const response = proxy(
        new NextRequest(new URL(pathname, "http://localhost:3000")),
      )
      expect(response.headers.get("x-middleware-next")).toBe("1")
      expect(response.headers.get("Location")).toBeNull()
    })
  })
})
