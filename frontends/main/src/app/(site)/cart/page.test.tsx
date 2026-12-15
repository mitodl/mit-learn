import React from "react"
import { notFound, redirect } from "next/navigation"
import { allowConsoleErrors } from "ol-test-utilities"
import { factories, setMockResponse, urls } from "api/test-utils"
import { renderWithProviders, screen, waitFor } from "@/test-utils"
import { FeatureFlags } from "@/common/feature_flags"
import { useFeatureFlag } from "@/common/useFeatureFlag"
import { useFeatureFlagsSettled } from "@/common/useFeatureFlagsSettled"
import Page, { metadata } from "./page"

jest.mock("@/common/useFeatureFlagsSettled", () => ({
  useFeatureFlagsSettled: jest.fn(),
}))
jest.mock("@/common/useFeatureFlag")
jest.mock("@/app-pages/CartPage/CartPage", () => ({
  __esModule: true,
  default: () => <div data-testid="cart-page" />,
}))

const mockNotFound = jest.mocked(notFound)
const mockRedirect = jest.mocked(redirect)

const setFlag = (enabled: boolean) => {
  jest.mocked(useFeatureFlagsSettled).mockReturnValue(true)
  jest
    .mocked(useFeatureFlag)
    .mockImplementation((flag) => flag === FeatureFlags.LearnCart && enabled)
}

const setSignedIn = (isAuthenticated: boolean) =>
  setMockResponse.get(
    urls.userMe.get(),
    factories.user.user({ is_authenticated: isAuthenticated }),
  )

describe("cart page.tsx", () => {
  test("is not indexed", () => {
    expect(metadata.robots).toEqual({ index: false })
  })

  test("is not found, not a login redirect, for a signed-out visitor with the flag off", () => {
    allowConsoleErrors()
    mockNotFound.mockImplementation(() => {
      throw new Error("NEXT_NOT_FOUND")
    })
    setFlag(false)
    setSignedIn(false)

    expect(() => renderWithProviders(<Page />)).toThrow("NEXT_NOT_FOUND")
  })

  test("sends a signed-out visitor with the flag on to login, then back to the cart", async () => {
    setFlag(true)
    setSignedIn(false)

    renderWithProviders(<Page />, { url: "/cart" })

    await waitFor(() => expect(mockRedirect).toHaveBeenCalled())
    const loginUrl = new URL(mockRedirect.mock.calls[0][0])
    expect(new URL(loginUrl.searchParams.get("next")!).pathname).toBe("/cart")
    expect(screen.queryByTestId("cart-page")).not.toBeInTheDocument()
  })

  test("renders the cart for a signed-in learner with the flag on", async () => {
    setFlag(true)
    setSignedIn(true)

    renderWithProviders(<Page />)

    await screen.findByTestId("cart-page")
  })
})
