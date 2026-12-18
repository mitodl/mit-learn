import React from "react"
import {
  renderWithProviders,
  screen,
  setMockResponse,
  waitFor,
} from "@/test-utils"
import { makeRequest, urls } from "api/test-utils"
import { urls as b2bUrls, factories } from "api/mitxonline-test-utils"
import {
  enrollmentAlertErrorUrl,
  EnrollmentErrorType,
} from "@/common/mitxonline"
import * as commonUrls from "@/common/urls"
import { Permission } from "api/hooks/user"
import { MAX_REDIRECTS } from "@/common/useRedirectToAuth"
import { redirect } from "next/navigation"
import EnrollmentCodePage from "./EnrollmentCodePage"

// Mock next-nprogress-bar for App Router
const mockPush = jest.fn<void, [string]>()
jest.mock("next-nprogress-bar", () => ({
  useRouter: () => ({
    push: mockPush,
  }),
}))

describe("EnrollmentCodePage", () => {
  beforeEach(() => {
    jest.clearAllMocks()
    sessionStorage.clear()
    mockPush.mockClear()
  })

  test("Redirects to login when not authenticated, until that loops", async () => {
    setMockResponse.get(urls.userMe.get(), {
      [Permission.Authenticated]: false,
    })

    const mitxUser = factories.user.user()
    setMockResponse.get(b2bUrls.userMe.get(), mitxUser)

    setMockResponse.post(b2bUrls.b2bAttach.b2bAttachView("test-code"), [], {
      code: 403,
    })

    const url = commonUrls.b2bAttachView("test-code")
    const loginUrl = commonUrls.auth({
      next: { pathname: url, searchParams: new URLSearchParams() },
      skipOnboarding: true,
    })
    // Each render is a page load that comes back from login still anonymous.
    for (let i = 1; i <= MAX_REDIRECTS; i++) {
      const { view } = renderWithProviders(
        <EnrollmentCodePage code="test-code" />,
        { url },
      )
      await waitFor(() => {
        expect(jest.mocked(redirect)).toHaveBeenCalledTimes(i)
      })
      expect(jest.mocked(redirect)).toHaveBeenLastCalledWith(loginUrl)
      view.unmount()
    }

    renderWithProviders(<EnrollmentCodePage code="test-code" />, { url })
    await screen.findByRole("heading", { name: /couldn't log you in/ })
    expect(jest.mocked(redirect)).toHaveBeenCalledTimes(MAX_REDIRECTS)
  })

  test("Shows validating message when logged in", async () => {
    setMockResponse.get(urls.userMe.get(), {
      [Permission.Authenticated]: true,
    })

    const mitxUser = factories.user.user()
    setMockResponse.get(b2bUrls.userMe.get(), mitxUser)

    const { promise } = Promise.withResolvers()
    setMockResponse.post(b2bUrls.b2bAttach.b2bAttachView("test-code"), promise)

    renderWithProviders(<EnrollmentCodePage code="test-code" />, {
      url: commonUrls.B2B_ATTACH_VIEW,
    })

    await screen.findByText('Validating code "test-code"...')
  })

  test("Stores contract info and redirects to dashboard success on successful attachment", async () => {
    setMockResponse.get(urls.userMe.get(), {
      [Permission.Authenticated]: true,
    })

    const contract = factories.contracts.contract()

    const attachUrl = b2bUrls.b2bAttach.b2bAttachView("test-code")
    setMockResponse.post(attachUrl, [contract], { code: 201 })

    renderWithProviders(<EnrollmentCodePage code="test-code" />, {
      url: commonUrls.B2B_ATTACH_VIEW,
    })

    await waitFor(() => {
      expect(makeRequest).toHaveBeenCalledWith(
        expect.objectContaining({ method: "post", url: attachUrl }),
      )
    })

    await waitFor(() => {
      expect(mockPush).toHaveBeenCalled()
    })
    const url = new URL(mockPush.mock.calls[0][0], "http://localhost")
    expect(url.pathname).toBe("/dashboard")
    expect(url.searchParams.get("enrollment_status")).toBe("success")
    expect(url.searchParams.get("enrollment_title")).toBe(contract.name)
    expect(url.searchParams.get("enrollment_org_id")).toBe(
      String(contract.organization),
    )
  })

  test("Redirects to dashboard when user already attached to all contracts (200 status)", async () => {
    setMockResponse.get(urls.userMe.get(), {
      [Permission.Authenticated]: true,
    })

    const attachUrl = b2bUrls.b2bAttach.b2bAttachView("already-used-code")

    // 200 status indicates user already attached to all contracts - redirect home without success state
    setMockResponse.post(attachUrl, [], { code: 200 })

    renderWithProviders(<EnrollmentCodePage code="already-used-code" />, {
      url: commonUrls.B2B_ATTACH_VIEW,
    })

    await waitFor(() => {
      expect(makeRequest).toHaveBeenCalledWith(
        expect.objectContaining({ method: "post", url: attachUrl }),
      )
    })

    await waitFor(() => {
      expect(mockPush).toHaveBeenCalledWith(commonUrls.DASHBOARD_HOME)
    })
  })

  test("Redirects to dashboard with error for invalid code (404 status)", async () => {
    setMockResponse.get(urls.userMe.get(), {
      [Permission.Authenticated]: true,
    })

    const attachUrl = b2bUrls.b2bAttach.b2bAttachView("invalid-code")
    // 404 status indicates invalid or expired enrollment code
    setMockResponse.post(attachUrl, {}, { code: 404 })

    renderWithProviders(<EnrollmentCodePage code="invalid-code" />, {
      url: commonUrls.B2B_ATTACH_VIEW,
    })

    await waitFor(() => {
      expect(makeRequest).toHaveBeenCalledWith(
        expect.objectContaining({ method: "post", url: attachUrl }),
      )
    })

    await waitFor(() => {
      expect(mockPush).toHaveBeenCalledWith(
        enrollmentAlertErrorUrl(EnrollmentErrorType.INVALID_ENROLLMENT_CODE),
      )
    })
  })
})
