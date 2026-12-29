import React from "react"
import { renderWithProviders, screen } from "@/test-utils"
import { HOME } from "@/common/urls"
import ErrorPage from "./error"
import { ForbiddenError } from "@/common/errors"
import { setMockResponse, urls, factories } from "api/test-utils"

const makeUser = factories.user.user
const axiosError = (status: number) =>
  Object.assign(new Error("Request failed"), { response: { status } })

test("The error page shows error message", () => {
  const consoleSpy = jest.spyOn(console, "error").mockImplementation()
  const error = new Error("Ruh roh")
  renderWithProviders(<ErrorPage error={error} />)
  screen.getByRole("heading", { name: "Something went wrong." })
  screen.getByText("Oops!")
  const homeLink = screen.getByRole("link", { name: "Home" })
  expect(homeLink).toHaveAttribute("href", HOME)
  expect(consoleSpy).toHaveBeenCalledWith(
    "Error encountered in React error boundary:",
    error,
  )
  consoleSpy.mockRestore()
})

test.each([
  { name: "ForbiddenError", error: new ForbiddenError() },
  { name: "401", error: axiosError(401) },
  { name: "403", error: axiosError(403) },
])(
  "$name shows the forbidden page with a link to HomePage",
  async ({ error }) => {
    const consoleSpy = jest.spyOn(console, "error").mockImplementation()
    setMockResponse.get(urls.userMe.get(), makeUser())

    renderWithProviders(<ErrorPage error={error} />)
    await screen.findByRole("heading", {
      name: "You do not have permission to access this resource.",
    })
    screen.getByText("Oops!")
    const homeLink = screen.getByRole("link", { name: "Home" })
    expect(homeLink).toHaveAttribute("href", HOME)
    expect(consoleSpy).toHaveBeenCalledWith(
      "Error encountered in React error boundary:",
      error,
    )
    consoleSpy.mockRestore()
  },
)
