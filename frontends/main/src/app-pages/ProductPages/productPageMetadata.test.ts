import { factories, urls } from "api/mitxonline-test-utils"
import { setMockResponse } from "api/test-utils"
import { coursesQueries } from "api/mitxonline-hooks/courses"
import { pagesQueries } from "api/mitxonline-hooks/pages"
import { nextNavigationMocks } from "ol-test-utilities/mocks/nextNavigation"
import { DEFAULT_RESOURCE_IMG } from "ol-utilities"
import { env } from "@/env"
import { productPageMetadata } from "./productPageMetadata"

jest.mock("@/app/getQueryClient", () => {
  const { makeBrowserQueryClient } = jest.requireActual("@/app/getQueryClient")
  return { getQueryClient: () => makeBrowserQueryClient({ maxRetries: 0 }) }
})

const siteName = env("NEXT_PUBLIC_SITE_NAME")

const setup = (readableId: string) => ({
  productsQuery: coursesQueries.coursesList({
    readable_id: readableId,
    live: true,
  }),
  wagtailPagesQuery: pagesQueries.coursePages(readableId),
})

const mockCourse = (course = factories.courses.course()) => {
  setMockResponse.get(
    urls.courses.coursesList({ readable_id: course.readable_id, live: true }),
    { results: [course] },
  )
  return course
}

const mockWagtailMeta = (
  readableId: string,
  meta: { seo_title: string; search_description: string },
) =>
  setMockResponse.get(urls.pages.coursePages(readableId), {
    items: [factories.pages.coursePageItem({ meta })],
  })

describe("productPageMetadata", () => {
  test("uses the Wagtail Title tag and Meta description", async () => {
    const course = mockCourse()
    mockWagtailMeta(course.readable_id, {
      seo_title: "Learn Python Online",
      search_description: "Start coding with MIT.",
    })

    const meta = await productPageMetadata(setup(course.readable_id))

    expect(meta.title).toBe(`Learn Python Online | ${siteName}`)
    expect(meta.openGraph?.title).toBe(`Learn Python Online | ${siteName}`)
    expect(meta.twitter?.title).toBe(`Learn Python Online | ${siteName}`)
    expect(meta.description).toBe("Start coding with MIT.")
    expect(meta.openGraph?.description).toBe("Start coding with MIT.")
    expect(meta.twitter?.description).toBe("Start coding with MIT.")
  })

  test.each([
    ["empty", { seo_title: "", search_description: "" }],
    ["blank", { seo_title: "  ", search_description: "\n" }],
  ])(
    "falls back to the product title and description when the SEO fields are %s",
    async (_label, seoMeta) => {
      const course = mockCourse(
        factories.courses.course({
          page: { description: "<p>Learn to code with MIT.</p>" },
        }),
      )
      mockWagtailMeta(course.readable_id, seoMeta)

      const meta = await productPageMetadata(setup(course.readable_id))

      expect(meta.title).toBe(`${course.title} | ${siteName}`)
      expect(meta.description).toBe("Learn to code with MIT.")
      expect(meta.openGraph?.description).toBe("Learn to code with MIT.")
    },
  )

  test("falls back to the product title when there's no Wagtail page", async () => {
    const course = mockCourse()
    setMockResponse.get(urls.pages.coursePages(course.readable_id), {
      items: [],
    })

    const meta = await productPageMetadata(setup(course.readable_id))

    expect(meta.title).toBe(`${course.title} | ${siteName}`)
  })

  test("falls back to the product title when the pages API fails", async () => {
    const course = mockCourse()
    setMockResponse.get(urls.pages.coursePages(course.readable_id), "error", {
      code: 500,
    })

    const meta = await productPageMetadata(setup(course.readable_id))

    expect(meta.title).toBe(`${course.title} | ${siteName}`)
  })

  test("uses the product's feature image, or the default image", async () => {
    const withImage = mockCourse(
      factories.courses.course({
        page: { feature_image_src: "https://example.com/feature.png" },
      }),
    )
    const withoutImage = mockCourse(
      factories.courses.course({ page: { feature_image_src: "" } }),
    )
    for (const course of [withImage, withoutImage]) {
      mockWagtailMeta(course.readable_id, {
        seo_title: "",
        search_description: "",
      })
    }

    const [metaWithImage, metaWithoutImage] = await Promise.all([
      productPageMetadata(setup(withImage.readable_id)),
      productPageMetadata(setup(withoutImage.readable_id)),
    ])

    expect(metaWithImage.twitter?.images).toEqual([
      "https://example.com/feature.png",
    ])
    expect(metaWithoutImage.twitter?.images).toEqual([DEFAULT_RESOURCE_IMG])
  })

  test("is a 404 when there's no live product", async () => {
    const readableId = "course-v1:MITx+missing"
    setMockResponse.get(
      urls.courses.coursesList({ readable_id: readableId, live: true }),
      { results: [] },
    )
    setMockResponse.get(urls.pages.coursePages(readableId), { items: [] })

    await productPageMetadata(setup(readableId))

    expect(nextNavigationMocks.notFound).toHaveBeenCalled()
  })
})
