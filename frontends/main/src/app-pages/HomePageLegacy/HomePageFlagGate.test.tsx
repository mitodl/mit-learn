import React from "react"
import { renderWithProviders, screen } from "@/test-utils"
import { FeatureFlags } from "@/common/feature_flags"
import { useFeatureFlag } from "@/common/useFeatureFlag"
import HomePageFlagGate from "./HomePageFlagGate"

jest.mock("@/common/useFeatureFlag")
jest.mock("@/app-pages/HomePage/HomePage", () => ({
  __esModule: true,
  default: () => <div>The home page</div>,
}))
jest.mock("./HomePageLegacy", () => ({
  __esModule: true,
  default: () => <div>The legacy home page</div>,
}))
const mockedUseFeatureFlag = jest.mocked(useFeatureFlag)

describe("HomePageFlagGate", () => {
  test.each([
    { on: true, shown: "The home page", hidden: "The legacy home page" },
    { on: false, shown: "The legacy home page", hidden: "The home page" },
  ])("home-page-redesign $on shows $shown", ({ on, shown, hidden }) => {
    mockedUseFeatureFlag.mockImplementation(
      (flag) => on && flag === FeatureFlags.HomePageRedesign,
    )
    renderWithProviders(<HomePageFlagGate heroImageIndex={1} />)
    expect(screen.getByText(shown)).toBeInTheDocument()
    expect(screen.queryByText(hidden)).not.toBeInTheDocument()
  })
})
