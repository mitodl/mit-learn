import { factories, urls } from "api/mitxonline-test-utils"
import { setMockResponse } from "api/test-utils"
import { env } from "@/env"
import { generateMetadata } from "./page"

const siteName = env("NEXT_PUBLIC_SITE_NAME")

jest.mock("@/app/getQueryClient", () => {
  const { makeBrowserQueryClient } = jest.requireActual("@/app/getQueryClient")
  return { getQueryClient: () => makeBrowserQueryClient({ maxRetries: 0 }) }
})

/**
 * Fallbacks are covered by productPageMetadata's tests; this checks the route
 * looks up the course and its course page.
 */
test("generateMetadata uses the course page's Wagtail SEO fields", async () => {
  const course = factories.courses.course()
  setMockResponse.get(
    urls.courses.coursesList({ readable_id: course.readable_id, live: true }),
    { results: [course] },
  )
  setMockResponse.get(urls.pages.coursePages(course.readable_id), {
    items: [
      factories.pages.coursePageItem({
        meta: {
          seo_title: "Learn Python Online",
          search_description: "Start coding with MIT.",
        },
      }),
    ],
  })

  const meta = await generateMetadata({
    params: Promise.resolve({
      readable_id: encodeURIComponent(course.readable_id),
    }),
  } as Parameters<typeof generateMetadata>[0])

  expect(meta.title).toBe(`Learn Python Online | ${siteName}`)
  expect(meta.description).toBe("Start coding with MIT.")
})
