import { renderWithProviders, screen } from "@/test-utils"
import { setMockResponse, urls } from "api/test-utils"
import { useFeatureFlag } from "@/common/useFeatureFlag"
import { useFeatureFlagsSettled } from "@/common/useFeatureFlagsSettled"
import Page, { generateMetadata } from "./page"

jest.mock("@/common/useFeatureFlagsSettled", () => ({
  useFeatureFlagsSettled: jest.fn(),
}))
jest.mock("@/common/useFeatureFlag")
jest.mock("@/app/getQueryClient", () => {
  const actual = jest.requireActual("@/app/getQueryClient")
  return {
    ...actual,
    getQueryClient: () => actual.makeBrowserQueryClient({ maxRetries: 0 }),
  }
})

const props = { params: Promise.resolve({}), searchParams: Promise.resolve({}) }

describe("learn page.tsx", () => {
  test("renders the Learn page when the home page redesign is on", async () => {
    jest.mocked(useFeatureFlagsSettled).mockReturnValue(true)
    jest.mocked(useFeatureFlag).mockReturnValue(true)
    setMockResponse.get(urls.userMe.get(), { is_authenticated: false })
    renderWithProviders(await Page(props))
    screen.getByRole("heading", {
      level: 1,
      name: "MIT courses. Free to learn",
    })
  })

  test("sets the title and description metadata", async () => {
    const metadata = await generateMetadata(props)
    expect(String(metadata.title)).toContain("Free MIT courses")
    expect(metadata.description).toBe(
      "Study subjects in depth with free MIT courses, from approachable introductions to rigorous academic materials.",
    )
  })
})
