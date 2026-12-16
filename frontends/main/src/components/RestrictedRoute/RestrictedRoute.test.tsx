import React from "react"
import {
  renderWithProviders,
  screen,
  TestingErrorBoundary,
  waitFor,
} from "../../test-utils"
import RestrictedRoute from "./RestrictedRoute"
import { Permission } from "api/hooks/user"
import { allowConsoleErrors } from "ol-test-utilities"
import { setMockResponse, urls, factories } from "api/test-utils"
import { ForbiddenError } from "@/common/errors"
import { redirect } from "next/navigation"
import * as routes from "@/common/urls"
import { MAX_REDIRECTS } from "@/common/useRedirectToAuth"

const makeUser = factories.user.user

beforeEach(() => {
  sessionStorage.clear()
})

test("Renders children if permission check satisfied", async () => {
  const errors: unknown[] = []
  setMockResponse.get(urls.userMe.get(), makeUser({ is_authenticated: true }))

  renderWithProviders(
    <RestrictedRoute requires={Permission.Authenticated}>
      Hello, world!
    </RestrictedRoute>,
  )

  await screen.findByText("Hello, world!")
  expect(!errors.length).toBe(true)
})

test.each(
  Object.values(Permission).filter((p) => p !== Permission.Authenticated),
)(
  "Throws error if and only if lacking required permission",
  async (permission) => {
    allowConsoleErrors()
    setMockResponse.get(urls.userMe.get(), makeUser({ [permission]: false }))

    const onError = jest.fn()
    renderWithProviders(
      <TestingErrorBoundary onError={onError}>
        <RestrictedRoute requires={permission}>Hello, world!</RestrictedRoute>
      </TestingErrorBoundary>,
    )

    await waitFor(() => {
      expect(onError).toHaveBeenCalled()
    })
    const error = onError.mock.calls[0][0]
    expect(error).toEqual(new ForbiddenError("Not allowed."))
  },
)

test("Sends anonymous users to log in, then shows an error if that loops", async () => {
  setMockResponse.get(urls.userMe.get(), { is_authenticated: false })
  const route = (
    <RestrictedRoute requires={Permission.Authenticated}>
      Secret
    </RestrictedRoute>
  )

  // Each render is a page load that comes back from login still anonymous.
  for (let i = 1; i <= MAX_REDIRECTS; i++) {
    const { view } = renderWithProviders(route, { url: "/dashboard" })
    await waitFor(() => {
      expect(jest.mocked(redirect)).toHaveBeenCalledTimes(i)
    })
    expect(jest.mocked(redirect)).toHaveBeenLastCalledWith(
      routes.auth({
        next: { pathname: "/dashboard", searchParams: new URLSearchParams() },
      }),
    )
    view.unmount()
  }

  renderWithProviders(route, { url: "/dashboard" })
  await screen.findByRole("heading", { name: /couldn't log you in/ })
  expect(jest.mocked(redirect)).toHaveBeenCalledTimes(MAX_REDIRECTS)
  expect(screen.queryByText("Secret")).not.toBeInTheDocument()
})
