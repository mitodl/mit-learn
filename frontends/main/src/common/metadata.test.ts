import type { AxiosError, AxiosResponse } from "axios"
import {
  safeGenerateMetadata,
  standardizeMetadata,
  getMetadataAsync,
  wagtailPageMetadata,
} from "./metadata"
import { env } from "@/env"
import { nextNavigationMocks } from "ol-test-utilities/mocks/nextNavigation"
import { setMockResponse, urls, factories } from "api/test-utils"

jest.mock("@/app/getQueryClient", () => {
  const { makeBrowserQueryClient } = jest.requireActual("@/app/getQueryClient")
  return { getQueryClient: () => makeBrowserQueryClient({ maxRetries: 0 }) }
})

describe("safeGenerateMetadata", () => {
  const mockMetadata = {
    title: "Test Title",
    description: "Test Description",
  }

  let consoleErrorSpy: jest.SpyInstance

  beforeEach(() => {
    consoleErrorSpy = jest.spyOn(console, "error").mockImplementation()
  })

  afterEach(() => {
    consoleErrorSpy.mockRestore()
  })

  test("Should call notFound() for errors with status 404", async () => {
    const error: Partial<AxiosError> = {
      response: { status: 404 } as AxiosResponse,
      message: "Not Found",
    }

    const fn = jest.fn().mockRejectedValue(error)

    await safeGenerateMetadata(fn)

    expect(nextNavigationMocks.notFound).toHaveBeenCalled()
    expect(consoleErrorSpy).not.toHaveBeenCalled()
  })

  test("Should return result on success", async () => {
    const fn = jest.fn().mockResolvedValue(mockMetadata)

    const result = await safeGenerateMetadata(fn)

    expect(result).toEqual(mockMetadata)
    expect(nextNavigationMocks.notFound).not.toHaveBeenCalled()
    expect(consoleErrorSpy).not.toHaveBeenCalled()
  })

  test("Should return standardized metadata for non-404 errors", async () => {
    const error = new Error("Something went wrong")
    const fn = jest.fn().mockRejectedValue(error)

    const result = await safeGenerateMetadata(fn)
    const standardizedMetadata = await standardizeMetadata()

    expect(result).toEqual(standardizedMetadata)
    expect(nextNavigationMocks.notFound).not.toHaveBeenCalled()
    expect(consoleErrorSpy).toHaveBeenCalledWith(
      "Error fetching page metadata",
      error,
    )
  })
})

describe("standardizeMetadata", () => {
  test("converts an HTML description to plain text in all description fields", async () => {
    const meta = await standardizeMetadata({
      description: "<p>Daryl Morey &amp; Jessica Gelman</p>",
    })

    expect(meta.description).toBe("Daryl Morey & Jessica Gelman")
    expect(meta.openGraph?.description).toBe("Daryl Morey & Jessica Gelman")
    expect(meta.twitter?.description).toBe("Daryl Morey & Jessica Gelman")
  })
})

describe("wagtailPageMetadata", () => {
  const siteName = env("NEXT_PUBLIC_SITE_NAME")

  test("uses the Title tag, with the site name, in every title field", () => {
    const meta = wagtailPageMetadata({
      meta: { seo_title: "Learn Python Online", search_description: "" },
      title: "Intro to CS",
    })

    expect(meta.title).toBe(`Learn Python Online | ${siteName}`)
    expect(meta.openGraph?.title).toBe(`Learn Python Online | ${siteName}`)
    expect(meta.twitter?.title).toBe(`Learn Python Online | ${siteName}`)
  })

  test("uses the Meta description in every description field", () => {
    const meta = wagtailPageMetadata({
      meta: { seo_title: "", search_description: "Start coding with MIT." },
      title: "Intro to CS",
      description: "Fallback",
    })

    expect(meta.description).toBe("Start coding with MIT.")
    expect(meta.openGraph?.description).toBe("Start coding with MIT.")
    expect(meta.twitter?.description).toBe("Start coding with MIT.")
  })

  test.each([
    ["blank", { seo_title: "  ", search_description: "\n" }],
    ["missing", undefined],
  ])("falls back when the SEO fields are %s", (_label, wagtailMeta) => {
    const meta = wagtailPageMetadata({
      meta: wagtailMeta,
      title: "Intro to CS",
      description: "Fallback",
    })

    expect(meta.title).toBe(`Intro to CS | ${siteName}`)
    expect(meta.openGraph?.title).toBe(`Intro to CS | ${siteName}`)
    expect(meta.description).toBe("Fallback")
  })
})

describe("getMetadataAsync drawer canonical", () => {
  test("canonicalizes the drawer to the resource's learn_url", async () => {
    // A resource with no page of its own: learn_url is this drawer URL, so the
    // canonical is self-referential.
    const resource = factories.learningResources.course({
      learn_url: "http://test.learn.odl.local:8062/search?resource=42",
    })
    setMockResponse.get(
      urls.learningResources.details({ id: resource.id }),
      resource,
    )
    const meta = await getMetadataAsync({
      searchParams: Promise.resolve({ resource: String(resource.id) }),
    })
    expect(meta.alternates?.canonical).toBe(resource.learn_url)
  })

  test("canonicalizes the drawer to a dedicated page where one exists", async () => {
    const resource = factories.learningResources.video({
      learn_url:
        "http://test.learn.odl.local:8062/video/6395/lecture-11?playlist=6384",
    })
    setMockResponse.get(
      urls.learningResources.details({ id: resource.id }),
      resource,
    )
    const meta = await getMetadataAsync({
      searchParams: Promise.resolve({ resource: String(resource.id) }),
    })
    expect(meta.alternates?.canonical).toBe(
      "http://test.learn.odl.local:8062/video/6395/lecture-11?playlist=6384",
    )
  })

  test("no canonical override when ?resource= is not a valid id", async () => {
    const meta = await getMetadataAsync({
      searchParams: Promise.resolve({ resource: "abc" }),
    })
    expect(meta.alternates?.canonical).toBeUndefined()
  })
})
