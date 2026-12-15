import React from "react"
import {
  renderWithProviders,
  screen,
  setMockResponse,
  user,
  waitFor,
} from "@/test-utils"
import { makeRequest } from "api/test-utils"
import {
  urls as mitxUrls,
  factories as mitxFactories,
} from "api/mitxonline-test-utils"
import { ComplianceFormFields, useComplianceForm } from "./ComplianceForm"
import type { UseComplianceFormOptions } from "./ComplianceForm"

const ComplianceForm: React.FC<Partial<UseComplianceFormOptions>> = ({
  onSaved = jest.fn(),
  onDeclined = jest.fn(),
  ...options
}) => {
  const form = useComplianceForm({ onSaved, onDeclined, ...options })
  return (
    <form noValidate onSubmit={form.formik.handleSubmit}>
      <ComplianceFormFields form={form} />
      <button type="button" onClick={form.focusFirstField}>
        Edit
      </button>
      {/* What FormDialog's onReset runs when the dialog opens or closes. */}
      <button type="button" onClick={() => form.formik.resetForm()}>
        Reset
      </button>
      <button type="submit">Save</button>
    </form>
  )
}

/** A profile that passes the form's own validation, so submitting saves it. */
const setupCompleteUser = () => {
  const mitxUser = mitxFactories.user.user({
    legal_address: {
      first_name: "David",
      last_name: ".",
      country: "GB",
      street_address_1: "1 Main St",
      city: "London",
    },
  })
  setMockResponse.get(mitxUrls.userMe.get(), mitxUser)
  setMockResponse.get(mitxUrls.countries.list(), [
    { code: "GB", name: "United Kingdom", states: [] },
  ])
  setMockResponse.patch(mitxUrls.userMe.get(), null)
  return mitxUser
}

const patchCalls = () =>
  jest
    .mocked(makeRequest)
    .mock.calls.map(([request]) => request)
    .filter(
      ({ method, url }) => method === "patch" && url === mitxUrls.userMe.get(),
    )

const waitForProfile = () =>
  waitFor(() =>
    expect(screen.getByRole("textbox", { name: "City" })).not.toHaveValue(""),
  )

describe("useComplianceForm", () => {
  test("saves the profile and calls onSaved", async () => {
    const mitxUser = setupCompleteUser()
    const onSaved = jest.fn()
    renderWithProviders(<ComplianceForm onSaved={onSaved} />)
    await waitForProfile()

    await user.click(screen.getByRole("button", { name: "Save" }))

    await waitFor(() => expect(onSaved).toHaveBeenCalledTimes(1))
    expect(patchCalls()).toHaveLength(1)
    const address = mitxUser.legal_address
    expect(patchCalls()[0].body).toEqual({
      legal_address: {
        first_name: address?.first_name,
        last_name: address?.last_name,
        country: address?.country,
        street_address_1: address?.street_address_1,
        street_address_2: "",
        city: address?.city,
        state: "",
        postal_code: "",
      },
    })
  })

  test("calls onDeclined when retry reports a decline", async () => {
    setupCompleteUser()
    const onSaved = jest.fn()
    const onDeclined = jest.fn()
    renderWithProviders(
      <ComplianceForm
        onSaved={onSaved}
        onDeclined={onDeclined}
        retry={jest.fn().mockResolvedValue({ kind: "declined" })}
      />,
    )
    await waitForProfile()

    await user.click(screen.getByRole("button", { name: "Save" }))

    await waitFor(() => expect(onDeclined).toHaveBeenCalledTimes(1))
    expect(onSaved).not.toHaveBeenCalled()
  })

  test("focusFirstField focuses the first field", async () => {
    setupCompleteUser()
    renderWithProviders(<ComplianceForm />)
    await waitForProfile()

    await user.click(screen.getByRole("button", { name: "Edit" }))

    expect(screen.getByRole("textbox", { name: "First Name" })).toHaveFocus()
  })

  test("after Formik resets the form, an invalid submit still moves focus to the first invalid field", async () => {
    setupCompleteUser()
    renderWithProviders(<ComplianceForm />)
    await waitForProfile()
    const city = screen.getByRole("textbox", { name: "City" })
    const invalidSubmit = async () => {
      await user.clear(city)
      await user.click(screen.getByRole("button", { name: "Save" }))
      await waitFor(() => expect(city).toHaveFocus())
    }
    await invalidSubmit()
    await user.click(screen.getByRole("button", { name: "Reset" }))

    await invalidSubmit()
  })
})
