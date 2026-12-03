import React from "react"
import {
  renderWithProviders,
  screen,
  setMockResponse,
  user,
  within,
} from "@/test-utils"
import { urls } from "api/test-utils"
import * as factories from "api/test-utils/factories"
import {
  CertificateDesiredEnum,
  CurrentEducationEnum,
  DeliveryEnum,
  GoalsEnum,
} from "api/v0"
import { ProfileContent } from "./ProfileContent"

const setup = () => {
  const profile = factories.user.profile({
    certificate_desired: CertificateDesiredEnum.Yes,
    current_education: CurrentEducationEnum.BachelorsDegree,
    goals: [GoalsEnum.CareerGrowth],
    delivery: [DeliveryEnum.Hybrid],
  })
  setMockResponse.get(urls.userMe.get(), factories.user.user())
  setMockResponse.get(urls.profileMe.get(), profile)
  setMockResponse.get(urls.topics.list({ is_toplevel: true }), {
    count: 0,
    next: null,
    previous: null,
    results: [],
  })
  renderWithProviders(<ProfileContent />)
}

describe("ProfileContent", () => {
  test("Shows the saved single- and multiple-choice answers", async () => {
    setup()

    const certificate = await screen.findByRole("radiogroup", {
      name: "Are you seeking a certificate?",
    })
    expect(
      within(certificate).getByRole("radio", {
        name: "Yes, I am looking for a certificate",
      }),
    ).toBeChecked()
    expect(
      screen.getByRole("combobox", {
        name: "What is your current level of education?",
      }),
    ).toHaveTextContent("Bachelor's degree")
    expect(
      screen.getByRole("checkbox", { name: "Career Growth" }),
    ).toBeChecked()
    expect(screen.getByRole("checkbox", { name: "Hybrid" })).toBeChecked()
  })

  test("Changing the certificate answer enables Update", async () => {
    setup()

    const no = await screen.findByRole("radio", {
      name: "No, I am not looking for a certificate",
    })
    const update = screen.getByRole("button", { name: "Update" })
    expect(update).toBeDisabled()

    await user.click(no)

    expect(no).toBeChecked()
    expect(update).toBeEnabled()
  })
})
