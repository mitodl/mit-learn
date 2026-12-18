import { renderHook } from "@testing-library/react"
import { useFeatureFlag } from "./useFeatureFlag"
import { FeatureFlags } from "./feature_flags"
import { EXPLORE, EXPLORE_PAGE } from "./urls"
import { useExploreHref } from "./useExploreHref"

jest.mock("./useFeatureFlag")
const mockUseFeatureFlag = jest.mocked(useFeatureFlag)

describe("useExploreHref", () => {
  test("is the Explore page while its flag is on", () => {
    mockUseFeatureFlag.mockReturnValue(true)
    const { result } = renderHook(() => useExploreHref())
    expect(result.current).toBe(EXPLORE_PAGE)
    expect(mockUseFeatureFlag).toHaveBeenCalledWith(
      FeatureFlags.ExplorePageRedesign,
    )
  })

  test("is the learning materials search while its flag is off", () => {
    mockUseFeatureFlag.mockReturnValue(false)
    const { result } = renderHook(() => useExploreHref())
    expect(result.current).toBe(EXPLORE)
  })
})
